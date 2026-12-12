"""AgentFlow Central Coordinator: plans multi-agent tasks, combines outputs, and logs approvals."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pydantic import BaseModel, Field
from pymongo import DESCENDING
from pymongo.database import Database

from ai.agents import (
    AGENT_REGISTRY,
    AnalyticsInput,
    CustomerSupportInput,
    EmailInput,
    KnowledgeInput,
    SalesInput,
    SentimentInput,
    WorkflowAutomationInput,
    ensure_seven_agents_for_org,
)
from ai.base_agent import AgentRunContext, ReadOnlyOrgToolbox
from ai.llm_provider import LLMProvider, get_llm_provider
from backend.notification_service import emit_org_notification
from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AssistantTaskRepository,
    AuditLogRepository,
    ConversationRepository,
    CustomerRepository,
    MessageRepository,
    coerce_object_id,
)
from models.agent import AssistantTask, ExecutionStatus
from models.base import utc_now
from models.conversation import Conversation
from models.user import UserRole

logger = get_logger(__name__)


class TaskPlanStep(BaseModel):
    """Single planned delegation to one of the seven specialized agents."""

    agent_key: str
    objective: str


class TaskPlan(BaseModel):
    """Structured orchestration plan produced by the Central Assistant."""

    goal: str
    selected_agents: list[str] = Field(min_length=1)
    steps: list[TaskPlanStep] = Field(default_factory=list)
    requires_approval: bool = False
    proposed_consequential_action: str | None = None
    rationale: str = ""


class CoordinatorResponse(BaseModel):
    """Structured end-to-end result returned by `AgentFlowCoordinator.handle_request`."""

    ok: bool
    status: str = "ok"  # "ok" | "not_configured" | "error"
    task_id: str | None = None
    task_plan: TaskPlan | None = None
    combined_response: str = ""
    agent_outputs: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    approval_status: str = "not_required"
    proposed_action: str | None = None
    total_tokens: int = 0
    latency_ms: int = 0
    error: str | None = None


@dataclass(frozen=True, slots=True)
class InboxAIAnalysisResult:
    """Result of running sentiment + suggested reply analysis on a conversation."""

    ok: bool
    status: str
    sentiment: str | None = None
    urgency: str | None = None
    suggested_reply: str | None = None
    escalation_recommended: bool = False
    error: str | None = None


class AgentFlowCoordinator:
    """Central AI Assistant orchestrating the seven specialized agents with approval gates."""

    def __init__(self, llm_provider: LLMProvider | None = None) -> None:
        self._llm_provider = llm_provider or get_llm_provider()

    def _build_agent_input(
        self,
        *,
        agent_key: str,
        user_request: str,
        objective: str,
        conversation_history: list[dict[str, str]],
        conversation_id: str | None = None,
        customer_id: str | None = None,
    ) -> BaseModel:
        history_text = "\n".join(
            f"{m.get('role', 'user')}: {m.get('content', '')}" for m in conversation_history[-6:]
        )
        merged_prompt = (
            f"User request: {user_request}\nObjective: {objective}\n"
            + (f"Recent assistant context:\n{history_text}" if history_text else "")
        ).strip()

        if agent_key == "customer_support":
            return CustomerSupportInput(
                query=merged_prompt,
                customer_id=customer_id,
                conversation_id=conversation_id,
            )
        if agent_key == "sentiment_analysis":
            return SentimentInput(text=merged_prompt, conversation_id=conversation_id)
        if agent_key == "sales":
            return SalesInput(inquiry=merged_prompt, customer_id=customer_id)
        if agent_key == "analytics":
            return AnalyticsInput(question=merged_prompt)
        if agent_key == "email":
            return EmailInput(objective=merged_prompt, customer_id=customer_id)
        if agent_key == "knowledge_base":
            return KnowledgeInput(question=user_request)
        return WorkflowAutomationInput(goal=merged_prompt)

    def handle_request(
        self,
        *,
        actor_role: UserRole | str | None,
        actor_user_id: str | ObjectId | None,
        organization_id: str | ObjectId,
        user_request: str,
        conversation_history: list[dict[str, str]] | None = None,
        conversation_id: str | None = None,
        customer_id: str | None = None,
        db: Database | None = None,
    ) -> CoordinatorResponse:
        """Plan, delegate to specialized agents, synthesize response, and log in `assistant_tasks`."""
        try:
            require_permission(actor_role, "conversations:read")
        except PermissionDeniedError as exc:
            return CoordinatorResponse(ok=False, status="error", error=str(exc))

        cleaned_request = user_request.strip()
        if not cleaned_request:
            return CoordinatorResponse(ok=False, status="error", error="Request cannot be empty.")

        if not self._llm_provider.is_configured():
            return CoordinatorResponse(
                ok=False,
                status="not_configured",
                error="AI Assistant is not configured (set OPENAI_API_KEY in .env or st.secrets).",
            )

        target_db = db if db is not None else get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)

        started = time.perf_counter()
        history = conversation_history or []

        planner_system = (
            "You are the AgentFlow Central Assistant Coordinator. "
            "Given a user request, select 1 to 3 relevant agents from these exact keys: "
            f"{list(AGENT_REGISTRY.keys())}. "
            "If the request asks to send an email, resolve/close/escalate a ticket, update customer records, "
            "or activate/modify a workflow, set requires_approval=true and describe proposed_consequential_action."
        )
        history_snippet = "\n".join(
            f"{m.get('role', 'user')}: {m.get('content', '')}" for m in history[-6:]
        )
        planner_user = (
            f"Request: {cleaned_request}\n"
            + (f"\nConversation context:\n{history_snippet}" if history_snippet else "")
        )
        plan_res = self._llm_provider.generate_json(
            system_prompt=planner_system,
            user_prompt=planner_user,
            response_model=TaskPlan,
        )

        task_repo = AssistantTaskRepository(target_db[col.ASSISTANT_TASKS])
        if not plan_res.ok or plan_res.data is None:
            failed_task = task_repo.create(
                org_oid,
                AssistantTask(
                    organization_id=org_oid,
                    requested_by=actor_oid,
                    title=cleaned_request[:120],
                    user_request=cleaned_request,
                    status=ExecutionStatus.FAILED,
                    error_message=plan_res.error or "Failed to generate TaskPlan.",
                    total_tokens=plan_res.usage.total_tokens,
                    latency_ms=plan_res.latency_ms,
                ),
            )
            return CoordinatorResponse(
                ok=False,
                status=plan_res.status,
                task_id=str(failed_task.id),
                error=plan_res.error or "Task planning failed.",
            )

        plan = plan_res.data
        valid_agents = [k for k in plan.selected_agents if k in AGENT_REGISTRY]
        if not valid_agents:
            valid_agents = ["customer_support"]
            plan = plan.model_copy(
                update={
                    "selected_agents": valid_agents,
                    "steps": [TaskPlanStep(agent_key="customer_support", objective=cleaned_request)],
                }
            )
        if not plan.steps:
            plan = plan.model_copy(
                update={
                    "steps": [
                        TaskPlanStep(agent_key=k, objective=cleaned_request) for k in valid_agents
                    ]
                }
            )

        toolbox = ReadOnlyOrgToolbox(
            organization_id=org_oid,
            actor_role=actor_role or UserRole.SUPPORT_AGENT,
            db=target_db,
        )
        run_context = AgentRunContext(
            organization_id=org_oid,
            actor_role=actor_role or UserRole.SUPPORT_AGENT,
            llm_provider=self._llm_provider,
            toolbox=toolbox,
        )

        agent_outputs: dict[str, Any] = {}
        total_tokens = plan_res.usage.total_tokens

        for step in plan.steps:
            agent = AGENT_REGISTRY.get(step.agent_key)
            if agent is None:
                continue
            payload = self._build_agent_input(
                agent_key=step.agent_key,
                user_request=cleaned_request,
                objective=step.objective,
                conversation_history=history,
                conversation_id=conversation_id,
                customer_id=customer_id,
            )
            res = agent.execute(
                context=run_context,
                raw_input=payload,
                conversation_id=conversation_id,
                db=target_db,
            )
            total_tokens += res.usage.total_tokens
            if res.ok and res.output is not None:
                agent_outputs[step.agent_key] = res.output.model_dump()
            else:
                agent_outputs[step.agent_key] = {"error": res.error, "status": res.status}

        synth_res = self._llm_provider.generate_text(
            system_prompt=(
                "You are the AgentFlow Central Assistant. Synthesize the specialized agent outputs "
                "into one clear, helpful response. Mention which agents contributed and highlight any "
                "pending approval requirement if requires_approval is true."
            ),
            user_prompt=(
                f"User Request: {cleaned_request}\n"
                f"Task Plan: {plan.model_dump_json()}\n"
                f"Agent Outputs: {agent_outputs}"
            ),
        )
        total_tokens += synth_res.usage.total_tokens
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        combined_text = (
            synth_res.content
            if synth_res.ok and synth_res.content
            else f"Executed agents ({', '.join(valid_agents)}). See structured outputs."
        )
        approval_status = "pending_approval" if plan.requires_approval else "not_required"

        task_record = task_repo.create(
            org_oid,
            AssistantTask(
                organization_id=org_oid,
                requested_by=actor_oid,
                conversation_id=coerce_object_id(conversation_id, "conversation_id") if conversation_id else None,
                title=plan.goal[:200] or cleaned_request[:120],
                user_request=cleaned_request,
                instructions=plan.rationale,
                status=ExecutionStatus.SUCCEEDED,
                selected_agents=valid_agents,
                task_plan=plan.model_dump(),
                combined_response=combined_text,
                agent_outputs=agent_outputs,
                requires_approval=plan.requires_approval,
                approval_status=approval_status,
                proposed_action=plan.proposed_consequential_action,
                total_tokens=total_tokens,
                latency_ms=latency_ms,
            ),
        )

        if plan.requires_approval:
            emit_org_notification(
                target_db,
                organization_id=org_oid,
                title="Approval required: AI Assistant Task",
                body=(
                    f"Task '{plan.goal[:90]}' proposed consequential action: "
                    f"{(plan.proposed_consequential_action or 'Review requested')[:200]}"
                ),
                level="warning",
                preferred_user_id=actor_oid,
            )

        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "assistant.task_executed",
                "resource_type": "assistant_task",
                "resource_id": str(task_record.id),
                "details": {
                    "selected_agents": valid_agents,
                    "requires_approval": plan.requires_approval,
                    "total_tokens": total_tokens,
                },
            },
        )

        return CoordinatorResponse(
            ok=True,
            status="ok",
            task_id=str(task_record.id),
            task_plan=plan,
            combined_response=combined_text,
            agent_outputs=agent_outputs,
            requires_approval=plan.requires_approval,
            approval_status=approval_status,
            proposed_action=plan.proposed_consequential_action,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
        )


def list_assistant_tasks(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 25,
    db: Database | None = None,
) -> list[AssistantTask]:
    """List logged Central Assistant tasks scoped to `organization_id`."""
    require_permission(actor_role, "conversations:read")
    target_db = db if db is not None else get_database()
    return AssistantTaskRepository(target_db[col.ASSISTANT_TASKS]).find_many(
        organization_id,
        sort=[("created_at", DESCENDING)],
        limit=limit,
    )


def decide_task_approval(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    task_id: str | ObjectId,
    approve: bool,
    db: Database | None = None,
) -> AssistantTask | None:
    """Approve or reject a pending consequential action requested by the Central Assistant."""
    require_permission(actor_role, "conversations:reply")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    task_oid = coerce_object_id(task_id, "task_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    new_status = "approved" if approve else "rejected"
    updated = AssistantTaskRepository(target_db[col.ASSISTANT_TASKS]).update_by_id(
        org_oid,
        task_oid,
        {"approval_status": new_status},
    )
    if updated is not None:
        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": f"assistant.approval_{new_status}",
                "resource_type": "assistant_task",
                "resource_id": str(task_oid),
                "details": {"proposed_action": updated.proposed_action},
            },
        )
    return updated


def analyze_conversation_with_ai(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> InboxAIAnalysisResult:
    """Run SentimentAnalysisAgent and CustomerSupportAgent on a thread and persist results."""
    try:
        require_permission(actor_role, "conversations:reply")
    except PermissionDeniedError as exc:
        return InboxAIAnalysisResult(ok=False, status="error", error=str(exc))

    provider = llm_provider or get_llm_provider()
    if not provider.is_configured():
        return InboxAIAnalysisResult(
            ok=False,
            status="not_configured",
            error="OpenAI API key is not configured (set OPENAI_API_KEY in .env).",
        )

    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    conv_oid = coerce_object_id(conversation_id, "conversation_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
    conv: Conversation | None = conv_repo.find_by_id(org_oid, conv_oid)
    if conv is None:
        return InboxAIAnalysisResult(ok=False, status="error", error="Conversation not found.")

    ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)
    msgs = MessageRepository(target_db[col.MESSAGES]).find_many(
        org_oid,
        filters={"conversation_id": conv_oid},
        limit=30,
    )
    thread_text = "\n".join(f"[{m.sender_type.value}] {m.content}" for m in msgs) or conv.subject

    toolbox = ReadOnlyOrgToolbox(
        organization_id=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        db=target_db,
    )
    ctx = AgentRunContext(
        organization_id=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        llm_provider=provider,
        toolbox=toolbox,
    )

    sent_agent = AGENT_REGISTRY["sentiment_analysis"]
    supp_agent = AGENT_REGISTRY["customer_support"]

    sent_res = sent_agent.execute(
        context=ctx,
        raw_input=SentimentInput(text=thread_text, conversation_id=str(conv_oid)),
        conversation_id=conv_oid,
        db=target_db,
    )
    if not sent_res.ok or sent_res.output is None:
        return InboxAIAnalysisResult(
            ok=False,
            status=sent_res.status,
            error=sent_res.error or "Sentiment analysis failed.",
        )

    supp_res = supp_agent.execute(
        context=ctx,
        raw_input=CustomerSupportInput(
            query=thread_text,
            customer_id=str(conv.customer_id),
            conversation_id=str(conv_oid),
        ),
        conversation_id=conv_oid,
        db=target_db,
    )
    if not supp_res.ok or supp_res.output is None:
        return InboxAIAnalysisResult(
            ok=False,
            status=supp_res.status,
            error=supp_res.error or "Suggested reply generation failed.",
        )

    sentiment_val = sent_res.output.sentiment
    suggestion_val = supp_res.output.suggested_reply
    conv_repo.update_by_id(
        org_oid,
        conv_oid,
        {
            "sentiment": sentiment_val,
            "ai_suggestion": suggestion_val,
        },
    )

    AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
        org_oid,
        {
            "actor_id": actor_oid,
            "action": "conversation.ai_analyzed",
            "resource_type": "conversation",
            "resource_id": str(conv_oid),
            "details": {
                "sentiment": sentiment_val,
                "urgency": sent_res.output.urgency,
                "escalation_recommended": sent_res.output.escalation_recommended,
            },
        },
    )

    return InboxAIAnalysisResult(
        ok=True,
        status="ok",
        sentiment=sentiment_val,
        urgency=sent_res.output.urgency,
        suggested_reply=suggestion_val,
        escalation_recommended=sent_res.output.escalation_recommended,
    )
