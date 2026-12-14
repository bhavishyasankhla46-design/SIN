"""Authentication, organization onboarding, RBAC enforcement, invitations, and lockouts."""

from __future__ import annotations

import hashlib
import re
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

import bcrypt
import streamlit as st
from bson import ObjectId
from pydantic import BaseModel, Field
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from config.logging_config import get_logger
from config.permissions import (
    ASSIGNABLE_ORG_ROLES,
    PermissionDeniedError,
    require_permission,
    require_role,
)
from config.settings import Settings, load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AuditLogRepository,
    DuplicateRecordError,
    InvitationRepository,
    MembershipRepository,
    OrganizationRepository,
    SubscriptionRepository,
    UserRepository,
    coerce_object_id,
)
from models.base import utc_now
from models.operations import Subscription
from models.organization import Invitation, InvitationStatus, Membership, Organization, PlanTier
from models.user import PasswordResetToken, User, UserRole, normalize_user_role

logger = get_logger(__name__)

_SESSION_STATE_KEY = "af_auth_session"
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_LOCKOUT_MINUTES = 15
_RESET_TOKEN_TTL_MINUTES = 30
_INVITE_TOKEN_TTL_DAYS = 7
_MIN_PASSWORD_LENGTH = 8


class AuthSession(BaseModel):
    """Authenticated user session bound strictly to a verified `organization_id`."""

    user_id: str
    organization_id: str
    organization_name: str
    email: str
    full_name: str
    role: UserRole
    issued_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime

    def is_expired(self) -> bool:
        """Return True when the session TTL has elapsed."""
        exp = (
            self.expires_at.replace(tzinfo=timezone.utc)
            if self.expires_at.tzinfo is None
            else self.expires_at.astimezone(timezone.utc)
        )
        return utc_now() >= exp


class AuthResult(BaseModel):
    """Structured outcome for login, registration, and invitation acceptance."""

    ok: bool
    message: str
    error: str | None = None
    session: AuthSession | None = None
    user: User | None = None
    organization: Organization | None = None
    membership: Membership | None = None


class PasswordResetRequestResult(BaseModel):
    """Structured outcome for a password reset request."""

    ok: bool
    message: str
    smtp_configured: bool
    dev_reset_link: str | None = None
    dev_reset_token: str | None = None
    error: str | None = None


class InvitationCreateResult(BaseModel):
    """Structured outcome for creating an organization invitation."""

    ok: bool
    message: str
    smtp_configured: bool = False
    invitation: Invitation | None = None
    dev_invite_link: str | None = None
    dev_invite_token: str | None = None
    error: str | None = None


class ServiceActionResult(BaseModel):
    """Generic result for profile, role, status, or reset operations."""

    ok: bool
    message: str
    error: str | None = None


def hash_password(plain_password: str) -> str:
    """Validate strength and hash a password using bcrypt."""
    if not plain_password or len(plain_password) < _MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {_MIN_PASSWORD_LENGTH} characters long.")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest for storing reset/invite tokens safely."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def _slugify(text: str) -> str:
    """Generate a URL-safe lowercase organization slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned[:64] or f"org-{secrets.token_hex(3)}"


def _unique_org_slug(org_repo: OrganizationRepository, org_name: str) -> str:
    """Produce a non-colliding slug for a new organization."""
    base = _slugify(org_name)
    if len(base) < 2:
        base = f"org-{secrets.token_hex(2)}"
    if org_repo.find_by_slug(base) is None:
        return base
    return f"{base[:54]}-{secrets.token_hex(3)}"


def _record_audit(
    db: Database,
    *,
    organization_id: ObjectId,
    actor_id: ObjectId | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Persist an organization-scoped audit event in `audit_logs`."""
    try:
        audit_repo = AuditLogRepository(db[col.AUDIT_LOGS])
        audit_repo.create(
            organization_id,
            {
                "actor_id": actor_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "details": details or {},
            },
        )
    except Exception as exc:  # noqa: BLE001 - audit failure should be logged loudly without masking primary error
        logger.error("Failed to write audit log (%s): %s", action, exc)


def _send_email_via_smtp(
    settings: Settings,
    *,
    to_email: str,
    subject: str,
    body: str,
) -> None:
    """Send a plaintext email via configured SMTP settings."""
    assert settings.smtp_host and settings.smtp_from_email
    msg = EmailMessage()
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username and settings.smtp_password is not None:
            server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(msg)


def _login_rate_key(email: str) -> str:
    return f"login_fail:{email.strip().lower()}"


