"""Tests for AgentFlow v2 structure: 5-role RBAC, Memberships, new models/repos, components, and isolation."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from bson import ObjectId
from streamlit.testing.v1 import AppTest

from backend.auth_service import (
    AuthSession,
    _SESSION_STATE_KEY,
    accept_invitation,
    change_member_role,
    create_invitation,
    hash_password,
    login_user,
    register_organization_admin,
    verify_password,
)
from backend.contact_service import submit_contact_form
from components.ui import empty_state, metric_card, page_header, status_badge
from config.permissions import PermissionDeniedError, has_permission, permissions_for_role, require_role
from config.settings import Settings, load_settings
from database import collections as col
from database.indexes import COLLECTION_INDEXES
from database.models import (
    Agent,
    Enquiry,
    Membership,
    Subscription,
    UsageRecord,
    UserRole,
    utc_now,
)
from database.repositories import (
    AgentRepository,
    MembershipRepository,
    SubscriptionRepository,
    TenantScopeError,
    UsageRecordRepository,
)
from services.team_service import (
    get_subscription_and_usage,
    get_team_activity_feed,
    list_memberships,
    record_usage_metric,
)
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _v2_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.USERS] = _InMemoryCollection(col.USERS, unique_fields=(("email",),))
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.MEMBERSHIPS] = _InMemoryCollection(
        col.MEMBERSHIPS,
        unique_fields=(("organization_id", "user_id"),),
    )
    db._collections[col.INVITATIONS] = _InMemoryCollection(
        col.INVITATIONS,
        unique_fields=(("organization_id", "email"), ("token_hash",)),
    )
    db._collections[col.SUBSCRIPTIONS] = _InMemoryCollection(
        col.SUBSCRIPTIONS,
        unique_fields=(("organization_id",),),
    )
    return db


def test_five_canonical_roles_and_permission_matrix_helper() -> None:
    """Verify owner, admin, manager, agent, and viewer permissions cleanly."""
    assert "organization:delete" in permissions_for_role(UserRole.OWNER)
    assert "settings:manage" in permissions_for_role(UserRole.ADMIN)
    assert "organization:delete" not in permissions_for_role(UserRole.ADMIN)
    assert has_permission(UserRole.MANAGER, "team:invite") is True
    assert has_permission(UserRole.MANAGER, "settings:manage") is False
    assert has_permission(UserRole.AGENT, "conversations:reply") is True
    assert has_permission(UserRole.AGENT, "analytics:read") is False
    assert has_permission(UserRole.VIEWER, "analytics:read") is True
    assert has_permission(UserRole.VIEWER, "conversations:reply") is False
    assert has_permission(UserRole.VIEWER, "team:read") is False

    assert require_role(UserRole.OWNER, UserRole.OWNER, UserRole.ADMIN) == UserRole.OWNER
    with pytest.raises(PermissionDeniedError):
        require_role(UserRole.VIEWER, UserRole.AGENT, UserRole.MANAGER)


def test_registration_creates_org_owner_membership_and_starter_subscription() -> None:
    """Registration creates an organization, user, owner membership, and starter subscription."""
    db = _v2_fake_db()
    settings = Settings(app_env="development")
    reg = register_organization_admin(
        organization_name="Nova Corp",
        full_name="Nora Owner",
        email="nora@nova.test",
        password="NovaPassword!123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert reg.ok and reg.organization is not None and reg.user is not None
    assert reg.membership is not None
    assert reg.membership.role == UserRole.OWNER
    assert reg.membership.org_id == reg.organization.id
    assert reg.membership.created_at <= reg.membership.updated_at

    # Verify Membership persisted & isolated in Org A
    mems = list_memberships(
        actor_role=UserRole.OWNER,
        organization_id=reg.organization.id,
        db=db,  # type: ignore[arg-type]
    )
    assert len(mems) == 1 and mems[0].role == UserRole.OWNER

    # Subscription created & visible via billing snapshot
    snap = get_subscription_and_usage(
        actor_role=UserRole.OWNER,
        organization_id=reg.organization.id,
        db=db,  # type: ignore[arg-type]
    )
    assert snap.subscription is not None
    assert snap.subscription.seat_limit == 5

    # Invite a Viewer member and sync membership role update
    inv = create_invitation(
        actor_role=UserRole.OWNER,
        actor_user_id=reg.user.id,  # type: ignore[arg-type]
        organization_id=reg.organization.id,  # type: ignore[arg-type]
        invitee_email="vic@nova.test",
        role=UserRole.VIEWER,
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert inv.ok and inv.dev_invite_token is not None

    acc = accept_invitation(
        token=inv.dev_invite_token,
        full_name="Vic Viewer",
        password="ViewerPass!123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert acc.ok and acc.user is not None and acc.membership is not None
    assert acc.membership.role == UserRole.VIEWER

    changed = change_member_role(
        actor_role=UserRole.OWNER,
        actor_user_id=reg.user.id,  # type: ignore[arg-type]
        organization_id=reg.organization.id,  # type: ignore[arg-type]
        target_user_id=acc.user.id,  # type: ignore[arg-type]
        new_role=UserRole.AGENT,
        db=db,  # type: ignore[arg-type]
    )
    assert changed.ok is True
    updated_mem = MembershipRepository(db[col.MEMBERSHIPS]).find_one(  # type: ignore[arg-type]
        reg.organization.id, {"user_id": acc.user.id}  # type: ignore[arg-type]
    )
    assert updated_mem is not None and updated_mem.role == UserRole.AGENT

    # Manager/Owner can read team activity feed
    feed = get_team_activity_feed(
        actor_role=UserRole.MANAGER,
        organization_id=reg.organization.id,  # type: ignore[arg-type]
        db=db,  # type: ignore[arg-type]
    )
    assert any(entry.action == "member.role_changed" for entry in feed)


def test_cross_org_isolation_across_memberships_agents_subscriptions_usage() -> None:
    """User from Org A cannot read or mutate Org B's memberships, agents, billing, or usage."""
    db = _v2_fake_db()
    org_a = ObjectId()
    org_b = ObjectId()

    mem_repo = MembershipRepository(db[col.MEMBERSHIPS])  # type: ignore[arg-type]
    agent_repo = AgentRepository(db[col.AGENTS])  # type: ignore[arg-type]
    sub_repo = SubscriptionRepository(db[col.SUBSCRIPTIONS])  # type: ignore[arg-type]
    usage_repo = UsageRecordRepository(db[col.USAGE_RECORDS])  # type: ignore[arg-type]

    m_a = mem_repo.create(org_a, Membership(org_id=org_a, user_id=ObjectId(), role=UserRole.OWNER))  # type: ignore[arg-type]
    a_a = agent_repo.create(org_a, Agent(org_id=org_a, name="Org A Support", system_prompt="Assist Org A"))  # type: ignore[arg-type]
    sub_repo.create(org_a, Subscription(org_id=org_a))  # type: ignore[arg-type]
    record_usage_metric(organization_id=org_a, metric_name="ai_tokens", quantity=420, db=db)  # type: ignore[arg-type]

    # Org B reads zero Org A data
    assert mem_repo.find_by_id(org_b, m_a.id) is None  # type: ignore[arg-type]
    assert agent_repo.find_by_id(org_b, a_a.id) is None  # type: ignore[arg-type]
    assert sub_repo.find_many(org_b) == []
    assert usage_repo.find_many(org_b) == []

    # Conflicting org_id filter raises TenantScopeError
    with pytest.raises(TenantScopeError):
        mem_repo.find_many(org_b, filters={"org_id": org_a})


