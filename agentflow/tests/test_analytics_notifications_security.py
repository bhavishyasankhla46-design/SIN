"""Tests for detailed Analytics, Notifications, Settings secret masking, and Security hardening."""

from __future__ import annotations

import pathlib
import re
from datetime import date, timedelta

import pytest
from bson import ObjectId
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from ai.llm_provider import MockLLMProvider
from ai.orchestrator import run_standard_cx_pipeline
from backend.analytics_service import (
    build_analytics_csv,
    build_analytics_markdown_report,
    compute_detailed_analytics,
    seed_org_demo_records,
)
from backend.auth_service import AuthSession, _SESSION_STATE_KEY, register_organization_admin
from backend.conversation_service import create_conversation, send_conversation_message
from backend.customer_service import create_customer
from backend.notification_service import (
    create_notification,
    list_notifications,
    list_pending_approvals,
    mark_all_notifications_read,
    mark_notification_read,
    unread_notification_count,
)
from config.permissions import PermissionDeniedError
from config.settings import BASE_DIR, Settings
from database import collections as col
from models.agent import AgentExecution, ExecutionStatus
from models.base import utc_now
from models.conversation import ConversationStatus, MessageSender, PriorityLevel
from models.user import UserRole
from models.workflow import WorkflowExecution
from tests.test_database import _InMemoryDatabase

AGENTFLOW_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _register_org(db: _InMemoryDatabase, *, email: str, org_name: str):
    res = register_organization_admin(
        full_name=f"{org_name} Admin",
        email=email,
        password="StrongPassword!123",
        organization_name=org_name,
        db=db,  # type: ignore[arg-type]
    )
    assert res.ok and res.session is not None
    return res