def _is_login_locked(db: Database, email: str) -> tuple[bool, int]:
    """Return `(locked, attempts_count)` for an email in the current lockout window."""
    key = _login_rate_key(email)
    now = utc_now()
    record = db[col.RATE_LIMITS].find_one({"key": key})
    if not record:
        return False, 0

    expires_at = record.get("expires_at")
    if isinstance(expires_at, datetime):
        exp_utc = (
            expires_at.replace(tzinfo=timezone.utc)
            if expires_at.tzinfo is None
            else expires_at.astimezone(timezone.utc)
        )
        if exp_utc <= now:
            db[col.RATE_LIMITS].delete_many({"key": key})
            return False, 0

    count = int(record.get("count", 0))
    return count >= _LOGIN_MAX_ATTEMPTS, count


def _record_failed_login_attempt(db: Database, email: str) -> int:
    """Increment failed login counter with TTL expiry and return updated count."""
    key = _login_rate_key(email)
    now = utc_now()
    expires_at = now + timedelta(minutes=_LOGIN_LOCKOUT_MINUTES)
    existing = db[col.RATE_LIMITS].find_one({"key": key})
    if existing:
        new_count = int(existing.get("count", 0)) + 1
        db[col.RATE_LIMITS].update_one(
            {"_id": existing["_id"]},
            {"$set": {"count": new_count, "expires_at": expires_at, "updated_at": now}},
        )
        return new_count

    db[col.RATE_LIMITS].insert_one(
        {
            "key": key,
            "count": 1,
            "window_start": now,
            "expires_at": expires_at,
            "created_at": now,
            "updated_at": now,
        }
    )
    return 1


def _clear_failed_login_attempts(db: Database, email: str) -> None:
    db[col.RATE_LIMITS].delete_many({"key": _login_rate_key(email)})


def _build_session(user: User, organization: Organization, settings: Settings) -> AuthSession:
    """Create an `AuthSession` bound to the user's verified `organization_id`."""
    now = utc_now()
    return AuthSession(
        user_id=str(user.id),
        organization_id=str(user.organization_id),
        organization_name=organization.name,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        issued_at=now,
        expires_at=now + timedelta(minutes=settings.session_ttl_minutes),
    )


def register_organization_admin(
    *,
    organization_name: str,
    full_name: str,
    email: str,
    password: str,
    settings: Settings | None = None,
    db: Database | None = None,
) -> AuthResult:
    """Register a new Organization and assign the creator as Organization Admin."""
    cfg = settings or load_settings(require_secrets=False)
    cleaned_org = organization_name.strip()
    cleaned_name = full_name.strip()
    cleaned_email = email.strip().lower()

    if len(cleaned_org) < 2:
        return AuthResult(ok=False, message="Organization name must be at least 2 characters.", error="invalid_org")
    if len(cleaned_name) < 1:
        return AuthResult(ok=False, message="Full name is required.", error="invalid_name")

    try:
        pw_hash = hash_password(password)
    except ValueError as exc:
        return AuthResult(ok=False, message=str(exc), error="weak_password")

    try:
        target_db = db if db is not None else get_database(settings=cfg)
        if target_db[col.USERS].find_one({"email": cleaned_email}) is not None:
            return AuthResult(
                ok=False,
                message="An account with this email already exists. Please sign in instead.",
                error="duplicate_email",
            )

        org_repo = OrganizationRepository(target_db[col.ORGANIZATIONS])
        slug = _unique_org_slug(org_repo, cleaned_org)
        org = org_repo.create(
            Organization(
                name=cleaned_org,
                slug=slug,
                plan=PlanTier.STARTER,
            )
        )
        assert org.id is not None

        user_repo = UserRepository(target_db[col.USERS])
        user = user_repo.create(
            org.id,
            User(
                organization_id=org.id,
                email=cleaned_email,
                full_name=cleaned_name,
                password_hash=pw_hash,
                role=UserRole.ORG_ADMIN,
                is_active=True,
                last_login_at=utc_now(),
            ),
        )
        assert user.id is not None

        target_db[col.ORGANIZATIONS].update_one(
            {"_id": org.id},
            {"$set": {"owner_id": user.id, "updated_at": utc_now()}},
        )
        org = org.model_copy(update={"owner_id": user.id})

        membership = MembershipRepository(target_db[col.MEMBERSHIPS]).create(
            org.id,
            Membership(
                organization_id=org.id,
                user_id=user.id,
                role=UserRole.OWNER,
                status="active",
            ),
        )
        SubscriptionRepository(target_db[col.SUBSCRIPTIONS]).create(
            org.id,
            Subscription(
                organization_id=org.id,
                plan=PlanTier.STARTER,
                status="active",
                seat_limit=5,
                monthly_token_quota=250000,
            ),
        )

        _record_audit(
            target_db,
            organization_id=org.id,
            actor_id=user.id,
            action="auth.registered",
            resource_type="user",
            resource_id=str(user.id),
            details={"email": user.email, "role": user.role.value, "organization_slug": org.slug},
        )
        session = _build_session(user, org, cfg)
        return AuthResult(
            ok=True,
            message=f"Workspace '{org.name}' created! Signed in as Organization Admin.",
            session=session,
            user=user,
            organization=org,
            membership=membership,
        )
    except DuplicateRecordError:
        return AuthResult(
            ok=False,
            message="An account with this email already exists.",
            error="duplicate_email",
        )
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        logger.error("Registration failed: %s", exc)
        return AuthResult(ok=False, message="Registration failed.", error=str(exc))


