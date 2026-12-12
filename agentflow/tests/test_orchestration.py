"""Tests for DAG orchestration engine: success, retry, timeout, failure propagation, and approvals."""

from __future__ import annotations

import threading
import time
from datetime import timedelta
from pathlib import Path

from bson import ObjectId

from ai.dag_executor import (
    DAGValidationError,
    ExecutionLimits,
    StepOutcome,
    StepSpec,
    execute_dag,
)
from ai.llm_provider import MockLLMProvider, OpenAIProvider
from ai.orchestrator import (
    approve_or_reject_pipeline_run,
    get_orchestration_run_detail,
    list_orchestration_runs,
    rerun_failed_pipeline_steps,
    run_standard_cx_pipeline,
)
from backend.auth_service import AuthSession, _SESSION_STATE_KEY, register_organization_admin
from backend.conversation_service import create_conversation, get_conversation_detail
from backend.customer_service import create_customer
from config.settings import Settings
from database import collections as col
from models.agent import ExecutionStatus
from models.base import utc_now
from models.user import UserRole
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _orch_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.USERS] = _InMemoryCollection(col.USERS, unique_fields=(("email",),))
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.CUSTOMERS] = _InMemoryCollection(
        col.CUSTOMERS,
        unique_fields=(("organization_id", "email"),),
    )
    db._collections[col.AI_AGENTS] = _InMemoryCollection(
        col.AI_AGENTS,
        unique_fields=(("organization_id", "name"),),
    )
    return db


def test_dag_executor_parallel_retry_timeout_limits_and_failure_propagation() -> None:
    """Verify DAG thread pool parallelism, retries, timeouts, limits, and failure propagation."""
    # 1. Parallel execution + retry success
    attempts_counter = {"n": 0}
    active_threads: list[str] = []
    lock = threading.Lock()

    def root_fn(_up):
        return StepOutcome(ok=True, output_data={"v": 1}, prompt_tokens=10, completion_tokens=5)

    def branch_a(_up):
        with lock:
            active_threads.append(threading.current_thread().name)
        attempts_counter["n"] += 1
        if attempts_counter["n"] == 1:
            return StepOutcome(ok=False, error="Transient glitch")
        return StepOutcome(ok=True, output_data={"a": 2}, prompt_tokens=15, completion_tokens=5)

    def branch_b(_up):
        with lock:
            active_threads.append(threading.current_thread().name)
        time.sleep(0.03)
        return StepOutcome(ok=True, output_data={"b": 3}, prompt_tokens=10, completion_tokens=10)

    def join_fn(up):
        return StepOutcome(ok=True, output_data={"sum": up["a"]["a"] + up["b"]["b"]})

    ok_res = execute_dag(
        [
            StepSpec("root", "Root", "intake", "Intake", (), root_fn),
            StepSpec("a", "Branch A", "a", "A", ("root",), branch_a, max_retries=1, retry_backoff_seconds=0.01),
            StepSpec("b", "Branch B", "b", "B", ("root",), branch_b),
            StepSpec("join", "Join", "join", "Join", ("a", "b"), join_fn),
        ],
        limits=ExecutionLimits(max_workers=4),
    )
    assert ok_res.status == ExecutionStatus.SUCCEEDED
    by_id = {s.step_id: s for s in ok_res.steps}
    assert by_id["a"].attempts == 2
    assert by_id["join"].output_data["sum"] == 5

    # 2. Timeout + failure propagation to downstream steps
    def slow_fn(_up):
        time.sleep(0.35)
        return StepOutcome(ok=True)

    timeout_res = execute_dag(
        [
            StepSpec("slow", "Slow Step", "slow", "Slow", (), slow_fn, timeout_seconds=0.05, max_retries=0),
            StepSpec("after", "Downstream", "after", "After", ("slow",), lambda _u: StepOutcome(ok=True)),
        ]
    )
    assert timeout_res.status == ExecutionStatus.TIMED_OUT
    t_steps = {s.step_id: s for s in timeout_res.steps}
    assert t_steps["slow"].status == ExecutionStatus.TIMED_OUT
    assert t_steps["after"].status == ExecutionStatus.CANCELLED
    assert "timed out" in (timeout_res.error_message or "").lower()

    # 3. Failure propagation (never marks SUCCEEDED when a step fails)
    fail_res = execute_dag(
        [
            StepSpec("s1", "Fail Step", "s1", "S1", (), lambda _u: StepOutcome(ok=False, error="Bad input"), max_retries=0),
            StepSpec("s2", "Blocked", "s2", "S2", ("s1",), lambda _u: StepOutcome(ok=True)),
        ]
    )
    assert fail_res.status == ExecutionStatus.FAILED
    f_steps = {s.step_id: s for s in fail_res.steps}
    assert f_steps["s1"].status == ExecutionStatus.FAILED
    assert f_steps["s2"].status == ExecutionStatus.CANCELLED
    assert "Bad input" in (fail_res.error_message or "")

    # 4. Token limit enforcement
    tok_res = execute_dag(
        [
            StepSpec("t1", "Heavy Step", "t1", "T1", (), lambda _u: StepOutcome(ok=True, prompt_tokens=100, completion_tokens=100)),
            StepSpec("t2", "Next Step", "t2", "T2", ("t1",), lambda _u: StepOutcome(ok=True)),
        ],
        limits=ExecutionLimits(max_tokens=50),
    )
    assert tok_res.status == ExecutionStatus.FAILED
    assert "Token limit exceeded" in (tok_res.error_message or "")

    # 5. Cycle detection
    import pytest

    with pytest.raises(DAGValidationError):
        execute_dag(
            [
                StepSpec("x", "X", "x", "X", ("y",), lambda _u: StepOutcome(ok=True)),
                StepSpec("y", "Y", "y", "Y", ("x",), lambda _u: StepOutcome(ok=True)),
            ]
        )


