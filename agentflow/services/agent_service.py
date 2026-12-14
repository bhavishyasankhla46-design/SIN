"""Organization-scoped AI Agent CRUD, templates, tool permissions, test-run & execution history."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pydantic import BaseModel, Field
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.notification_service import emit_org_notification
from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AgentExecutionRepository,
    AIAgentRepository,
    AuditLogRepository,
    DuplicateRecordError,
    WorkflowExecutionRepository,
    coerce_object_id,
)
from models.agent import AgentExecution, AgentStatus, AIAgent, ExecutionStatus
from models.base import utc_now
from models.user import UserRole
from models.workflow import WorkflowExecution
from services.ai_service import AIService, AIServiceResult, get_prompt_version
from services.billing_service import PlanLimitExceededError, enforce_plan_limit

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Registered tool capability with approval-gate classification."""

    key: str
    display_name: str
    description: str
    category: str
    requires_approval: bool = False


AGENT_TOOL_REGISTRY: dict[str, ToolDefinition] = {
    "read_customer_profile": ToolDefinition(
        key="read_customer_profile",
        display_name="Read Customer Profile",
        description="Read org-scoped customer metadata and notes.",
        category="CRM Read",
        requires_approval=False,
    ),
    "search_conversations": ToolDefinition(
        key="search_conversations",
        display_name="Search Conversations",
        description="Search recent threads and message history in the organization.",
        category="Inbox Read",
        requires_approval=False,
    ),
    "search_knowledge_base": ToolDefinition(
        key="search_knowledge_base",
        display_name="Search Knowledge Base",
        description="Retrieve relevant PDF/TXT and FAQ citations from the knowledge base.",
        category="Knowledge Read",
        requires_approval=False,
    ),
    "get_org_analytics_summary": ToolDefinition(
        key="get_org_analytics_summary",
        display_name="Read Org Analytics Summary",
        description="Read aggregate conversation, latency, and automation counts.",
        category="Analytics Read",
        requires_approval=False,
    ),
    "draft_customer_reply": ToolDefinition(
        key="draft_customer_reply",
        display_name="Draft Customer Reply",
        description="Prepare suggested responses for human review.",
        category="Inbox Draft",
        requires_approval=False,
    ),
    "send_external_reply": ToolDefinition(
        key="send_external_reply",
        display_name="Send Outbound Reply",
        description="Deliver customer-facing communications (sensitive action).",
        category="External Action",
        requires_approval=True,
    ),
    "update_crm_record": ToolDefinition(
        key="update_crm_record",
        display_name="Update CRM Record",
        description="Modify customer fields, tags, or lifecycle status (sensitive action).",
        category="CRM Write",
        requires_approval=True,
    ),
    "trigger_workflow_action": ToolDefinition(
        key="trigger_workflow_action",
        display_name="Trigger Workflow Action",
        description="Launch downstream automation sequences or escalations (sensitive action).",
        category="Automation Write",
        requires_approval=True,
    ),
}

# Built-in read-only aliases from ai/agents.py
_LEGACY_SAFE_TOOLS: frozenset[str] = frozenset(
    {
        "get_customer_profile",
        "list_recent_conversations",
        "get_analytics_summary",
        "search_knowledge_docs",
    }
)


@dataclass(frozen=True, slots=True)
class AgentTemplateSpec:
    """Starter template for quickly creating common enterprise AI agents."""

    key: str
    name: str
    role_type: str
    description: str
    prompt_key: str
    default_tools: tuple[str, ...]


AGENT_TEMPLATES: dict[str, AgentTemplateSpec] = {
    "Customer Support": AgentTemplateSpec(
        key="customer_support",
        name="Customer Support Specialist",
        role_type="Customer Support",
        description="Resolves support inquiries using knowledge citations and drafts human-reviewed replies.",
        prompt_key="customer_support",
        default_tools=("read_customer_profile", "search_conversations", "search_knowledge_base", "draft_customer_reply"),
    ),
    "Sales": AgentTemplateSpec(
        key="sales",
        name="Sales Expansion Advisor",
        role_type="Sales",
        description="Handles plan questions, expansion fit, and consultative follow-up drafts.",
        prompt_key="sales",
        default_tools=("read_customer_profile", "search_knowledge_base", "draft_customer_reply"),
    ),
    "Lead Qualification": AgentTemplateSpec(
        key="lead_qualification",
        name="Lead Qualification Analyst",
        role_type="Lead Qualification",
        description="Scores inbound prospects across size, urgency, and fit; flags CRM updates for approval.",
        prompt_key="lead_qualification",
        default_tools=("read_customer_profile", "search_conversations", "update_crm_record"),
    ),
    "Research": AgentTemplateSpec(
        key="research",
        name="Knowledge & Research Analyst",
        role_type="Research",
        description="Synthesizes documentation, conversation trends, and analytics honestly.",
        prompt_key="research",
        default_tools=("search_knowledge_base", "search_conversations", "get_org_analytics_summary"),
    ),
    "Workflow Automation": AgentTemplateSpec(
        key="workflow_automation",
        name="Workflow Automation Coordinator",
        role_type="Workflow Automation",
        description="Coordinates escalation routing and automation sequences with approval gates.",
        prompt_key="workflow_automation",
        default_tools=("search_conversations", "get_org_analytics_summary", "trigger_workflow_action"),
    ),
}


@dataclass(frozen=True, slots=True)
class ToolPermissionResult:
    """Outcome of checking a tool invocation against an agent's whitelist."""

    allowed: bool
    tool_key: str
    requires_approval: bool
    reason: str = ""


@dataclass(frozen=True, slots=True)
class AgentCRUDResult:
    """Structured result for agent create, update, status toggle, or delete."""

    ok: bool
    message: str
    agent: AIAgent | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class AgentTestRunResult:
    """Result of executing an interactive Test Run against an AI agent."""

    ok: bool
    status: str
    output: str
    ai_result: AIServiceResult | None = None
    execution: AgentExecution | None = None
    approval_required_tools: tuple[str, ...] = ()
    error: str | None = None