def login_user(
    *,
    email: str,
    password: str,
    settings: Settings | None = None,
    db: Database | None = None,
) -> AuthResult:
    """Authenticate a user with bcrypt, MongoDB-backed rate-limiting/lockout, and audit logs."""
    cfg = settings or load_settings(require_secrets=False)
    cleaned_email = email.strip().lower()
    if not cleaned_email or not password:
        return AuthResult(ok=False, message="Email and password are required.", error="missing_credentials")

    try:
        target_db = db if db is not None else get_database(settings=cfg)
        locked, _ = _is_login_locked(target_db, cleaned_email)
        user_doc = target_db[col.USERS].find_one({"email": cleaned_email})

        if locked:
            if user_doc is not None:
                _record_audit(
                    target_db,
                    organization_id=user_doc["organization_id"],
                    actor_id=user_doc.get("_id"),
                    action="auth.login_locked",
                    resource_type="user",
                    resource_id=str(user_doc.get("_id")),
                    details={"email": cleaned_email},
                )
            return AuthResult(
                ok=False,
                message=(
                    f"Too many failed sign-in attempts. Login is locked for {_LOGIN_LOCKOUT_MINUTES} minutes "
                    "or until you reset your password."
                ),
                error="account_locked",
            )

        if user_doc is None:
            attempts = _record_failed_login_attempt(target_db, cleaned_email)
            remaining = max(0, _LOGIN_MAX_ATTEMPTS - attempts)
            return AuthResult(
                ok=False,
                message=f"Invalid email or password. ({remaining} attempt(s) remaining before temporary lockout.)",
                error="invalid_credentials",
            )

        user = User.from_mongo(user_doc)
        assert user.id is not None

        if not user.is_active:
            _record_audit(
                target_db,
                organization_id=user.organization_id,
                actor_id=user.id,
                action="auth.login_blocked_inactive",
                resource_type="user",
                resource_id=str(user.id),
                details={"email": user.email},
            )
            return AuthResult(
                ok=False,
                message="Your account has been deactivated by an Organization Admin.",
                error="account_inactive",
            )

        if not verify_password(password, user.password_hash):
            attempts = _record_failed_login_attempt(target_db, cleaned_email)
            _record_audit(
                target_db,
                organization_id=user.organization_id,
                actor_id=user.id,
                action="auth.login_failed",
                resource_type="user",
                resource_id=str(user.id),
                details={"attempt_count": attempts},
            )
            if attempts >= _LOGIN_MAX_ATTEMPTS:
                return AuthResult(
                    ok=False,
                    message=f"Account temporarily locked for {_LOGIN_LOCKOUT_MINUTES} minutes due to repeated failed attempts.",
                    error="account_locked",
                )
            remaining = _LOGIN_MAX_ATTEMPTS - attempts
            return AuthResult(
                ok=False,
                message=f"Invalid email or password. ({remaining} attempt(s) remaining before lockout.)",
                error="invalid_credentials",
            )

        _clear_failed_login_attempts(target_db, cleaned_email)
        user_repo = UserRepository(target_db[col.USERS])
        updated_user = user_repo.update_by_id(
            user.organization_id,
            user.id,
            {"last_login_at": utc_now()},
        ) or user

        org_repo = OrganizationRepository(target_db[col.ORGANIZATIONS])
        org = org_repo.find_by_id(user.organization_id)
        if org is None:
            return AuthResult(
                ok=False,
                message="Associated organization workspace was not found.",
                error="organization_missing",
            )

        _record_audit(
            target_db,
            organization_id=user.organization_id,
            actor_id=user.id,
            action="auth.login_succeeded",
            resource_type="user",
            resource_id=str(user.id),
            details={"email": user.email, "role": user.role.value},
        )
        session = _build_session(updated_user, org, cfg)
        return AuthResult(
            ok=True,
            message=f"Signed in as {updated_user.full_name}.",
            session=session,
            user=updated_user,
            organization=org,
        )
    except (DatabaseConnectionError, PyMongoError) as exc:
        logger.error("Login failed due to database error: %s", exc)
        return AuthResult(ok=False, message="Unable to sign in right now.", error=str(exc))


def store_session(session: AuthSession) -> None:
    """Persist an authenticated `AuthSession` in Streamlit session state."""
    st.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")


