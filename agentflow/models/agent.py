"""Pydantic v2 schemas for AIAgents, AssistantTasks, and AgentExecutions."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import Field

from models.base import PyObjectId, TenantScopedModel, UTCDatetime


class AgentStatus(StrEnum):
    """Operational state for an organization's AI agent."""

    ACTIVE = "active"
    PAUSED = "paused"
    DRAFT = "draft"
    ARCHIVED = "archived"


class ExecutionStatus(StrEnum):
    """Execution lifecycle state for agent, orchestration step, and workflow runs."""

    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"


class AIAgent(TenantScopedModel):
    """Configured AI customer-experience agent (`ai_agents` collection)."""

    agent_key: str = Field(default="custom", max_length=64)
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    role_type: str = Field(default="support", max_length=60)
    system_prompt: str = Field(min_length=1, max_length=8000)
    provider: str = Field(default="openai", max_length=40)
    model_name: str = Field(default="gpt-4o-mini", max_length=80)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    status: AgentStatus = Field(default=AgentStatus.ACTIVE)
    read_only: bool = Field(default=True)
    tools: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    configuration: dict[str, Any] = Field(default_factory=dict)
    task_history: list[dict[str, Any]] = Field(default_factory=list)
    metrics: dict[str, float | int] = Field(
        default_factory=lambda: {
            "total_runs": 0,
            "successful_runs": 0,
            "failed_runs": 0,
            "avg_latency_ms": 0.0,
            "total_tokens": 0,
        }
    )
    error_log: list[dict[str, Any]] = Field(default_factory=list)


class AssistantTask(TenantScopedModel):
    """Queued, executed, or pending-approval task logged by Central Assistant (`assistant_tasks`)."""

    agent_id: PyObjectId | None = Field(default=None)
    conversation_id: PyObjectId | None = Field(default=None)
    requested_by: PyObjectId | None = Field(default=None)
    title: str = Field(min_length=1, max_length=200)
    user_request: str = Field(default="", max_length=4000)
    instructions: str = Field(default="", max_length=4000)
    priority: str = Field(default="medium", max_length=20)
    status: ExecutionStatus = Field(default=ExecutionStatus.QUEUED)
    selected_agents: list[str] = Field(default_factory=list)
    task_plan: dict[str, Any] = Field(default_factory=dict)
    combined_response: str = Field(default="", max_length=20000)
    agent_outputs: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = Field(default=False)
    approval_status: str = Field(default="not_required", max_length=32)
    proposed_action: str | None = Field(default=None, max_length=1000)
    total_tokens: int = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)
    error_message: str | None = Field(default=None, max_length=1000)
    due_at: UTCDatetime | None = Field(default=None)


class AgentExecution(TenantScopedModel):
    """Audit and telemetry record of a single agent or pipeline step (`agent_executions`)."""

    agent_id: PyObjectId
    conversation_id: PyObjectId | None = Field(default=None)
    workflow_execution_id: PyObjectId | None = Field(default=None)
    run_id: str | None = Field(default=None, max_length=64)
    step_id: str | None = Field(default=None, max_length=64)
    step_name: str | None = Field(default=None, max_length=120)
    agent_key: str | None = Field(default=None, max_length=64)
    agent_name: str | None = Field(default=None, max_length=120)
    sequence_order: int = Field(default=0, ge=0)
    depends_on: list[str] = Field(default_factory=list)
    attempts: int = Field(default=1, ge=0)
    status: ExecutionStatus = Field(default=ExecutionStatus.PENDING)
    input_preview: str = Field(default="", max_length=1000)
    output_preview: str = Field(default="", max_length=1000)
    output_data: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = Field(default=0, ge=0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    started_at: UTCDatetime | None = Field(default=None)
    completed_at: UTCDatetime | None = Field(default=None)
    error_message: str | None = Field(default=None, max_length=1000)


Agent = AIAgent