def check_agent_tool_permission(agent: AIAgent, tool_key: str) -> ToolPermissionResult:
    """Enforce that `agent` may only execute whitelisted tools and flag approval requirements."""
    cleaned_tool = tool_key.strip()
    permitted = set(agent.allowed_tools or agent.tools)
    if cleaned_tool not in permitted:
        raise PermissionDeniedError(
            f"Agent '{agent.name}' is not permitted to use tool '{cleaned_tool}'."
        )
    spec = AGENT_TOOL_REGISTRY.get(cleaned_tool)
    if spec is None and cleaned_tool not in _LEGACY_SAFE_TOOLS:
        raise PermissionDeniedError(f"Tool '{cleaned_tool}' is not registered in the tool registry.")
    requires_approval = spec.requires_approval if spec is not None else False
    return ToolPermissionResult(
        allowed=True,
        tool_key=cleaned_tool,
        requires_approval=requires_approval,
        reason="requires approval" if requires_approval else "read-only / draft permitted",
    )


def _slug_key(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return (slug or "custom_agent")[:60]


def _validate_tools(tools: list[str] | tuple[str, ...] | None) -> list[str]:
    if not tools:
        return []
    validated: list[str] = []
    for raw in tools:
        key = str(raw).strip()
        if not key:
            continue
        if key not in AGENT_TOOL_REGISTRY and key not in _LEGACY_SAFE_TOOLS:
            raise ValueError(f"Unknown tool '{key}' is not in AGENT_TOOL_REGISTRY.")
        if key not in validated:
            validated.append(key)
    return validated


def _audit_agent(
    db: Database,
    *,
    organization_id: ObjectId,
    actor_id: ObjectId | None,
    action: str,
    agent_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    try:
        AuditLogRepository(db[col.AUDIT_LOGS]).create(
            organization_id,
            {
                "actor_id": actor_id,
                "action": action,
                "resource_type": "ai_agent",
                "resource_id": agent_id,
                "details": details or {},
            },
        )
    except Exception as exc:
        logger.warning("Failed to audit agent action %s: %s", action, exc)


def list_agents(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    include_demo: bool = True,
    db: Database | None = None,
) -> list[AIAgent]:
    """List AI agents strictly scoped to `organization_id`."""
    require_permission(actor_role, "agents:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    filters: dict[str, Any] = {} if include_demo else {"is_demo": {"$ne": True}}
    return AIAgentRepository(target_db[col.AI_AGENTS]).find_many(
        org_oid,
        filters=filters,
        sort=[("created_at", DESCENDING)],
        limit=200,
    )


def create_agent(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    name: str,
    role_type: str = "Customer Support",
    description: str = "",
    system_prompt: str,
    model_name: str = "gpt-4o-mini",
    temperature: float = 0.2,
    allowed_tools: list[str] | tuple[str, ...] | None = None,
    status: AgentStatus | str = AgentStatus.ACTIVE,
    is_demo: bool = False,
    db: Database | None = None,
) -> AgentCRUDResult:
    """Create a custom or template-derived AI agent strictly inside `organization_id`."""
    try:
        require_permission(actor_role, "agents:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        cleaned_tools = _validate_tools(allowed_tools)
        status_enum = status if isinstance(status, AgentStatus) else AgentStatus(str(status).strip().lower())
        requires_approval_tools = [
            t for t in cleaned_tools if t in AGENT_TOOL_REGISTRY and AGENT_TOOL_REGISTRY[t].requires_approval
        ]

        target_db = db if db is not None else get_database()
        enforce_plan_limit(target_db, organization_id=org_oid, limit_type="agents")
        repo = AIAgentRepository(target_db[col.AI_AGENTS])
        agent = repo.create(
            org_oid,
            AIAgent(
                organization_id=org_oid,
                agent_key=_slug_key(name),
                name=name.strip(),
                role_type=role_type.strip() or "Customer Support",
                description=description.strip(),
                system_prompt=system_prompt.strip(),
                model_name=model_name.strip() or "gpt-4o-mini",
                temperature=max(0.0, min(2.0, float(temperature))),
                status=status_enum,
                read_only=len(requires_approval_tools) == 0,
                tools=cleaned_tools,
                allowed_tools=cleaned_tools,
                configuration={
                    "approval_required_tools": requires_approval_tools,
                    "prompt_version": "v1.0",
                },
                is_demo=is_demo,
            ),
        )
        _audit_agent(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="ai_agent.created",
            agent_id=str(agent.id),
            details={"name": agent.name, "role_type": agent.role_type, "tools": cleaned_tools},
        )
        return AgentCRUDResult(ok=True, message=f"Created AI agent '{agent.name}'.", agent=agent)
    except PlanLimitExceededError as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error="plan_limit_exceeded")
    except PermissionDeniedError as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error="permission_denied")
    except DuplicateRecordError:
        return AgentCRUDResult(ok=False, message=f"An agent named '{name}' already exists in your organization.", error="duplicate_name")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error=str(exc))


def create_agent_from_template(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    template_name: str,
    custom_name: str | None = None,
    model_name: str = "gpt-4o-mini",
    db: Database | None = None,
) -> AgentCRUDResult:
    """Create an organization agent preconfigured from one of the 5 standard templates."""
    tmpl = AGENT_TEMPLATES.get(template_name)
    if tmpl is None:
        return AgentCRUDResult(ok=False, message=f"Unknown agent template: {template_name!r}", error="unknown_template")
    prompt_spec = get_prompt_version(tmpl.prompt_key)
    sys_prompt = prompt_spec.system_prompt if prompt_spec else f"You are {tmpl.name}."
    return create_agent(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        name=(custom_name or tmpl.name).strip(),
        role_type=tmpl.role_type,
        description=tmpl.description,
        system_prompt=sys_prompt,
        model_name=model_name,
        allowed_tools=list(tmpl.default_tools),
        status=AgentStatus.ACTIVE,
        db=db,
    )


def update_agent(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    agent_id: str | ObjectId,
    name: str | None = None,
    role_type: str | None = None,
    description: str | None = None,
    system_prompt: str | None = None,
    model_name: str | None = None,
    temperature: float | None = None,
    allowed_tools: list[str] | tuple[str, ...] | None = None,
    status: AgentStatus | str | None = None,
    db: Database | None = None,
) -> AgentCRUDResult:
    """Update an organization-scoped AI agent with validation and audit logging."""
    try:
        require_permission(actor_role, "agents:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        agent_oid = coerce_object_id(agent_id, "agent_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()
        enforce_plan_limit(target_db, organization_id=org_oid, limit_type="agents")
        repo = AIAgentRepository(target_db[col.AI_AGENTS])

        updates: dict[str, Any] = {}
        if name is not None and name.strip():
            updates["name"] = name.strip()
        if role_type is not None and role_type.strip():
            updates["role_type"] = role_type.strip()
        if description is not None:
            updates["description"] = description.strip()
        if system_prompt is not None and system_prompt.strip():
            updates["system_prompt"] = system_prompt.strip()
        if model_name is not None and model_name.strip():
            updates["model_name"] = model_name.strip()
        if temperature is not None:
            updates["temperature"] = max(0.0, min(2.0, float(temperature)))
        if allowed_tools is not None:
            cleaned = _validate_tools(allowed_tools)
            req_app = [t for t in cleaned if t in AGENT_TOOL_REGISTRY and AGENT_TOOL_REGISTRY[t].requires_approval]
            updates["tools"] = cleaned
            updates["allowed_tools"] = cleaned
            updates["read_only"] = len(req_app) == 0
        if status is not None:
            status_enum = status if isinstance(status, AgentStatus) else AgentStatus(str(status).strip().lower())
            updates["status"] = status_enum.value

        updated = repo.update_by_id(org_oid, agent_oid, updates)
        if updated is None:
            return AgentCRUDResult(ok=False, message="Agent not found in your organization.", error="not_found")
        _audit_agent(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="ai_agent.updated",
            agent_id=str(agent_oid),
            details={"fields": sorted(updates.keys())},
        )
        return AgentCRUDResult(ok=True, message=f"Updated agent '{updated.name}'.", agent=updated)
    except PermissionDeniedError as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error=str(exc))


def set_agent_active(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    agent_id: str | ObjectId,
    active: bool,
    db: Database | None = None,
) -> AgentCRUDResult:
    """Activate or deactivate an organization AI agent."""
    target_status = AgentStatus.ACTIVE if active else AgentStatus.PAUSED
    return update_agent(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        agent_id=agent_id,
        status=target_status,
        db=db,
    )


def delete_agent(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    agent_id: str | ObjectId,
    db: Database | None = None,
) -> AgentCRUDResult:
    """Delete an organization-scoped AI agent and record an audit event."""
    try:
        require_permission(actor_role, "agents:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        agent_oid = coerce_object_id(agent_id, "agent_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()
        enforce_plan_limit(target_db, organization_id=org_oid, limit_type="agents")
        repo = AIAgentRepository(target_db[col.AI_AGENTS])
        existing = repo.find_by_id(org_oid, agent_oid)
        if existing is None:
            return AgentCRUDResult(ok=False, message="Agent not found in your organization.", error="not_found")
        deleted = repo.delete_by_id(org_oid, agent_oid)
        if not deleted:
            return AgentCRUDResult(ok=False, message="Failed to delete agent.", error="delete_failed")
        _audit_agent(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="ai_agent.deleted",
            agent_id=str(agent_oid),
            details={"name": existing.name},
        )
        return AgentCRUDResult(ok=True, message=f"Deleted agent '{existing.name}'.", agent=existing)
    except PermissionDeniedError as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return AgentCRUDResult(ok=False, message=str(exc), error=str(exc))


def list_agent_executions(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    agent_id: str | ObjectId,
    limit: int = 20,
    db: Database | None = None,
) -> list[AgentExecution]:
    """Return execution logs for a specific organization-scoped agent."""
    require_permission(actor_role, "agents:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    agent_oid = coerce_object_id(agent_id, "agent_id")
    target_db = db if db is not None else get_database()
    return AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"agent_id": agent_oid},
        sort=[("created_at", DESCENDING)],
        limit=max(1, min(limit, 200)),
    )


def run_agent_test(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    agent_id: str | ObjectId,
    user_input: str,
    requested_tools: list[str] | tuple[str, ...] | None = None,
    ai_service: AIService | None = None,
    demo_mode: bool | None = None,
    db: Database | None = None,
) -> AgentTestRunResult:
    """Execute an interactive test prompt against an org-scoped agent, logging tokens & history."""
    try:
        require_permission(actor_role, "agents:read")
        org_oid = coerce_object_id(organization_id, "organization_id")
        agent_oid = coerce_object_id(agent_id, "agent_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        cleaned_input = (user_input or "").strip()
        if not cleaned_input:
            return AgentTestRunResult(ok=False, status="invalid_input", output="", error="Test prompt cannot be empty.")

        target_db = db if db is not None else get_database()
        agent_repo = AIAgentRepository(target_db[col.AI_AGENTS])
        agent = agent_repo.find_by_id(org_oid, agent_oid)
        if agent is None:
            return AgentTestRunResult(ok=False, status="not_found", output="", error="Agent not found in your organization.")
        if agent.status != AgentStatus.ACTIVE:
            return AgentTestRunResult(
                ok=False,
                status="inactive",
                output="",
                error=f"Agent '{agent.name}' is currently '{agent.status.value}'. Activate it before running tests.",
            )

        approval_tools: list[str] = []
        for tool_key in requested_tools or ():
            perm = check_agent_tool_permission(agent, tool_key)
            if perm.requires_approval:
                approval_tools.append(perm.tool_key)

        svc = ai_service or AIService()
        started = time.perf_counter()
        ai_res = svc.generate_response(
            user_prompt=cleaned_input,
            system_prompt=agent.system_prompt,
            model=agent.model_name,
            temperature=agent.temperature,
            organization_id=org_oid,
            actor_id=actor_oid,
            resource_id=str(agent_oid),
            demo_mode=demo_mode,
            db=target_db,
        )
        latency_ms = ai_res.latency_ms or max(1, int((time.perf_counter() - started) * 1000))

        exec_status = (
            ExecutionStatus.SUCCEEDED
            if ai_res.ok
            else ExecutionStatus.TIMED_OUT
            if ai_res.status == "timeout"
            else ExecutionStatus.FAILED
        )
        exec_repo = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS])
        exec_doc = exec_repo.create(
            org_oid,
            AgentExecution(
                organization_id=org_oid,
                agent_id=agent_oid,
                agent_key=agent.agent_key,
                agent_name=agent.name,
                step_name="Test Run",
                status=exec_status,
                input_preview=cleaned_input[:300],
                output_preview=(ai_res.content if ai_res.ok else (ai_res.error or ""))[:300],
                latency_ms=latency_ms,
                prompt_tokens=ai_res.usage.prompt_tokens,
                completion_tokens=ai_res.usage.completion_tokens,
                error_message=ai_res.error,
                started_at=utc_now(),
                completed_at=utc_now(),
                is_demo=ai_res.is_demo,
            ),
        )

        # Update agent metrics & history summary
        metrics = dict(agent.metrics or {})
        prev_total = int(metrics.get("total_runs", 0))
        prev_ok = int(metrics.get("successful_runs", 0))
        prev_fail = int(metrics.get("failed_runs", 0))
        prev_avg = float(metrics.get("avg_latency_ms", 0.0))
        new_total = prev_total + 1
        metrics["total_runs"] = new_total
        metrics["successful_runs"] = prev_ok + (1 if ai_res.ok else 0)
        metrics["failed_runs"] = prev_fail + (0 if ai_res.ok else 1)
        metrics["avg_latency_ms"] = round(((prev_avg * prev_total) + latency_ms) / new_total, 1)
        metrics["total_tokens"] = int(metrics.get("total_tokens", 0)) + ai_res.usage.total_tokens

        history = list(agent.task_history or [])
        history.insert(
            0,
            {
                "timestamp": utc_now().strftime("%Y-%m-%d %H:%M UTC"),
                "status": exec_status.value,
                "latency_ms": latency_ms,
                "tokens": ai_res.usage.total_tokens,
                "summary": cleaned_input[:90],
            },
        )
        updates: dict[str, Any] = {
            "metrics": metrics,
            "task_history": history[:30],
        }
        if not ai_res.ok and ai_res.error:
            err_log = list(agent.error_log or [])
            err_log.insert(
                0,
                {
                    "timestamp": utc_now().strftime("%Y-%m-%d %H:%M UTC"),
                    "error": ai_res.error[:300],
                },
            )
            updates["error_log"] = err_log[:20]

        agent_repo.update_by_id(org_oid, agent_oid, updates)
        return AgentTestRunResult(
            ok=ai_res.ok,
            status=ai_res.status,
            output=ai_res.content,
            ai_result=ai_res,
            execution=exec_doc,
            approval_required_tools=tuple(approval_tools),
            error=ai_res.error,
        )
    except PermissionDeniedError as exc:
        return AgentTestRunResult(ok=False, status="permission_denied", output="", error=str(exc))
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return AgentTestRunResult(ok=False, status="error", output="", error=str(exc))


