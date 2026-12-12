"""Unit tests for customer_service CRUD, org isolation, Overview 8 KPIs & 5 charts, and UI."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from bson import ObjectId

from backend.analytics_service import (
    clear_org_demo_records,
    compute_overview_dashboard,
    seed_org_demo_records,
)
from backend.auth_service import AuthSession, _SESSION_STATE_KEY
from backend.customer_service import (
    create_customer,
    delete_customer,
    get_customer_profile,
    list_customer_tags,
    list_customers,
    update_customer,
)
from database import collections as col
from models.base import utc_now
from models.customer import CustomerStatus
from models.user import UserRole
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _crm_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.CUSTOMERS] = _InMemoryCollection(
        col.CUSTOMERS,
        unique_fields=(("organization_id", "email"),),
    )
    return db


def test_customer_crud_search_tags_pagination_timeline_and_rbac() -> None:
    """Verify full customer CRUD, search/filters, tags, pagination, timeline, and RBAC."""
    db = _crm_fake_db()
    org_id = ObjectId()
    admin_id = ObjectId()

    # Support Agent cannot create customers
    denied = create_customer(
        actor_role=UserRole.SUPPORT_AGENT,
        actor_user_id=admin_id,
        organization_id=org_id,
        full_name="Denied",
        db=db,  # type: ignore[arg-type]
    )
    assert denied.ok is False
    assert denied.error == "permission_denied"

    # Org Admin creates 3 customers
    c1 = create_customer(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=admin_id,
        organization_id=org_id,
        full_name="Jordan Lee",
        email="Jordan@Northstar.test",
        phone="+1-555-0101",
        company="Northstar Inc",
        job_title="VP Ops",
        location="Austin, TX",
        status=CustomerStatus.VIP,
        tags="Enterprise, VIP, vip",
        notes="Prefers morning updates.",
        db=db,  # type: ignore[arg-type]
    )
    c2 = create_customer(
        actor_role=UserRole.MANAGER,
        actor_user_id=admin_id,
        organization_id=org_id,
        full_name="Samira Patel",
        email="samira@orbit.test",
        company="Orbit Labs",
        status=CustomerStatus.ACTIVE,
        tags=["saas", "onboarding"],
        db=db,  # type: ignore[arg-type]
    )
    c3 = create_customer(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=admin_id,
        organization_id=org_id,
        full_name="Demo Prospect",
        email="demo@example.invalid",
        status=CustomerStatus.LEAD,
        tags=["demo"],
        is_demo=True,
        db=db,  # type: ignore[arg-type]
    )
    assert c1.ok and c1.customer is not None and c1.customer.id is not None
    assert c2.ok and c2.customer is not None
    assert c3.ok and c3.customer is not None

    # Tags deduplicated and normalized
    assert c1.customer.tags == ["enterprise", "vip"]
    assert set(list_customer_tags(actor_role=UserRole.SUPPORT_AGENT, organization_id=org_id, db=db)) == {  # type: ignore[arg-type]
        "demo",
        "enterprise",
        "onboarding",
        "saas",
        "vip",
    }

    # Search, status, tag, and demo filters
    search_res = list_customers(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        search="northstar",
        db=db,  # type: ignore[arg-type]
    )
    assert search_res.total == 1
    assert search_res.items[0].full_name == "Jordan Lee"

    vip_res = list_customers(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        status=CustomerStatus.VIP.value,
        tag="vip",
        db=db,  # type: ignore[arg-type]
    )
    assert vip_res.total == 1

    no_demo = list_customers(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        include_demo=False,
        db=db,  # type: ignore[arg-type]
    )
    assert no_demo.total == 2

    # Pagination
    p1 = list_customers(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        page=1,
        page_size=2,
        db=db,  # type: ignore[arg-type]
    )
    p2 = list_customers(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        page=2,
        page_size=2,
        db=db,  # type: ignore[arg-type]
    )
    assert p1.total == 3 and len(p1.items) == 2 and p1.has_next is True
    assert len(p2.items) == 1 and p2.has_prev is True

    # Update customer + verify profile timeline audit entries
    upd = update_customer(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=admin_id,
        organization_id=org_id,
        customer_id=c1.customer.id,
        full_name="Jordan Lee",
        email="jordan@northstar.test",
        company="Northstar Global",
        status=CustomerStatus.VIP,
        tags="enterprise, renewal",
        notes="Updated notes.",
        db=db,  # type: ignore[arg-type]
    )
    assert upd.ok and upd.customer is not None
    assert upd.customer.company == "Northstar Global"

    profile = get_customer_profile(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        customer_id=c1.customer.id,
        db=db,  # type: ignore[arg-type]
    )
    assert profile is not None
    actions = [e.action for e in profile.timeline]
    assert "customer.created" in actions
    assert "customer.updated" in actions

    # Delete customer + verify audit log
    deleted = delete_customer(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=admin_id,
        organization_id=org_id,
        customer_id=c1.customer.id,
        db=db,  # type: ignore[arg-type]
    )
    assert deleted.ok is True
    assert get_customer_profile(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_id,
        customer_id=c1.customer.id,
        db=db,  # type: ignore[arg-type]
    ) is None
    audit_actions = {d["action"] for d in db[col.AUDIT_LOGS].docs}
    assert "customer.deleted" in audit_actions


def test_customer_cross_organization_isolation() -> None:
    """Org B cannot read, list, update, or delete Org A's customers."""
    db = _crm_fake_db()
    org_a = ObjectId()
    org_b = ObjectId()
    user_a = ObjectId()
    user_b = ObjectId()

    created = create_customer(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        full_name="Private Customer A",
        email="private@orga.test",
        db=db,  # type: ignore[arg-type]
    )
    assert created.ok and created.customer is not None and created.customer.id is not None

    assert list_customers(actor_role=UserRole.ORG_ADMIN, organization_id=org_b, db=db).total == 0  # type: ignore[arg-type]
    assert get_customer_profile(actor_role=UserRole.ORG_ADMIN, organization_id=org_b, customer_id=created.customer.id, db=db) is None  # type: ignore[arg-type]
    assert (
        update_customer(
            actor_role=UserRole.ORG_ADMIN,
            actor_user_id=user_b,
            organization_id=org_b,
            customer_id=created.customer.id,
            full_name="Tampered",
            db=db,  # type: ignore[arg-type]
        ).ok
        is False
    )
    assert (
        delete_customer(
            actor_role=UserRole.ORG_ADMIN,
            actor_user_id=user_b,
            organization_id=org_b,
            customer_id=created.customer.id,
            db=db,  # type: ignore[arg-type]
        ).ok
        is False
    )


