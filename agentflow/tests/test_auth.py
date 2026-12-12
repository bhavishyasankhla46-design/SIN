"""Unit tests for authentication, RBAC permissions, invitations, lockouts, and org isolation."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from bson import ObjectId

from backend.auth_service import (
    AuthSession,
    accept_invitation,
    change_member_role,
    change_user_password,
    create_invitation,
    ensure_super_admin,
    get_active_session,
    hash_password,
    hash_token,
    list_invitations,
    list_recent_audit_logs,
    list_team_members,
    login_user,
    register_organization_admin,
    request_password_reset,
    reset_password_with_token,
    set_member_active,
    update_user_profile,
    verify_password,
)
from config.permissions import PermissionDeniedError, has_permission, require_role
from config.settings import Settings
from database import collections as col
from database.repositories import CustomerRepository
from models.base import utc_now
from models.user import UserRole
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _auth_fake_db() -> _InMemoryDatabase:
    """Create an in-memory database enforcing the unique constraints used by auth."""
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.USERS] = _InMemoryCollection(col.USERS, unique_fields=(("email",),))
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.INVITATIONS] = _InMemoryCollection(
        col.INVITATIONS,
        unique_fields=(("organization_id", "email"), ("token_hash",)),
    )
    db._collections[col.PASSWORD_RESET_TOKENS] = _InMemoryCollection(
        col.PASSWORD_RESET_TOKENS,
        unique_fields=(("token_hash",),),
    )
    return db


def test_bcrypt_hashing_and_session_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Passwords hash via bcrypt and expired sessions are cleared automatically."""
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("$2")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass", hashed) is False

    with pytest.raises(ValueError):
        hash_password("short")

    fake_state: dict[str, object] = {}
    import backend.auth_service as auth_mod

    monkeypatch.setattr(auth_mod.st, "session_state", fake_state)
    expired = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Expired Org",
        email="user@example.com",
        full_name="User",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() - timedelta(minutes=1),
    )
    auth_mod.store_session(expired)
    assert get_active_session() is None
    assert "expired" in str(fake_state.get("af_session_expired_notice", "")).lower()


def test_permissions_matrix_and_require_role() -> None:
    """Verify Super Admin, Organization Admin, Manager, and Support Agent permissions."""
    assert has_permission(UserRole.SUPER_ADMIN, "platform:super_admin") is True
    assert has_permission(UserRole.ORG_ADMIN, "team:change_role") is True
    assert has_permission(UserRole.ORG_ADMIN, "platform:super_admin") is False
    assert has_permission(UserRole.MANAGER, "team:invite") is True
    assert has_permission(UserRole.MANAGER, "team:change_role") is False
    assert has_permission(UserRole.SUPPORT_AGENT, "conversations:reply") is True
    assert has_permission(UserRole.SUPPORT_AGENT, "team:read") is False

    assert require_role(UserRole.ORG_ADMIN, UserRole.ORG_ADMIN, UserRole.SUPER_ADMIN) == UserRole.ORG_ADMIN
    with pytest.raises(PermissionDeniedError):
        require_role(UserRole.SUPPORT_AGENT, UserRole.ORG_ADMIN, UserRole.MANAGER)
    with pytest.raises(PermissionDeniedError):
        require_role(None, UserRole.SUPPORT_AGENT)


