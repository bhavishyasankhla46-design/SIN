"""Tests for AIService (retry/timeout/failure/cost estimate), Agent CRUD/tools, Dashboard, Inbox & Webhook."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from openai import APITimeoutError, OpenAIError
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from ai.llm_provider import MockLLMProvider, OpenAIProvider
from api.webhooks import create_webhook_app
from backend.auth_service import AuthSession, _SESSION_STATE_KEY, register_organization_admin
from backend.conversation_service import (
    create_conversation,
    list_conversations,
    takeover_conversation,
)
from backend.customer_service import create_customer
from config.permissions import PermissionDeniedError
from config.settings import Settings
from database import collections as col
from database.repositories import PaginatedResult
from models.agent import AgentStatus, ExecutionStatus
from models.base import utc_now
from models.conversation import ConversationStatus, PriorityLevel
from models.user import UserRole
from services.agent_service import (
    AGENT_TEMPLATES,
    check_agent_tool_permission,
    create_agent,
    create_agent_from_template,
    delete_agent,
    list_agent_executions,
    list_agents,
    run_agent_test,
    set_agent_active,
    update_agent,
)
from services.ai_service import AIService, estimate_token_cost, get_prompt_version
from services.dashboard_service import compute_command_center
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _full_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.USERS] = _InMemoryCollection(col.USERS, unique_fields=(("email",),))
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.AI_AGENTS] = _InMemoryCollection(col.AI_AGENTS, unique_fields=(("organization_id", "name"),))
    db._collections[col.CUSTOMERS] = _InMemoryCollection(
        col.CUSTOMERS,
        unique_fields=(("organization_id", "email"),),
    )
    return db


def test_ai_service_unconfigured_demo_cost_estimate_retry_timeout_and_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify honest not-configured, labeled DEMO sample, cost estimate, retries, timeouts, and failures."""
    db = _full_fake_db()
    org_id = ObjectId()

    # 1. No API key, demo_mode=False -> honest 'AI not configured', no fake output
    svc_off = AIService(settings=Settings(app_env="development", demo_mode=False))
    assert svc_off.is_configured() is False
    assert svc_off.status_label() == "AI not configured"
    off_res = svc_off.generate_response(user_prompt="Hello", organization_id=org_id, db=db)  # type: ignore[arg-type]
    assert off_res.ok is False
    assert off_res.status == "not_configured"
    assert off_res.content == ""

    # 2. No API key, demo_mode=True -> clearly labeled DEMO DATA response
    svc_demo = AIService(settings=Settings(app_env="development", demo_mode=True))
    demo_res = svc_demo.generate_response(user_prompt="Hello", organization_id=org_id, db=db)  # type: ignore[arg-type]
    assert demo_res.ok is True
    assert demo_res.is_demo is True
    assert "DEMO DATA" in demo_res.content

    # 3. Versioned prompt & cost estimate label
    spec = get_prompt_version("customer_support")
    assert spec is not None and spec.version == "v1.0"
    est = estimate_token_cost(model="gpt-4o-mini", prompt_tokens=1000, completion_tokens=500)
    assert est.is_estimate is True
    assert est.label == "estimate"
    assert est.estimated_usd > 0

    # 4. Success with MockLLMProvider -> logs usage_records
    mock_svc = AIService(
        provider=MockLLMProvider(responses=["Draft reply from AgentFlow."]),
        settings=Settings(app_env="development", openai_model="gpt-4o-mini"),
    )
    ok_res = mock_svc.generate_response(
        user_prompt="Customer asked for invoice.",
        prompt_key="inbox_reply_draft",
        organization_id=org_id,
        db=db,  # type: ignore[arg-type]
    )
    assert ok_res.ok is True
    assert ok_res.prompt_version == "v1.0"
    assert ok_res.cost_estimate is not None and ok_res.cost_estimate.label == "estimate"
    assert len(db[col.USAGE_RECORDS].docs) == 1

    # 5. OpenAIProvider transient timeout -> retry succeeds on 2nd attempt
    attempts = {"n": 0}

    class _RetryClient:
        class _Chat:
            class _Completions:
                def create(self, **_kwargs):
                    attempts["n"] += 1
                    if attempts["n"] == 1:
                        raise APITimeoutError(request=None)  # type: ignore[arg-type]
                    return SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="Recovered answer"))],
                        usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
                        model="gpt-4o-mini",
                    )

            completions = _Completions()

        chat = _Chat()

    cfg_key = Settings(openai_api_key=SecretStr("sk-test-fake-key-123456"), openai_base_url="https://api.example.test/v1")
    provider = OpenAIProvider(settings=cfg_key, max_retries=1, retry_backoff_seconds=0.0)
    monkeypatch.setattr(provider, "_build_client", lambda _t: _RetryClient())
    retry_svc = AIService(provider=provider, settings=cfg_key)
    retry_res = retry_svc.generate_response(user_prompt="Retry test", organization_id=org_id, db=db)  # type: ignore[arg-type]
    assert retry_res.ok is True
    assert attempts["n"] == 2

    # 6. Exhausted timeout -> status == "timeout"
    class _TimeoutClient:
        class _Chat:
            class _Completions:
                def create(self, **_kwargs):
                    raise APITimeoutError(request=None)  # type: ignore[arg-type]

            completions = _Completions()

        chat = _Chat()

    provider_to = OpenAIProvider(settings=cfg_key, max_retries=1, retry_backoff_seconds=0.0)
    monkeypatch.setattr(provider_to, "_build_client", lambda _t: _TimeoutClient())
    to_res = AIService(provider=provider_to, settings=cfg_key).generate_response(user_prompt="Timeout")
    assert to_res.ok is False and to_res.status == "timeout"

    # 7. Hard OpenAIError -> status == "error"
    class _FailClient:
        class _Chat:
            class _Completions:
                def create(self, **_kwargs):
                    raise OpenAIError("Bad gateway 502")

            completions = _Completions()

        chat = _Chat()

    provider_err = OpenAIProvider(settings=cfg_key, max_retries=0, retry_backoff_seconds=0.0)
    monkeypatch.setattr(provider_err, "_build_client", lambda _t: _FailClient())
    err_res = AIService(provider=provider_err, settings=cfg_key).generate_response(user_prompt="Fail")
    assert err_res.ok is False and err_res.status == "error"