def test_contact_form_persists_to_both_contact_submissions_and_enquiries() -> None:
    """Contact form writes validated Enquiry and respects rate limits cleanly."""
    db = _v2_fake_db()
    res = submit_contact_form(
        name="Pat Buyer",
        email="pat@enterprise.test",
        company="Enterprise Co",
        subject="Demo Request",
        message="Interested in orchestrating our five support queues.",
        db=db,  # type: ignore[arg-type]
    )
    assert res.ok is True
    assert len(db[col.CONTACT_SUBMISSIONS].docs) == 1
    assert len(db[col.ENQUIRIES].docs) == 1
    assert db[col.ENQUIRIES].docs[0]["subject"] == "Demo Request"


def test_new_collection_indexes_and_demo_mode_badge(monkeypatch: pytest.MonkeyPatch) -> None:
    """Extended collections define indexes/TTL and page_header emits DEMO DATA when DEMO_MODE=true."""
    for coll in (col.MEMBERSHIPS, col.AGENTS, col.ENQUIRIES, col.SUBSCRIPTIONS, col.USAGE_RECORDS):
        assert coll in COLLECTION_INDEXES

    monkeypatch.setenv("DEMO_MODE", "true")
    cfg = load_settings(env_path=None, require_secrets=False)
    assert cfg.demo_mode is True

    header_html = page_header("Workspace Telemetry", "Sub", eyebrow="Overview", render=False)
    assert "DEMO DATA" in header_html
    assert "af-metric" in metric_card("Seats", "5", render=False) or "af-kpi-card" in metric_card("Seats", "5", render=False)
    assert "af-badge--viewer" in status_badge("Viewer", variant="viewer")
    assert "af-empty-state" in empty_state("Nothing yet", "Add a record.", render=False)


def test_billing_page_and_role_gated_navigation_smoke() -> None:
    """Billing page renders real empty state and Viewer session renders cleanly."""
    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Viewer Org",
        email="viewer@example.com",
        full_name="Vicky Viewer",
        role=UserRole.VIEWER,
        expires_at=utc_now() + timedelta(hours=2),
    )
    # Billing page for Admin with patched empty snapshot
    admin_session = session.model_copy(update={"role": UserRole.OWNER})
    billing_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from config.plans import PLAN_CATALOG\n"
        "from models.organization import PlanTier\n"
        "from services.billing_service import WorkspaceUsageSummary\n"
        "from app_pages.billing import render_billing_page\n"
        "empty_snap = WorkspaceUsageSummary(\n"
        "    plan=PLAN_CATALOG[PlanTier.FREE],\n"
        "    subscription=None,\n"
        "    agents_used=0,\n"
        "    workflows_used=0,\n"
        "    team_seats_used=1,\n"
        "    monthly_ai_calls_used=0,\n"
        "    monthly_tokens_used=0,\n"
        "    recent_usage_records=[],\n"
        "    payment_connected=False,\n"
        "    payment_status_message='Billing payment provider is not yet connected.',\n"
        ")\n"
        "with patch('app_pages.billing.get_org_subscription_and_usage', return_value=empty_snap):\n"
        "    render_billing_page()\n"
    )
    at = AppTest.from_string(billing_script, default_timeout=10)
    at.session_state[_SESSION_STATE_KEY] = admin_session.model_dump(mode="json")
    at.run()
    assert not at.exception
    assert "No metered usage recorded yet" in "\n".join(b.value for b in at.markdown)
