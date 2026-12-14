"""Tests for synchronous 3-agent orchestrator, failure policies, approvals, safe conditions, SSRF & workflows."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from openai import APITimeoutError
from pydantic import SecretStr

from ai.llm_provider import MockLLMProvider, OpenAIProvider
from api.webhooks import create_webhook_app
from config.settings import Settings
from database import collections as col
from models.agent import ExecutionStatus
from models.user import UserRole
from models.workflow import WorkflowStep, WorkflowTriggerType
from services.agent_service import (
    AgentSequenceStep,
    create_agent_from_template,
    decide_orchestrator_approval,
    get_sequence_run_executions,
    list_agent_sequence_runs,
    list_pending_orchestrator_approvals,
    resume_agent_orchestrator,
    run_agent_orchestrator,
)
from services.ai_service import AIService
from services.workflow_service import (
    SSRFProtectionError,
    UnsafeConditionError,
    create_structured_workflow,
    decide_workflow_approval_v2,
    fire_workflows_for_event,
    run_workflow_v2,
    safe_eval_condition,
    set_workflow_active,
    validate_outbound_webhook_url,
    validate_workflow_definition,
)
from tests.test_database import _InMemoryCollection, _InMemoryDatabase


def _v2_orch_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.AI_AGENTS] = _InMemoryCollection(col.AI_AGENTS, unique_fields=(("organization_id", "name"),))
    db._collections[col.WORKFLOWS] = _InMemoryCollection(col.WORKFLOWS, unique_fields=(("organization_id", "name"),))
    return db


def test_three_agent_sequence_handoff_approval_and_org_isolation() -> None:
    """3-agent sequence passes context across hops, pauses for approval, resumes, and isolates orgs."""
    db = _v2_orch_db()
    org_a = ObjectId()
    org_b = ObjectId()
    user_a = ObjectId()

    a1 = create_agent_from_template(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_a, template_name="Research", db=db).agent  # type: ignore[arg-type]
    a2 = create_agent_from_template(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_a, template_name="Customer Support", db=db).agent  # type: ignore[arg-type]
    # Lead Qualification template contains `update_crm_record` (requires approval!)
    a3 = create_agent_from_template(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_a, template_name="Lead Qualification", db=db).agent  # type: ignore[arg-type]
    assert a1 and a2 and a3 and a1.id and a2.id and a3.id

    seen_prompts: list[str] = []

    def _capture_handler(_sys: str, user_prompt: str, _schema):
        seen_prompts.append(user_prompt)
        return f"Step output #{len(seen_prompts)}"

    mock_svc = AIService(provider=MockLLMProvider(handler=_capture_handler))
    steps = [
        AgentSequenceStep(step_id="step_1", agent_id=str(a1.id), task_instruction="Summarize customer history"),
        AgentSequenceStep(step_id="step_2", agent_id=str(a2.id), task_instruction="Draft resolution response"),
        AgentSequenceStep(step_id="step_3", agent_id=str(a3.id), task_instruction="Update CRM lead score", requires_approval=True),
    ]

    # Run synchronously -> runs step_1 and step_2, then pauses at step_3 approval gate
    paused = run_agent_orchestrator(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        run_name="3-Agent Sequence",
        ordered_steps=steps,
        initial_input="Enterprise customer asking about Q1 migration",
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert paused.ok is True
    assert paused.run is not None and paused.run.id is not None
    assert paused.run.status == ExecutionStatus.AWAITING_APPROVAL
    assert paused.run.current_step_id == "step_3"
    assert len(seen_prompts) == 2
    assert "Step output #1" in seen_prompts[1]  # Handoff context from step_1 passed to step_2!

    # Appears in pending approvals for Org A, hidden from Org B
    assert len(list_pending_orchestrator_approvals(actor_role=UserRole.MANAGER, organization_id=org_a, db=db)) == 1  # type: ignore[arg-type]
    assert list_pending_orchestrator_approvals(actor_role=UserRole.MANAGER, organization_id=org_b, db=db) == []  # type: ignore[arg-type]

    # Unauthorized Agent cannot approve; cross-org Admin cannot approve
    denied = decide_orchestrator_approval(
        actor_role=UserRole.AGENT,
        actor_user_id=user_a,
        organization_id=org_a,
        run_id=paused.run.id,
        approve=True,
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert denied.ok is False and denied.error == "permission_denied"
    cross = decide_orchestrator_approval(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_b,
        run_id=paused.run.id,
        approve=True,
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert cross.ok is False and cross.error == "not_found"

    # Authorized Owner approves -> completes step_3 and logs audit + handoff hops
    resumed = decide_orchestrator_approval(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        run_id=paused.run.id,
        approve=True,
        reason="Verified CRM update",
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert resumed.ok is True and resumed.run is not None
    assert resumed.run.status == ExecutionStatus.SUCCEEDED
    assert len(seen_prompts) == 3
    assert "Step output #2" in seen_prompts[2]

    hops = get_sequence_run_executions(actor_role=UserRole.OWNER, organization_id=org_a, run_id=paused.run.id, db=db)  # type: ignore[arg-type]
    assert len(hops) == 3
    assert all(h.status == ExecutionStatus.SUCCEEDED for h in hops)
    assert list_agent_sequence_runs(actor_role=UserRole.OWNER, organization_id=org_b, db=db) == []  # type: ignore[arg-type]
    assert any(a["action"] == "orchestrator.approval_approved" for a in db[col.AUDIT_LOGS].docs)


def test_orchestrator_retry_and_failure_policies_stop_skip_escalate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify retry with backoff, plus 'stop' + manual resume, 'skip', and 'escalate' policies."""
    db = _v2_orch_db()
    org_id = ObjectId()
    user_id = ObjectId()
    a1 = create_agent_from_template(actor_role=UserRole.OWNER, actor_user_id=user_id, organization_id=org_id, template_name="Research", db=db).agent  # type: ignore[arg-type]
    a2 = create_agent_from_template(actor_role=UserRole.OWNER, actor_user_id=user_id, organization_id=org_id, template_name="Customer Support", db=db).agent  # type: ignore[arg-type]
    assert a1 and a2 and a1.id and a2.id

    # 1. Retry succeeds on attempt 2 using OpenAIProvider mock
    calls = {"count": 0}

    class _FlakyClient:
        class _Chat:
            class _Completions:
                def create(self, **_kw):
                    calls["count"] += 1
                    if calls["count"] == 1:
                        raise APITimeoutError(request=None)  # type: ignore[arg-type]
                    return SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="Recovered"))],
                        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
                        model="gpt-4o-mini",
                    )

            completions = _Completions()

        chat = _Chat()

    cfg = Settings(openai_api_key=SecretStr("sk-test-123456"))
    provider = OpenAIProvider(settings=cfg, max_retries=0, retry_backoff_seconds=0.0)
    monkeypatch.setattr(provider, "_build_client", lambda _t: _FlakyClient())
    retry_res = run_agent_orchestrator(
        actor_role=UserRole.OWNER,
        actor_user_id=user_id,
        organization_id=org_id,
        run_name="Retry Run",
        ordered_steps=[
            AgentSequenceStep(step_id="step_1", agent_id=str(a1.id), task_instruction="Research", max_retries=1, backoff_seconds=0.0)
        ],
        initial_input="Test retry",
        ai_service=AIService(provider=provider, settings=cfg),
        db=db,  # type: ignore[arg-type]
    )
    assert retry_res.ok is True
    assert retry_res.executions[0].attempts == 2

    # 2. Failure policy = "stop" -> stops, then manual resume recovers with healthy provider
    unconfigured_svc = AIService(settings=Settings(app_env="development", demo_mode=False))
    stopped = run_agent_orchestrator(
        actor_role=UserRole.OWNER,
        actor_user_id=user_id,
        organization_id=org_id,
        run_name="Stop Policy Run",
        ordered_steps=[
            AgentSequenceStep(step_id="step_1", agent_id=str(a1.id), task_instruction="Step 1", max_retries=0, failure_policy="stop"),
            AgentSequenceStep(step_id="step_2", agent_id=str(a2.id), task_instruction="Step 2", max_retries=0, failure_policy="stop"),
        ],
        initial_input="Recoverable task",
        ai_service=unconfigured_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert stopped.ok is False and stopped.run is not None and stopped.run.id is not None
    assert stopped.run.status == ExecutionStatus.FAILED

    healthy_svc = AIService(provider=MockLLMProvider(responses=["Fixed step 1", "Step 2 done"]))
    resumed = resume_agent_orchestrator(
        actor_role=UserRole.OWNER,
        actor_user_id=user_id,
        organization_id=org_id,
        run_id=stopped.run.id,
        ai_service=healthy_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert resumed.ok is True and resumed.run is not None
    assert resumed.run.status == ExecutionStatus.SUCCEEDED

    # 3. Failure policy = "skip" -> step_1 fails, step_2 still runs
    calls_skip = {"n": 0}

    def _fail_first_handler(_sys: str, _u: str, _schema):
        calls_skip["n"] += 1
        if calls_skip["n"] == 1:
            raise RuntimeError("Transient outage")
        return "Step 2 completed after skip"

    class _FirstFailProvider(MockLLMProvider):
        def generate_text(self, **kwargs):
            calls_skip["n"] += 1
            if calls_skip["n"] == 1:
                from ai.llm_provider import LLMResponse

                return LLMResponse(ok=False, status="error", error="Simulated step 1 error")
            return super().generate_text(**kwargs)

    skip_res = run_agent_orchestrator(
        actor_role=UserRole.OWNER,
        actor_user_id=user_id,
        organization_id=org_id,
        run_name="Skip Policy Run",
        ordered_steps=[
            AgentSequenceStep(step_id="step_1", agent_id=str(a1.id), task_instruction="Fails", max_retries=0, backoff_seconds=0.0, failure_policy="skip"),
            AgentSequenceStep(step_id="step_2", agent_id=str(a2.id), task_instruction="Continues", max_retries=0, backoff_seconds=0.0, failure_policy="stop"),
        ],
        initial_input="Proceed even if step 1 fails",
        ai_service=AIService(provider=_FirstFailProvider(responses=["Step 2 ok"])),
        db=db,  # type: ignore[arg-type]
    )
    assert skip_res.ok is True and skip_res.run is not None
    assert skip_res.executions[0].status == ExecutionStatus.FAILED
    assert skip_res.executions[1].status == ExecutionStatus.SUCCEEDED

    # 4. Failure policy = "escalate" -> pauses with AWAITING_APPROVAL + audit + notification
    esc_res = run_agent_orchestrator(
        actor_role=UserRole.OWNER,
        actor_user_id=user_id,
        organization_id=org_id,
        run_name="Escalate Policy Run",
        ordered_steps=[
            AgentSequenceStep(step_id="step_1", agent_id=str(a1.id), task_instruction="Fails", max_retries=0, backoff_seconds=0.0, failure_policy="escalate"),
        ],
        initial_input="Escalate on error",
        ai_service=unconfigured_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert esc_res.ok is False and esc_res.run is not None
    assert esc_res.run.status == ExecutionStatus.AWAITING_APPROVAL
    assert esc_res.run.approval_status == "escalated_to_human"


def test_safe_condition_evaluator_blocks_malicious_inputs() -> None:
    """AST condition evaluator handles valid rules and rejects injection payloads without eval()."""
    ctx = {"priority": "high", "team": "Support", "score": 85, "is_vip": True}
    assert safe_eval_condition("priority == 'high' and team in ['Sales', 'Support']", ctx) is True
    assert safe_eval_condition("score >= 80 and is_vip", ctx) is True
    assert safe_eval_condition("priority == 'low' or not is_vip", ctx) is False

    malicious_payloads = [
        "__import__('os').system('whoami')",
        "(1).__class__.__base__",
        "open('/etc/passwd').read()",
        "[x for x in (1, 2)]",
        "lambda x: x",
        "print('hello')",
    ]
    for bad in malicious_payloads:
        with pytest.raises(UnsafeConditionError):
            safe_eval_condition(bad, ctx)


def test_workflow_validation_ssrf_dry_run_triggers_and_isolation() -> None:
    """Workflow builder rejects empty/cyclic/SSRF URLs, runs dry-run & event triggers cleanly."""
    db = _v2_orch_db()
    org_a = ObjectId()
    org_b = ObjectId()
    user_a = ObjectId()
    db[col.ORGANIZATIONS].insert_one({"_id": org_a, "name": "WF Org A", "slug": "wf-org-a"})

    # 1. Empty workflow & cycle rejection
    with pytest.raises(ValueError, match="at least one step"):
        validate_workflow_definition(steps=[])

    with pytest.raises(ValueError, match="Cycle"):
        validate_workflow_definition(
            steps=[
                WorkflowStep(step_id="s1", name="One", step_type="create_notification", depends_on=["s2"]),
                WorkflowStep(step_id="s2", name="Two", step_type="create_notification", depends_on=["s1"]),
            ]
        )

    # 2. SSRF protection checks
    blocked_urls = [
        "http://hooks.partner.example/hook",  # non-HTTPS
        "https://localhost/hook",
        "https://127.0.0.1/hook",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/hook",
        "https://unlisted.evil.example/hook",  # not in allowlist
    ]
    for bad_url in blocked_urls:
        with pytest.raises(SSRFProtectionError):
            validate_outbound_webhook_url(
                bad_url,
                allowed_domains=["hooks.partner.example"],
                resolver=lambda _h, _p: ["93.184.216.34"],
            )

    # DNS resolving to private IP also blocked!
    with pytest.raises(SSRFProtectionError):
        validate_outbound_webhook_url(
            "https://hooks.partner.example/hook",
            allowed_domains=["hooks.partner.example"],
            resolver=lambda _h, _p: ["192.168.1.50"],
        )

    # Public allowlisted HTTPS URL passes
    assert (
        validate_outbound_webhook_url(
            "https://hooks.partner.example/hook",
            allowed_domains=["hooks.partner.example"],
            resolver=lambda _h, _p: ["93.184.216.34"],
        )
        == "https://hooks.partner.example/hook"
    )

    # 3. Unauthorized role cannot create or activate workflows
    unauth = create_structured_workflow(
        actor_role=UserRole.AGENT,
        actor_user_id=user_a,
        organization_id=org_a,
        name="Blocked WF",
        steps=[WorkflowStep(step_id="s1", name="Notify", step_type="create_notification")],
        db=db,  # type: ignore[arg-type]
    )
    assert unauth.ok is False and unauth.error == "permission_denied"

    # 4. Create active workflow for `new_enquiry` with condition, notification, email, & approval gate
    wf_res = create_structured_workflow(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        name="VIP Enquiry Webhook Flow",
        trigger_type=WorkflowTriggerType.NEW_ENQUIRY.value,
        condition_expression="priority == 'high'",
        allowed_webhook_domains=["hooks.partner.example"],
        steps=[
            WorkflowStep(step_id="s1", name="Notify Team", step_type="create_notification", config={"title": "VIP Enquiry"}),
            WorkflowStep(step_id="s2", name="Email Check", step_type="send_email", config={"to_email": "lead@client.test"}),
            WorkflowStep(step_id="s3", name="Approval Gate", step_type="approval_gate", depends_on=["s2"]),
            WorkflowStep(
                step_id="s4",
                name="Outbound Hook",
                step_type="outbound_webhook",
                depends_on=["s3"],
                config={"url": "https://hooks.partner.example/hook"},
            ),
        ],
        is_active=True,
        resolver=lambda _h, _p: ["93.184.216.34"],
        db=db,  # type: ignore[arg-type]
    )
    assert wf_res.ok and wf_res.workflow is not None and wf_res.workflow.id is not None
    wf = wf_res.workflow

    # Dry-run simulates all 4 steps WITHOUT writing notifications
    dry = run_workflow_v2(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        workflow_id=wf.id,
        event_context={"priority": "high"},
        dry_run=True,
        resolver=lambda _h, _p: ["93.184.216.34"],
        db=db,  # type: ignore[arg-type]
    )
    assert dry.ok is True and dry.run is not None and dry.run.dry_run is True
    assert len(db[col.NOTIFICATIONS].docs) == 0

    # Non-matching event skipped cleanly
    non_match = fire_workflows_for_event(
        trigger_type="new_enquiry",
        organization_id=org_a,
        event_context={"priority": "low"},
        db=db,  # type: ignore[arg-type]
    )
    assert len(non_match) == 1 and non_match[0].condition_matched is False

    # Matching event runs s1 (notification), s2 (email not_configured), pauses at s3 approval_gate
    matched = fire_workflows_for_event(
        trigger_type="new_enquiry",
        organization_id=org_a,
        actor_user_id=user_a,
        event_context={"priority": "high", "subject": "Urgent VIP"},
        db=db,  # type: ignore[arg-type]
    )
    assert len(matched) == 1 and matched[0].run is not None and matched[0].run.id is not None
    assert matched[0].run.status == ExecutionStatus.AWAITING_APPROVAL
    assert "not_configured" in str(matched[0].step_logs[1]["detail"])

    # Deactivate and verify Org B isolation
    assert set_workflow_active(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_b, workflow_id=wf.id, is_active=False, db=db).ok is False  # type: ignore[arg-type]
    assert decide_workflow_approval_v2(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_b, run_id=matched[0].run.id, approve=True, db=db).ok is False  # type: ignore[arg-type]

    # Trigger webhook workflow endpoint via FastAPI TestClient
    simple_wf = create_structured_workflow(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        name="Cron Webhook Triggered Flow",
        trigger_type=WorkflowTriggerType.WEBHOOK.value,
        steps=[WorkflowStep(step_id="s1", name="Notify", step_type="create_notification", config={"title": "Cron ping"})],
        is_active=True,
        db=db,  # type: ignore[arg-type]
    ).workflow
    assert simple_wf and simple_wf.id
    app = create_webhook_app(settings=Settings(webhook_secret=SecretStr("whsec-wf-123")), db=db)  # type: ignore[arg-type]
    client = TestClient(app)
    wh_resp = client.post(
        f"/api/webhooks/workflows/{org_a}/{simple_wf.id}",
        headers={"X-AgentFlow-Webhook-Secret": "whsec-wf-123"},
        json={"source": "external_cron"},
    )
    assert wh_resp.status_code == 200 and wh_resp.json()["ok"] is True