def get_active_session() -> AuthSession | None:
    """Retrieve the active `AuthSession` from session state, clearing it if expired."""
    raw = st.session_state.get(_SESSION_STATE_KEY)
    if not raw:
        return None
    try:
        session = AuthSession.model_validate(raw)
    except Exception:  # noqa: BLE001
        st.session_state.pop(_SESSION_STATE_KEY, None)
        return None

    if session.is_expired():
        logger.info("Session expired for user_id=%s", session.user_id)
        st.session_state.pop(_SESSION_STATE_KEY, None)
        st.session_state["af_session_expired_notice"] = (
            "Your session expired. Please sign in again."
        )
        return None
    return session


def logout_user(db: Database | None = None) -> None:
    """Write logout audit log (if DB reachable) and clear Streamlit session state."""
    session = get_active_session()
    if session is not None:
        try:
            target_db = db if db is not None else get_database()
            _record_audit(
                target_db,
                organization_id=coerce_object_id(session.organization_id, "organization_id"),
                actor_id=coerce_object_id(session.user_id, "user_id"),
                action="auth.logout",
                resource_type="user",
                resource_id=session.user_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Skipping logout audit log: %s", exc)

    st.session_state.pop(_SESSION_STATE_KEY, None)


def update_user_profile(
    *,
    organization_id: str | ObjectId,
    user_id: str | ObjectId,
    full_name: str,
    db: Database | None = None,
) -> ServiceActionResult:
    """Update a user's profile name strictly scoped by `organization_id`."""
    cleaned_name = full_name.strip()
    if len(cleaned_name) < 1 or len(cleaned_name) > 120:
        return ServiceActionResult(ok=False, message="Full name must be between 1 and 120 characters.")

    try:
        target_db = db if db is not None else get_database()
        user_repo = UserRepository(target_db[col.USERS])
        updated = user_repo.update_by_id(organization_id, user_id, {"full_name": cleaned_name})
        if updated is None:
            return ServiceActionResult(ok=False, message="User record not found in your organization.")

        org_oid = coerce_object_id(organization_id, "organization_id")
        uid = coerce_object_id(user_id, "user_id")
        _record_audit(
            target_db,
            organization_id=org_oid,
            actor_id=uid,
            action="profile.updated",
            resource_type="user",
            resource_id=str(uid),
            details={"full_name": cleaned_name},
        )
        return ServiceActionResult(ok=True, message="Profile updated successfully.")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return ServiceActionResult(ok=False, message="Failed to update profile.", error=str(exc))


def change_user_password(
    *,
    organization_id: str | ObjectId,
    user_id: str | ObjectId,
    current_password: str,
    new_password: str,
    db: Database | None = None,
) -> ServiceActionResult:
    """Verify current password and update bcrypt hash strictly within `organization_id`."""
    try:
        new_hash = hash_password(new_password)
        target_db = db if db is not None else get_database()
        user_repo = UserRepository(target_db[col.USERS])
        user = user_repo.find_by_id(organization_id, user_id)
        if user is None:
            return ServiceActionResult(ok=False, message="User account not found.")
        if not verify_password(current_password, user.password_hash):
            return ServiceActionResult(ok=False, message="Current password is incorrect.")

        user_repo.update_by_id(organization_id, user_id, {"password_hash": new_hash})
        org_oid = coerce_object_id(organization_id, "organization_id")
        uid = coerce_object_id(user_id, "user_id")
        _record_audit(
            target_db,
            organization_id=org_oid,
            actor_id=uid,
            action="profile.password_changed",
            resource_type="user",
            resource_id=str(uid),
        )
        return ServiceActionResult(ok=True, message="Password updated successfully.")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return ServiceActionResult(ok=False, message=str(exc), error=str(exc))


def request_password_reset(
    *,
    email: str,
    settings: Settings | None = None,
    db: Database | None = None,
) -> PasswordResetRequestResult:
    """Create a hashed, expiring password reset token and email or return dev-only link."""
    cfg = settings or load_settings(require_secrets=False)
    cleaned_email = email.strip().lower()
    smtp_ready = cfg.is_smtp_configured()

    try:
        target_db = db if db is not None else get_database(settings=cfg)
        user_doc = target_db[col.USERS].find_one({"email": cleaned_email})
        if user_doc is None:
            return PasswordResetRequestResult(
                ok=True,
                message=(
                    "If an account exists for that email, reset instructions have been processed."
                ),
                smtp_configured=smtp_ready,
            )

        user = User.from_mongo(user_doc)
        assert user.id is not None

        raw_token = secrets.token_urlsafe(32)
        expires_at = utc_now() + timedelta(minutes=_RESET_TOKEN_TTL_MINUTES)
        reset_record = PasswordResetToken(
            user_id=user.id,
            organization_id=user.organization_id,
            token_hash=hash_token(raw_token),
            used=False,
            expires_at=expires_at,
        )
        target_db[col.PASSWORD_RESET_TOKENS].insert_one(reset_record.to_mongo())
        _record_audit(
            target_db,
            organization_id=user.organization_id,
            actor_id=user.id,
            action="auth.password_reset_requested",
            resource_type="user",
            resource_id=str(user.id),
        )

        reset_link = f"{cfg.app_base_url.rstrip('/')}/?reset_token={raw_token}"
        if smtp_ready:
            _send_email_via_smtp(
                cfg,
                to_email=user.email,
                subject="AgentFlow Password Reset",
                body=(
                    f"Use this token or link within {_RESET_TOKEN_TTL_MINUTES} minutes to reset "
                    f"your AgentFlow password:\n\nToken: {raw_token}\nLink: {reset_link}\n"
                ),
            )
            return PasswordResetRequestResult(
                ok=True,
                message="Password reset email sent via configured SMTP server.",
                smtp_configured=True,
            )

        if cfg.is_development_mode():
            return PasswordResetRequestResult(
                ok=True,
                message=(
                    "SMTP is not configured. Because APP_ENV is in development mode, "
                    "the reset link and token are shown below for local testing."
                ),
                smtp_configured=False,
                dev_reset_link=reset_link,
                dev_reset_token=raw_token,
            )

        return PasswordResetRequestResult(
            ok=False,
            message=(
                "SMTP is not configured on this server, so reset emails cannot be delivered "
                "and reset links are hidden outside development mode."
            ),
            smtp_configured=False,
            error="smtp_not_configured",
        )
    except (DatabaseConnectionError, PyMongoError, OSError) as exc:
        logger.error("Password reset request failed: %s", exc)
        return PasswordResetRequestResult(
            ok=False,
            message="Failed to process password reset request.",
            smtp_configured=smtp_ready,
            error=str(exc),
        )


def reset_password_with_token(
    *,
    token: str,
    new_password: str,
    db: Database | None = None,
) -> ServiceActionResult:
    """Validate a raw reset token against its stored SHA-256 hash and update password."""
    cleaned_token = token.strip()
    if not cleaned_token:
        return ServiceActionResult(ok=False, message="Reset token is required.")

    try:
        new_hash = hash_password(new_password)
        target_db = db if db is not None else get_database()
        token_doc = target_db[col.PASSWORD_RESET_TOKENS].find_one(
            {"token_hash": hash_token(cleaned_token)}
        )
        if token_doc is None:
            return ServiceActionResult(ok=False, message="Invalid or expired password reset token.")

        record = PasswordResetToken.from_mongo(token_doc)
        if record.used or record.expires_at <= utc_now():
            return ServiceActionResult(ok=False, message="This password reset token has expired or already been used.")

        user_repo = UserRepository(target_db[col.USERS])
        updated_user = user_repo.update_by_id(
            record.organization_id,
            record.user_id,
            {"password_hash": new_hash},
        )
        if updated_user is None:
            return ServiceActionResult(ok=False, message="Associated user account was not found.")

        target_db[col.PASSWORD_RESET_TOKENS].update_one(
            {"_id": record.id},
            {"$set": {"used": True, "updated_at": utc_now()}},
        )
        _clear_failed_login_attempts(target_db, updated_user.email)
        _record_audit(
            target_db,
            organization_id=record.organization_id,
            actor_id=record.user_id,
            action="auth.password_reset_completed",
            resource_type="user",
            resource_id=str(record.user_id),
        )
        return ServiceActionResult(ok=True, message="Password reset successful. You can now sign in.")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return ServiceActionResult(ok=False, message=str(exc), error=str(exc))


def create_invitation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId,
    organization_id: str | ObjectId,
    invitee_email: str,
    role: UserRole | str,
    settings: Settings | None = None,
    db: Database | None = None,
) -> InvitationCreateResult:
    """Create a token-backed invitation scoped to `organization_id`."""
    cfg = settings or load_settings(require_secrets=False)
    smtp_ready = cfg.is_smtp_configured()

    try:
        verified_actor_role = require_permission(actor_role, "team:invite")
        target_role = normalize_user_role(role)
        if target_role == UserRole.SUPER_ADMIN or target_role not in ASSIGNABLE_ORG_ROLES:
            raise PermissionDeniedError("Invitations cannot assign Super Admin role.")
        if target_role in {UserRole.OWNER, UserRole.ADMIN, UserRole.ORG_ADMIN}:
            require_role(
                verified_actor_role,
                UserRole.SUPER_ADMIN,
                UserRole.OWNER,
                UserRole.ADMIN,
                UserRole.ORG_ADMIN,
            )
    except (PermissionDeniedError, ValueError) as exc:
        return InvitationCreateResult(
            ok=False,
            message=str(exc),
            smtp_configured=smtp_ready,
            error="permission_denied",
        )

    cleaned_email = invitee_email.strip().lower()
    try:
        target_db = db if db is not None else get_database(settings=cfg)
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id")

        from services.billing_service import PlanLimitExceededError, enforce_plan_limit

        try:
            enforce_plan_limit(target_db, organization_id=org_oid, limit_type="team_seats")
        except PlanLimitExceededError as exc:
            return InvitationCreateResult(
                ok=False,
                message=str(exc),
                smtp_configured=smtp_ready,
                error="plan_limit_exceeded",
            )

        if target_db[col.USERS].find_one({"email": cleaned_email}) is not None:
            return InvitationCreateResult(
                ok=False,
                message="A user with this email already has an AgentFlow account.",
                smtp_configured=smtp_ready,
                error="user_exists",
            )

        raw_token = secrets.token_urlsafe(32)
        expires_at = utc_now() + timedelta(days=_INVITE_TOKEN_TTL_DAYS)
        inv_repo = InvitationRepository(target_db[col.INVITATIONS])

        existing_invite = inv_repo.find_one(org_oid, {"email": cleaned_email})
        if existing_invite is not None and existing_invite.status == InvitationStatus.PENDING and existing_invite.expires_at > utc_now():
            return InvitationCreateResult(
                ok=False,
                message="An active pending invitation already exists for this email.",
                smtp_configured=smtp_ready,
                error="duplicate_invitation",
            )
        if existing_invite is not None and existing_invite.id is not None:
            inv_repo.delete_by_id(org_oid, existing_invite.id)

        invitation = inv_repo.create(
            org_oid,
            Invitation(
                organization_id=org_oid,
                email=cleaned_email,
                role=target_role,
                invited_by=actor_oid,
                token_hash=hash_token(raw_token),
                status=InvitationStatus.PENDING,
                expires_at=expires_at,
            ),
        )
        _record_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="invitation.created",
            resource_type="invitation",
            resource_id=str(invitation.id),
            details={"email": cleaned_email, "role": target_role.value},
        )

        invite_link = f"{cfg.app_base_url.rstrip('/')}/?invite_token={raw_token}"
        if smtp_ready:
            _send_email_via_smtp(
                cfg,
                to_email=cleaned_email,
                subject="You are invited to AgentFlow",
                body=(
                    f"You have been invited to join an AgentFlow workspace as {target_role.value}.\n\n"
                    f"Token: {raw_token}\nLink: {invite_link}\n"
                    f"Expires in {_INVITE_TOKEN_TTL_DAYS} days."
                ),
            )
            return InvitationCreateResult(
                ok=True,
                message=f"Invitation sent to {cleaned_email} via SMTP.",
                smtp_configured=True,
                invitation=invitation,
            )

        if cfg.is_development_mode():
            return InvitationCreateResult(
                ok=True,
                message=(
                    f"Invitation created for {cleaned_email}. SMTP is not configured, "
                    "so the development invite token/link is displayed below."
                ),
                smtp_configured=False,
                invitation=invitation,
                dev_invite_link=invite_link,
                dev_invite_token=raw_token,
            )

        return InvitationCreateResult(
            ok=True,
            message=(
                f"Invitation created for {cleaned_email}. Configure SMTP to deliver invitation emails automatically."
            ),
            smtp_configured=False,
            invitation=invitation,
        )
    except (DatabaseConnectionError, DuplicateRecordError, PyMongoError, OSError, ValueError) as exc:
        logger.error("Invitation creation failed: %s", exc)
        return InvitationCreateResult(
            ok=False,
            message="Failed to create invitation.",
            smtp_configured=smtp_ready,
            error=str(exc),
        )