def test_overview_kpis_and_five_charts_reflect_database_and_demo_toggle() -> None:
    """Overview computes all 8 KPIs and 5 charts from DB and respects include_demo toggle."""
    db = _crm_fake_db()
    org_a = ObjectId()
    org_b = ObjectId()
    admin_a = ObjectId()

    # Empty org starts at zero / None
    empty = compute_overview_dashboard(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=org_a,
        include_demo=False,
        db=db,  # type: ignore[arg-type]
    )
    assert empty.kpis.total_customers == 0
    assert empty.kpis.avg_response_time_ms is None
    assert empty.charts.conversations_over_time.empty

    # Adding 1 real customer increases Total Customers KPI immediately
    create_customer(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=admin_a,
        organization_id=org_a,
        full_name="Real Customer",
        email="real@orga.test",
        tags=["priority"],
        db=db,  # type: ignore[arg-type]
    )
    after_cust = compute_overview_dashboard(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=org_a,
        include_demo=False,
        db=db,  # type: ignore[arg-type]
    )
    assert after_cust.kpis.total_customers == 1

    # Seed demo records into Org A and Org B
    seed_org_demo_records(actor_role=UserRole.ORG_ADMIN, organization_id=org_a, db=db)  # type: ignore[arg-type]
    seed_org_demo_records(actor_role=UserRole.ORG_ADMIN, organization_id=org_b, db=db)  # type: ignore[arg-type]

    # With include_demo=False, demo records are excluded
    live_only = compute_overview_dashboard(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=org_a,
        include_demo=False,
        db=db,  # type: ignore[arg-type]
    )
    assert live_only.kpis.total_customers == 1
    assert live_only.kpis.active_conversations == 0

    # With include_demo=True, all 8 KPIs and 5 charts reflect Org A's real + demo records
    with_demo = compute_overview_dashboard(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=org_a,
        include_demo=True,
        db=db,  # type: ignore[arg-type]
    )
    assert with_demo.kpis.total_customers == 3
    assert with_demo.kpis.active_conversations == 1
    assert with_demo.kpis.resolved_conversations == 1
    assert with_demo.kpis.avg_response_time_ms == 400.0
    assert with_demo.kpis.satisfaction_score == 4.7
    assert with_demo.kpis.active_ai_agents == 1
    assert with_demo.kpis.pending_tasks == 1
    assert with_demo.kpis.automation_success_rate == 100.0

    assert not with_demo.charts.conversations_over_time.empty
    assert not with_demo.charts.conversations_by_status_priority.empty
    assert not with_demo.charts.customer_tags.empty
    assert not with_demo.charts.execution_outcomes.empty
    assert not with_demo.charts.latency_trend.empty

    # Clearing Org A demo records preserves real customer and Org B's demo records
    clear_org_demo_records(actor_role=UserRole.ORG_ADMIN, organization_id=org_a, db=db)  # type: ignore[arg-type]
    after_clear = compute_overview_dashboard(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=org_a,
        include_demo=True,
        db=db,  # type: ignore[arg-type]
    )
    assert after_clear.kpis.total_customers == 1
    org_b_after_clear = compute_overview_dashboard(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=org_b,
        include_demo=True,
        db=db,  # type: ignore[arg-type]
    )
    assert org_b_after_clear.kpis.total_customers == 2


def test_authenticated_shell_renders_overview_and_coming_soon_without_exceptions() -> None:
    """Authenticated streamlit_app.py renders the 12-item workspace shell cleanly."""
    from streamlit.testing.v1 import AppTest

    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Test Org",
        email="admin@test.example",
        full_name="Test Admin",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() + timedelta(hours=4),
    )

    at = AppTest.from_file(str(AGENTFLOW_ROOT / "streamlit_app.py"), default_timeout=15)
    at.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at.run()
    assert not at.exception
    rendered = "\n".join(b.value for b in at.markdown)
    assert "Test Org Overview" in rendered

    cs_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from app_pages.coming_soon import render_coming_soon_page\n"
        "render_coming_soon_page(title='Workflows', eyebrow='Automation', summary='Planned', planned_capabilities=('Step builder',))\n"
    )
    cs_at = AppTest.from_string(cs_script, default_timeout=10)
    cs_at.run()
    assert not cs_at.exception
    assert "Built in a Later Step" in "\n".join(b.value for b in cs_at.markdown)
