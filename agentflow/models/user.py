"""Pydantic v2 schemas for Users, PasswordResetTokens, and RateLimitRecords."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, field_validator

from models.base import BaseMongoModel, PyObjectId, TenantScopedModel, UTCDatetime, utc_now


class UserRole(StrEnum):
    """Role-based access levels across platform and tenant organizations."""

    SUPER_ADMIN = "super_admin"
    ORG_ADMIN = "org_admin"
    MANAGER = "manager"
    SUPPORT_AGENT = "support_agent"


_LEGACY_ROLE_ALIASES: dict[str, str] = {
    "owner": UserRole.ORG_ADMIN.value,
    "admin": UserRole.ORG_ADMIN.value,
    "agent_manager": UserRole.MANAGER.value,
    "member": UserRole.SUPPORT_AGENT.value,
}


def normalize_user_role(value: UserRole | str) -> UserRole:
    """Normalize role strings (including legacy aliases) into a canonical `UserRole`."""
    if isinstance(value, UserRole):
        return value
    cleaned = str(value).strip().lower()
    mapped = _LEGACY_ROLE_ALIASES.get(cleaned, cleaned)
    return UserRole(mapped)


class User(TenantScopedModel):
    """Authenticated platform user (`users` collection), always scoped to an organization."""

    email: str = Field(min_length=3, max_length=254)
    full_name: str = Field(min_length=1, max_length=120)
    password_hash: str = Field(min_length=20, max_length=255)
    role: UserRole = Field(default=UserRole.SUPPORT_AGENT)
    is_active: bool = Field(default=True)
    last_login_at: UTCDatetime | None = Field(default=None)

    @field_validator("role", mode="before")
    @classmethod
    def coerce_role(cls, value: UserRole | str) -> UserRole:
        """Accept canonical roles and legacy role aliases cleanly."""
        return normalize_user_role(value)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Normalize user emails to lowercase for unique index consistency."""
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address format.")
        return cleaned


class PasswordResetToken(BaseMongoModel):
    """Short-lived password reset token (`password_reset_tokens` TTL collection)."""

    user_id: PyObjectId
    organization_id: PyObjectId
    token_hash: str = Field(min_length=32, max_length=128)
    used: bool = Field(default=False)
    expires_at: UTCDatetime = Field(default_factory=utc_now)


class RateLimitRecord(BaseMongoModel):
    """Sliding/fixed window rate-limit counter (`rate_limits` TTL collection)."""

    key: str = Field(min_length=1, max_length=200)
    organization_id: PyObjectId | None = Field(default=None)
    count: int = Field(default=1, ge=0)
    window_start: UTCDatetime = Field(default_factory=utc_now)
    expires_at: UTCDatetime = Field(default_factory=utc_now)