def accept_invitation(
    *,
    token: str,
    full_name: str,
    password: str,
    settings: Settings | None = None,
    db: Database | None = None,
) -> AuthResult:
    """Validate an invite token, create the user inside the inviter's organization, and sign in."""
    cfg = settings or load_settings(require_secrets=False)
    cleaned_token = token.strip()
    cleaned_name = full_name.strip()
    if not cleaned_token:
        return AuthResult(ok=False, message="Invitation token is required.", error="missing_token")
    if not cleaned_name:
        return AuthResult(ok=False, message="Full name is required.", error="missing_name")

    try:
        pw_hash = hash_password(password)
    except ValueError as exc:
        return AuthResult(ok=False, message=str(exc), error="weak_password")

    try:
        target_db = db if db is not None else get_database(settings=cfg)
        inv_doc = target_db[col.INVITATIONS].find_one({"token_hash": hash_token(cleaned_token)})
        if inv_doc is None:
            return AuthResult(ok=False, message="Invalid invitation token.", error="invalid_token")

        invitation = Invitation.from_mongo(inv_doc)
        if invitation.status != InvitationStatus.PENDING:
            return AuthResult(ok=False, message=f"Invitation is {invitation.status.value}.", error="invite_not_pending")
        if invitation.expires_at <= utc_now():
            inv_repo = InvitationRepository(target_db[col.INVITATIONS])
            if invitation.id is not None:
                inv_repo.update_by_id(
                    invitation.organization_id,
                    invitation.id,
                    {"status": InvitationStatus.EXPIRED.value},
                )
            return AuthResult(ok=False, message="This invitation has expired.", error="invite_expired")

        if target_db[col.USERS].find_one({"email": invitation.email}) is not None:
            return AuthResult(ok=False, message="An account with this email already exists.", error="duplicate_email")

        user_repo = UserRepository(target_db[col.USERS])
        user = user_repo.create(
            invitation.organization_id,
            User(
                organization_id=invitation.organization_id,
                email=invitation.email,
                full_name=cleaned_name,
                password_hash=pw_hash,
                role=invitation.role,
                is_active=True,
                last_login_at=utc_now(),
            ),
        )
        assert user.id is not None

        inv_repo = InvitationRepository(target_db[col.INVITATIONS])
        if invitation.id is not None:
            inv_repo.update_by_id(
                invitation.organization_id,
                invitation.id,
                {"status": InvitationStatus.ACCEPTED.value},
            )

        org = OrganizationRepository(target_db[col.ORGANIZATIONS]).find_by_id(invitation.organization_id)
        if org is None:
            return AuthResult(ok=False, message="Organization not found.", error="organization_missing")

        membership = MembershipRepository(target_db[col.MEMBERSHIPS]).create(
            invitation.organization_id,
            Membership(
                organization_id=invitation.organization_id,
                user_id=user.id,
                role=user.role,
                status="active",
                invited_by=invitation.invited_by,
            ),
        )

        _record_audit(
            target_db,
            organization_id=invitation.organization_id,
            actor_id=user.id,
            action="invitation.accepted",
            resource_type="invitation",
            resource_id=str(invitation.id),
            details={"email": user.email, "role": user.role.value},
        )
        session = _build_session(user, org, cfg)
        return AuthResult(
            ok=True,
            message=f"Joined '{org.name}' as {user.role.value}.",
            session=session,
            user=user,
            organization=org,
            membership=membership,
        )
    except (DatabaseConnectionError, DuplicateRecordError, PyMongoError, ValueError) as exc:
        logger.error("Failed to accept invitation: %s", exc)
        return AuthResult(ok=False, message="Failed to accept invitation.", error=str(exc))


