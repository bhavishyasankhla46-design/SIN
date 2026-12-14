"""Final QA, security hardening, billing limits, integration probes, and E2E tests."""

from __future__ import annotations

import pathlib
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ai.llm_provider import MockLLMProvider
from backend.analytics_service import compute_detailed_analytics
from backend.auth_service import AuthSession
from config.plans import PLAN_CATALOG, get_plan_config
from config.settings import Settings
from database import collections as col
from database.repositories import (
    SubscriptionRepository,
    UsageRecordRepository,
    UserRepository,
    WorkflowRepository,
)
from models.base import PyObjectId
from models.operations import UsageRecord
from models.organization import PlanTier
from models.user import User, UserRole
from models.workflow import WorkflowStep
from services.agent_service import create_agent, create_agent_from_template, list_agents
from services.ai_service import AIService
from services.auth_service import create_invitation, hash_password, register_organization_admin
from services.billing_service import (
    PlanLimitExceededError,
    UnconfiguredPaymentProvider,
    enforce_plan_limit,
    get_org_subscription_and_usage,
    set_organization_plan_tier,
)
from services.contact_service import list_enquiries_admin, submit_enquiry
from services.integrations import (
    CRMIntegration,
    EmailSMTPIntegration,
    ExternalAppsIntegration,
    OpenAICompatibleIntegration,
    WebhookIntegration,
    WhatsAppIntegration,
    get_all_integrations,
)
from services.workflow_service import create_structured_workflow, run_workflow_v2
from tests.test_database import _InMemoryDatabase as FakeDatabase


# ---------------------------------------------------------------------------
# 1. Billing Plan Limits & Payment Provider Honesty
# ---------------------------------------------------------------------------


def test_plan_catalog_and_unconfigured_payment_provider():
    assert set(PLAN_CATALOG.keys()) == {PlanTier.FREE, PlanTier.STARTER, PlanTier.PRO, PlanTier.ENTERPRISE}
    free_cfg = get_plan_config(PlanTier.FREE)
    assert free_cfg.max_agents == 2
    assert free_cfg.max_workflows == 2
    assert free_cfg.max_team_seats == 2

    provider = UnconfiguredPaymentProvider()
    assert provider.is_configured() is False
    status = provider.status_message()
    assert "not yet connected" in status.lower()
    checkout = provider.create_checkout_session(
        organization_id="507f1f77bcf86cd799439011",
        target_plan=PlanTier.PRO,
        customer_email="owner@quota.test",
    )
    assert checkout.ok is False
    assert checkout.configured is False


