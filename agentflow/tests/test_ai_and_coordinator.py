"""Unit tests for LLMProvider, 7 specialized agents, Central Coordinator, and Inbox AI wiring."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from bson import ObjectId

from ai.agents import (
    AGENT_REGISTRY,
    AnalyticsInput,
    CustomerSupportInput,
    EmailInput,
    KnowledgeInput,
    SalesInput,
    SentimentInput,
    WorkflowAutomationInput,
    ensure_seven_agents_for_org,
    list_org_agents,
    update_org_agent_settings,
)
from ai.base_agent import AgentRunContext, ReadOnlyOrgToolbox, ToolAccessDeniedError
from ai.coordinator import (
    AgentFlowCoordinator,
    analyze_conversation_with_ai,
    decide_task_approval,
    list_assistant_tasks,
)
from ai.llm_provider import MockLLMProvider, OpenAIProvider
from backend.auth_service import AuthSession, _SESSION_STATE_KEY, register_organization_admin
from backend.conversation_service import create_conversation, get_conversation_detail
from backend.customer_service import create_customer
from config.settings import Settings
from database import collections as col
from models.agent import AgentStatus
from models.base import utc_now
from models.user import UserRole
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _ai_fake_db() -> _InMemoryDatabase:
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


def test_openai_provider_reports_not_configured_without_key() -> None:
    """OpenAIProvider never fabricates output when OPENAI_API_KEY is missing."""
    provider = OpenAIProvider(settings=Settings(openai_api_key=None))
    assert provider.is_configured() is False

    txt = provider.generate_text(system_prompt="sys", user_prompt="hi")
    assert txt.ok is False and txt.status == "not_configured" and txt.content == ""

    from pydantic import BaseModel

    class _Dummy(BaseModel):
        value: str

    js = provider.generate_json(system_prompt="sys", user_prompt="hi", response_model=_Dummy)
    assert js.ok is False and js.status == "not_configured" and js.data is None


def test_read_only_toolbox_and_whitelist_enforcement() -> None:
    """Agents cannot invoke tools outside their whitelist and never receive raw DB access."""
    db = _ai_fake_db()
    org_id = ObjectId()
    toolbox = ReadOnlyOrgToolbox(organization_id=org_id, actor_role=UserRole.ORG_ADMIN, db=db)  # type: ignore[arg-type]

    metrics = toolbox.call_tool("get_overview_metrics", ("get_overview_metrics",))
    assert metrics["total_customers"] == 0

    with pytest.raises(ToolAccessDeniedError):
        toolbox.call_tool("get_overview_metrics", ("search_knowledge",))


def test_all_seven_agents_execute_and_persist_metrics_and_errors() -> None:
    """All 7 specialized agents persist in `ai_agents`, execute via MockLLMProvider, and log errors."""
    db = _ai_fake_db()
    org_id = ObjectId()
    agents = ensure_seven_agents_for_org(organization_id=org_id, db=db)  # type: ignore[arg-type]
    assert len(agents) == 7
    assert {a.agent_key for a in agents} == {
        "customer_support",
        "sentiment_analysis",
        "sales",
        "analytics",
        "email",
        "knowledge_base",
        "workflow_automation",
    }

    mock_llm = MockLLMProvider(
        responses=[
            {"suggested_reply": "Happy to help!", "recommended_action": "reply", "needs_human_escalation": False},
            {"sentiment": "neutral", "urgency": "low", "escalation_recommended": False, "key_signals": ["calm"]},
            {"qualification_tier": "qualified", "recommended_plan": "Professional", "next_steps": ["Demo"], "draft_response": "Let's chat."},
            {"summary": "0 customers", "key_observations": ["Empty org"], "metrics_referenced": {"total_customers": 0}},
            {"email_subject": "Follow-up", "email_body": "Hello!", "requires_send_approval": True},
            {"answer": "No matching docs found.", "cited_titles": [], "knowledge_gaps": "Add FAQ doc"},
            {"recommended_workflow_name": "Intake Triage", "trigger_type": "conversation_created", "proposed_steps": ["Classify", "Route"], "requires_approval": True},
        ]
    )
    ctx = AgentRunContext(
        organization_id=org_id,
        actor_role=UserRole.ORG_ADMIN,
        llm_provider=mock_llm,
        toolbox=ReadOnlyOrgToolbox(organization_id=org_id, actor_role=UserRole.ORG_ADMIN, db=db),  # type: ignore[arg-type]
    )

    inputs = {
        "customer_support": CustomerSupportInput(query="Where is my order?"),
        "sentiment_analysis": SentimentInput(text="Thanks for checking."),
        "sales": SalesInput(inquiry="Interested in Professional for 12 seats."),
        "analytics": AnalyticsInput(question="How many customers do we have?"),
        "email": EmailInput(objective="Send onboarding follow-up"),
        "knowledge_base": KnowledgeInput(question="How do invitations work?"),
        "workflow_automation": WorkflowAutomationInput(goal="Automate urgent escalations"),
    }

    for key, payload in inputs.items():
        res = AGENT_REGISTRY[key].execute(context=ctx, raw_input=payload, db=db)  # type: ignore[arg-type]
        assert res.ok is True and res.output is not None

    # Verify invalid JSON logs to agent error_log and increments failed_runs
    bad_llm = MockLLMProvider(responses=["{not-valid-json"])
    bad_ctx = AgentRunContext(
        organization_id=org_id,
        actor_role=UserRole.ORG_ADMIN,
        llm_provider=bad_llm,
        toolbox=ctx.toolbox,
    )
    fail_res = AGENT_REGISTRY["sentiment_analysis"].execute(
        context=bad_ctx,
        raw_input=SentimentInput(text="Testing error log"),
        db=db,  # type: ignore[arg-type]
    )
    assert fail_res.ok is False

    refreshed = {a.agent_key: a for a in list_org_agents(actor_role=UserRole.ORG_ADMIN, organization_id=org_id, db=db)}  # type: ignore[arg-type]
    sent_doc = refreshed["sentiment_analysis"]
    assert sent_doc.metrics["total_runs"] == 2
    assert sent_doc.metrics["successful_runs"] == 1
    assert sent_doc.metrics["failed_runs"] == 1
    assert len(sent_doc.error_log) == 1
    assert len(sent_doc.task_history) == 2

    # Pausing an agent prevents execution
    assert sent_doc.id is not None
    update_org_agent_settings(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=ObjectId(),
        organization_id=org_id,
        agent_id=sent_doc.id,
        status=AgentStatus.PAUSED,
        model_name="gpt-4o-mini",
        temperature=0.1,
        system_prompt=sent_doc.system_prompt,
        db=db,  # type: ignore[arg-type]
    )
    paused_res = AGENT_REGISTRY["sentiment_analysis"].execute(
        context=ctx,
        raw_input=SentimentInput(text="Should not run"),
        db=db,  # type: ignore[arg-type]
    )
    assert paused_res.ok is False and paused_res.status == "paused"


def test_coordinator_multi_agent_task_plan_approval_and_isolation() -> None:
    """Coordinator delegates to >=2 agents, logs in `assistant_tasks`, and creates approval request."""
    db = _ai_fake_db()
    org_a = ObjectId()
    org_b = ObjectId()
    user_a = ObjectId()

    mock_llm = MockLLMProvider(
        responses=[
            # 1. TaskPlan selecting 2 agents with consequential action requiring approval
            {
                "goal": "Analyze metrics and draft follow-up email",
                "selected_agents": ["analytics", "email"],
                "steps": [
                    {"agent_key": "analytics", "objective": "Summarize current customer and conversation counts"},
                    {"agent_key": "email", "objective": "Draft customer follow-up email"},
                ],
                "requires_approval": True,
                "proposed_consequential_action": "Send drafted follow-up email to customer",
                "rationale": "Requires analytics context plus outbound email draft.",
            },
            # 2. AnalyticsAgent JSON output
            {
                "summary": "Workspace currently has 0 customers and 0 active threads.",
                "key_observations": ["No conversations recorded yet."],
                "metrics_referenced": {"total_customers": 0},
                "caveats": "Empty workspace.",
            },
            # 3. EmailAgent JSON output
            {
                "email_subject": "Checking in on your onboarding",
                "email_body": "Hi there, let us know if you need help setting up your workspace.",
                "requires_send_approval": True,
            },
            # 4. Coordinator synthesized response
            "Analytics checked your workspace metrics and the Email Agent drafted a follow-up message awaiting your approval.",
        ]
    )

    coordinator = AgentFlowCoordinator(llm_provider=mock_llm)
    res = coordinator.handle_request(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        user_request="Review our metrics and draft a follow-up email to send to our customer.",
        conversation_history=[{"role": "user", "content": "Working on onboarding today."}],
        db=db,  # type: ignore[arg-type]
    )

    assert res.ok is True
    assert res.task_id is not None
    assert res.task_plan is not None
    assert len(res.task_plan.selected_agents) == 2
    assert set(res.agent_outputs.keys()) == {"analytics", "email"}
    assert res.requires_approval is True
    assert res.approval_status == "pending_approval"
    assert res.total_tokens > 0

    # Logged in assistant_tasks and scoped strictly to org_a
    org_a_tasks = list_assistant_tasks(actor_role=UserRole.ORG_ADMIN, organization_id=org_a, db=db)  # type: ignore[arg-type]
    assert len(org_a_tasks) == 1
    assert org_a_tasks[0].selected_agents == ["analytics", "email"]
    assert list_assistant_tasks(actor_role=UserRole.ORG_ADMIN, organization_id=org_b, db=db) == []  # type: ignore[arg-type]

    # Approve the pending task
    approved = decide_task_approval(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        task_id=res.task_id,
        approve=True,
        db=db,  # type: ignore[arg-type]
    )
    assert approved is not None and approved.approval_status == "approved"


def test_inbox_sentiment_and_suggested_reply_wiring() -> None:
    """Inbox stays 'not analyzed' when unconfigured, and populates when provider succeeds."""
    db = _ai_fake_db()
    settings = Settings(app_env="development")
    reg = register_organization_admin(
        organization_name="AI Inbox Org",
        full_name="Inbox Admin",
        email="ai-inbox@example.test",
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
        full_name="Taylor Customer",
        email="taylor@example.test",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.ok and cust.customer is not None and cust.customer.id is not None

    conv = create_conversation(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        organization_id=org_id,
        customer_id=cust.customer.id,
        subject="Delayed shipment",
        initial_message="My package still hasn't arrived and I'm frustrated.",
        db=db,  # type: ignore[arg-type]
    )
    assert conv.ok and conv.conversation is not None and conv.conversation.id is not None
    conv_id = conv.conversation.id

    # Unconfigured provider -> stays None ('not analyzed')
    unconf = analyze_conversation_with_ai(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        organization_id=org_id,
        conversation_id=conv_id,
        llm_provider=OpenAIProvider(settings=Settings(openai_api_key=None)),
        db=db,  # type: ignore[arg-type]
    )
    assert unconf.ok is False and unconf.status == "not_configured"
    detail_before = get_conversation_detail(
        actor_role=reg.session.role,
        organization_id=org_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert detail_before is not None
    assert detail_before.conversation.sentiment is None
    assert detail_before.conversation.ai_suggestion is None

    # Configured MockLLMProvider -> persists real sentiment & suggested reply
    mock_llm = MockLLMProvider(
        responses=[
            {"sentiment": "frustrated", "urgency": "high", "escalation_recommended": True, "key_signals": ["delayed"]},
            {"suggested_reply": "I apologize for the delay—let me check your shipment tracking immediately.", "recommended_action": "check_tracking", "needs_human_escalation": True},
        ]
    )
    ok_res = analyze_conversation_with_ai(
        actor_role=reg.session.role,
        actor_user_id=reg.session.user_id,
        organization_id=org_id,
        conversation_id=conv_id,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert ok_res.ok is True
    assert ok_res.sentiment == "frustrated"
    assert "apologize" in (ok_res.suggested_reply or "")

    detail_after = get_conversation_detail(
        actor_role=reg.session.role,
        organization_id=org_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert detail_after is not None
    assert detail_after.conversation.sentiment == "frustrated"
    assert detail_after.conversation.ai_suggestion == ok_res.suggested_reply


def test_ai_assistant_page_renders_honestly_when_unconfigured() -> None:
    """AI Assistant UI renders cleanly and shows Not Configured when OPENAI_API_KEY is absent."""
    from streamlit.testing.v1 import AppTest

    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="AI UI Org",
        email="ui@example.test",
        full_name="UI Admin",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() + timedelta(hours=2),
    )
    script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from app_pages.ai_assistant import render_ai_assistant_page\n"
        "with patch('app_pages.ai_assistant.list_assistant_tasks', return_value=[]):\n"
        "    render_ai_assistant_page()\n"
    )
    at = AppTest.from_string(script, default_timeout=10)
    at.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at.run()
    assert not at.exception
    rendered = "\n".join(b.value for b in at.markdown)
    assert "AgentFlow Central Assistant" in rendered
    assert "Not Configured" in rendered