# ==============================================================================
# Synchronous Multi-Agent Sequence Orchestrator (Pause / Resume / Retry / Handoff)
# ==============================================================================

SEQUENCE_ORCHESTRATOR_WORKFLOW_ID = ObjectId("000000000000000000000002")
VALID_FAILURE_POLICIES: frozenset[str] = frozenset({"stop", "skip", "escalate"})


class AgentSequenceStep(BaseModel):
    """Single step inside an ordered multi-agent orchestration sequence."""

    step_id: str = Field(min_length=1, max_length=64)
    agent_id: str = Field(min_length=1, max_length=64)
    task_instruction: str = Field(min_length=1, max_length=4000)
    timeout_seconds: float = Field(default=20.0, gt=0.0, le=120.0)
    max_retries: int = Field(default=1, ge=0, le=5)
    backoff_seconds: float = Field(default=0.1, ge=0.0, le=10.0)
    failure_policy: str = Field(default="stop", max_length=24)
    requires_approval: bool = Field(default=False)


@dataclass(frozen=True, slots=True)
class OrchestratorRunResult:
    """Result returned by starting, resuming, or approving a multi-agent sequence run."""

    ok: bool
    message: str
    run: WorkflowExecution | None = None
    executions: list[AgentExecution] = None  # type: ignore[assignment]
    error: str | None = None