def test_standard_cx_pipeline_approval_deliver_store_analytics_and_isolation() -> None:
    """Trigger CX pipeline, pause for approval, approve reply, verify storage & org isolation."""
    db = _orch_fake_db()
    settings = Settings(app_env="development")
    reg_a = register_organization_admin(
        organization_name="Orch Org A",
        full_name="Operator A",
        email="op-a@orch.test",
        password="Password123!",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    reg_b = register_organization_admin(
        organization_name="Orch Org B",
        full_name="Operator B",
        email="op-b@orch.test",
        password="Password123!",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert reg_a.ok and reg_a.session is not None
    assert reg_b.ok and reg_b.session is not None
    org_a_id = reg_a.session.organization_id
    org_b_id = reg_b.session.organization_id

    cust = create_customer(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        full_name="Morgan Client",
        email="morgan@client.test",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.ok and cust.customer is not None and cust.customer.id is not None

    conv = create_conversation(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        customer_id=cust.customer.id,
        subject="Subscription invoice help",
        initial_message="Can you explain our billing cycle?",
        db=db,  # type: ignore[arg-type]
    )
    assert conv.ok and conv.conversation is not None and conv.conversation.id is not None
    conv_id = conv.conversation.id

    def _pipeline_mock_handler(_sys: str, _usr: str, schema) -> dict:
        name = schema.__name__ if schema else ""
        if name == "SentimentOutput":
            return {"sentiment": "neutral", "urgency": "medium", "escalation_recommended": False, "key_signals": ["billing"]}
        if name == "CustomerSupportOutput":
            return {"suggested_reply": "Your workspace bills on the 1st of each month.", "recommended_action": "reply", "needs_human_escalation": False}
        return {"answer": "Billing cycles run monthly or annually.", "cited_titles": ["Billing FAQ"], "knowledge_gaps": ""}

    mock_llm = MockLLMProvider(handler=_pipeline_mock_handler)

    # Run with approval gate enabled -> pauses at awaiting_approval
    paused = run_standard_cx_pipeline(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=reg_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=conv_id,
        require_approval=True,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert paused.ok is True
    assert paused.run is not None and paused.run.id is not None
    assert paused.run.status == ExecutionStatus.AWAITING_APPROVAL
    assert "Billing FAQ" in (paused.run.pending_reply or "")
    step_map = {s.step_id: s for s in paused.steps}
    assert step_map["sentiment"].status == ExecutionStatus.SUCCEEDED
    assert step_map["support"].status == ExecutionStatus.SUCCEEDED
    assert step_map["knowledge"].status == ExecutionStatus.SUCCEEDED
    assert step_map["combine"].status == ExecutionStatus.SUCCEEDED
    assert step_map["approval_gate"].status == ExecutionStatus.AWAITING_APPROVAL
    assert step_map["deliver_channel"].status == ExecutionStatus.PENDING

    # Org B cannot view or approve Org A's run
    assert list_orchestration_runs(actor_role=reg_b.session.role, organization_id=org_b_id, db=db) == []  # type: ignore[arg-type]
    assert get_orchestration_run_detail(actor_role=reg_b.session.role, organization_id=org_b_id, run_id=paused.run.id, db=db) is None  # type: ignore[arg-type]
    assert approve_or_reject_pipeline_run(
        actor_role=reg_b.session.role,
        actor_user_id=reg_b.session.user_id,
        actor_name=reg_b.session.full_name,
        organization_id=org_b_id,
        run_id=paused.run.id,
        approve=True,
        db=db,  # type: ignore[arg-type]
    ).ok is False

    # Approve and deliver edited reply
    approved_text = "Your workspace bills monthly on the 1st. (Approved)"
    resumed = approve_or_reject_pipeline_run(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=reg_a.session.full_name,
        organization_id=org_a_id,
        run_id=paused.run.id,
        approve=True,
        edited_reply=approved_text,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert resumed.ok is True
    assert resumed.run is not None
    assert resumed.run.status == ExecutionStatus.SUCCEEDED
    assert all(s.status == ExecutionStatus.SUCCEEDED for s in resumed.steps)

    # Verify conversation, delivered message, and analytics persisted
    detail = get_conversation_detail(
        actor_role=reg_a.session.role,
        organization_id=org_a_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert detail is not None
    assert detail.conversation.sentiment == "neutral"
    assert detail.conversation.ai_suggestion == approved_text
    assert any(m.content == approved_text for m in detail.messages)
    assert any(
        d.get("metric_name") == "orchestration_pipeline_completed"
        for d in db[col.ANALYTICS].docs
    )


def test_failed_pipeline_honest_error_and_rerun_failed_steps() -> None:
    """Unconfigured provider fails honestly at sentiment, cancels downstream, and reruns cleanly."""
    db = _orch_fake_db()
    settings = Settings(app_env="development")
    reg = register_organization_admin(
        organization_name="Rerun Org",
        full_name="Op",
        email="op@rerun.test",
        password="Password123!",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert reg.ok and reg.session is not None
    org_id = reg.session.organization_id

    cust = create_customer(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        organization_id=org_id,
        full_name="Client R",
        email="client@rerun.test",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.customer is not None and cust.customer.id is not None
    conv = create_conversation(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        organization_id=org_id,
        customer_id=cust.customer.id,
        subject="Rerun test",
        initial_message="Help please",
        db=db,  # type: ignore[arg-type]
    )
    assert conv.conversation is not None and conv.conversation.id is not None

    # 1. Run with unconfigured provider -> fails honestly at sentiment, cancels downstream
    failed = run_standard_cx_pipeline(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        actor_name=reg.session.full_name,
        organization_id=org_id,
        conversation_id=conv.conversation.id,
        require_approval=False,
        llm_provider=OpenAIProvider(settings=Settings(openai_api_key=None)),
        db=db,  # type: ignore[arg-type]
    )
    assert failed.ok is False
    assert failed.run is not None and failed.run.id is not None
    assert failed.run.status == ExecutionStatus.FAILED
    f_map = {s.step_id: s for s in failed.steps}
    assert f_map["customer_message"].status == ExecutionStatus.SUCCEEDED
    assert f_map["sentiment"].status == ExecutionStatus.FAILED
    assert f_map["support"].status == ExecutionStatus.CANCELLED
    assert f_map["deliver_channel"].status == ExecutionStatus.CANCELLED

    # 2. Rerun failed steps with configured MockLLMProvider -> completes cleanly
    mock_llm = MockLLMProvider(
        handler=lambda _s, _u, schema: (
            {"sentiment": "positive", "urgency": "low", "escalation_recommended": False, "key_signals": []}
            if schema.__name__ == "SentimentOutput"
            else {"suggested_reply": "Glad to help!", "recommended_action": "reply", "needs_human_escalation": False}
            if schema.__name__ == "CustomerSupportOutput"
            else {"answer": "Info", "cited_titles": [], "knowledge_gaps": ""}
        )
    )
    rerun = rerun_failed_pipeline_steps(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        actor_name=reg.session.full_name,
        organization_id=org_id,
        run_id=failed.run.id,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert rerun.ok is True
    assert rerun.run is not None
    assert rerun.run.status == ExecutionStatus.SUCCEEDED
    assert all(s.status == ExecutionStatus.SUCCEEDED for s in rerun.steps)


def test_orchestration_monitor_page_renders_without_exceptions() -> None:
    """Agent Orchestration UI page renders cleanly via AppTest."""
    from streamlit.testing.v1 import AppTest

    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Orch UI Org",
        email="ui@orch.test",
        full_name="UI Admin",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() + timedelta(hours=2),
    )
    script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from database.repositories import PaginatedResult\n"
        "from app_pages.orchestration import render_orchestration_page\n"
        "empty_page = PaginatedResult(items=[], total=0, page=1, page_size=50, total_pages=0, has_next=False, has_prev=False)\n"
        "with patch('app_pages.orchestration.list_conversations', return_value=empty_page), \\\n"
        "     patch('app_pages.orchestration.list_orchestration_runs', return_value=[]):\n"
        "    render_orchestration_page()\n"
    )
    at = AppTest.from_string(script, default_timeout=10)
    at.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at.run()
    assert not at.exception
    assert "Multi-Agent Orchestration Monitor" in "\n".join(b.value for b in at.markdown)