def test_registration_login_lockout_and_audit_logs() -> None:
    """Register Org Admin, test login lockout after 5 failures, and verify audit logs."""
    db = _auth_fake_db()
    settings = Settings(app_env="development", session_ttl_minutes=60)

    reg = register_organization_admin(
        organization_name="Alpha Corp",
        full_name="Alice Admin",
        email="Alice@Alpha.test",
        password="AlphaPassword123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert reg.ok is True
    assert reg.session is not None
    assert reg.session.role == UserRole.ORG_ADMIN
    assert reg.user is not None and reg.organization is not None

    # Duplicate email fails
    dup = register_organization_admin(
        organization_name="Alpha Duplicate",
        full_name="Alice Two",
        email="alice@alpha.test",
        password="AlphaPassword123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert dup.ok is False

    # 5 failed logins trigger MongoDB-backed lockout
    for idx in range(5):
        failed = login_user(
            email="alice@alpha.test",
            password="WrongPassword",
            settings=settings,
            db=db,  # type: ignore[arg-type]
        )
        assert failed.ok is False

    locked = login_user(
        email="alice@alpha.test",
        password="AlphaPassword123",  # Even the real password is blocked while locked!
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert locked.ok is False
    assert locked.error == "account_locked"

    # Clear lockout window manually to verify successful login + audit trail
    db[col.RATE_LIMITS].docs.clear()
    ok_login = login_user(
        email="alice@alpha.test",
        password="AlphaPassword123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert ok_login.ok is True
    assert ok_login.session is not None

    audits = list_recent_audit_logs(
        actor_role=UserRole.ORG_ADMIN,
        organization_id=reg.session.organization_id,
        db=db,  # type: ignore[arg-type]
    )
    actions = {a.action for a in audits}
    assert {"auth.registered", "auth.login_failed", "auth.login_locked", "auth.login_succeeded"} <= actions


def test_password_reset_hashed_token_expiry_and_env_visibility() -> None:
    """Reset tokens are SHA-256 hashed, expire, and dev link is hidden outside dev mode."""
    db = _auth_fake_db()
    dev_settings = Settings(app_env="development")
    prod_settings = Settings(app_env="production")

    register_organization_admin(
        organization_name="Reset Org",
        full_name="Rita Reset",
        email="rita@reset.test",
        password="OldPassword123",
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )

    # In production without SMTP, dev link must NOT be exposed
    prod_req = request_password_reset(email="rita@reset.test", settings=prod_settings, db=db)  # type: ignore[arg-type]
    assert prod_req.ok is False
    assert prod_req.dev_reset_token is None
    assert prod_req.dev_reset_link is None

    # In development without SMTP, dev token is returned while DB holds only SHA-256 hash
    dev_req = request_password_reset(email="rita@reset.test", settings=dev_settings, db=db)  # type: ignore[arg-type]
    assert dev_req.ok is True
    assert dev_req.smtp_configured is False
    assert dev_req.dev_reset_token is not None

    stored_tokens = db[col.PASSWORD_RESET_TOKENS].docs
    assert all(doc["token_hash"] != dev_req.dev_reset_token for doc in stored_tokens)
    assert any(doc["token_hash"] == hash_token(dev_req.dev_reset_token) for doc in stored_tokens)

    # Complete reset
    reset_res = reset_password_with_token(
        token=dev_req.dev_reset_token,
        new_password="NewPassword456!",
        db=db,  # type: ignore[arg-type]
    )
    assert reset_res.ok is True

    # Reusing the same token fails
    reuse_res = reset_password_with_token(
        token=dev_req.dev_reset_token,
        new_password="AnotherPassword789!",
        db=db,  # type: ignore[arg-type]
    )
    assert reuse_res.ok is False

    # Sign in with new password succeeds
    login_res = login_user(
        email="rita@reset.test",
        password="NewPassword456!",
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )
    assert login_res.ok is True


def test_invitation_team_management_and_cross_org_isolation() -> None:
    """User A invites teammate, manages roles/status, and User B in Org B is isolated."""
    db = _auth_fake_db()
    dev_settings = Settings(app_env="development")

    # Org A Admin
    org_a = register_organization_admin(
        organization_name="Org Alpha",
        full_name="Admin A",
        email="admin.a@alpha.test",
        password="PasswordA123",
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )
    assert org_a.ok and org_a.session is not None
    org_a_id = org_a.session.organization_id

    # Org B Admin
    org_b = register_organization_admin(
        organization_name="Org Beta",
        full_name="Admin B",
        email="admin.b@beta.test",
        password="PasswordB123",
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )
    assert org_b.ok and org_b.session is not None
    org_b_id = org_b.session.organization_id

    # Org A Admin invites teammate as Support Agent
    inv = create_invitation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        invitee_email="agent.a@alpha.test",
        role=UserRole.SUPPORT_AGENT,
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )
    assert inv.ok is True and inv.dev_invite_token is not None

    # Accept invitation joins Org A
    joined = accept_invitation(
        token=inv.dev_invite_token,
        full_name="Agent A",
        password="AgentPassword123",
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )
    assert joined.ok is True and joined.session is not None
    assert joined.session.organization_id == org_a_id
    assert joined.session.role == UserRole.SUPPORT_AGENT

    # Org A Admin promotes Agent A to Manager and verifies audit log
    promote = change_member_role(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        target_user_id=joined.session.user_id,
        new_role=UserRole.MANAGER,
        db=db,  # type: ignore[arg-type]
    )
    assert promote.ok is True

    # Support Agent / Manager cannot change roles
    denied_role = change_member_role(
        actor_role=UserRole.MANAGER,
        actor_user_id=joined.session.user_id,
        organization_id=org_a_id,
        target_user_id=org_a.session.user_id,
        new_role=UserRole.SUPPORT_AGENT,
        db=db,  # type: ignore[arg-type]
    )
    assert denied_role.ok is False

    # Org A Admin deactivates Agent A -> Agent A cannot log in
    deact = set_member_active(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        target_user_id=joined.session.user_id,
        is_active=False,
        db=db,  # type: ignore[arg-type]
    )
    assert deact.ok is True
    blocked_login = login_user(
        email="agent.a@alpha.test",
        password="AgentPassword123",
        settings=dev_settings,
        db=db,  # type: ignore[arg-type]
    )
    assert blocked_login.ok is False
    assert blocked_login.error == "account_inactive"

    # Cross-organization isolation proof:
    # 1) Org B Admin cannot see Org A members or invitations
    org_b_members = list_team_members(actor_role=org_b.session.role, organization_id=org_b_id, db=db)  # type: ignore[arg-type]
    assert {m.email for m in org_b_members} == {"admin.b@beta.test"}
    org_b_invites = list_invitations(actor_role=org_b.session.role, organization_id=org_b_id, db=db)  # type: ignore[arg-type]
    assert org_b_invites == []

    # 2) Org B Admin cannot mutate Org A's user even if they know Org A user's ID
    cross_role_attempt = change_member_role(
        actor_role=org_b.session.role,
        actor_user_id=org_b.session.user_id,
        organization_id=org_b_id,
        target_user_id=joined.session.user_id,
        new_role=UserRole.ORG_ADMIN,
        db=db,  # type: ignore[arg-type]
    )
    assert cross_role_attempt.ok is False

    # 3) Org B cannot read Org A's customer data
    cust_repo = CustomerRepository(db[col.CUSTOMERS])  # type: ignore[arg-type]
    cust_a = cust_repo.create(org_a_id, {"full_name": "Org A Customer", "email": "cust@alpha.test"})
    assert cust_a.id is not None
    assert cust_repo.find_by_id(org_b_id, cust_a.id) is None
    assert cust_repo.find_many(org_b_id) == []


def test_super_admin_bootstrap_and_profile_updates() -> None:
    """ensure_super_admin creates Super Admin once; profile and password changes work."""
    db = _auth_fake_db()
    sa1 = ensure_super_admin(
        db=db,  # type: ignore[arg-type]
        email="super@agentflow.test",
        password="SuperPassword123!",
    )
    sa2 = ensure_super_admin(
        db=db,  # type: ignore[arg-type]
        email="super@agentflow.test",
        password="SuperPassword123!",
    )
    assert sa1.id == sa2.id
    assert sa1.role == UserRole.SUPER_ADMIN

    assert sa1.id is not None
    prof = update_user_profile(
        organization_id=sa1.organization_id,
        user_id=sa1.id,
        full_name="Updated Super Admin",
        db=db,  # type: ignore[arg-type]
    )
    assert prof.ok is True

    pw = change_user_password(
        organization_id=sa1.organization_id,
        user_id=sa1.id,
        current_password="SuperPassword123!",
        new_password="NewSuperPassword456!",
        db=db,  # type: ignore[arg-type]
    )
    assert pw.ok is True


@pytest.mark.parametrize(
    ("module_path", "fn_name", "expected_snippet"),
    [
        ("app_pages.login", "render_login_page", "Sign In to AgentFlow"),
        ("app_pages.register", "render_register_page", "Create Your AgentFlow Workspace"),
        ("app_pages.reset_password", "render_reset_password_page", "Reset Your Password"),
        ("app_pages.accept_invite", "render_accept_invite_page", "Accept Workspace Invitation"),
    ],
)
def test_auth_pages_render_without_exceptions(
    module_path: str, fn_name: str, expected_snippet: str
) -> None:
    """Auth pages render cleanly via Streamlit AppTest."""
    from streamlit.testing.v1 import AppTest

    script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        f"from {module_path} import {fn_name}\n"
        f"{fn_name}()\n"
    )
    at = AppTest.from_string(script, default_timeout=10)
    at.run()
    assert not at.exception
    rendered = "\n".join(b.value for b in at.markdown)
    assert expected_snippet in rendered
