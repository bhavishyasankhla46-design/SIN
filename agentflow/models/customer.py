"""Pydantic v2 schemas for Customers and public ContactSubmissions."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, field_validator

from models.base import BaseMongoModel, PyObjectId, TenantScopedModel


class ContactStatus(StrEnum):
    """Triage status for contact form submissions."""

    NEW = "new"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"


class CustomerStatus(StrEnum):
    """Lifecycle status for a tenant customer record."""

    ACTIVE = "active"
    LEAD = "lead"
    VIP = "vip"
    INACTIVE = "inactive"


class Customer(TenantScopedModel):
    """End-customer profile belonging to a tenant organization (`customers` collection)."""

    full_name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    external_id: str | None = Field(default=None, max_length=120)
    status: CustomerStatus = Field(default=CustomerStatus.ACTIVE)
    tags: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)

    @field_validator("email")
    @classmethod
    def normalize_optional_email(cls, value: str | None) -> str | None:
        """Lowercase customer email when provided."""
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        local, sep, domain = cleaned.partition("@")
        if not sep or not local or "." not in domain:
            raise ValueError("Invalid customer email address.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, values: list[str]) -> list[str]:
        """Deduplicate and lowercase tags while preserving order."""
        seen: set[str] = set()
        result: list[str] = []
        for raw in values:
            tag = raw.strip().lower()
            if tag and tag not in seen:
                seen.add(tag)
                result.append(tag)
        return result


class ContactSubmission(BaseMongoModel):
    """Inbound contact inquiry (`contact_submissions` collection)."""

    organization_id: PyObjectId | None = Field(default=None)
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    company: str | None = Field(default=None, max_length=120)
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=10, max_length=5000)
    status: ContactStatus = Field(default=ContactStatus.NEW)

    @field_validator("email")
    @classmethod
    def validate_contact_email(cls, value: str) -> str:
        """Normalize and validate contact email format."""
        cleaned = value.strip().lower()
        local, sep, domain = cleaned.partition("@")
        if not sep or not local or "." not in domain:
            raise ValueError("Please enter a valid email address.")
        return cleaned
