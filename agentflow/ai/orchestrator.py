"""Standard multi-agent CX orchestration pipeline with persistence, approvals, and reruns."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from ai.agents import (
    AGENT_REGISTRY,
    CustomerSupportInput,
    KnowledgeInput,
    SentimentInput,
    ensure_seven_agents_for_org,
)
from ai.base_agent import AgentRunContext, ReadOnlyOrgToolbox
from ai.dag_executor import (
    DAGRunResult,
    ExecutionLimits,
    StepOutcome,
    StepSpec,
    StepState,
    execute_dag,
)
from ai.llm_provider import LLMProvider, get_llm_provider
from backend.conversation_service import send_conversation_message
from backend.notification_service import emit_org_notification
from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AgentExecutionRepository,
    AnalyticsRepository,
    AuditLogRepository,
    ConversationRepository,
    CustomerRepository,
    MessageRepository,
    WorkflowExecutionRepository,
    coerce_object_id,
)
from models.agent import AgentExecution, AIAgent, ExecutionStatus
from models.base import utc_now
from models.conversation import ConversationStatus, MessageSender
from models.operations import AnalyticsRecord
from models.user import UserRole
from models.workflow import WorkflowExecution

logger = get_logger(__name__)

STANDARD_PIPELINE_WORKFLOW_ID = ObjectId("000000000000000000000001")


@dataclass(frozen=True, slots=True)
class OrchestrationRunBundle:
    """Combined persisted workflow run and individual step execution records."""

    ok: bool
    run: WorkflowExecution | None
    steps: list[AgentExecution]
    message: str
    error: str | None = None


def _build_standard_pipeline_specs(
    *,
    db: Database,
    org_oid: ObjectId,
    actor_role: UserRole | str,
    actor_user_id: ObjectId | None,
    actor_name: str | None,
    conv_oid: ObjectId,
    llm_provider: LLMProvider,
    agents_by_key: dict[str, AIAgent],
    require_approval: bool,
    step_timeout_seconds: float,
    step_max_retries: int,
    approved_reply_override: str | None = None,
) -> list[StepSpec]:
    """Construct the 9-step standard CX orchestration DAG."""
    toolbox = ReadOnlyOrgToolbox(organization_id=org_oid, actor_role=actor_role, db=db)
    ctx = AgentRunContext(
        organization_id=org_oid,
        actor_role=actor_role,
        llm_provider=llm_provider,
        toolbox=toolbox,
    )

    def _step_customer_message(_upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        conv = ConversationRepository(db[col.CONVERSATIONS]).find_by_id(org_oid, conv_oid)
        if conv is None:
            return StepOutcome(ok=False, error="Conversation not found in organization.")
        customer = CustomerRepository(db[col.CUSTOMERS]).find_by_id(org_oid, conv.customer_id)
        msgs = MessageRepository(db[col.MESSAGES]).find_many(
            org_oid,
            filters={"conversation_id": conv_oid},
            sort=[("created_at", ASCENDING)],
            limit=50,
        )
        customer_msgs = [m for m in msgs if m.sender_type == MessageSender.CUSTOMER]
        latest_text = customer_msgs[-1].content if customer_msgs else conv.summary or conv.subject
        thread_text = "\n".join(f"[{m.sender_type.value}] {m.content}" for m in msgs) or conv.subject
        return StepOutcome(
            ok=True,
            output_data={
                "conversation_id": str(conv_oid),
                "customer_id": str(conv.customer_id),
                "customer_name": customer.full_name if customer else "Customer",
                "latest_message": latest_text,
                "thread_text": thread_text,
                "subject": conv.subject,
            },
            output_preview=f"Loaded customer message ({len(msgs)} turn(s))",
        )

    def _step_sentiment(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        intake = upstream.get("customer_message", {})
        res = AGENT_REGISTRY["sentiment_analysis"].execute(
            context=ctx,
            raw_input=SentimentInput(
                text=str(intake.get("thread_text") or intake.get("latest_message") or "Hello"),
                conversation_id=str(conv_oid),
            ),
            conversation_id=conv_oid,
            db=db,
        )
        if not res.ok or res.output is None:
            return StepOutcome(
                ok=False,
                prompt_tokens=res.usage.prompt_tokens,
                completion_tokens=res.usage.completion_tokens,
                error=res.error or "Sentiment analysis failed.",
            )
        return StepOutcome(
            ok=True,
            output_data=res.output.model_dump(),
            output_preview=f"Sentiment={res.output.sentiment}, Urgency={res.output.urgency}",
            prompt_tokens=res.usage.prompt_tokens,
            completion_tokens=res.usage.completion_tokens,
        )

    def _step_support(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        intake = upstream.get("customer_message") or _step_customer_message({}).output_data
        res = AGENT_REGISTRY["customer_support"].execute(
            context=ctx,
            raw_input=CustomerSupportInput(
                query=str(intake.get("thread_text") or intake.get("latest_message") or "Help"),
                customer_id=intake.get("customer_id"),
                conversation_id=str(conv_oid),
            ),
            conversation_id=conv_oid,
            db=db,
        )
        if not res.ok or res.output is None:
            return StepOutcome(
                ok=False,
                prompt_tokens=res.usage.prompt_tokens,
                completion_tokens=res.usage.completion_tokens,
                error=res.error or "Customer support agent failed.",
            )
        return StepOutcome(
            ok=True,
            output_data=res.output.model_dump(),
            output_preview=res.output.suggested_reply[:160],
            prompt_tokens=res.usage.prompt_tokens,
            completion_tokens=res.usage.completion_tokens,
        )

    def _step_knowledge(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        intake = upstream.get("customer_message") or _step_customer_message({}).output_data
        res = AGENT_REGISTRY["knowledge_base"].execute(
            context=ctx,
            raw_input=KnowledgeInput(
                question=str(intake.get("latest_message") or intake.get("subject") or "Help"),
            ),
            conversation_id=conv_oid,
            db=db,
        )
        if not res.ok or res.output is None:
            return StepOutcome(
                ok=False,
                prompt_tokens=res.usage.prompt_tokens,
                completion_tokens=res.usage.completion_tokens,
                error=res.error or "Knowledge base agent failed.",
            )
        return StepOutcome(
            ok=True,
            output_data=res.output.model_dump(),
            output_preview=res.output.answer[:160],
            prompt_tokens=res.usage.prompt_tokens,
            completion_tokens=res.usage.completion_tokens,
        )

    def _step_combine(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        support_out = upstream.get("support", {})
        kb_out = upstream.get("knowledge", {})
        draft = approved_reply_override or str(support_out.get("suggested_reply", "")).strip()
        if not draft:
            draft = str(kb_out.get("answer", "")).strip()
        if not draft:
            return StepOutcome(ok=False, error="No reply content produced by support or knowledge agents.")

        cited = kb_out.get("cited_titles") or []
        final_reply = draft
        if cited and not approved_reply_override:
            final_reply = f"{draft}\n\nReferences: {', '.join(str(t) for t in cited)}"
        return StepOutcome(
            ok=True,
            output_data={
                "draft_reply": final_reply,
                "cited_titles": cited,
                "recommended_action": support_out.get("recommended_action", "reply"),
            },
            output_preview=final_reply[:180],
        )

    def _step_approval_gate(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        combine_out = upstream.get("combine", {})
        return StepOutcome(
            ok=True,
            output_data={"approved": True, "reply": combine_out.get("draft_reply", "")},
            output_preview="Approved for internal channel delivery",
        )

    def _step_deliver_channel(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        gate_out = upstream.get("approval_gate", {})
        combine_out = upstream.get("combine", {})
        reply_text = (
            approved_reply_override
            or str(gate_out.get("reply") or combine_out.get("draft_reply") or "").strip()
        )
        if not reply_text:
            return StepOutcome(ok=False, error="Cannot deliver empty reply.")

        send_res = send_conversation_message(
            actor_role=actor_role,
            actor_user_id=actor_user_id,
            actor_name=actor_name or "AgentFlow Orchestrator",
            organization_id=org_oid,
            conversation_id=conv_oid,
            sender_type=MessageSender.AGENT,
            content=reply_text,
            channel="simulator",
            db=db,
        )
        if not send_res.ok or send_res.sent_message is None:
            return StepOutcome(ok=False, error=send_res.message)
        return StepOutcome(
            ok=True,
            output_data={
                "message_id": str(send_res.sent_message.id),
                "delivered_reply": reply_text,
                "response_time_ms": send_res.sent_message.response_time_ms,
            },
            output_preview=f"Delivered message {send_res.sent_message.id}",
        )

    def _step_store_conversation(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        deliver_out = upstream.get("deliver_channel", {})
        sent_out = upstream.get("sentiment", {})
        combine_out = upstream.get("combine", {})

        reply_text = str(deliver_out.get("delivered_reply") or combine_out.get("draft_reply") or "")
        updates: dict[str, Any] = {
            "ai_suggestion": reply_text,
        }
        if sent_out.get("sentiment"):
            updates["sentiment"] = str(sent_out["sentiment"])
        if sent_out.get("escalation_recommended"):
            updates["status"] = ConversationStatus.ESCALATED.value

        updated = ConversationRepository(db[col.CONVERSATIONS]).update_by_id(
            org_oid, conv_oid, updates
        )
        if updated is None:
            return StepOutcome(ok=False, error="Failed to update conversation record.")
        return StepOutcome(
            ok=True,
            output_data={"conversation_id": str(conv_oid), "sentiment": updated.sentiment},
            output_preview=f"Stored sentiment={updated.sentiment or 'unchanged'} & reply",
        )

    def _step_update_analytics(upstream: dict[str, dict[str, Any]]) -> StepOutcome:
        store_out = upstream.get("store_conversation", {})
        rec = AnalyticsRepository(db[col.ANALYTICS]).create(
            org_oid,
            AnalyticsRecord(
                organization_id=org_oid,
                metric_name="orchestration_pipeline_completed",
                metric_value=1.0,
                dimensions={
                    "conversation_id": str(conv_oid),
                    "sentiment": str(store_out.get("sentiment") or "unknown"),
                },
            ),
        )
        return StepOutcome(
            ok=True,
            output_data={"analytics_id": str(rec.id)},
            output_preview="Recorded analytics metric",
        )

    return [
        StepSpec(
            step_id="customer_message",
            name="Customer Message Intake",
            agent_key="intake",
            agent_name="Customer Intake",
            depends_on=(),
            runner=_step_customer_message,
            timeout_seconds=step_timeout_seconds,
            max_retries=0,
        ),
        StepSpec(
            step_id="sentiment",
            name="Sentiment Analysis",
            agent_key="sentiment_analysis",
            agent_name=agents_by_key["sentiment_analysis"].name,
            depends_on=("customer_message",),
            runner=_step_sentiment,
            timeout_seconds=step_timeout_seconds,
            max_retries=step_max_retries,
        ),
        StepSpec(
            step_id="support",
            name="Customer Support Draft",
            agent_key="customer_support",
            agent_name=agents_by_key["customer_support"].name,
            depends_on=("sentiment",),
            runner=_step_support,
            timeout_seconds=step_timeout_seconds,
            max_retries=step_max_retries,
        ),
        StepSpec(
            step_id="knowledge",
            name="Knowledge Base Lookup",
            agent_key="knowledge_base",
            agent_name=agents_by_key["knowledge_base"].name,
            depends_on=("sentiment",),
            runner=_step_knowledge,
            timeout_seconds=step_timeout_seconds,
            max_retries=step_max_retries,
        ),
        StepSpec(
            step_id="combine",
            name="Combine Agent Results",
            agent_key="synthesizer",
            agent_name="Response Synthesizer",
            depends_on=("support", "knowledge"),
            runner=_step_combine,
            timeout_seconds=step_timeout_seconds,
            max_retries=0,
        ),
        StepSpec(
            step_id="approval_gate",
            name="Human Approval Gate",
            agent_key="approval_gate",
            agent_name="Human Approval Gate",
            depends_on=("combine",),
            runner=_step_approval_gate,
            timeout_seconds=step_timeout_seconds,
            max_retries=0,
            is_approval_gate=require_approval,
        ),
        StepSpec(
            step_id="deliver_channel",
            name="Deliver via Internal Channel",
            agent_key="channel_delivery",
            agent_name="Internal Channel Adapter",
            depends_on=("approval_gate",),
            runner=_step_deliver_channel,
            timeout_seconds=step_timeout_seconds,
            max_retries=0,
        ),
        StepSpec(
            step_id="store_conversation",
            name="Store Conversation State",
            agent_key="conversation_store",
            agent_name="Conversation Repository",
            depends_on=("deliver_channel",),
            runner=_step_store_conversation,
            timeout_seconds=step_timeout_seconds,
            max_retries=0,
        ),
        StepSpec(
            step_id="update_analytics",
            name="Update Analytics",
            agent_key="analytics_updater",
            agent_name="Analytics Service",
            depends_on=("store_conversation",),
            runner=_step_update_analytics,
            timeout_seconds=step_timeout_seconds,
            max_retries=0,
        ),
    ]


def _persist_step_state(
    *,
    db: Database,
    lock: threading.Lock,
    org_oid: ObjectId,
    run_id: ObjectId,
    conv_oid: ObjectId,
    default_agent_id: ObjectId,
    agents_by_key: dict[str, AIAgent],
    state: StepState,
) -> None:
    """Upsert a step execution record in `agent_executions` scoped by `organization_id`."""
    with lock:
        repo = AgentExecutionRepository(db[col.AGENT_EXECUTIONS])
        agent_doc = agents_by_key.get(state.agent_key)
        agent_oid = agent_doc.id if (agent_doc and agent_doc.id) else default_agent_id

        existing = repo.find_one(
            org_oid,
            {"workflow_execution_id": run_id, "step_id": state.step_id},
        )
        fields: dict[str, Any] = {
            "status": state.status.value,
            "attempts": state.attempts,
            "latency_ms": state.latency_ms,
            "prompt_tokens": state.prompt_tokens,
            "completion_tokens": state.completion_tokens,
            "output_preview": state.output_preview,
            "output_data": state.output_data,
            "started_at": state.started_at,
            "completed_at": state.completed_at,
            "error_message": state.error_message,
        }
        if existing is not None and existing.id is not None:
            repo.update_by_id(org_oid, existing.id, fields)
        else:
            repo.create(
                org_oid,
                AgentExecution(
                    organization_id=org_oid,
                    agent_id=agent_oid,
                    conversation_id=conv_oid,
                    workflow_execution_id=run_id,
                    run_id=str(run_id),
                    step_id=state.step_id,
                    step_name=state.name,
                    agent_key=state.agent_key,
                    agent_name=state.agent_name,
                    sequence_order=state.sequence_order,
                    depends_on=list(state.depends_on),
                    **fields,
                ),
            )


def _finalize_run_record(
    *,
    db: Database,
    org_oid: ObjectId,
    run_id: ObjectId,
    actor_oid: ObjectId | None,
    dag_result: DAGRunResult,
    require_approval: bool,
) -> WorkflowExecution | None:
    """Persist final or paused run state on `workflow_executions` and write `audit_logs`."""
    combine_step = next((s for s in dag_result.steps if s.step_id == "combine"), None)
    pending_reply = (
        str(combine_step.output_data.get("draft_reply", ""))
        if combine_step and combine_step.status == ExecutionStatus.SUCCEEDED
        else None
    )

    is_paused = dag_result.status == ExecutionStatus.AWAITING_APPROVAL
    updates: dict[str, Any] = {
        "status": dag_result.status.value,
        "current_step_id": dag_result.awaiting_step_id,
        "total_tokens": dag_result.total_tokens,
        "error_message": dag_result.error_message,
        "requires_approval": require_approval,
        "approval_status": (
            "pending_approval"
            if is_paused
            else "approved"
            if (require_approval and dag_result.status == ExecutionStatus.SUCCEEDED)
            else "not_required"
        ),
        "pending_reply": pending_reply,
        "step_results": [
            {
                "step_id": s.step_id,
                "name": s.name,
                "agent_name": s.agent_name,
                "status": s.status.value,
                "latency_ms": s.latency_ms,
                "error": s.error_message,
            }
            for s in dag_result.steps
        ],
    }
    if not is_paused:
        updates["completed_at"] = utc_now()

    updated_run = WorkflowExecutionRepository(db[col.WORKFLOW_EXECUTIONS]).update_by_id(
        org_oid, run_id, updates
    )
    if is_paused:
        emit_org_notification(
            db,
            organization_id=org_oid,
            title="Approval required: CX Orchestration Pipeline",
            body=(
                f"Pipeline run '{run_id}' paused at '{dag_result.awaiting_step_id or 'approval_gate'}' "
                "and requires human review before external/internal delivery."
            ),
            level="warning",
            preferred_user_id=actor_oid,
        )
    AuditLogRepository(db[col.AUDIT_LOGS]).create(
        org_oid,
        {
            "actor_id": actor_oid,
            "action": f"orchestration.{dag_result.status.value}",
            "resource_type": "workflow_execution",
            "resource_id": str(run_id),
            "details": {
                "total_tokens": dag_result.total_tokens,
                "duration_ms": dag_result.duration_ms,
                "error": dag_result.error_message,
            },
        },
    )
    return updated_run


def run_standard_cx_pipeline(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    require_approval: bool = True,
    llm_provider: LLMProvider | None = None,
    limits: ExecutionLimits | None = None,
    step_timeout_seconds: float = 20.0,
    step_max_retries: int = 1,
    db: Database | None = None,
) -> OrchestrationRunBundle:
    """Execute the standard 9-step CX multi-agent DAG pipeline for a conversation."""
    try:
        require_permission(actor_role, "conversations:reply")
    except PermissionDeniedError as exc:
        return OrchestrationRunBundle(ok=False, run=None, steps=[], message=str(exc), error=str(exc))

    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    conv_oid = coerce_object_id(conversation_id, "conversation_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    conv = ConversationRepository(target_db[col.CONVERSATIONS]).find_by_id(org_oid, conv_oid)
    if conv is None:
        return OrchestrationRunBundle(
            ok=False,
            run=None,
            steps=[],
            message="Conversation not found in your organization.",
            error="conversation_not_found",
        )

    agents = ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)
    agents_by_key = {a.agent_key: a for a in agents}
    default_agent_id = agents[0].id or ObjectId()
    provider = llm_provider or get_llm_provider()
    eff_limits = limits or ExecutionLimits()

    wf_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    run_doc = wf_repo.create(
        org_oid,
        WorkflowExecution(
            organization_id=org_oid,
            workflow_id=STANDARD_PIPELINE_WORKFLOW_ID,
            triggered_by=actor_oid,
            conversation_id=conv_oid,
            run_name=f"CX Pipeline: {conv.subject[:90]}",
            pipeline_type="standard_cx_pipeline",
            status=ExecutionStatus.RUNNING,
            max_steps=eff_limits.max_steps,
            max_duration_seconds=eff_limits.max_duration_seconds,
            max_tokens=eff_limits.max_tokens,
            requires_approval=require_approval,
            started_at=utc_now(),
            is_demo=conv.is_demo,
        ),
    )
    assert run_doc.id is not None
    run_id = run_doc.id

    specs = _build_standard_pipeline_specs(
        db=target_db,
        org_oid=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        actor_user_id=actor_oid,
        actor_name=actor_name,
        conv_oid=conv_oid,
        llm_provider=provider,
        agents_by_key=agents_by_key,
        require_approval=require_approval,
        step_timeout_seconds=step_timeout_seconds,
        step_max_retries=step_max_retries,
    )

    lock = threading.Lock()
    dag_result = execute_dag(
        specs,
        limits=eff_limits,
        on_step_update=lambda st_obj: _persist_step_state(
            db=target_db,
            lock=lock,
            org_oid=org_oid,
            run_id=run_id,
            conv_oid=conv_oid,
            default_agent_id=default_agent_id,
            agents_by_key=agents_by_key,
            state=st_obj,
        ),
    )

    updated_run = _finalize_run_record(
        db=target_db,
        org_oid=org_oid,
        run_id=run_id,
        actor_oid=actor_oid,
        dag_result=dag_result,
        require_approval=require_approval,
    )
    persisted_steps = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_id},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
    ok_flag = dag_result.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.AWAITING_APPROVAL}
    msg = (
        "Pipeline paused at Human Approval Gate — review and approve reply to deliver."
        if dag_result.status == ExecutionStatus.AWAITING_APPROVAL
        else "Pipeline completed successfully."
        if dag_result.status == ExecutionStatus.SUCCEEDED
        else f"Pipeline {dag_result.status.value}: {dag_result.error_message}"
    )
    return OrchestrationRunBundle(
        ok=ok_flag,
        run=updated_run,
        steps=persisted_steps,
        message=msg,
        error=dag_result.error_message,
    )


def _load_step_states_from_db(
    *,
    db: Database,
    org_oid: ObjectId,
    run_id: ObjectId,
    specs: list[StepSpec],
) -> dict[str, StepState]:
    """Reconstruct `StepState` objects from persisted `agent_executions` records."""
    persisted = AgentExecutionRepository(db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_id},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
    by_step_id = {s.step_id: s for s in persisted if s.step_id}
    states: dict[str, StepState] = {}
    for idx, spec in enumerate(specs, start=1):
        rec = by_step_id.get(spec.step_id)
        if rec is None:
            states[spec.step_id] = StepState(
                step_id=spec.step_id,
                name=spec.name,
                agent_key=spec.agent_key,
                agent_name=spec.agent_name,
                sequence_order=idx,
                depends_on=spec.depends_on,
            )
        else:
            states[spec.step_id] = StepState(
                step_id=spec.step_id,
                name=rec.step_name or spec.name,
                agent_key=rec.agent_key or spec.agent_key,
                agent_name=rec.agent_name or spec.agent_name,
                sequence_order=rec.sequence_order or idx,
                depends_on=tuple(rec.depends_on) or spec.depends_on,
                status=rec.status,
                attempts=rec.attempts,
                latency_ms=rec.latency_ms,
                prompt_tokens=rec.prompt_tokens,
                completion_tokens=rec.completion_tokens,
                output_data=dict(rec.output_data),
                output_preview=rec.output_preview,
                error_message=rec.error_message,
                started_at=rec.started_at,
                completed_at=rec.completed_at,
            )
    return states


def approve_or_reject_pipeline_run(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    approve: bool,
    edited_reply: str | None = None,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> OrchestrationRunBundle:
    """Approve or reject a paused orchestration run and resume downstream steps."""
    try:
        require_permission(actor_role, "conversations:reply")
    except PermissionDeniedError as exc:
        return OrchestrationRunBundle(ok=False, run=None, steps=[], message=str(exc), error=str(exc))

    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    run_oid = coerce_object_id(run_id, "run_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    wf_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    run_doc = wf_repo.find_by_id(org_oid, run_oid)
    if run_doc is None or run_doc.conversation_id is None:
        return OrchestrationRunBundle(ok=False, run=None, steps=[], message="Orchestration run not found.", error="not_found")
    if run_doc.status != ExecutionStatus.AWAITING_APPROVAL:
        return OrchestrationRunBundle(
            ok=False,
            run=run_doc,
            steps=[],
            message=f"Run is '{run_doc.status.value}', not awaiting approval.",
            error="invalid_state",
        )

    agents = ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)
    agents_by_key = {a.agent_key: a for a in agents}
    default_agent_id = agents[0].id or ObjectId()
    provider = llm_provider or get_llm_provider()
    lock = threading.Lock()

    specs = _build_standard_pipeline_specs(
        db=target_db,
        org_oid=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        actor_user_id=actor_oid,
        actor_name=actor_name,
        conv_oid=run_doc.conversation_id,
        llm_provider=provider,
        agents_by_key=agents_by_key,
        require_approval=False,  # Gate already reached; we are resolving it now
        step_timeout_seconds=20.0,
        step_max_retries=1,
        approved_reply_override=edited_reply.strip() if edited_reply and edited_reply.strip() else None,
    )
    states = _load_step_states_from_db(db=target_db, org_oid=org_oid, run_id=run_oid, specs=specs)

    gate_state = states.get("approval_gate")
    if not approve:
        if gate_state is not None:
            gate_state.status = ExecutionStatus.CANCELLED
            gate_state.error_message = "Rejected by human operator."
            gate_state.completed_at = utc_now()
            _persist_step_state(
                db=target_db,
                lock=lock,
                org_oid=org_oid,
                run_id=run_oid,
                conv_oid=run_doc.conversation_id,
                default_agent_id=default_agent_id,
                agents_by_key=agents_by_key,
                state=gate_state,
            )
        for s in states.values():
            if s.status == ExecutionStatus.PENDING:
                s.status = ExecutionStatus.CANCELLED
                s.error_message = "Cancelled because approval was rejected."
                s.completed_at = utc_now()
                _persist_step_state(
                    db=target_db,
                    lock=lock,
                    org_oid=org_oid,
                    run_id=run_oid,
                    conv_oid=run_doc.conversation_id,
                    default_agent_id=default_agent_id,
                    agents_by_key=agents_by_key,
                    state=s,
                )

        updated_run = wf_repo.update_by_id(
            org_oid,
            run_oid,
            {
                "status": ExecutionStatus.CANCELLED.value,
                "approval_status": "rejected",
                "completed_at": utc_now(),
                "error_message": "Rejected by human operator.",
            },
        )
        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "orchestration.approval_rejected",
                "resource_type": "workflow_execution",
                "resource_id": str(run_oid),
            },
        )
        steps = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
            org_oid,
            filters={"workflow_execution_id": run_oid},
            sort=[("sequence_order", ASCENDING)],
            limit=100,
        )
        return OrchestrationRunBundle(ok=True, run=updated_run, steps=steps, message="Approval rejected; run cancelled.")

    # Approved: mark gate succeeded and resume remaining pending steps
    if gate_state is not None:
        reply_val = (
            edited_reply.strip()
            if edited_reply and edited_reply.strip()
            else str(states["combine"].output_data.get("draft_reply", ""))
        )
        gate_state.status = ExecutionStatus.SUCCEEDED
        gate_state.attempts = 1
        gate_state.output_data = {"approved": True, "reply": reply_val}
        gate_state.output_preview = "Approved by human operator"
        gate_state.completed_at = utc_now()
        _persist_step_state(
            db=target_db,
            lock=lock,
            org_oid=org_oid,
            run_id=run_oid,
            conv_oid=run_doc.conversation_id,
            default_agent_id=default_agent_id,
            agents_by_key=agents_by_key,
            state=gate_state,
        )

    dag_result = execute_dag(
        specs,
        limits=ExecutionLimits(
            max_steps=run_doc.max_steps,
            max_duration_seconds=run_doc.max_duration_seconds,
            max_tokens=run_doc.max_tokens,
        ),
        initial_states=states,
        on_step_update=lambda st_obj: _persist_step_state(
            db=target_db,
            lock=lock,
            org_oid=org_oid,
            run_id=run_oid,
            conv_oid=run_doc.conversation_id,
            default_agent_id=default_agent_id,
            agents_by_key=agents_by_key,
            state=st_obj,
        ),
    )
    updated_run = _finalize_run_record(
        db=target_db,
        org_oid=org_oid,
        run_id=run_oid,
        actor_oid=actor_oid,
        dag_result=dag_result,
        require_approval=True,
    )
    steps = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_oid},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
    return OrchestrationRunBundle(
        ok=(dag_result.status == ExecutionStatus.SUCCEEDED),
        run=updated_run,
        steps=steps,
        message=(
            "Reply approved, delivered through internal channel, stored, and analytics updated."
            if dag_result.status == ExecutionStatus.SUCCEEDED
            else f"Resume failed: {dag_result.error_message}"
        ),
        error=dag_result.error_message,
    )


def rerun_failed_pipeline_steps(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> OrchestrationRunBundle:
    """Reset failed, timed-out, and downstream cancelled steps to pending and rerun."""
    try:
        require_permission(actor_role, "conversations:reply")
    except PermissionDeniedError as exc:
        return OrchestrationRunBundle(ok=False, run=None, steps=[], message=str(exc), error=str(exc))

    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    run_oid = coerce_object_id(run_id, "run_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    wf_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    run_doc = wf_repo.find_by_id(org_oid, run_oid)
    if run_doc is None or run_doc.conversation_id is None:
        return OrchestrationRunBundle(ok=False, run=None, steps=[], message="Orchestration run not found.", error="not_found")

    agents = ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)
    agents_by_key = {a.agent_key: a for a in agents}
    default_agent_id = agents[0].id or ObjectId()
    provider = llm_provider or get_llm_provider()
    lock = threading.Lock()

    specs = _build_standard_pipeline_specs(
        db=target_db,
        org_oid=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        actor_user_id=actor_oid,
        actor_name=actor_name,
        conv_oid=run_doc.conversation_id,
        llm_provider=provider,
        agents_by_key=agents_by_key,
        require_approval=run_doc.requires_approval,
        step_timeout_seconds=20.0,
        step_max_retries=1,
    )
    states = _load_step_states_from_db(db=target_db, org_oid=org_oid, run_id=run_oid, specs=specs)

    for s in states.values():
        if s.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT, ExecutionStatus.CANCELLED}:
            s.status = ExecutionStatus.PENDING
            s.error_message = None
            s.completed_at = None

    wf_repo.update_by_id(org_oid, run_oid, {"status": ExecutionStatus.RUNNING.value, "error_message": None})

    dag_result = execute_dag(
        specs,
        limits=ExecutionLimits(
            max_steps=run_doc.max_steps,
            max_duration_seconds=run_doc.max_duration_seconds,
            max_tokens=run_doc.max_tokens,
        ),
        initial_states=states,
        on_step_update=lambda st_obj: _persist_step_state(
            db=target_db,
            lock=lock,
            org_oid=org_oid,
            run_id=run_oid,
            conv_oid=run_doc.conversation_id,
            default_agent_id=default_agent_id,
            agents_by_key=agents_by_key,
            state=st_obj,
        ),
    )
    updated_run = _finalize_run_record(
        db=target_db,
        org_oid=org_oid,
        run_id=run_oid,
        actor_oid=actor_oid,
        dag_result=dag_result,
        require_approval=run_doc.requires_approval,
    )
    steps = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_oid},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
    ok_flag = dag_result.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.AWAITING_APPROVAL}
    return OrchestrationRunBundle(
        ok=ok_flag,
        run=updated_run,
        steps=steps,
        message=(
            "Rerun paused at Human Approval Gate."
            if dag_result.status == ExecutionStatus.AWAITING_APPROVAL
            else "Rerun succeeded."
            if dag_result.status == ExecutionStatus.SUCCEEDED
            else f"Rerun {dag_result.status.value}: {dag_result.error_message}"
        ),
        error=dag_result.error_message,
    )


def list_orchestration_runs(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 25,
    db: Database | None = None,
) -> list[WorkflowExecution]:
    """List orchestration pipeline runs strictly scoped to `organization_id`."""
    require_permission(actor_role, "conversations:read")
    target_db = db if db is not None else get_database()
    return WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_many(
        organization_id,
        filters={"pipeline_type": "standard_cx_pipeline"},
        sort=[("created_at", DESCENDING)],
        limit=limit,
    )


def get_orchestration_run_detail(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    db: Database | None = None,
) -> OrchestrationRunBundle | None:
    """Fetch a single orchestration run and its ordered `agent_executions` steps."""
    require_permission(actor_role, "conversations:read")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    run_oid = coerce_object_id(run_id, "run_id")

    run_doc = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_by_id(org_oid, run_oid)
    if run_doc is None:
        return None
    steps = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_oid},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
    return OrchestrationRunBundle(
        ok=run_doc.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.AWAITING_APPROVAL},
        run=run_doc,
        steps=steps,
        message=f"Run status: {run_doc.status.value}",
        error=run_doc.error_message,
    )