def test_agent_crud_templates_tool_permissions_test_run_and_org_isolation() -> None:
    """Verify agent templates, CRUD, sensitive tool approval flags, test run logging, & isolation."""
    db = _full_fake_db()
    org_a = ObjectId()
    org_b = ObjectId()
    user_a = ObjectId()

    assert set(AGENT_TEMPLATES.keys()) == {
        "Customer Support",
        "Sales",
        "Lead Qualification",
        "Research",
        "Workflow Automation",
    }

    # Create from Lead Qualification template (contains sensitive `update_crm_record`)
    created = create_agent_from_template(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        template_name="Lead Qualification",
        custom_name="Inbound Lead Scorer",
        db=db,  # type: ignore[arg-type]
    )
    assert created.ok and created.agent is not None and created.agent.id is not None
    agent = created.agent

    # Tool whitelist & approval flags
    perm_safe = check_agent_tool_permission(agent, "read_customer_profile")
    assert perm_safe.allowed is True and perm_safe.requires_approval is False
    perm_sensitive = check_agent_tool_permission(agent, "update_crm_record")
    assert perm_sensitive.allowed is True and perm_sensitive.requires_approval is True
    with pytest.raises(PermissionDeniedError):
        check_agent_tool_permission(agent, "send_external_reply")

    # Disallowed tool rejected cleanly on Test Run
    mock_svc = AIService(provider=MockLLMProvider(responses=["Score: High fit", "Updated reply"]))
    blocked_run = run_agent_test(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        agent_id=agent.id,
        user_input="Score Acme lead",
        requested_tools=["send_external_reply"],
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert blocked_run.ok is False and blocked_run.status == "permission_denied"

    # Valid Test Run with sensitive tool succeeds, flags approval_required_tools, logs execution
    ok_run = run_agent_test(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        agent_id=agent.id,
        user_input="Score Acme lead",
        requested_tools=["read_customer_profile", "update_crm_record"],
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert ok_run.ok is True
    assert ok_run.approval_required_tools == ("update_crm_record",)
    assert len(list_agent_executions(actor_role=UserRole.OWNER, organization_id=org_a, agent_id=agent.id, db=db)) == 1  # type: ignore[arg-type]

    # Edit, deactivate, verify inactive blocked from run, then delete
    upd = update_agent(
        actor_role=UserRole.ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        agent_id=agent.id,
        description="Updated lead scorer",
        db=db,  # type: ignore[arg-type]
    )
    assert upd.ok is True
    deact = set_agent_active(
        actor_role=UserRole.ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        agent_id=agent.id,
        active=False,
        db=db,  # type: ignore[arg-type]
    )
    assert deact.ok and deact.agent is not None and deact.agent.status == AgentStatus.PAUSED
    inactive_run = run_agent_test(
        actor_role=UserRole.ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        agent_id=agent.id,
        user_input="Should fail when paused",
        ai_service=mock_svc,
        db=db,  # type: ignore[arg-type]
    )
    assert inactive_run.ok is False and inactive_run.status == "inactive"

    # Org B cannot list, update, or delete Org A's agent
    assert list_agents(actor_role=UserRole.OWNER, organization_id=org_b, db=db) == []  # type: ignore[arg-type]
    assert update_agent(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_b, agent_id=agent.id, name="Hijack", db=db).ok is False  # type: ignore[arg-type]
    assert delete_agent(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_b, agent_id=agent.id, db=db).ok is False  # type: ignore[arg-type]

    # Org A deletes cleanly
    deleted = delete_agent(actor_role=UserRole.OWNER, actor_user_id=user_a, organization_id=org_a, agent_id=agent.id, db=db)  # type: ignore[arg-type]
    assert deleted.ok is True
    assert list_agents(actor_role=UserRole.OWNER, organization_id=org_a, db=db) == []  # type: ignore[arg-type]


def test_inbox_filtering_human_handoff_dashboard_metrics_and_fastapi_webhook() -> None:
    """Verify inbox team/priority filters, human handoff, Command Center metrics, & FastAPI webhook."""
    db = _full_fake_db()
    reg_a = register_organization_admin(
        organization_name="CX Corp",
        full_name="Sam Owner",
        email="sam@cxcorp.test",
        password="StrongPassword!123",
        db=db,  # type: ignore[arg-type]
    )
    assert reg_a.ok and reg_a.organization is not None and reg_a.user is not None
    org_a = str(reg_a.organization.id)
    user_a = str(reg_a.user.id)

    # Create active agent + manual conversation + webhook ingestion via FastAPI TestClient
    create_agent(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        name="Inbox Helper",
        system_prompt="Draft replies.",
        db=db,  # type: ignore[arg-type]
    )
    cust = create_customer(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        full_name="Maya Client",
        email="maya@buyer.test",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.customer is not None
    conv = create_conversation(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        organization_id=org_a,
        customer_id=str(cust.customer.id),
        subject="Enterprise SSO setup",
        initial_message="Need SAML guidance.",
        team="Technical Support",
        priority=PriorityLevel.HIGH,
        db=db,  # type: ignore[arg-type]
    )
    assert conv.ok and conv.conversation is not None

    # FastAPI Webhook endpoint test (unauthorized rejected 401, valid ingested 201)
    wh_settings = Settings(webhook_secret=SecretStr("whsec-test-secret-999"))
    app = create_webhook_app(settings=wh_settings, db=db)  # type: ignore[arg-type]
    client = TestClient(app)

    unauth = client.post(
        f"/api/webhooks/conversations/{org_a}",
        json={
            "customer_name": "Webhook User",
            "customer_email": "wh@external.test",
            "subject": "Inbound Hook",
            "message": "Webhook message arrived",
            "team": "Sales",
            "priority": "medium",
        },
    )
    assert unauth.status_code == 401

    ok_hook = client.post(
        f"/api/webhooks/conversations/{org_a}",
        headers={"X-AgentFlow-Webhook-Secret": "whsec-test-secret-999"},
        json={
            "customer_name": "Webhook User",
            "customer_email": "wh@external.test",
            "subject": "Inbound Hook",
            "message": "Webhook message arrived",
            "team": "Sales",
            "priority": "medium",
        },
    )
    assert ok_hook.status_code == 201
    assert ok_hook.json()["ok"] is True

    # Filter inbox strictly by team="Technical Support" and team="Sales"
    tech_list = list_conversations(
        actor_role=UserRole.OWNER,
        organization_id=org_a,
        team="Technical Support",
        db=db,  # type: ignore[arg-type]
    )
    assert tech_list.total == 1 and tech_list.items[0].subject == "Enterprise SSO setup"

    sales_list = list_conversations(
        actor_role=UserRole.OWNER,
        organization_id=org_a,
        team="Sales",
        db=db,  # type: ignore[arg-type]
    )
    assert sales_list.total == 1 and sales_list.items[0].subject == "Inbound Hook"

    # Human handoff sets human_takeover=True and logs audit + system message
    handoff = takeover_conversation(
        actor_role=UserRole.OWNER,
        actor_user_id=user_a,
        actor_name="Sam Owner",
        organization_id=org_a,
        conversation_id=str(conv.conversation.id),
        db=db,  # type: ignore[arg-type]
    )
    assert handoff.ok and handoff.conversation is not None
    assert handoff.conversation.human_takeover is True

    # Command Center metrics reflect real database counts (isolated from Org B)
    cc = compute_command_center(
        actor_role=UserRole.OWNER,
        organization_id=org_a,
        start_date=date.today() - timedelta(days=7),
        end_date=date.today(),
        db=db,  # type: ignore[arg-type]
    )
    assert cc.metrics.active_agents == 1
    assert cc.metrics.total_conversations == 2
    assert len(cc.recent_activity) >= 2

    cc_other = compute_command_center(
        actor_role=UserRole.OWNER,
        organization_id=ObjectId(),
        db=db,  # type: ignore[arg-type]
    )
    assert cc_other.metrics.active_agents == 0
    assert cc_other.metrics.total_conversations == 0


def test_dashboard_agents_and_inbox_ui_smoke() -> None:
    """Dashboard, Agents, and Inbox pages render cleanly via AppTest."""
    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Command Org",
        email="cmd@example.com",
        full_name="Cmd Admin",
        role=UserRole.OWNER,
        expires_at=utc_now() + timedelta(hours=2),
    )

    dash_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "import pandas as pd\n"
        "from services.dashboard_service import CommandCenterData, CommandCenterMetrics\n"
        "from app_pages.dashboard import render_dashboard_page\n"
        "empty_cc = CommandCenterData(\n"
        "    metrics=CommandCenterMetrics(0, 0, 0, 0, 0, None, False),\n"
        "    conversations_by_day=pd.DataFrame(columns=['date', 'count']),\n"
        "    automation_outcomes=pd.DataFrame(columns=['status', 'count']),\n"
        "    recent_activity=[],\n"
        ")\n"
        "with patch('app_pages.dashboard.compute_command_center', return_value=empty_cc):\n"
        "    render_dashboard_page()\n"
    )
    at_dash = AppTest.from_string(dash_script, default_timeout=10)
    at_dash.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_dash.run()
    assert not at_dash.exception
    assert "Command Center" in "\n".join(b.value for b in at_dash.markdown)

    agents_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from app_pages.agents import render_agents_page\n"
        "with patch('app_pages.agents.list_org_agents', return_value=[]):\n"
        "    render_agents_page()\n"
    )
    at_ag = AppTest.from_string(agents_script, default_timeout=10)
    at_ag.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_ag.run()
    assert not at_ag.exception
    assert "AI Agent Management" in "\n".join(b.value for b in at_ag.markdown)

    inbox_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from database.repositories import PaginatedResult\n"
        "from app_pages.inbox import render_inbox_page\n"
        "empty = PaginatedResult(items=[], total=0, page=1, page_size=50, total_pages=0, has_next=False, has_prev=False)\n"
        "with patch('app_pages.inbox.list_customers', return_value=empty), \\\n"
        "     patch('app_pages.inbox.list_assignable_agents', return_value=[]), \\\n"
        "     patch('app_pages.inbox.list_conversations', return_value=empty):\n"
        "    render_inbox_page()\n"
    )
    at_in = AppTest.from_string(inbox_script, default_timeout=10)
    at_in.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_in.run()
    assert not at_in.exception
    assert "Customer Experience Inbox" in "\n".join(b.value for b in at_in.markdown)
