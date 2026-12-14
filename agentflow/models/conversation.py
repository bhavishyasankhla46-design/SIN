"""Pydantic v2 schemas for customer Conversations and Messages."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from models.base import PyObjectId, TenantScopedModel, UTCDatetime


class ConversationStatus(StrEnum):
    """Lifecycle states of a customer support conversation."""

    OPEN = "open"
    PENDING = "pending"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class PriorityLevel(StrEnum):
    """Urgency tiers matching UI priority badges."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MessageSender(StrEnum):
    """Originator of a conversation message turn."""

    CUSTOMER = "customer"
    AGENT = "agent"
    HUMAN = "human"
    SYSTEM = "system"


class Conversation(TenantScopedModel):
    """Customer conversation thread (`conversations` collection)."""

    customer_id: PyObjectId
    assigned_agent_id: PyObjectId | None = Field(default=None)
    assigned_user_id: PyObjectId | None = Field(default=None)
    subject: str = Field(min_length=1, max_length=240)
    summary: str = Field(default="", max_length=2000)
    channel: str = Field(default="web", max_length=40)
    team: str = Field(default="Support", max_length=60)
    status: ConversationStatus = Field(default=ConversationStatus.OPEN)
    priority: PriorityLevel = Field(default=PriorityLevel.MEDIUM)
    sentiment: str | None = Field(default=None, max_length=32)
    ai_suggestion: str | None = Field(default=None, max_length=4000)
    satisfaction_score: float | None = Field(default=None, ge=1.0, le=5.0)
    human_takeover: bool = Field(default=False)
    taken_over_by: PyObjectId | None = Field(default=None)
    taken_over_at: UTCDatetime | None = Field(default=None)
    first_response_time_ms: int | None = Field(default=None, ge=0)
    last_response_time_ms: int | None = Field(default=None, ge=0)
    last_message_at: UTCDatetime | None = Field(default=None)


class Message(TenantScopedModel):
    """Individual message turn within a conversation (`messages` collection)."""

    conversation_id: PyObjectId
    sender_type: MessageSender
    sender_id: PyObjectId | None = Field(default=None)
    sender_name: str | None = Field(default=None, max_length=120)
    channel: str = Field(default="simulator", max_length=40)
    content: str = Field(min_length=1, max_length=20000)
    response_time_ms: int | None = Field(default=None, ge=0)
    model_used: str | None = Field(default=None, max_length=100)
    token_usage: dict[str, int] = Field(default_factory=dict)
