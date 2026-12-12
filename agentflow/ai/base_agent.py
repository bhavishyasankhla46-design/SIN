"""Base agent abstraction, read-only whitelisted toolbox, and `ai_agents` persistence."""

from __future__ import annotations

import re
from abc import ABC
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, TypeVar

from bson import ObjectId
from pydantic import BaseModel, ValidationError
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from ai.llm_provider import LLMProvider, TokenUsage
from backend.analytics_service import compute_overview_dashboard
from config.logging_config import get_logger
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AgentExecutionRepository,
    AIAgentRepository,
    ConversationRepository,
    CustomerRepository,
    KnowledgeDocumentRepository,
    MessageRepository,
    coerce_object_id,
)
from models.agent import AgentExecution, AgentStatus, AIAgent, ExecutionStatus
from models.base import utc_now
from models.user import UserRole

logger = get_logger(__name__)

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)

_MAX_HISTORY_ITEMS = 25
_MAX_ERROR_ITEMS = 25


class ToolAccessDeniedError(PermissionError):
    """Raised when an agent attempts to call a tool outside its allowed whitelist."""


class ReadOnlyOrgToolbox:
    """Strict read-only, organization-scoped tool facade; agents never receive raw DB handles."""

    def __init__(
        self,
        *,
        organization_id: str | ObjectId,
        actor_role: UserRole | str,
        db: Database,
    ) -> None:
        self._org_oid = coerce_object_id(organization_id, "organization_id")
        self._actor_role = actor_role
        self._db = db
        self._tools: dict[str, Callable[..., dict[str, Any]]] = {
            "get_customer_summary": self._tool_get_customer_summary,
            "get_conversation_summary": self._tool_get_conversation_summary,
            "list_recent_conversations": self._tool_list_recent_conversations,
            "get_overview_metrics": self._tool_get_overview_metrics,
            "search_knowledge": self._tool_search_knowledge,
        }

    def available_tools(self) -> tuple[str, ...]:
        """Return all registered read-only tool names."""
        return tuple(self._tools.keys())

    def call_tool(
        self,
        tool_name: str,
        allowed_tools: set[str] | frozenset[str] | list[str] | tuple[str, ...],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Invoke a read-only tool only if `tool_name` is in the agent's whitelist."""
        if tool_name not in allowed_tools:
            raise ToolAccessDeniedError(
                f"Tool '{tool_name}' is not in agent whitelist: {sorted(allowed_tools)}"
            )
        fn = self._tools.get(tool_name)
        if fn is None:
            raise ToolAccessDeniedError(f"Unknown read-only tool '{tool_name}'.")
        return fn(**kwargs)

    def _tool_get_customer_summary(
        self,
        *,
        customer_id: str | None = None,
        query: str = "",
    ) -> dict[str, Any]:
        repo = CustomerRepository(self._db[col.CUSTOMERS])
        if customer_id:
            cust = repo.find_by_id(self._org_oid, customer_id)
            if cust is None:
                return {"found": False}
            return {
                "found": True,
                "full_name": cust.full_name,
                "company": cust.company,
                "status": cust.status.value,
                "tags": cust.tags,
            }
        filt: dict[str, Any] = {}
        if query.strip():
            rx = {"$regex": re.escape(query.strip()), "$options": "i"}
            filt["$or"] = [{"full_name": rx}, {"company": rx}, {"email": rx}]
        matches = repo.find_many(self._org_oid, filters=filt, limit=5)
        return {
            "count": len(matches),
            "customers": [
                {
                    "id": str(c.id),
                    "full_name": c.full_name,
                    "company": c.company,
                    "status": c.status.value,
                    "tags": c.tags,
                }
                for c in matches
            ],
        }

    def _tool_get_conversation_summary(
        self,
        *,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        conv_repo = ConversationRepository(self._db[col.CONVERSATIONS])
        if not conversation_id:
            return self._tool_list_recent_conversations(limit=3)
        conv = conv_repo.find_by_id(self._org_oid, conversation_id)
        if conv is None:
            return {"found": False}
        msgs = MessageRepository(self._db[col.MESSAGES]).find_many(
            self._org_oid,
            filters={"conversation_id": conv.id},
            sort=[("created_at", ASCENDING)],
            limit=20,
        )
        return {
            "found": True,
            "subject": conv.subject,
            "status": conv.status.value,
            "priority": conv.priority.value,
            "channel": conv.channel,
            "messages": [
                {"sender": m.sender_type.value, "content": m.content[:500]}
                for m in msgs
            ],
        }

    def _tool_list_recent_conversations(self, *, limit: int = 5) -> dict[str, Any]:
        convs = ConversationRepository(self._db[col.CONVERSATIONS]).find_many(
            self._org_oid,
            sort=[("updated_at", DESCENDING)],
            limit=max(1, min(limit, 10)),
        )
        return {
            "count": len(convs),
            "conversations": [
                {
                    "id": str(c.id),
                    "subject": c.subject,
                    "status": c.status.value,
                    "priority": c.priority.value,
                    "sentiment": c.sentiment or "not analyzed",
                }
                for c in convs
            ],
        }

    def _tool_get_overview_metrics(self, *, include_demo: bool = False) -> dict[str, Any]:
        data = compute_overview_dashboard(
            actor_role=self._actor_role,
            organization_id=self._org_oid,
            include_demo=include_demo,
            db=self._db,
        )
        k = data.kpis
        return {
            "total_customers": k.total_customers,
            "active_conversations": k.active_conversations,
            "resolved_conversations": k.resolved_conversations,
            "avg_response_time_ms": k.avg_response_time_ms,
            "satisfaction_score": k.satisfaction_score,
            "active_ai_agents": k.active_ai_agents,
            "pending_tasks": k.pending_tasks,
            "automation_success_rate": k.automation_success_rate,
        }

    def _tool_search_knowledge(self, *, query: str = "", limit: int = 3) -> dict[str, Any]:
        repo = KnowledgeDocumentRepository(self._db[col.KNOWLEDGE_DOCUMENTS])
        filt: dict[str, Any] = {"status": "active"}
        if query.strip():
            rx = {"$regex": re.escape(query.strip()), "$options": "i"}
            filt["$or"] = [{"title": rx}, {"content": rx}]
        docs = repo.find_many(self._org_oid, filters=filt, limit=max(1, min(limit, 5)))
        return {
            "count": len(docs),
            "documents": [
                {"title": d.title, "snippet": d.content[:400], "tags": d.tags}
                for d in docs
            ],
        }


@dataclass(frozen=True, slots=True)
class AgentRunContext:
    """Execution context injected into an agent (no raw database handle exposed)."""

    organization_id: str | ObjectId
    actor_role: UserRole | str
    llm_provider: LLMProvider
    toolbox: ReadOnlyOrgToolbox


@dataclass(frozen=True, slots=True)
class AgentRunResult(Generic[OutputT]):
    """Typed outcome of executing a specialized `BaseAgent`."""

    ok: bool
    agent_key: str
    agent_name: str
    output: OutputT | None = None
    status: str = "ok"  # "ok" | "not_configured" | "paused" | "error"
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: int = 0
    error: str | None = None


class BaseAgent(ABC, Generic[InputT, OutputT]):
    """Base class for all specialized AgentFlow agents backed by `ai_agents`."""

    agent_key: str
    default_name: str
    default_description: str
    role_type: str
    default_system_prompt: str
    allowed_tools: tuple[str, ...]
    input_model: type[InputT]
    output_model: type[OutputT]
    read_only: bool = True

    def ensure_persisted(
        self,
        *,
        db: Database,
        organization_id: str | ObjectId,
    ) -> AIAgent:
        """Load or idempotently create this agent's `AIAgent` document in `ai_agents`."""
        org_oid = coerce_object_id(organization_id, "organization_id")
        repo = AIAgentRepository(db[col.AI_AGENTS])
        existing = repo.find_one(org_oid, {"agent_key": self.agent_key})
        if existing is not None:
            return existing

        by_name = repo.find_one(org_oid, {"name": self.default_name})
        if by_name is not None:
            return by_name

        return repo.create(
            org_oid,
            AIAgent(
                organization_id=org_oid,
                agent_key=self.agent_key,
                name=self.default_name,
                description=self.default_description,
                role_type=self.role_type,
                system_prompt=self.default_system_prompt,
                provider="openai",
                model_name="gpt-4o-mini",
                temperature=0.2,
                status=AgentStatus.ACTIVE,
                read_only=self.read_only,
                tools=list(self.allowed_tools),
                allowed_tools=list(self.allowed_tools),
                configuration={
                    "read_only": self.read_only,
                    "input_schema": self.input_model.__name__,
                    "output_schema": self.output_model.__name__,
                },
            ),
        )

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: InputT,
    ) -> dict[str, Any]:
        """Optionally gather whitelisted read-only context before calling the LLM."""
        return {}

    def execute(
        self,
        *,
        context: AgentRunContext,
        raw_input: InputT | dict[str, Any],
        conversation_id: str | ObjectId | None = None,
        db: Database | None = None,
    ) -> AgentRunResult[OutputT]:
        """Validate input, enforce status & tool whitelist, call LLMProvider, and log telemetry."""
        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(context.organization_id, "organization_id")
        record = self.ensure_persisted(db=target_db, organization_id=org_oid)
        assert record.id is not None

        if record.status != AgentStatus.ACTIVE:
            return AgentRunResult(
                ok=False,
                agent_key=self.agent_key,
                agent_name=record.name,
                status="paused",
                error=f"Agent '{record.name}' is currently '{record.status.value}' and cannot execute.",
            )

        if not context.llm_provider.is_configured():
            return AgentRunResult(
                ok=False,
                agent_key=self.agent_key,
                agent_name=record.name,
                status="not_configured",
                error="AI provider is not configured (OPENAI_API_KEY missing).",
            )

        try:
            parsed_input = (
                raw_input
                if isinstance(raw_input, self.input_model)
                else self.input_model.model_validate(raw_input)
            )
        except ValidationError as exc:
            return AgentRunResult(
                ok=False,
                agent_key=self.agent_key,
                agent_name=record.name,
                status="error",
                error=f"Invalid input for {record.name}: {exc}",
            )

        whitelist = frozenset(record.allowed_tools or self.allowed_tools)
        try:
            tool_context = self.gather_read_only_context(
                toolbox=context.toolbox,
                allowed_tools=whitelist,
                parsed_input=parsed_input,
            )
        except ToolAccessDeniedError as exc:
            self._record_run_outcome(
                db=target_db,
                record=record,
                status=ExecutionStatus.FAILED,
                input_preview=str(parsed_input.model_dump())[:500],
                output_preview="",
                latency_ms=0,
                usage=TokenUsage(),
                error_message=str(exc),
                conversation_id=conversation_id,
            )
            return AgentRunResult(
                ok=False,
                agent_key=self.agent_key,
                agent_name=record.name,
                status="error",
                error=str(exc),
            )

        user_prompt = (
            f"Input payload:\n{parsed_input.model_dump_json(indent=2)}\n\n"
            f"Scoped read-only workspace context:\n{tool_context}"
        )
        llm_res = context.llm_provider.generate_json(
            system_prompt=record.system_prompt,
            user_prompt=user_prompt,
            response_model=self.output_model,
            model=record.model_name,
            temperature=record.temperature,
        )

        if not llm_res.ok or llm_res.data is None:
            self._record_run_outcome(
                db=target_db,
                record=record,
                status=ExecutionStatus.FAILED,
                input_preview=parsed_input.model_dump_json()[:500],
                output_preview=llm_res.raw_content[:500],
                latency_ms=llm_res.latency_ms,
                usage=llm_res.usage,
                error_message=llm_res.error or "Unknown LLM error",
                conversation_id=conversation_id,
            )
            return AgentRunResult(
                ok=False,
                agent_key=self.agent_key,
                agent_name=record.name,
                status=llm_res.status,
                usage=llm_res.usage,
                latency_ms=llm_res.latency_ms,
                error=llm_res.error,
            )

        self._record_run_outcome(
            db=target_db,
            record=record,
            status=ExecutionStatus.SUCCEEDED,
            input_preview=parsed_input.model_dump_json()[:500],
            output_preview=llm_res.data.model_dump_json()[:500],
            latency_ms=llm_res.latency_ms,
            usage=llm_res.usage,
            error_message=None,
            conversation_id=conversation_id,
        )
        return AgentRunResult(
            ok=True,
            agent_key=self.agent_key,
            agent_name=record.name,
            output=llm_res.data,
            status="ok",
            usage=llm_res.usage,
            latency_ms=llm_res.latency_ms,
        )

    def _record_run_outcome(
        self,
        *,
        db: Database,
        record: AIAgent,
        status: ExecutionStatus,
        input_preview: str,
        output_preview: str,
        latency_ms: int,
        usage: TokenUsage,
        error_message: str | None,
        conversation_id: str | ObjectId | None,
    ) -> None:
        assert record.id is not None
        conv_oid = coerce_object_id(conversation_id, "conversation_id") if conversation_id else None

        AgentExecutionRepository(db[col.AGENT_EXECUTIONS]).create(
            record.organization_id,
            AgentExecution(
                organization_id=record.organization_id,
                agent_id=record.id,
                conversation_id=conv_oid,
                status=status,
                input_preview=input_preview,
                output_preview=output_preview,
                latency_ms=latency_ms,
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                error_message=error_message,
            ),
        )

        now_iso = utc_now().isoformat()
        history_entry = {
            "timestamp": now_iso,
            "status": status.value,
            "latency_ms": latency_ms,
            "tokens": usage.total_tokens,
            "summary": output_preview[:140] if status == ExecutionStatus.SUCCEEDED else (error_message or "")[:140],
        }
        new_history = [history_entry, *record.task_history][:_MAX_HISTORY_ITEMS]

        prev_metrics = dict(record.metrics)
        total_runs = int(prev_metrics.get("total_runs", 0)) + 1
        succ_runs = int(prev_metrics.get("successful_runs", 0)) + (
            1 if status == ExecutionStatus.SUCCEEDED else 0
        )
        fail_runs = int(prev_metrics.get("failed_runs", 0)) + (
            1 if status == ExecutionStatus.FAILED else 0
        )
        prev_avg = float(prev_metrics.get("avg_latency_ms", 0.0))
        new_avg = round(((prev_avg * (total_runs - 1)) + latency_ms) / total_runs, 1)
        total_tokens = int(prev_metrics.get("total_tokens", 0)) + usage.total_tokens

        updates: dict[str, Any] = {
            "task_history": new_history,
            "metrics": {
                "total_runs": total_runs,
                "successful_runs": succ_runs,
                "failed_runs": fail_runs,
                "avg_latency_ms": new_avg,
                "total_tokens": total_tokens,
            },
        }
        if error_message:
            new_errors = [
                {"timestamp": now_iso, "error": error_message[:300]},
                *record.error_log,
            ][:_MAX_ERROR_ITEMS]
            updates["error_log"] = new_errors

        AIAgentRepository(db[col.AI_AGENTS]).update_by_id(
            record.organization_id,
            record.id,
            updates,
        )