def _sync_step_execution_doc(
    db: Database,
    *,
    org_oid: ObjectId,
    run_id: ObjectId,
    conv_oid: ObjectId | None,
    step_index: int,
    step: AgentSequenceStep,
    agent: AIAgent,
    status: ExecutionStatus,
    attempts: int,
    input_preview: str,
    output_preview: str,
    output_data: dict[str, Any],
    latency_ms: int,
    prompt_tokens: int,
    completion_tokens: int,
    error_message: str | None,
    is_demo: bool,
) -> AgentExecution:
    repo = AgentExecutionRepository(db[col.AGENT_EXECUTIONS])
    agent_oid = agent.id if agent.id is not None else ObjectId()
    existing = repo.find_one(org_oid, {"workflow_execution_id": run_id, "step_id": step.step_id})
    now = utc_now()
    fields: dict[str, Any] = {
        "agent_id": agent_oid,
        "agent_key": agent.agent_key,
        "agent_name": agent.name,
        "step_name": step.task_instruction[:110],
        "status": status.value,
        "attempts": attempts,
        "input_preview": input_preview[:950],
        "output_preview": output_preview[:950],
        "output_data": output_data,
        "latency_ms": latency_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "error_message": error_message[:950] if error_message else None,
        "completed_at": now if status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT, ExecutionStatus.CANCELLED} else None,
    }
    if existing is not None and existing.id is not None:
        updated = repo.update_by_id(org_oid, existing.id, fields)
        return updated or existing

    depends_on = [f"step_{step_index}"] if step_index > 0 else []
    return repo.create(
        org_oid,
        AgentExecution(
            organization_id=org_oid,
            agent_id=agent_oid,
            conversation_id=conv_oid,
            workflow_execution_id=run_id,
            run_id=str(run_id),
            step_id=step.step_id,
            step_name=step.task_instruction[:110],
            agent_key=agent.agent_key,
            agent_name=agent.name,
            sequence_order=step_index + 1,
            depends_on=depends_on,
            attempts=attempts,
            status=status,
            input_preview=input_preview[:950],
            output_preview=output_preview[:950],
            output_data=output_data,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            started_at=now,
            completed_at=fields["completed_at"],
            error_message=error_message[:950] if error_message else None,
            is_demo=is_demo,
        ),
    )


