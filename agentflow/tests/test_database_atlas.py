"""Live MongoDB Atlas integration tests using `MONGODB_TEST_DB_NAME` from environment.

Skipped automatically when `MONGODB_URI` is not configured in `.env` / environment.
"""

from __future__ import annotations

import pytest
from bson import ObjectId

from backend.analytics_service import compute_overview_dashboard
from backend.auth_service import accept_invitation, create_invitation, register_organization_admin
from backend.contact_service import submit_contact_form
from backend.conversation_service import (
    create_conversation,
    reopen_conversation,
    resolve_conversation,
    send_conversation_message,
)
from backend.customer_service import create_customer, delete_customer, list_customers, update_customer
from config.settings import load_settings
from database import collections as col
from database.connection import check_database_health, get_database
from database.initialize import initialize_database
from database.repositories import CustomerRepository
from models.conversation import ConversationStatus, MessageSender
from models.user import UserRole

_SETTINGS = load_settings(require_secrets=False)
_HAS_ATLAS = _SETTINGS.readiness_summary()["mongodb"]

pytestmark = pytest.mark.skipif(
    not _HAS_ATLAS,
    reason="MONGODB_URI not configured; skipping live MongoDB Atlas integration tests.",
)


def test_atlas_health_init_and_scoped_crud_on_test_db() -> None:
    """Verify Atlas ping, idempotent init, and tenant-scoped CRUD on `MONGODB_TEST_DB_NAME`."""
    assert _SETTINGS.mongodb_test_db_name != _SETTINGS.mongodb_db_name

    health = check_database_health(settings=_SETTINGS, use_test_db=True)
    assert health.ok is True, health.error

    test_db = get_database(settings=_SETTINGS, use_test_db=True)
    report = initialize_database(db=test_db)
    existing = set(test_db.list_collection_names())
    for name in col.ALL_COLLECTIONS:
        assert name in existing
    assert report.database == _SETTINGS.mongodb_test_db_name

    org_a = ObjectId()
    org_b = ObjectId()
    repo = CustomerRepository(test_db[col.CUSTOMERS])
    created = repo.create(
        org_a,
        {
            "full_name": "Atlas Integration Test",
            "email": f"test-{ObjectId()}@example.invalid",
            "is_demo": True,
        },
    )
    try:
        assert created.id is not None
        assert repo.find_by_id(org_a, created.id) is not None
        assert repo.find_by_id(org_b, created.id) is None
    finally:
        if created.id is not None:
            repo.delete_by_id(org_a, created.id)


def test_atlas_contact_submission_persists_on_test_db() -> None:
    """Verify submit_contact_form persists to `contact_submissions` on `MONGODB_TEST_DB_NAME`."""
    test_db = get_database(settings=_SETTINGS, use_test_db=True)
    test_email = f"atlas-contact-{ObjectId()}@example.invalid"
    result = submit_contact_form(
        name="Atlas Contact Test",
        email=test_email,
        company="Test Org",
        subject="Integration Test",
        message="Testing contact_submissions persistence on Atlas test database.",
        db=test_db,
    )
    assert result.ok is True, result.error
    assert result.submission_id is not None
    try:
        saved = test_db[col.CONTACT_SUBMISSIONS].find_one({"_id": ObjectId(result.submission_id)})
        assert saved is not None
        assert saved["email"] == test_email
    finally:
        test_db[col.CONTACT_SUBMISSIONS].delete_one({"_id": ObjectId(result.submission_id)})
        test_db[col.RATE_LIMITS].delete_many({"key": f"contact_submission:{test_email}"})


