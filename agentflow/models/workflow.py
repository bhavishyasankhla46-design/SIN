"""Pydantic v2 schemas for multi-step Workflows and WorkflowExecutions."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from models.agent import ExecutionStatus
from models.base import PyObjectId, TenantScopedModel, UTCDatetime


class WorkflowStatus(StrEnum):
    """Lifecycle status of a workflow definition."""

    ACTIVE = "active"
    PAUSED = "paused"
    DRAFT = "draft"


class WorkflowTriggerType(StrEnum):
    """Supported triggers for automated workflows."""

    MANUAL = "manual"
    NEW_ENQUIRY = "new_enquiry"
    NEW_CONVERSATION = "new_conversation"
    WEBHOOK = "webhook"
    MESSAGE_RECEIVED = "message_received"
    NEGATIVE_MESSAGE = "negative_message"
    CONVERSATION_CREATED = "conversation_created"


class WorkflowCondition(BaseModel):
    """Validated rule condition evaluated before or during workflow execution."""

    field: str = Field(min_length=1, max_length=64)
    operator: str = Field(default="equals", max_length=32)
    value: str | list[str]


class WorkflowStep(BaseModel):
    """Single step inside an agent orchestration workflow."""

    step_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    step_type: str = Field(default="agent_call", max_length=50)
    agent_id: PyObjectId | None = Field(default=None)
    assigned_agent_key: str | None = Field(default=None, max_length=64)
    depends_on: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    next_step_id: str | None = Field(default=None, max_length=64)


class Workflow(TenantScopedModel):
    """Tenant-scoped workflow definition (`workflows` collection)."""

    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=600)
    trigger_type: str = Field(default=WorkflowTriggerType.MANUAL.value, max_length=60)
    condition_expression: str | None = Field(default=None, max_length=400)
    conditions: list[WorkflowCondition] = Field(default_factory=list)
    allowed_webhook_domains: list[str] = Field(default_factory=list)
    assigned_user_id: PyObjectId | None = Field(default=None)
    requires_manual_approval: bool = Field(default=False)
    status: WorkflowStatus = Field(default=WorkflowStatus.DRAFT)
    is_active: bool = Field(default=False)
    steps: list[WorkflowStep] = Field(default_factory=list)


class WorkflowExecution(TenantScopedModel):
    """Execution run state for a workflow or orchestration pipeline (`workflow_executions`)."""

    workflow_id: PyObjectId
    triggered_by: PyObjectId | None = Field(default=None)
    conversation_id: PyObjectId | None = Field(default=None)
    run_name: str = Field(default="Workflow Run", max_length=160)
    pipeline_type: str = Field(default="workflow", max_length=64)
    status: ExecutionStatus = Field(default=ExecutionStatus.PENDING)
    current_step_id: str | None = Field(default=None, max_length=64)
    step_results: list[dict[str, Any]] = Field(default_factory=list)
    total_tokens: int = Field(default=0, ge=0)
    max_steps: int = Field(default=20, ge=1)
    max_duration_seconds: float = Field(default=60.0, gt=0.0)
    max_tokens: int = Field(default=20000, ge=1)
    requires_approval: bool = Field(default=False)
    approval_status: str = Field(default="not_required", max_length=32)
    dry_run: bool = Field(default=False)
    pending_reply: str | None = Field(default=None, max_length=10000)
    context_snapshot: dict[str, Any] = Field(default_factory=dict)
    started_at: UTCDatetime | None = Field(default=None)
    completed_at: UTCDatetime | None = Field(default=None)
    error_message: str | None = Field(default=None, max_length=1000)