def test_backend_plan_limits_enforced_across_services():
    db = FakeDatabase()
    settings = Settings(app_env="development")
    reg = register_organization_admin(
        organization_name="Quota Org",
        full_name="Owner User",
        email="owner@quota.test",
        password="StrongPassword123!",
        settings=settings,
        db=db,
    )
    assert reg.ok and reg.session is not None
    org_id = reg.session.organization_id
    user_id = reg.session.user_id
    actor_role = reg.session.role

    # Downgrade to FREE (max_agents=2, max_workflows=2, max_team_seats=2, monthly_ai_calls=100)
    plan_res = set_organization_plan_tier(
        actor_role=actor_role,
        actor_user_id=user_id,
        organization_id=org_id,
        new_plan=PlanTier.FREE,
        db=db,
    )
    assert plan_res.ok

    # Paid tier downgrade/upgrade blocked honestly when PaymentProvider is unconfigured
    paid_res = set_organization_plan_tier(
        actor_role=actor_role,
        actor_user_id=user_id,
        organization_id=org_id,
        new_plan=PlanTier.PRO,
        db=db,
    )
    assert paid_res.ok is False
    assert paid_res.error == "payment_not_configured"

    # 2 agents allowed, 3rd blocked by backend create_agent
    for idx in range(2):
        res = create_agent(
            actor_role=actor_role,
            actor_user_id=user_id,
            organization_id=org_id,
            name=f"Agent {idx + 1}",
            role_type="Customer Support",
            description="Test agent",
            system_prompt="Help users accurately.",
            allowed_tools=["read_customer_profile"],
            db=db,
        )
        assert res.ok, res.message

    blocked_agent = create_agent(
        actor_role=actor_role,
        actor_user_id=user_id,
        organization_id=org_id,
        name="Agent 3 Blocked",
        role_type="Customer Support",
        description="Exceeds quota",
        system_prompt="Help users.",
        allowed_tools=[],
        db=db,
    )
    assert blocked_agent.ok is False
    assert blocked_agent.error == "plan_limit_exceeded"

    # 2 workflows allowed, 3rd blocked by backend create_structured_workflow
    for idx in range(2):
        wf_res = create_structured_workflow(
            actor_role=actor_role,
            actor_user_id=user_id,
            organization_id=org_id,
            name=f"WF {idx + 1}",
            trigger_type="manual",
            steps=[
                WorkflowStep(
                    step_id=f"s{idx + 1}",
                    name="Notify",
                    step_type="create_notification",
                    config={"title": "Hi", "body": "Body"},
                )
            ],
            db=db,
        )
        assert wf_res.ok, wf_res.message

    blocked_wf = create_structured_workflow(
        actor_role=actor_role,
        actor_user_id=user_id,
        organization_id=org_id,
        name="WF 3 Blocked",
        trigger_type="manual",
        steps=[
            WorkflowStep(
                step_id="s3",
                name="Notify",
                step_type="create_notification",
                config={"title": "Hi", "body": "Body"},
            )
        ],
        db=db,
    )
    assert blocked_wf.ok is False
    assert blocked_wf.error == "plan_limit_exceeded"

    # Team seats: 1 active owner + 1 additional active user = 2 seats; next invitation blocked
    org_oid = PyObjectId(org_id)
    UserRepository(db[col.USERS]).create(
        org_oid,
        User(
            organization_id=org_oid,
            email="teammate1@quota.test",
            full_name="Teammate One",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.AGENT,
        ),
    )
    inv_blocked = create_invitation(
        actor_role=actor_role,
        actor_user_id=user_id,
        organization_id=org_id,
        invitee_email="teammate2@quota.test",
        role=UserRole.AGENT,
        settings=settings,
        db=db,
    )
    assert inv_blocked.ok is False
    assert "plan limit" in inv_blocked.message.lower()

    # AI call limit enforcement via AIService when monthly call count hits 100
    sub = SubscriptionRepository(db[col.SUBSCRIPTIONS]).find_one(org_oid)
    assert sub is not None
    usage_repo = UsageRecordRepository(db[col.USAGE_RECORDS])
    for _ in range(100):
        usage_repo.create(
            org_oid,
            UsageRecord(
                organization_id=org_oid,
                metric_name="ai_tokens",
                quantity=50.0,
                unit="tokens",
                is_demo=False,
            ),
        )

    with pytest.raises(PlanLimitExceededError):
        enforce_plan_limit(db, organization_id=org_id, limit_type="ai_calls")

    ai_svc = AIService(
        provider=MockLLMProvider(
            responses=[
                "Priority High: Enterprise pricing inquiry.",
                "Pricing summary drafted accurately.",
            ]
        )
    )
    ai_blocked = ai_svc.generate_response(
        organization_id=org_id,
        system_prompt="Support",
        user_prompt="Hello",
        db=db,
    )
    assert ai_blocked.ok is False
    assert ai_blocked.status == "plan_limit_exceeded"

    summary = get_org_subscription_and_usage(actor_role=actor_role, organization_id=org_id, db=db)
    assert summary.plan.tier == PlanTier.FREE
    assert summary.agents_used == 2
    assert summary.workflows_used == 2
    assert summary.team_seats_used == 2
    assert summary.monthly_ai_calls_used == 100


# ---------------------------------------------------------------------------
# 2. Modular Integrations Interface & Honest Connectivity Checks
# ---------------------------------------------------------------------------