def list_team_members(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[User]:
    """List all users belonging strictly to `organization_id`."""
    require_permission(actor_role, "team:read")
    target_db = db if db is not None else get_database()
    return UserRepository(target_db[col.USERS]).find_many(organization_id, limit=200)


def list_invitations(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[Invitation]:
    """List invitations belonging strictly to `organization_id`."""
    require_permission(actor_role, "team:read")
    target_db = db if db is not None else get_database()
    return InvitationRepository(target_db[col.INVITATIONS]).find_many(organization_id, limit=100)


def revoke_invitation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId,
    organization_id: str | ObjectId,
    invitation_id: str | ObjectId,
    db: Database | None = None,
) -> ServiceActionResult:
    """Revoke a pending invitation inside `organization_id`."""
    try:
        require_permission(actor_role, "team:invite")
        target_db = db if db is not None else get_database()
        inv_repo = InvitationRepository(target_db[col.INVITATIONS])
        updated = inv_repo.update_by_id(
            organization_id,
            invitation_id,
            {"status": InvitationStatus.REVOKED.value},
        )
        if updated is None:
            return ServiceActionResult(ok=False, message="Invitation not found in this organization.")

        _record_audit(
            target_db,
            organization_id=coerce_object_id(organization_id, "organization_id"),
            actor_id=coerce_object_id(actor_user_id, "actor_user_id"),
            action="invitation.revoked",
            resource_type="invitation",
            resource_id=str(updated.id),
            details={"email": updated.email},
        )
        return ServiceActionResult(ok=True, message=f"Revoked invitation for {updated.email}.")
    except (PermissionDeniedError, DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return ServiceActionResult(ok=False, message=str(exc), error=str(exc))


def change_member_role(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId,
    organization_id: str | ObjectId,
    target_user_id: str | ObjectId,
    new_role: UserRole | str,
    db: Database | None = None,
) -> ServiceActionResult:
    """Change a team member's role inside `organization_id`, guarded by `require_permission`."""
    try:
        require_permission(actor_role, "team:change_role")
        target_role = normalize_user_role(new_role)
        if target_role == UserRole.SUPER_ADMIN or target_role not in ASSIGNABLE_ORG_ROLES:
            raise PermissionDeniedError("Cannot assign Super Admin role via organization team management.")

        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id")
        target_oid = coerce_object_id(target_user_id, "target_user_id")

        user_repo = UserRepository(target_db[col.USERS])
        target_user = user_repo.find_by_id(org_oid, target_oid)
        if target_user is None:
            return ServiceActionResult(ok=False, message="Member not found in your organization.")

        admin_like_roles = {UserRole.OWNER, UserRole.ADMIN, UserRole.ORG_ADMIN}
        if target_user.role in admin_like_roles and target_role not in admin_like_roles:
            active_admins = user_repo.count(
                org_oid,
                {
                    "role": {"$in": [r.value for r in admin_like_roles]},
                    "is_active": True,
                },
            )
            if active_admins <= 1:
                return ServiceActionResult(
                    ok=False,
                    message="Cannot demote the sole active Organization Admin / Owner.",
                )

        previous_role = target_user.role
        user_repo.update_by_id(org_oid, target_oid, {"role": target_role.value})
        mem_repo = MembershipRepository(target_db[col.MEMBERSHIPS])
        existing_mem = mem_repo.find_one(org_oid, {"user_id": target_oid})
        if existing_mem and existing_mem.id is not None:
            mem_repo.update_by_id(org_oid, existing_mem.id, {"role": target_role.value})
        _record_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="member.role_changed",
            resource_type="user",
            resource_id=str(target_oid),
            details={"previous_role": previous_role.value, "new_role": target_role.value},
        )
        return ServiceActionResult(
            ok=True,
            message=f"Updated {target_user.email} role to {target_role.value}.",
        )
    except (PermissionDeniedError, DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return ServiceActionResult(ok=False, message=str(exc), error=str(exc))


def set_member_active(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId,
    organization_id: str | ObjectId,
    target_user_id: str | ObjectId,
    is_active: bool,
    db: Database | None = None,
) -> ServiceActionResult:
    """Activate or deactivate an organization member (`team:deactivate` permission)."""
    try:
        require_permission(actor_role, "team:deactivate")
        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id")
        target_oid = coerce_object_id(target_user_id, "target_user_id")

        if actor_oid == target_oid and not is_active:
            return ServiceActionResult(ok=False, message="You cannot deactivate your own account.")

        user_repo = UserRepository(target_db[col.USERS])
        target_user = user_repo.find_by_id(org_oid, target_oid)
        if target_user is None:
            return ServiceActionResult(ok=False, message="Member not found in your organization.")

        user_repo.update_by_id(org_oid, target_oid, {"is_active": is_active})
        mem_repo = MembershipRepository(target_db[col.MEMBERSHIPS])
        existing_mem = mem_repo.find_one(org_oid, {"user_id": target_oid})
        if existing_mem and existing_mem.id is not None:
            mem_repo.update_by_id(
                org_oid,
                existing_mem.id,
                {"status": "active" if is_active else "suspended"},
            )
        _record_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="member.status_changed",
            resource_type="user",
            resource_id=str(target_oid),
            details={"is_active": is_active, "email": target_user.email},
        )
        state_word = "activated" if is_active else "deactivated"
        return ServiceActionResult(ok=True, message=f"Member {target_user.email} {state_word}.")
    except (PermissionDeniedError, DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return ServiceActionResult(ok=False, message=str(exc), error=str(exc))


def list_recent_audit_logs(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 25,
    db: Database | None = None,
):
    """Return recent audit logs strictly scoped to `organization_id`."""
    require_permission(actor_role, "audit_logs:read")
    target_db = db if db is not None else get_database()
    return AuditLogRepository(target_db[col.AUDIT_LOGS]).find_many(
        organization_id,
        sort=[("created_at", DESCENDING)],
        limit=limit,
    )


def ensure_super_admin(
    *,
    db: Database,
    email: str,
    password: str,
    full_name: str = "AgentFlow Super Admin",
) -> User:
    """Idempotently bootstrap a Super Admin account from initialization config/CLI."""
    cleaned_email = email.strip().lower()
    pw_hash = hash_password(password)

    existing = db[col.USERS].find_one({"email": cleaned_email})
    if existing is not None:
        return User.from_mongo(existing)

    org_repo = OrganizationRepository(db[col.ORGANIZATIONS])
    platform_org = org_repo.find_by_slug("agentflow-platform")
    if platform_org is None:
        platform_org = org_repo.create(
            Organization(
                name="AgentFlow Platform",
                slug="agentflow-platform",
                plan=PlanTier.ENTERPRISE,
            )
        )
    assert platform_org.id is not None

    user_repo = UserRepository(db[col.USERS])
    try:
        user = user_repo.create(
            platform_org.id,
            User(
                organization_id=platform_org.id,
                email=cleaned_email,
                full_name=full_name,
                password_hash=pw_hash,
                role=UserRole.SUPER_ADMIN,
                is_active=True,
            ),
        )
        if platform_org.owner_id is None and user.id is not None:
            db[col.ORGANIZATIONS].update_one(
                {"_id": platform_org.id},
                {"$set": {"owner_id": user.id, "updated_at": utc_now()}},
            )
        _record_audit(
            db,
            organization_id=platform_org.id,
            actor_id=user.id,
            action="auth.super_admin_bootstrapped",
            resource_type="user",
            resource_id=str(user.id),
            details={"email": cleaned_email},
        )
        return user
    except DuplicateKeyError:
        doc = db[col.USERS].find_one({"email": cleaned_email})
        assert doc is not None
        return User.from_mongo(doc)