def test_detailed_analytics_date_filters_demo_separation_and_isolation() -> None:
    """Detailed analytics separates demo/prod, filters dates, exports CSV/MD, and isolates orgs."""
    db = _InMemoryDatabase()
    org_a = _register_org(db, email="ana_a@example.com", org_name="Analytics Org A")
    org_b = _register_org(db, email="ana_b@example.com", org_name="Analytics Org B")
    assert org_a.session is not None and org_b.session is not None

    org_a_id = org_a.session.organization_id
    org_b_id = org_b.session.organization_id

    cust_a = create_customer(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        full_name="Prod Customer",
        email="prod@example.com",
        db=db,  # type: ignore[arg-type]
    )
    assert cust_a.ok and cust_a.customer is not None

    conv_a = create_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        customer_id=str(cust_a.customer.id),
        subject="Billing delay",
        initial_message="We still have not received invoice confirmation.",
        priority=PriorityLevel.HIGH,
        assigned_user_id=org_a.session.user_id,
        db=db,  # type: ignore[arg-type]
    )
    assert conv_a.ok and conv_a.conversation is not None

    # Update production conversation with sentiment, satisfaction, response time, and resolved status
    db[col.CONVERSATIONS].update_one(
        {"_id": conv_a.conversation.id},
        {
            "$set": {
                "status": ConversationStatus.RESOLVED.value,
                "sentiment": "positive",
                "satisfaction_score": 4.8,
                "last_response_time_ms": 1200,
            }
        },
    )
    # Also insert an older production conversation outside a 3-day window
    old_ts = utc_now() - timedelta(days=20)
    db[col.CONVERSATIONS].insert_one(
        {
            "organization_id": ObjectId(org_a_id),
            "customer_id": cust_a.customer.id,
            "subject": "Old archived inquiry",
            "status": ConversationStatus.OPEN.value,
            "priority": PriorityLevel.LOW.value,
            "sentiment": "neutral",
            "is_demo": False,
            "created_at": old_ts,
            "updated_at": old_ts,
        }
    )

    # Seed demo data for Org A (adds demo conversations + executions)
    seed_org_demo_records(actor_role=org_a.session.role, organization_id=org_a_id, db=db)  # type: ignore[arg-type]

    # Add an agent execution & workflow run for Org A production
    db[col.AGENT_EXECUTIONS].insert_one(
        AgentExecution(
            organization_id=ObjectId(org_a_id),
            agent_id=ObjectId(),
            step_name="Sentiment Analysis",
            agent_name="Sentiment Analyst",
            status=ExecutionStatus.SUCCEEDED,
            latency_ms=310,
            prompt_tokens=90,
            completion_tokens=40,
            is_demo=False,
        ).to_mongo()
    )
    db[col.WORKFLOW_EXECUTIONS].insert_one(
        WorkflowExecution(
            organization_id=ObjectId(org_a_id),
            workflow_id=ObjectId(),
            run_name="VIP Escalation",
            pipeline_type="custom_workflow",
            status=ExecutionStatus.SUCCEEDED,
            is_demo=False,
        ).to_mongo()
    )

    # Production-only view over all time -> excludes demo records
    prod_all = compute_detailed_analytics(
        actor_role=org_a.session.role,
        organization_id=org_a_id,
        data_scope="production",
        db=db,  # type: ignore[arg-type]
    )
    assert prod_all.metrics.total_conversations == 2
    assert prod_all.metrics.resolved_conversations == 1
    assert prod_all.metrics.resolution_rate == 50.0
    assert prod_all.metrics.satisfaction_score == 4.8
    assert prod_all.metrics.demo_record_count > 0
    assert prod_all.metrics.production_record_count >= 4
    assert not prod_all.agent_metrics.empty
    assert not prod_all.workflow_metrics.empty
    assert not prod_all.team_metrics.empty

    # Recent date window excludes the 20-day-old conversation
    today = date.today()
    prod_recent = compute_detailed_analytics(
        actor_role=org_a.session.role,
        organization_id=org_a_id,
        start_date=today - timedelta(days=3),
        end_date=today,
        data_scope="production",
        db=db,  # type: ignore[arg-type]
    )
    assert prod_recent.metrics.total_conversations == 1
    assert prod_recent.metrics.resolution_rate == 100.0

    # Demo-only view excludes production records
    demo_only = compute_detailed_analytics(
        actor_role=org_a.session.role,
        organization_id=org_a_id,
        data_scope="demo",
        db=db,  # type: ignore[arg-type]
    )
    assert demo_only.metrics.total_conversations == 2
    assert set(demo_only.volume_by_day["data_origin"].unique()) == {"demo"}

    # CSV & Markdown exports
    csv_bytes = build_analytics_csv(prod_recent)
    assert b"Total Conversations,1" in csv_bytes
    md_text = build_analytics_markdown_report(prod_recent, organization_name="Analytics Org A")
    assert "Analytics Org A" in md_text
    assert "Sentiment Distribution" in md_text

    # Invalid date range fails cleanly
    with pytest.raises(ValueError):
        compute_detailed_analytics(
            actor_role=org_a.session.role,
            organization_id=org_a_id,
            start_date=today,
            end_date=today - timedelta(days=1),
            db=db,  # type: ignore[arg-type]
        )

    # Support agent cannot read Analytics
    with pytest.raises(PermissionDeniedError):
        compute_detailed_analytics(
            actor_role=UserRole.SUPPORT_AGENT,
            organization_id=org_a_id,
            db=db,  # type: ignore[arg-type]
        )

    # Org B sees zero Org A telemetry
    org_b_report = compute_detailed_analytics(
        actor_role=org_b.session.role,
        organization_id=org_b_id,
        data_scope="all",
        db=db,  # type: ignore[arg-type]
    )
    assert org_b_report.metrics.total_conversations == 0
    assert org_b_report.metrics.total_agent_executions == 0