def _execute_sequence_from_index(
    *,
    db: Database,
    org_oid: ObjectId,
    actor_oid: ObjectId | None,
    run_id: ObjectId,
    conv_oid: ObjectId | None,
    steps: list[AgentSequenceStep],
    start_index: int,
    initial_input: str,
    prior_outputs: list[dict[str, Any]],
    approved_step_ids: set[str],
    ai_service: AIService,
    demo_mode: bool | None,
) -> OrchestratorRunResult:
    wf_repo = WorkflowExecutionRepository(db[col.WORKFLOW_EXECUTIONS])
    agent_repo = AIAgentRepository(db[col.AI_AGENTS])
    exec_repo = AgentExecutionRepository(db[col.AGENT_EXECUTIONS])

    existing_run = wf_repo.find_by_id(org_oid, run_id)
    total_tokens = existing_run.total_tokens if existing_run else 0
    step_summaries: list[dict[str, Any]] = list(existing_run.step_results) if existing_run else []
    had_skipped_failure = False

    def _upsert_step_summary(entry: dict[str, Any]) -> None:
        for i, cur in enumerate(step_summaries):
            if cur.get("step_id") == entry["step_id"]:
                step_summaries[i] = entry
                return
        step_summaries.append(entry)

    for idx in range(start_index, len(steps)):
        step = steps[idx]
        policy = step.failure_policy.strip().lower()
        if policy not in VALID_FAILURE_POLICIES:
            policy = "stop"

        agent_oid = coerce_object_id(step.agent_id, "agent_id")
        agent = agent_repo.find_by_id(org_oid, agent_oid)
        if agent is None:
            err = f"Assigned agent '{step.agent_id}' not found in organization."
            updated_run = wf_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "status": ExecutionStatus.FAILED.value,
                    "current_step_id": step.step_id,
                    "error_message": err,
                    "completed_at": utc_now(),
                    "context_snapshot": {
                        "steps": [s.model_dump() for s in steps],
                        "initial_input": initial_input,
                        "prior_outputs": prior_outputs,
                        "resume_index": idx,
                        "approved_step_ids": sorted(approved_step_ids),
                    },
                },
            )
            execs = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_id}, sort=[("sequence_order", ASCENDING)], limit=100)
            return OrchestratorRunResult(ok=False, message=err, run=updated_run, executions=execs, error=err)

        # Build explicit handoff context passed from previous agent(s)
        prev_hop_agent = prior_outputs[-1]["agent_name"] if prior_outputs else "User Intake"
        handoff_context = initial_input
        if prior_outputs:
            joined = "\n".join(
                f"[{p['step_id']} / {p['agent_name']}]: {p['output']}"
                for p in prior_outputs
            )
            handoff_context = f"Initial Request:\n{initial_input}\n\nPrevious Agent Handoffs:\n{joined}"

        # Detect sensitive tools requiring approval
        agent_tools = agent.allowed_tools or agent.tools
        sensitive_tools = [
            t for t in agent_tools if t in AGENT_TOOL_REGISTRY and AGENT_TOOL_REGISTRY[t].requires_approval
        ]
        needs_approval = bool(step.requires_approval or sensitive_tools) and (step.step_id not in approved_step_ids)

        if needs_approval:
            _sync_step_execution_doc(
                db,
                org_oid=org_oid,
                run_id=run_id,
                conv_oid=conv_oid,
                step_index=idx,
                step=step,
                agent=agent,
                status=ExecutionStatus.AWAITING_APPROVAL,
                attempts=0,
                input_preview=f"Handoff from {prev_hop_agent}: {handoff_context[:400]}",
                output_preview="Paused at human approval gate.",
                output_data={"handoff_from": prev_hop_agent, "handoff_to": agent.name, "sensitive_tools": sensitive_tools},
                latency_ms=0,
                prompt_tokens=0,
                completion_tokens=0,
                error_message=None,
                is_demo=bool(demo_mode),
            )
            _upsert_step_summary(
                {
                    "step_id": step.step_id,
                    "agent_name": agent.name,
                    "handoff_from": prev_hop_agent,
                    "status": ExecutionStatus.AWAITING_APPROVAL.value,
                    "latency_ms": 0,
                    "tokens": 0,
                    "error": None,
                }
            )
            updated_run = wf_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "status": ExecutionStatus.AWAITING_APPROVAL.value,
                    "current_step_id": step.step_id,
                    "requires_approval": True,
                    "approval_status": "pending_approval",
                    "total_tokens": total_tokens,
                    "step_results": step_summaries,
                    "context_snapshot": {
                        "steps": [s.model_dump() for s in steps],
                        "initial_input": initial_input,
                        "prior_outputs": prior_outputs,
                        "resume_index": idx,
                        "approved_step_ids": sorted(approved_step_ids),
                    },
                },
            )
            emit_org_notification(
                db,
                organization_id=org_oid,
                title=f"Approval required: {agent.name} ({step.step_id})",
                body=f"Multi-agent orchestrator run '{run_id}' requires approval before running '{step.task_instruction[:100]}'.",
                level="warning",
                preferred_user_id=actor_oid,
            )
            execs = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_id}, sort=[("sequence_order", ASCENDING)], limit=100)
            return OrchestratorRunResult(
                ok=True,
                message=f"Paused at approval gate for '{agent.name}' ({step.step_id}).",
                run=updated_run,
                executions=execs,
            )

        # Execute step synchronously with configured retries + backoff + per-step timeout
        composed_prompt = f"Step Task: {step.task_instruction}\n\nContext:\n{handoff_context}"
        attempts_used = 0
        last_res: AIServiceResult | None = None
        for attempt in range(1, step.max_retries + 2):
            attempts_used = attempt
            if agent.status != AgentStatus.ACTIVE:
                last_res = AIServiceResult(
                    ok=False,
                    status="error",
                    error=f"Agent '{agent.name}' is '{agent.status.value}' and cannot execute.",
                )
                break
            last_res = ai_service.generate_response(
                user_prompt=composed_prompt,
                system_prompt=agent.system_prompt,
                model=agent.model_name,
                temperature=agent.temperature,
                timeout_seconds=step.timeout_seconds,
                organization_id=org_oid,
                actor_id=actor_oid,
                resource_id=f"{run_id}:{step.step_id}",
                demo_mode=demo_mode,
                db=db,
            )
            if last_res.ok:
                break
            if attempt <= step.max_retries and step.backoff_seconds > 0:
                time.sleep(step.backoff_seconds * (2 ** (attempt - 1)))

        assert last_res is not None
        step_tokens = last_res.usage.total_tokens
        total_tokens += step_tokens

        if last_res.ok:
            _sync_step_execution_doc(
                db,
                org_oid=org_oid,
                run_id=run_id,
                conv_oid=conv_oid,
                step_index=idx,
                step=step,
                agent=agent,
                status=ExecutionStatus.SUCCEEDED,
                attempts=attempts_used,
                input_preview=f"Handoff from {prev_hop_agent}: {handoff_context[:400]}",
                output_preview=last_res.content[:400],
                output_data={
                    "handoff_from": prev_hop_agent,
                    "handoff_to": agent.name,
                    "output": last_res.content,
                    "tokens": step_tokens,
                },
                latency_ms=last_res.latency_ms,
                prompt_tokens=last_res.usage.prompt_tokens,
                completion_tokens=last_res.usage.completion_tokens,
                error_message=None,
                is_demo=last_res.is_demo,
            )
            prior_outputs.append(
                {
                    "step_id": step.step_id,
                    "agent_id": str(agent.id),
                    "agent_name": agent.name,
                    "handoff_from": prev_hop_agent,
                    "output": last_res.content,
                }
            )
            _upsert_step_summary(
                {
                    "step_id": step.step_id,
                    "agent_name": agent.name,
                    "handoff_from": prev_hop_agent,
                    "status": ExecutionStatus.SUCCEEDED.value,
                    "attempts": attempts_used,
                    "latency_ms": last_res.latency_ms,
                    "tokens": step_tokens,
                    "error": None,
                }
            )
            # Persist intermediate checkpoint synchronously after every step
            wf_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "current_step_id": step.step_id,
                    "total_tokens": total_tokens,
                    "step_results": step_summaries,
                    "context_snapshot": {
                        "steps": [s.model_dump() for s in steps],
                        "initial_input": initial_input,
                        "prior_outputs": prior_outputs,
                        "resume_index": idx + 1,
                        "approved_step_ids": sorted(approved_step_ids),
                    },
                },
            )
            continue

        # Step failed after retries — apply failure policy
        fail_status = ExecutionStatus.TIMED_OUT if last_res.status == "timeout" else ExecutionStatus.FAILED
        err_text = last_res.error or f"Step '{step.step_id}' failed."
        _sync_step_execution_doc(
            db,
            org_oid=org_oid,
            run_id=run_id,
            conv_oid=conv_oid,
            step_index=idx,
            step=step,
            agent=agent,
            status=fail_status,
            attempts=attempts_used,
            input_preview=f"Handoff from {prev_hop_agent}: {handoff_context[:400]}",
            output_preview="",
            output_data={
                "handoff_from": prev_hop_agent,
                "handoff_to": agent.name,
                "failure_policy": policy,
            },
            latency_ms=last_res.latency_ms,
            prompt_tokens=last_res.usage.prompt_tokens,
            completion_tokens=last_res.usage.completion_tokens,
            error_message=err_text,
            is_demo=bool(demo_mode),
        )
        _upsert_step_summary(
            {
                "step_id": step.step_id,
                "agent_name": agent.name,
                "handoff_from": prev_hop_agent,
                "status": fail_status.value,
                "attempts": attempts_used,
                "latency_ms": last_res.latency_ms,
                "tokens": step_tokens,
                "error": f"[{policy}] {err_text}",
            }
        )

        if policy == "skip":
            had_skipped_failure = True
            prior_outputs.append(
                {
                    "step_id": step.step_id,
                    "agent_id": str(agent.id),
                    "agent_name": agent.name,
                    "handoff_from": prev_hop_agent,
                    "output": f"[SKIPPED AFTER ERROR: {err_text}]",
                }
            )
            wf_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "current_step_id": step.step_id,
                    "total_tokens": total_tokens,
                    "step_results": step_summaries,
                    "context_snapshot": {
                        "steps": [s.model_dump() for s in steps],
                        "initial_input": initial_input,
                        "prior_outputs": prior_outputs,
                        "resume_index": idx + 1,
                        "approved_step_ids": sorted(approved_step_ids),
                    },
                },
            )
            continue

        if policy == "escalate":
            updated_run = wf_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "status": ExecutionStatus.AWAITING_APPROVAL.value,
                    "current_step_id": step.step_id,
                    "requires_approval": True,
                    "approval_status": "escalated_to_human",
                    "error_message": f"Escalated after failure at '{step.step_id}': {err_text}",
                    "total_tokens": total_tokens,
                    "step_results": step_summaries,
                    "context_snapshot": {
                        "steps": [s.model_dump() for s in steps],
                        "initial_input": initial_input,
                        "prior_outputs": prior_outputs,
                        "resume_index": idx,
                        "approved_step_ids": sorted(approved_step_ids),
                    },
                },
            )
            emit_org_notification(
                db,
                organization_id=org_oid,
                title=f"Escalation: {agent.name} failed ({step.step_id})",
                body=f"Failure policy 'escalate' triggered on run '{run_id}': {err_text[:250]}",
                level="error",
                preferred_user_id=actor_oid,
            )
            _audit_agent(
                db,
                organization_id=org_oid,
                actor_id=actor_oid,
                action="orchestrator.escalated_to_human",
                agent_id=str(run_id),
                details={"step_id": step.step_id, "error": err_text},
            )
            execs = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_id}, sort=[("sequence_order", ASCENDING)], limit=100)
            return OrchestratorRunResult(
                ok=False,
                message=f"Step '{step.step_id}' failed after retries and escalated to a human.",
                run=updated_run,
                executions=execs,
                error=err_text,
            )

        # policy == "stop"
        updated_run = wf_repo.update_by_id(
            org_oid,
            run_id,
            {
                "status": fail_status.value,
                "current_step_id": step.step_id,
                "error_message": err_text,
                "total_tokens": total_tokens,
                "step_results": step_summaries,
                "completed_at": utc_now(),
                "context_snapshot": {
                    "steps": [s.model_dump() for s in steps],
                    "initial_input": initial_input,
                    "prior_outputs": prior_outputs,
                    "resume_index": idx,
                    "approved_step_ids": sorted(approved_step_ids),
                },
            },
        )
        execs = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_id}, sort=[("sequence_order", ASCENDING)], limit=100)
        return OrchestratorRunResult(
            ok=False,
            message=f"Run stopped at '{step.step_id}' ({err_text}). You can manually retry/resume.",
            run=updated_run,
            executions=execs,
            error=err_text,
        )

    final_run = wf_repo.update_by_id(
        org_oid,
        run_id,
        {
            "status": ExecutionStatus.SUCCEEDED.value,
            "current_step_id": None,
            "total_tokens": total_tokens,
            "step_results": step_summaries,
            "completed_at": utc_now(),
            "error_message": "Completed with skipped step failure(s)." if had_skipped_failure else None,
            "context_snapshot": {
                "steps": [s.model_dump() for s in steps],
                "initial_input": initial_input,
                "prior_outputs": prior_outputs,
                "resume_index": len(steps),
                "approved_step_ids": sorted(approved_step_ids),
            },
        },
    )
    execs = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_id}, sort=[("sequence_order", ASCENDING)], limit=100)
    return OrchestratorRunResult(
        ok=True,
        message=(
            "Orchestrator completed (with skipped step failure)."
            if had_skipped_failure
            else f"Orchestrator completed all {len(steps)} step(s) successfully."
        ),
        run=final_run,
        executions=execs,
    )