def test_integrations_honest_unconfigured_and_probe_results(monkeypatch):
    for var in (
        "OPENAI_API_KEY",
        "SMTP_HOST",
        "SMTP_FROM_EMAIL",
        "WHATSAPP_API_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "CRM_API_URL",
        "CRM_API_KEY",
        "AGENTFLOW_WEBHOOK_SECRET",
        "WEBHOOK_HEALTHCHECK_URL",
        "EXTERNAL_APP_WEBHOOK_URL",
        "EXTERNAL_APP_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    empty_settings = Settings(app_env="test")
    adapters = get_all_integrations(settings=empty_settings)
    assert len(adapters) == 6
    for adapter in adapters:
        st_before = adapter.status()
        assert st_before.state == "Not configured"
        st_test = adapter.test_connection()
        assert st_test.state == "Not configured"

    class _FakeSMTP:
        def __init__(self, host, port, timeout=5.0):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            return None

        def login(self, user, pw):
            return None

        def noop(self):
            return 250, b"OK"

    smtp_ok = EmailSMTPIntegration(settings=empty_settings, smtp_factory=_FakeSMTP)
    pre = smtp_ok.connect(
        {"smtp_host": "smtp.example.com", "smtp_from_email": "noreply@example.com", "smtp_password": "secret-password-value"}
    )
    assert pre.state == "Connected"
    assert "secret-password-value" not in pre.detail
    assert "secret-password-value" not in str(pre.metadata)

    class _FakeOpenAIClient:
        class models:
            @staticmethod
            def list():
                return SimpleNamespace(data=[SimpleNamespace(id="gpt-4o-mini")])

    oa = OpenAICompatibleIntegration(settings=empty_settings, client_factory=lambda **kw: _FakeOpenAIClient())
    oa._overrides["api_key"] = "sk-test-secret-do-not-leak"
    assert oa.status().state == "Not configured"
    res_oa = oa.test_connection()
    assert res_oa.state == "Connected"
    assert "sk-test-secret-do-not-leak" not in res_oa.detail

    wa_fail = WhatsAppIntegration(http_probe=lambda url, h, t: (False, "HTTP 401: Unauthorized"))
    wa_res = wa_fail.connect({"api_token": "tok", "phone_number_id": "12345"})
    assert wa_res.state == "Failed"
    assert "401" in wa_res.detail

    crm_ok = CRMIntegration(http_probe=lambda url, h, t: (True, "HTTPS check succeeded (HTTP 200)."))
    assert crm_ok.connect({"api_url": "https://api.example.com/crm", "api_key": "crm-secret"}).state == "Connected"

    wh_ok = WebhookIntegration(settings=empty_settings, http_probe=lambda url, h, t: (True, "HTTP 200"))
    assert wh_ok.connect({"webhook_secret": "whsec", "healthcheck_url": "https://hooks.example.com/ping"}).state == "Connected"

    ext_ok = ExternalAppsIntegration(http_probe=lambda url, h, t: (True, "HTTP 200"))
    assert ext_ok.connect({"endpoint_url": "https://apps.example.com/hook"}).state == "Connected"


# ---------------------------------------------------------------------------
# 3. End-to-End Integration Flow + Cross-Org Isolation + Analytics Accuracy
# ---------------------------------------------------------------------------


def test_end_to_end_main_flow_and_tenant_isolation():
    db = FakeDatabase()
    settings = Settings(app_env="development")

    # 1) Register Org A and Org B
    reg_a = register_organization_admin(
        organization_name="Alpha Corp",
        full_name="Alice Admin",
        email="alice@alpha.test",
        password="AlphaPassword123!",
        settings=settings,
        db=db,
    )
    reg_b = register_organization_admin(
        organization_name="Beta Corp",
        full_name="Bob Admin",
        email="bob@beta.test",
        password="BetaPassword123!",
        settings=settings,
        db=db,
    )
    assert reg_a.ok and reg_a.session is not None
    assert reg_b.ok and reg_b.session is not None
    org_a = reg_a.session.organization_id
    user_a = reg_a.session.user_id
    role_a = reg_a.session.role
    org_b = reg_b.session.organization_id
    role_b = reg_b.session.role

    # 2) Create an agent from template in Org A
    agent_res = create_agent_from_template(
        actor_role=role_a,
        actor_user_id=user_a,
        organization_id=org_a,
        template_name="Customer Support",
        db=db,
    )
    assert agent_res.ok and agent_res.agent is not None

    # 3) Submit a public enquiry
    enq_res = submit_enquiry(
        name="Prospect Pat",
        email="pat@customer.test",
        company="Pat Retail",
        enquiry_type="Sales",
        subject="Enterprise pricing question",
        message="We want 15 agents and SSO details.",
        extra_details={"business_requirements": "Multi-region support", "team_size": "11-50", "timeline": "This quarter"},
        privacy_consent=True,
        elapsed_seconds=4.0,
        db=db,
    )
    assert enq_res.ok and enq_res.enquiry_id is not None and enq_res.enquiry_id.startswith("AF-")

    # Unauthorized Viewer cannot access Admin Enquiries list
    with pytest.raises(Exception):
        list_enquiries_admin(actor_role=UserRole.VIEWER, db=db)
    admin_enq = list_enquiries_admin(actor_role=role_a, db=db)
    assert admin_enq.total >= 1

    # 4) Create & execute a workflow in Org A using MockLLMProvider
    wf_create = create_structured_workflow(
        actor_role=role_a,
        actor_user_id=user_a,
        organization_id=org_a,
        name="E2E Enquiry Triage",
        trigger_type="manual",
        steps=[
            WorkflowStep(
                step_id="step_notify",
                name="Notify Lead Owner",
                step_type="create_notification",
                config={"title": "New enquiry", "body": "Triage started."},
            ),
            WorkflowStep(
                step_id="step_agent",
                name="Draft Agent Reply",
                step_type="call_agent",
                agent_id=agent_res.agent.id,
                config={"agent_id": str(agent_res.agent.id), "instruction": "Summarize enquiry priority concisely."},
            ),
        ],
        db=db,
    )
    assert wf_create.ok and wf_create.workflow is not None
    ai_svc = AIService(
        provider=MockLLMProvider(
            responses=[
                "Priority High: Enterprise pricing inquiry.",
                "Pricing summary drafted accurately.",
            ]
        )
    )
    wf_run = run_workflow_v2(
        actor_role=role_a,
        actor_user_id=user_a,
        organization_id=org_a,
        workflow_id=str(wf_create.workflow.id),
        event_context={"subject": "Enterprise pricing question"},
        ai_service=ai_svc,
        db=db,
    )
    assert wf_run.ok and wf_run.run is not None
    assert wf_run.run.status.value == "succeeded" or str(wf_run.run.status) == "succeeded"

    # 5) Record AI usage directly and verify Analytics reflects real DB data + empty satisfaction state
    ai_out = ai_svc.generate_response(
        organization_id=org_a,
        system_prompt="Support assistant",
        user_prompt="Summarize pricing tiers",
        resource_id=str(agent_res.agent.id),
        db=db,
    )
    assert ai_out.ok

    analytics_a = compute_detailed_analytics(
        actor_role=role_a,
        organization_id=org_a,
        data_scope="production",
        db=db,
    )
    assert analytics_a.metrics.total_workflow_executions == 1
    assert analytics_a.metrics.ai_calls_count >= 1
    assert analytics_a.metrics.total_tokens > 0
    assert analytics_a.metrics.satisfaction_score is None  # No customer ratings -> honest None

    # 6) Verify Org B sees ZERO of Org A's agents, workflows, workflow executions, or AI usage!
    assert list_agents(actor_role=role_b, organization_id=org_b, db=db) == []
    assert WorkflowRepository(db[col.WORKFLOWS]).find_many(PyObjectId(org_b)) == []
    analytics_b = compute_detailed_analytics(
        actor_role=role_b,
        organization_id=org_b,
        data_scope="production",
        db=db,
    )
    assert analytics_b.metrics.total_workflow_executions == 0
    assert analytics_b.metrics.ai_calls_count == 0


# ---------------------------------------------------------------------------
# 4. Security Hardening & Settings/Analytics UI Smoke Checks
# ---------------------------------------------------------------------------


def test_security_scan_no_secrets_no_eval_exec_and_escaped_regex():
    root = pathlib.Path(__file__).resolve().parent.parent
    assert not (root / ".env").exists(), "Real .env must never be committed in test/repo root"
    assert not (root / ".streamlit" / "secrets.toml").exists(), "Real secrets.toml must not exist in repo"

    code_dirs = ["services", "backend", "ai", "app_pages", "database", "api", "config", "utils", "models", "components"]
    py_files = [p for d in code_dirs if (root / d).exists() for p in (root / d).rglob("*.py")] + [root / "streamlit_app.py"]

    for p in py_files:
        text = p.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"""'):
                continue
            assert not re.search(r"(?<![a-zA-Z0-9_])(eval|exec)\s*\(", stripped), f"Unsafe eval/exec in {p}:{idx}"
            if "$regex" in stripped:
                assert "re.escape" in text, f"Unescaped $regex in {p}:{idx}"
            assert not re.search(r"sk-[A-Za-z0-9]{20,}", stripped), f"Secret OpenAI key in {p}:{idx}"
            assert not re.search(r"mongodb\+srv://[A-Za-z0-9_]+:[A-Za-z0-9_@!]+@", stripped), f"Secret Mongo URI in {p}:{idx}"


def test_settings_page_renders_honest_integrations_states():
    from streamlit.testing.v1 import AppTest

    def _run_settings():
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        from unittest.mock import patch

        from app_pages.settings import render_settings_page
        from backend.auth_service import AuthSession
        from config.settings import Settings
        from models.user import UserRole

        sess = AuthSession(
            user_id="507f1f77bcf86cd799439011",
            organization_id="507f1f77bcf86cd799439012",
            organization_name="Test Org",
            email="admin@test.org",
            full_name="Test Admin",
            role=UserRole.ORG_ADMIN,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
        )
        with (
            patch("app_pages.settings_page.get_active_session", return_value=sess),
            patch("app_pages.settings_page.load_settings", return_value=Settings(app_env="test")),
            patch(
                "app_pages.settings_page.check_database_health",
                return_value=SimpleNamespace(ok=False, database="agentflow", message="Offline", latency_ms=None, error=None),
            ),
            patch("app_pages.settings_page._load_org_metadata", return_value=("test-org", "Free", 1)),
        ):
            render_settings_page()

    at = AppTest.from_function(_run_settings)
    at.run(timeout=10)
    assert not at.exception
    rendered = "\n".join(m.value for m in at.markdown)
    assert "Not configured" in rendered
    assert "Email (SMTP)" in rendered
    assert "WhatsApp Business API" in rendered
    assert "OpenAI-Compatible API" in rendered
    assert "CRM Sync" in rendered
    assert "Webhooks (Inbound & Outbound)" in rendered
    assert "External Apps & Automation Bridges" in rendered
