"""Pydantic v2 schemas for tenant Organizations and workspace Invitations."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, field_validator

from models.base import BaseMongoModel, PyObjectId, TenantScopedModel, UTCDatetime, utc_now
from models.user import UserRole, normalize_user_role


class PlanTier(StrEnum):
    """Supported SaaS workspace subscription tiers."""

    FREE = "free"
    STARTER = "starter"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class InvitationStatus(StrEnum):
    """Lifecycle states for an organization member invitation."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    REVOKED = "revoked"


class Organization(BaseMongoModel):
    """Tenant workspace root entity (`organizations` collection)."""

    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    plan: PlanTier = Field(default=PlanTier.STARTER)
    owner_id: PyObjectId | None = Field(default=None)
    is_active: bool = Field(default=True)
    settings: dict[str, str | bool | int] = Field(default_factory=dict)


class Invitation(TenantScopedModel):
    """Organization-scoped pending invitation (`invitations` collection)."""

    email: str = Field(min_length=3, max_length=254)
    role: UserRole = Field(default=UserRole.SUPPORT_AGENT)
    invited_by: PyObjectId | None = Field(default=None)
    token_hash: str | None = Field(default=None, max_length=128)
    status: InvitationStatus = Field(default=InvitationStatus.PENDING)
    expires_at: UTCDatetime = Field(default_factory=utc_now)

    @field_validator("email")
    @classmethod
    def normalize_invite_email(cls, value: str) -> str:
        """Normalize invited email to lowercase."""
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid invitation email address.")
        return cleaned

    @field_validator("role", mode="before")
    @classmethod
    def coerce_invite_role(cls, value: UserRole | str) -> UserRole:
        """Validate invited role against canonical UserRole values."""
        return normalize_user_role(value)


class Membership(TenantScopedModel):
    """Organization membership binding a user to a tenant workspace (`memberships` collection)."""

    user_id: PyObjectId
    role: UserRole = Field(default=UserRole.AGENT)
    status: str = Field(default="active", max_length=32)
    invited_by: PyObjectId | None = Field(default=None)
    joined_at: UTCDatetime = Field(default_factory=utc_now)

    @field_validator("role", mode="before")
    @classmethod
    def coerce_membership_role(cls, value: UserRole | str) -> UserRole:
        """Normalize membership role values into canonical `UserRole` members."""
        return normalize_user_role(value)