def run_agent_orchestrator(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    run_name: str,
    ordered_steps: list[AgentSequenceStep],
    initial_input: str,
    conversation_id: str | ObjectId | None = None,
    ai_service: AIService | None = None,
    demo_mode: bool | None = None,
    db: Database | None = None,
) -> OrchestratorRunResult:
    """Create and synchronously execute a multi-agent sequence step-by-step with persistence."""
    try:
        require_permission(actor_role, "workflows:read")
        if not ordered_steps:
            return OrchestratorRunResult(ok=False, message="At least one agent step is required.", error="empty_sequence")
        if not (initial_input or "").strip():
            return OrchestratorRunResult(ok=False, message="Initial task input is required.", error="empty_input")

        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        conv_oid = coerce_object_id(conversation_id, "conversation_id") if conversation_id else None

        wf_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
        run_doc = wf_repo.create(
            org_oid,
            WorkflowExecution(
                organization_id=org_oid,
                workflow_id=SEQUENCE_ORCHESTRATOR_WORKFLOW_ID,
                triggered_by=actor_oid,
                conversation_id=conv_oid,
                run_name=(run_name or "Agent Sequence").strip()[:160],
                pipeline_type="agent_sequence",
                status=ExecutionStatus.RUNNING,
                started_at=utc_now(),
                context_snapshot={
                    "steps": [s.model_dump() for s in ordered_steps],
                    "initial_input": initial_input.strip(),
                    "prior_outputs": [],
                    "resume_index": 0,
                    "approved_step_ids": [],
                },
                is_demo=bool(demo_mode),
            ),
        )
        assert run_doc.id is not None
        return _execute_sequence_from_index(
            db=target_db,
            org_oid=org_oid,
            actor_oid=actor_oid,
            run_id=run_doc.id,
            conv_oid=conv_oid,
            steps=ordered_steps,
            start_index=0,
            initial_input=initial_input.strip(),
            prior_outputs=[],
            approved_step_ids=set(),
            ai_service=ai_service or AIService(),
            demo_mode=demo_mode,
        )
    except PermissionDeniedError as exc:
        return OrchestratorRunResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return OrchestratorRunResult(ok=False, message=str(exc), error=str(exc))