def test_atlas_auth_registration_invite_and_org_isolation_on_test_db() -> None:
    """Verify real MongoDB Atlas auth registration, invitation accept, and org isolation."""
    test_db = get_database(settings=_SETTINGS, use_test_db=True)
    suffix = str(ObjectId())
    email_a = f"atlas-admin-a-{suffix}@example.invalid"
    email_a2 = f"atlas-agent-a-{suffix}@example.invalid"
    email_b = f"atlas-admin-b-{suffix}@example.invalid"

    reg_a = register_organization_admin(
        organization_name=f"Atlas Org A {suffix}",
        full_name="Atlas Admin A",
        email=email_a,
        password="AtlasPassword123!",
        settings=_SETTINGS,
        db=test_db,
    )
    reg_b = register_organization_admin(
        organization_name=f"Atlas Org B {suffix}",
        full_name="Atlas Admin B",
        email=email_b,
        password="AtlasPassword123!",
        settings=_SETTINGS,
        db=test_db,
    )
    assert reg_a.ok and reg_a.session is not None
    assert reg_b.ok and reg_b.session is not None

    try:
        inv = create_invitation(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            invitee_email=email_a2,
            role=UserRole.SUPPORT_AGENT,
            settings=_SETTINGS,
            db=test_db,
        )
        assert inv.ok and inv.dev_invite_token is not None

        joined = accept_invitation(
            token=inv.dev_invite_token,
            full_name="Atlas Agent A2",
            password="AtlasAgentPass123!",
            settings=_SETTINGS,
            db=test_db,
        )
        assert joined.ok and joined.session is not None
        assert joined.session.organization_id == reg_a.session.organization_id

        cust_repo = CustomerRepository(test_db[col.CUSTOMERS])
        cust_a = cust_repo.create(
            reg_a.session.organization_id,
            {"full_name": "Org A Private Customer", "email": f"cust-{suffix}@example.invalid"},
        )
        assert cust_a.id is not None
        assert cust_repo.find_by_id(reg_b.session.organization_id, cust_a.id) is None

        # Verify customer service CRUD + KPI count + isolation on Atlas
        c_res = create_customer(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            full_name="Atlas Service Customer",
            email=f"svc-{suffix}@example.invalid",
            tags=["atlas"],
            db=test_db,
        )
        assert c_res.ok and c_res.customer is not None and c_res.customer.id is not None
        assert compute_overview_dashboard(
            actor_role=reg_a.session.role,
            organization_id=reg_a.session.organization_id,
            include_demo=False,
            db=test_db,
        ).kpis.total_customers == 2
        assert list_customers(
            actor_role=reg_b.session.role,
            organization_id=reg_b.session.organization_id,
            db=test_db,
        ).total == 0
        assert update_customer(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            customer_id=c_res.customer.id,
            full_name="Atlas Service Customer Updated",
            db=test_db,
        ).ok is True
        assert delete_customer(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            customer_id=c_res.customer.id,
            db=test_db,
        ).ok is True

        # Verify conversation persistence + simulator reply + resolve + reopen on Atlas
        conv_res = create_conversation(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            customer_id=cust_a.id,
            subject="Atlas Inbox Test",
            initial_message="Need help with onboarding.",
            db=test_db,
        )
        assert conv_res.ok and conv_res.conversation is not None and conv_res.conversation.id is not None
        reply_res = send_conversation_message(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            actor_name=reg_a.session.full_name,
            organization_id=reg_a.session.organization_id,
            conversation_id=conv_res.conversation.id,
            sender_type=MessageSender.HUMAN,
            content="Happy to help!",
            db=test_db,
        )
        assert reply_res.ok and reply_res.sent_message is not None
        assert reply_res.sent_message.response_time_ms is not None
        assert resolve_conversation(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            conversation_id=conv_res.conversation.id,
            db=test_db,
        ).conversation.status == ConversationStatus.RESOLVED  # type: ignore[union-attr]
        assert reopen_conversation(
            actor_role=reg_a.session.role,
            actor_user_id=reg_a.session.user_id,
            organization_id=reg_a.session.organization_id,
            conversation_id=conv_res.conversation.id,
            db=test_db,
        ).conversation.status == ConversationStatus.OPEN  # type: ignore[union-attr]
    finally:
        org_ids = [ObjectId(reg_a.session.organization_id), ObjectId(reg_b.session.organization_id)]
        test_db[col.MESSAGES].delete_many({"organization_id": {"$in": org_ids}})
        test_db[col.CONVERSATIONS].delete_many({"organization_id": {"$in": org_ids}})
        test_db[col.CUSTOMERS].delete_many({"organization_id": {"$in": org_ids}})
        test_db[col.INVITATIONS].delete_many({"organization_id": {"$in": org_ids}})
        test_db[col.AUDIT_LOGS].delete_many({"organization_id": {"$in": org_ids}})
        test_db[col.USERS].delete_many({"organization_id": {"$in": org_ids}})
        test_db[col.ORGANIZATIONS].delete_many({"_id": {"$in": org_ids}})
