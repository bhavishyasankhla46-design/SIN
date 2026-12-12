"""Pydantic v2 schemas for KnowledgeDocuments, Notifications, Analytics, and AuditLogs."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from models.base import PyObjectId, TenantScopedModel, UTCDatetime, utc_now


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
