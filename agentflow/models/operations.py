"""Pydantic v2 schemas for KnowledgeDocuments, Notifications, Analytics, and AuditLogs."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import Field

from models.base import BaseMongoModel, PyObjectId, TenantScopedModel, UTCDatetime, utc_now
from models.organization import PlanTier


class EnquiryType(StrEnum):
    """Supported Contact & Support Center enquiry categories."""

    SALES = "Sales"
    TECHNICAL_SUPPORT = "Technical Support"
    PARTNERSHIP = "Partnership"
    GENERAL = "General"
    BOOK_A_DEMO = "Book a Demo"


class EnquiryStatus(StrEnum):
    """Admin workflow states for customer enquiries."""

    NEW = "New"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"


class EnquiryPriority(StrEnum):
    """Triage priority levels for enquiries."""

    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class KnowledgeDocument(TenantScopedModel):
    """Tenant knowledge-base document or FAQ (`knowledge_documents` collection)."""

    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=200000)
    category: str = Field(default="general", max_length=80)
    source_type: str = Field(default="markdown", max_length=40)
    mime_type: str = Field(default="text/plain", max_length=120)
    file_size_bytes: int = Field(default=0, ge=0)
    tags: list[str] = Field(default_factory=list)
    status: str = Field(default="active", max_length=32)
    is_faq: bool = Field(default=False)
    question: str | None = Field(default=None, max_length=500)
    embedding_model: str | None = Field(default=None, max_length=80)
    chunk_count: int = Field(default=0, ge=0)
    chunks: list[dict[str, Any]] = Field(default_factory=list)


class Notification(TenantScopedModel):
    """In-app notification targeted to an organization user (`notifications` collection)."""

    user_id: PyObjectId
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=1000)
    level: str = Field(default="info", max_length=24)
    is_read: bool = Field(default=False)


class AnalyticsRecord(TenantScopedModel):
    """Time-bucketed tenant telemetry metric (`analytics` collection)."""

    metric_name: str = Field(min_length=1, max_length=120)
    metric_value: float = Field(default=0.0)
    dimensions: dict[str, str] = Field(default_factory=dict)
    period_start: UTCDatetime = Field(default_factory=utc_now)
    period_end: UTCDatetime | None = Field(default=None)


class AuditLog(TenantScopedModel):
    """Immutable tenant security and activity audit event (`audit_logs` collection)."""

    actor_id: PyObjectId | None = Field(default=None)
    action: str = Field(min_length=1, max_length=120)
    resource_type: str = Field(min_length=1, max_length=80)
    resource_id: str | None = Field(default=None, max_length=120)
    details: dict[str, Any] = Field(default_factory=dict)


class Enquiry(BaseMongoModel):
    """Public or workspace-linked inbound enquiry (`enquiries` collection)."""

    organization_id: PyObjectId | None = Field(default=None)
    enquiry_id: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    company: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    company_size: str | None = Field(default=None, max_length=40)
    enquiry_type: str = Field(default=EnquiryType.GENERAL.value, max_length=40)
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=5, max_length=5000)
    preferred_contact_method: str = Field(default="Email", max_length=32)
    privacy_consent: bool = Field(default=True)
    extra_details: dict[str, Any] = Field(default_factory=dict)
    content_hash: str | None = Field(default=None, max_length=128)
    session_key: str | None = Field(default=None, max_length=128)
    email_send_status: str = Field(default="not_configured", max_length=32)
    status: str = Field(default=EnquiryStatus.NEW.value, max_length=32)
    priority: str = Field(default=EnquiryPriority.MEDIUM.value, max_length=32)
    assigned_to: PyObjectId | None = Field(default=None)
    assigned_to_name: str | None = Field(default=None, max_length=120)
    internal_notes: list[dict[str, Any]] = Field(default_factory=list)
    resolved_at: UTCDatetime | None = Field(default=None)
    resolution_time_minutes: float | None = Field(default=None, ge=0.0)
    source: str = Field(default="contact_form", max_length=40)


class Subscription(TenantScopedModel):
    """Organization subscription plan & quota state (`subscriptions` collection)."""

    plan: PlanTier = Field(default=PlanTier.STARTER)
    status: str = Field(default="active", max_length=32)
    billing_cycle: str = Field(default="monthly", max_length=24)
    seat_limit: int = Field(default=5, ge=1)
    monthly_token_quota: int = Field(default=250000, ge=0)
    current_period_start: UTCDatetime = Field(default_factory=utc_now)
    current_period_end: UTCDatetime | None = Field(default=None)


class UsageRecord(TenantScopedModel):
    """Metered workspace consumption record (`usage_records` collection)."""

    metric_name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(default=0.0, ge=0.0)
    unit: str = Field(default="count", max_length=32)
    actor_id: PyObjectId | None = Field(default=None)
    resource_id: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)
    expires_at: UTCDatetime | None = Field(default=None)