def test_notifications_fed_by_approvals_read_state_and_org_isolation() -> None:
    """Approval pauses emit notifications; unread filters, mark-read, RBAC, and isolation pass."""
    db = _InMemoryDatabase()
    org_a = _register_org(db, email="notif_a@example.com", org_name="Notif Org A")
    org_b = _register_org(db, email="notif_b@example.com", org_name="Notif Org B")
    assert org_a.session is not None and org_b.session is not None

    org_a_id = org_a.session.organization_id
    org_b_id = org_b.session.organization_id

    cust = create_customer(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        full_name="Notif Customer",
        email="ncust@example.com",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.customer is not None
    conv = create_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        customer_id=str(cust.customer.id),
        subject="Service interruption",
        initial_message="Why is my API returning 500 errors?",
        db=db,  # type: ignore[arg-type]
    )
    assert conv.conversation is not None
    send_conversation_message(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        actor_name="Notif Customer",
        organization_id=org_a_id,
        conversation_id=str(conv.conversation.id),
        sender_type=MessageSender.CUSTOMER,
        content="Why is my API returning 500 errors?",
        db=db,  # type: ignore[arg-type]
    )

    _merged_reply = {
        "sentiment": "negative",
        "urgency": "high",
        "confidence": 0.9,
        "key_signals": ["500 errors"],
        "summary": "API outage complaint",
        "urgency_reason": "500 errors",
        "escalation_recommended": False,
        "suggested_reply": "We are investigating the 500 error right away.",
        "tone": "empathetic",
        "recommended_action": "reply",
        "needs_human_escalation": False,
        "answer": "Restart API client.",
        "found": True,
        "cited_titles": [],
        "confidence_note": "Verified runbook",
    }
    mock_provider = MockLLMProvider(responses=[_merged_reply, _merged_reply, _merged_reply])

    bundle = run_standard_cx_pipeline(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        actor_name=org_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=str(conv.conversation.id),
        require_approval=True,
        llm_provider=mock_provider,
        db=db,  # type: ignore[arg-type]
    )
    assert bundle.run is not None
    assert bundle.run.status == ExecutionStatus.AWAITING_APPROVAL

    # Pipeline pause emitted an unread notification and appears in pending approvals
    unread = list_notifications(
        actor_role=org_a.session.role,
        organization_id=org_a_id,
        unread_only=True,
        db=db,  # type: ignore[arg-type]
    )
    assert len(unread) == 1
    assert "Approval required" in unread[0].title
    assert unread_notification_count(actor_role=org_a.session.role, organization_id=org_a_id, db=db) == 1  # type: ignore[arg-type]

    wf_pending, _ = list_pending_approvals(
        actor_role=org_a.session.role,
        organization_id=org_a_id,
        db=db,  # type: ignore[arg-type]
    )
    assert len(wf_pending) == 1

    # Add a second notification owned by Admin; Support Agent with different ID cannot mark it read
    extra = create_notification(
        organization_id=org_a_id,
        user_id=org_a.session.user_id,
        title="Workflow escalation triggered",
        body="Negative message flagged.",
        level="warning",
        db=db,  # type: ignore[arg-type]
    )
    other_agent_id = str(ObjectId())
    denied = mark_notification_read(
        actor_role=UserRole.SUPPORT_AGENT,
        actor_user_id=other_agent_id,
        organization_id=org_a_id,
        notification_id=str(extra.id),
        is_read=True,
        db=db,  # type: ignore[arg-type]
    )
    assert denied.ok is False
    assert denied.error == "permission_denied"

    # Org B cannot access or mark Org A's notifications
    assert list_notifications(actor_role=org_b.session.role, organization_id=org_b_id, db=db) == []  # type: ignore[arg-type]
    cross_org = mark_notification_read(
        actor_role=org_b.session.role,
        actor_user_id=org_b.session.user_id,
        organization_id=org_b_id,
        notification_id=str(extra.id),
        db=db,  # type: ignore[arg-type]
    )
    assert cross_org.ok is False and cross_org.error == "not_found"

    # Admin marks one read, then marks all remaining read
    mark_one = mark_notification_read(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        notification_id=str(extra.id),
        is_read=True,
        db=db,  # type: ignore[arg-type]
    )
    assert mark_one.ok is True
    assert unread_notification_count(actor_role=org_a.session.role, organization_id=org_a_id, db=db) == 1  # type: ignore[arg-type]

    mark_rest = mark_all_notifications_read(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        db=db,  # type: ignore[arg-type]
    )
    assert mark_rest.ok and mark_rest.updated_count == 1
    assert unread_notification_count(actor_role=org_a.session.role, organization_id=org_a_id, db=db) == 0  # type: ignore[arg-type]


def test_security_hardening_no_committed_or_hardcoded_secrets() -> None:
    """Verify no secret files are present and no production file embeds credentials."""
    assert not (BASE_DIR / ".env").exists()
    assert not (BASE_DIR / ".streamlit" / "secrets.toml").exists()

    gitignore_text = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore_text
    assert ".streamlit/secrets.toml" in gitignore_text

    secret_pattern = re.compile(
        r"sk-proj-[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{30,}|mongodb\+srv://[^<\s:]+:[^<\s@]+@"
    )
    offenders: list[str] = []
    for path in AGENTFLOW_ROOT.rglob("*.py"):
        if ".venv" in path.parts or "tests" in path.parts:
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        if secret_pattern.search(content):
            offenders.append(str(path))
    assert offenders == []