def resume_agent_orchestrator(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    ai_service: AIService | None = None,
    demo_mode: bool | None = None,
    db: Database | None = None,
) -> OrchestratorRunResult:
    """Manually retry or resume a paused/failed synchronous agent-sequence run."""
    try:
        require_permission(actor_role, "workflows:manage")
        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        run_oid = coerce_object_id(run_id, "run_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        wf_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
        run = wf_repo.find_by_id(org_oid, run_oid)
        if run is None or run.pipeline_type != "agent_sequence":
            return OrchestratorRunResult(ok=False, message="Sequence run not found in your organization.", error="not_found")
        snap = run.context_snapshot or {}
        steps = [AgentSequenceStep.model_validate(s) for s in snap.get("steps", [])]
        if not steps:
            return OrchestratorRunResult(ok=False, message="No step checkpoint available to resume.", error="no_checkpoint")

        resume_idx = int(snap.get("resume_index", 0))
        if resume_idx >= len(steps):
            return OrchestratorRunResult(ok=False, message="Run already reached the end of the sequence.", error="already_finished")

        wf_repo.update_by_id(org_oid, run_oid, {"status": ExecutionStatus.RUNNING.value, "error_message": None})
        _audit_agent(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="orchestrator.manual_resumed",
            agent_id=str(run_oid),
            details={"resume_index": resume_idx},
        )
        return _execute_sequence_from_index(
            db=target_db,
            org_oid=org_oid,
            actor_oid=actor_oid,
            run_id=run_oid,
            conv_oid=run.conversation_id,
            steps=steps,
            start_index=resume_idx,
            initial_input=str(snap.get("initial_input", "")),
            prior_outputs=list(snap.get("prior_outputs", [])),
            approved_step_ids=set(str(x) for x in snap.get("approved_step_ids", [])),
            ai_service=ai_service or AIService(),
            demo_mode=demo_mode,
        )
    except PermissionDeniedError as exc:
        return OrchestratorRunResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return OrchestratorRunResult(ok=False, message=str(exc), error=str(exc))


def decide_orchestrator_approval(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    approve: bool,
    reason: str = "",
    ai_service: AIService | None = None,
    db: Database | None = None,
) -> OrchestratorRunResult:
    """Approve or reject a paused multi-agent sequence gate with mandatory audit log."""
    try:
        require_permission(actor_role, "workflows:manage")
        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        run_oid = coerce_object_id(run_id, "run_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        wf_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
        exec_repo = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS])
        run = wf_repo.find_by_id(org_oid, run_oid)
        if run is None or run.pipeline_type != "agent_sequence":
            return OrchestratorRunResult(ok=False, message="Approval target run not found.", error="not_found")
        if run.status != ExecutionStatus.AWAITING_APPROVAL:
            return OrchestratorRunResult(ok=False, message="Run is not awaiting approval.", error="not_awaiting_approval")

        snap = dict(run.context_snapshot or {})
        steps = [AgentSequenceStep.model_validate(s) for s in snap.get("steps", [])]
        resume_idx = int(snap.get("resume_index", 0))
        step_id = run.current_step_id or (steps[resume_idx].step_id if resume_idx < len(steps) else "unknown")

        if not approve:
            step_doc = exec_repo.find_one(org_oid, {"workflow_execution_id": run_oid, "step_id": step_id})
            if step_doc and step_doc.id is not None:
                exec_repo.update_by_id(
                    org_oid,
                    step_doc.id,
                    {"status": ExecutionStatus.CANCELLED.value, "error_message": f"Rejected: {reason or 'Operator declined'}"},
                )
            cancelled = wf_repo.update_by_id(
                org_oid,
                run_oid,
                {
                    "status": ExecutionStatus.CANCELLED.value,
                    "approval_status": "rejected",
                    "error_message": f"Rejected at '{step_id}': {reason or 'Operator declined'}",
                    "completed_at": utc_now(),
                },
            )
            _audit_agent(
                target_db,
                organization_id=org_oid,
                actor_id=actor_oid,
                action="orchestrator.approval_rejected",
                agent_id=str(run_oid),
                details={"step_id": step_id, "reason": reason},
            )
            execs = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_oid}, sort=[("sequence_order", ASCENDING)], limit=100)
            return OrchestratorRunResult(ok=True, message="Orchestrator run rejected and cancelled.", run=cancelled, executions=execs)

        approved_ids = set(str(x) for x in snap.get("approved_step_ids", []))
        approved_ids.add(step_id)
        snap["approved_step_ids"] = sorted(approved_ids)
        wf_repo.update_by_id(
            org_oid,
            run_oid,
            {
                "status": ExecutionStatus.RUNNING.value,
                "approval_status": "approved",
                "error_message": None,
                "context_snapshot": snap,
            },
        )
        _audit_agent(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="orchestrator.approval_approved",
            agent_id=str(run_oid),
            details={"step_id": step_id, "reason": reason},
        )
        return _execute_sequence_from_index(
            db=target_db,
            org_oid=org_oid,
            actor_oid=actor_oid,
            run_id=run_oid,
            conv_oid=run.conversation_id,
            steps=steps,
            start_index=resume_idx,
            initial_input=str(snap.get("initial_input", "")),
            prior_outputs=list(snap.get("prior_outputs", [])),
            approved_step_ids=approved_ids,
            ai_service=ai_service or AIService(),
            demo_mode=run.is_demo,
        )
    except PermissionDeniedError as exc:
        return OrchestratorRunResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return OrchestratorRunResult(ok=False, message=str(exc), error=str(exc))


def list_pending_orchestrator_approvals(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[WorkflowExecution]:
    """List agent-sequence runs paused at a human approval or escalation gate."""
    require_permission(actor_role, "workflows:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    return WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_many(
        org_oid,
        filters={"pipeline_type": "agent_sequence", "status": ExecutionStatus.AWAITING_APPROVAL.value},
        sort=[("created_at", DESCENDING)],
        limit=50,
    )


def list_agent_sequence_runs(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 25,
    db: Database | None = None,
) -> list[WorkflowExecution]:
    """List synchronous agent-sequence orchestration runs in `organization_id`."""
    require_permission(actor_role, "workflows:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    return WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_many(
        org_oid,
        filters={"pipeline_type": "agent_sequence"},
        sort=[("created_at", DESCENDING)],
        limit=max(1, min(limit, 100)),
    )


def get_sequence_run_executions(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    db: Database | None = None,
) -> list[AgentExecution]:
    """Fetch step-by-step hop executions for a specific sequence run."""
    require_permission(actor_role, "workflows:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    run_oid = coerce_object_id(run_id, "run_id")
    target_db = db if db is not None else get_database()
    return AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_oid},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