def test_analytics_notifications_and_settings_ui_smoke_and_secret_masking() -> None:
    """Render Analytics, Notifications, and Settings pages cleanly; verify Settings never shows secrets."""
    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Smoke Org",
        email="smoke@example.com",
        full_name="Smoke Admin",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() + timedelta(hours=2),
    )

    # 1. Analytics UI smoke test
    ana_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "import pandas as pd\n"
        "from backend.analytics_service import DetailedAnalyticsData, DetailedAnalyticsMetrics\n"
        "from app_pages.analytics import render_analytics_page\n"
        "empty_data = DetailedAnalyticsData(\n"
        "    metrics=DetailedAnalyticsMetrics('production','2026-01-01','2026-01-30',0,0,None,None,None,0,0,None,0,0,0),\n"
        "    volume_by_day=pd.DataFrame(columns=['date','data_origin','conversations','resolved']),\n"
        "    response_time_by_day=pd.DataFrame(columns=['date','avg_response_time_ms']),\n"
        "    sentiment_distribution=pd.DataFrame(columns=['sentiment','count']),\n"
        "    agent_metrics=pd.DataFrame(columns=['agent_name','executions','succeeded','failed','success_rate','avg_latency_ms','total_tokens']),\n"
        "    team_metrics=pd.DataFrame(columns=['member_name','role','assigned_conversations','resolved_conversations','resolution_rate','avg_response_time_ms']),\n"
        "    workflow_metrics=pd.DataFrame(columns=['workflow_name','runs','succeeded','awaiting_approval','failed','success_rate']),\n"
        "    automation_summary=pd.DataFrame(columns=['category','total','succeeded','failed','success_rate']),\n"
        "    export_rows=pd.DataFrame([{'section':'Summary','name':'Total Conversations','value':'0'}]),\n"
        ")\n"
        "with patch('app_pages.analytics.compute_detailed_analytics', return_value=empty_data):\n"
        "    render_analytics_page()\n"
    )
    at_ana = AppTest.from_string(ana_script, default_timeout=10)
    at_ana.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_ana.run()
    assert not at_ana.exception
    assert "Workspace Analytics" in "\n".join(b.value for b in at_ana.markdown)

    # 2. Notifications UI smoke test
    notif_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from app_pages.notifications import render_notifications_page\n"
        "with patch('app_pages.notifications.unread_notification_count', return_value=0), \\\n"
        "     patch('app_pages.notifications.list_notifications', return_value=[]), \\\n"
        "     patch('app_pages.notifications.list_pending_approvals', return_value=([], [])):\n"
        "    render_notifications_page()\n"
    )
    at_notif = AppTest.from_string(notif_script, default_timeout=10)
    at_notif.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_notif.run()
    assert not at_notif.exception
    assert "Notifications" in "\n".join(b.value for b in at_notif.markdown)

    # 3. Settings UI smoke test & secret-masking guarantee
    canary_openai = "sk-CANARY-NEVER-DISPLAY-999999999"
    canary_mongo = "mongodb+srv://canaryuser:CANARYPASS999@cluster0.example.net/agentflow"
    settings_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from pydantic import SecretStr\n"
        "from config.settings import Settings\n"
        "from database.connection import DatabaseHealth\n"
        "from app_pages.settings_page import render_settings_page\n"
        f"fake_settings = Settings(openai_api_key=SecretStr({canary_openai!r}), mongodb_uri=SecretStr({canary_mongo!r}))\n"
        "fake_health = DatabaseHealth(ok=True, database='agentflow', latency_ms=12.3, message='Connected')\n"
        "with patch('app_pages.settings_page.load_settings', return_value=fake_settings), \\\n"
        "     patch('app_pages.settings_page.check_database_health', return_value=fake_health), \\\n"
        "     patch('app_pages.settings_page._load_org_metadata', return_value=('smoke-org', 'Starter', 2)):\n"
        "    render_settings_page()\n"
    )
    at_set = AppTest.from_string(settings_script, default_timeout=10)
    at_set.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_set.run()
    assert not at_set.exception
    rendered_text = "\n".join(
        [b.value for b in at_set.markdown]
        + [b.value for b in at_set.caption]
        + [b.value for b in at_set.text]
    )
    assert canary_openai not in rendered_text
    assert canary_mongo not in rendered_text
    assert "CANARYPASS999" not in rendered_text
    assert "Not connected" in rendered_text
