"""Organization-scoped Workflow Builder, condition validation, and DAG execution service."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pydantic import ValidationError
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from ai.agents import AGENT_REGISTRY, CustomerSupportInput, SentimentInput, ensure_seven_agents_for_org
from ai.base_agent import AgentRunContext, ReadOnlyOrgToolbox
from ai.dag_executor import ExecutionLimits, StepOutcome, StepSpec, StepState, execute_dag
from ai.llm_provider import LLMProvider, get_llm_provider
from backend.conversation_service import send_conversation_message
from backend.notification_service import emit_org_notification
from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AgentExecutionRepository,
    AuditLogRepository,
    ConversationRepository,
    DuplicateRecordError,
    NotificationRepository,
    UserRepository,
    WorkflowExecutionRepository,
    WorkflowRepository,
    coerce_object_id,
)
from models.agent import AgentExecution, ExecutionStatus
from models.base import utc_now
from models.conversation import MessageSender, PriorityLevel
from models.operations import Notification
from models.user import UserRole
from models.workflow import (
    Workflow,
    WorkflowCondition,
    WorkflowExecution,
    WorkflowStatus,
    WorkflowStep,
    WorkflowTriggerType,
)

logger = get_logger(__name__)

VALID_CONDITION_FIELDS: frozenset[str] = frozenset(
    {"sentiment", "priority", "channel", "message_contains"}
)
VALID_CONDITION_OPERATORS: frozenset[str] = frozenset(
    {"equals", "not_equals", "contains", "in"}
)
VALID_ACTION_TYPES: frozenset[str] = frozenset(
    {
        "sentiment_analysis",
        "condition_check",
        "set_priority",
        "notify_manager",
        "suggest_reply",
        "manual_approval",
        "deliver_reply",
        "assign_agent",
        "agent_call",
    }
)
EXAMPLE_WORKFLOW_NAME = "Negative Sentiment Escalation & Review"


@dataclass(frozen=True, slots=True)
class WorkflowActionResult:
    """Outcome for workflow create/update/toggle/delete operations."""

    ok: bool
    message: str
    workflow: Workflow | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class WorkflowRunResult:
    """Outcome of triggering or resuming a custom workflow."""

    ok: bool
    message: str
    run: WorkflowExecution | None = None
    steps: list[AgentExecution] = None  # type: ignore[assignment]
    condition_matched: bool = True
    error: str | None = None


def _write_wf_audit(
    db: Database,
    *,
    organization_id: ObjectId,
    actor_id: ObjectId | None,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    try:
        AuditLogRepository(db[col.AUDIT_LOGS]).create(
            organization_id,
            {
                "actor_id": actor_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "details": details or {},
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to write workflow audit (%s): %s", action, exc)


def validate_workflow_definition(
    *,
    trigger_type: str,
    conditions: list[WorkflowCondition],
    steps: list[WorkflowStep],
) -> None:
    """Validate trigger type, condition fields/operators, step action types, and order."""
    allowed_triggers = {t.value for t in WorkflowTriggerType}
    if trigger_type not in allowed_triggers:
        raise ValueError(f"Unsupported trigger '{trigger_type}'. Allowed: {sorted(allowed_triggers)}")

    for cond in conditions:
        if cond.field not in VALID_CONDITION_FIELDS:
            raise ValueError(
                f"Invalid condition field '{cond.field}'. Allowed: {sorted(VALID_CONDITION_FIELDS)}"
            )
        if cond.operator not in VALID_CONDITION_OPERATORS:
            raise ValueError(
                f"Invalid operator '{cond.operator}'. Allowed: {sorted(VALID_CONDITION_OPERATORS)}"
            )

    if not steps:
        raise ValueError("Workflow must contain at least one ordered action step.")
    seen_ids: set[str] = set()
    for step in steps:
        if step.step_id in seen_ids:
            raise ValueError(f"Duplicate workflow step_id '{step.step_id}'.")
        seen_ids.add(step.step_id)
        if step.step_type not in VALID_ACTION_TYPES:
            raise ValueError(
                f"Unsupported step action '{step.step_type}'. Allowed: {sorted(VALID_ACTION_TYPES)}"
            )


def create_workflow(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    name: str,
    description: str = "",
    trigger_type: str = WorkflowTriggerType.MANUAL.value,
    conditions: list[WorkflowCondition] | list[dict[str, Any]] = (),
    steps: list[WorkflowStep] | list[dict[str, Any]] = (),
    assigned_user_id: str | ObjectId | None = None,
    requires_manual_approval: bool = False,
    is_active: bool = True,
    db: Database | None = None,
) -> WorkflowActionResult:
    """Create and validate a tenant-scoped workflow definition."""
    try:
        require_permission(actor_role, "workflows:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        assignee_oid = coerce_object_id(assigned_user_id, "assigned_user_id") if assigned_user_id else None

        parsed_conditions = [
            c if isinstance(c, WorkflowCondition) else WorkflowCondition.model_validate(c)
            for c in conditions
        ]
        parsed_steps = [
            s if isinstance(s, WorkflowStep) else WorkflowStep.model_validate(s)
            for s in steps
        ]
        validate_workflow_definition(
            trigger_type=trigger_type,
            conditions=parsed_conditions,
            steps=parsed_steps,
        )

        target_db = db if db is not None else get_database()
        if assignee_oid is not None:
            assignee = UserRepository(target_db[col.USERS]).find_by_id(org_oid, assignee_oid)
            if assignee is None or not assignee.is_active:
                return WorkflowActionResult(
                    ok=False,
                    message="Assigned team member was not found or is inactive in your organization.",
                    error="invalid_assignee",
                )

        wf = WorkflowRepository(target_db[col.WORKFLOWS]).create(
            org_oid,
            Workflow(
                organization_id=org_oid,
                name=name,
                description=description,
                trigger_type=trigger_type,
                conditions=parsed_conditions,
                assigned_user_id=assignee_oid,
                requires_manual_approval=requires_manual_approval
                or any(s.step_type == "manual_approval" for s in parsed_steps),
                status=WorkflowStatus.ACTIVE if is_active else WorkflowStatus.PAUSED,
                is_active=is_active,
                steps=parsed_steps,
            ),
        )
        _write_wf_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="workflow.created",
            resource_type="workflow",
            resource_id=str(wf.id),
            details={"name": wf.name, "trigger_type": wf.trigger_type, "is_active": wf.is_active},
        )
        return WorkflowActionResult(ok=True, message=f"Workflow '{wf.name}' created.", workflow=wf)
    except PermissionDeniedError as exc:
        return WorkflowActionResult(ok=False, message=str(exc), error="permission_denied")
    except DuplicateRecordError:
        return WorkflowActionResult(
            ok=False,
            message="A workflow with this name already exists in your organization.",
            error="duplicate_name",
        )
    except (ValidationError, ValueError) as exc:
        return WorkflowActionResult(ok=False, message=f"Validation error: {exc}", error="validation_error")
    except (DatabaseConnectionError, PyMongoError) as exc:
        return WorkflowActionResult(ok=False, message=f"Database error: {exc}", error=str(exc))


def toggle_workflow_active(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    workflow_id: str | ObjectId,
    is_active: bool,
    db: Database | None = None,
) -> WorkflowActionResult:
    """Activate or deactivate an organization workflow."""
    try:
        require_permission(actor_role, "workflows:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        wf_oid = coerce_object_id(workflow_id, "workflow_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        target_db = db if db is not None else get_database()
        updated = WorkflowRepository(target_db[col.WORKFLOWS]).update_by_id(
            org_oid,
            wf_oid,
            {
                "is_active": is_active,
                "status": WorkflowStatus.ACTIVE.value if is_active else WorkflowStatus.PAUSED.value,
            },
        )
        if updated is None:
            return WorkflowActionResult(ok=False, message="Workflow not found.", error="not_found")
        _write_wf_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="workflow.status_changed",
            resource_type="workflow",
            resource_id=str(wf_oid),
            details={"is_active": is_active},
        )
        return WorkflowActionResult(
            ok=True,
            message=f"Workflow '{updated.name}' {'activated' if is_active else 'deactivated'}.",
            workflow=updated,
        )
    except PermissionDeniedError as exc:
        return WorkflowActionResult(ok=False, message=str(exc), error="permission_denied")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return WorkflowActionResult(ok=False, message=str(exc), error=str(exc))


def list_workflows(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[Workflow]:
    """List workflows strictly scoped to `organization_id`."""
    require_permission(actor_role, "workflows:read")
    target_db = db if db is not None else get_database()
    return WorkflowRepository(target_db[col.WORKFLOWS]).find_many(
        organization_id,
        sort=[("updated_at", DESCENDING)],
        limit=100,
    )


def create_negative_sentiment_example_workflow(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    notify_user_id: str | ObjectId | None = None,
    db: Database | None = None,
) -> WorkflowActionResult:
    """Idempotently create the standard negative-message -> escalate -> notify -> review workflow."""
    require_permission(actor_role, "workflows:manage")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")

    existing = WorkflowRepository(target_db[col.WORKFLOWS]).find_one(
        org_oid,
        {"name": EXAMPLE_WORKFLOW_NAME},
    )
    if existing is not None:
        return WorkflowActionResult(
            ok=True,
            message=f"Example workflow '{existing.name}' is already configured.",
            workflow=existing,
        )

    steps = [
        WorkflowStep(
            step_id="sentiment_analysis",
            name="Analyze Message Sentiment",
            step_type="sentiment_analysis",
            assigned_agent_key="sentiment_analysis",
            depends_on=[],
        ),
        WorkflowStep(
            step_id="condition_check",
            name="Check Negative Sentiment Condition",
            step_type="condition_check",
            depends_on=["sentiment_analysis"],
        ),
        WorkflowStep(
            step_id="set_priority",
            name="Set High Priority",
            step_type="set_priority",
            depends_on=["condition_check"],
            config={"priority": PriorityLevel.HIGH.value},
        ),
        WorkflowStep(
            step_id="notify_manager",
            name="Notify Manager",
            step_type="notify_manager",
            depends_on=["set_priority"],
            config={"target_user_id": str(notify_user_id) if notify_user_id else None},
        ),
        WorkflowStep(
            step_id="suggest_reply",
            name="Generate Suggested Response",
            step_type="suggest_reply",
            assigned_agent_key="customer_support",
            depends_on=["notify_manager"],
        ),
        WorkflowStep(
            step_id="human_review",
            name="Human Review Gate",
            step_type="manual_approval",
            depends_on=["suggest_reply"],
        ),
        WorkflowStep(
            step_id="deliver_reply",
            name="Deliver Approved Reply",
            step_type="deliver_reply",
            depends_on=["human_review"],
        ),
    ]

    return create_workflow(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        organization_id=org_oid,
        name=EXAMPLE_WORKFLOW_NAME,
        description=(
            "Illustrative automation template: negative customer message -> sentiment analysis -> "
            "high priority -> notify manager -> suggested response -> human review."
        ),
        trigger_type=WorkflowTriggerType.MESSAGE_RECEIVED.value,
        conditions=[
            WorkflowCondition(
                field="sentiment",
                operator="in",
                value=["negative", "frustrated"],
            )
        ],
        steps=steps,
        assigned_user_id=notify_user_id,
        requires_manual_approval=True,
        is_active=True,
        db=target_db,
    )


def _evaluate_conditions(
    conditions: list[WorkflowCondition],
    context_values: dict[str, str],
) -> tuple[bool, str]:
    """Evaluate validated workflow conditions against runtime context."""
    for cond in conditions:
        actual = str(context_values.get(cond.field, "")).lower()
        if cond.operator == "equals":
            expected = str(cond.value).lower()
            if actual != expected:
                return False, f"{cond.field}='{actual}' != '{expected}'"
        elif cond.operator == "not_equals":
            expected = str(cond.value).lower()
            if actual == expected:
                return False, f"{cond.field}='{actual}' == '{expected}'"
        elif cond.operator == "contains":
            needle = str(cond.value).lower()
            if needle not in actual:
                return False, f"'{needle}' not found in {cond.field}"
        elif cond.operator == "in":
            choices = (
                [str(v).lower() for v in cond.value]
                if isinstance(cond.value, list)
                else [v.strip().lower() for v in str(cond.value).split(",")]
            )
            if actual not in choices:
                return False, f"{cond.field}='{actual}' not in {choices}"
    return True, "All conditions matched."


def _build_workflow_step_specs(
    *,
    db: Database,
    org_oid: ObjectId,
    actor_role: UserRole | str,
    actor_user_id: ObjectId | None,
    actor_name: str | None,
    workflow: Workflow,
    conv_oid: ObjectId | None,
    message_text: str,
    llm_provider: LLMProvider,
    bypass_approval: bool = False,
    edited_reply: str | None = None,
) -> list[StepSpec]:
    """Compile `Workflow.steps` into DAG `StepSpec` objects for `execute_dag`."""
    toolbox = ReadOnlyOrgToolbox(organization_id=org_oid, actor_role=actor_role, db=db)
    ctx = AgentRunContext(
        organization_id=org_oid,
        actor_role=actor_role,
        llm_provider=llm_provider,
        toolbox=toolbox,
    )
    conv_repo = ConversationRepository(db[col.CONVERSATIONS])
    notif_repo = NotificationRepository(db[col.NOTIFICATIONS])
    user_repo = UserRepository(db[col.USERS])

    specs: list[StepSpec] = []
    for idx, step in enumerate(workflow.steps):
        deps = (
            tuple(step.depends_on)
            if step.depends_on
            else ((workflow.steps[idx - 1].step_id,) if idx > 0 else ())
        )
        stype = step.step_type

        if stype == "sentiment_analysis":

            def _make_sentiment():
                def _run(_up: dict[str, dict[str, Any]]) -> StepOutcome:
                    text = message_text
                    if not text and conv_oid:
                        conv = conv_repo.find_by_id(org_oid, conv_oid)
                        text = conv.summary if conv else ""
                    res = AGENT_REGISTRY["sentiment_analysis"].execute(
                        context=ctx,
                        raw_input=SentimentInput(
                            text=text or "Customer inquiry",
                            conversation_id=str(conv_oid) if conv_oid else None,
                        ),
                        conversation_id=conv_oid,
                        db=db,
                    )
                    if not res.ok or res.output is None:
                        return StepOutcome(ok=False, error=res.error or "Sentiment analysis failed.")
                    if conv_oid:
                        conv_repo.update_by_id(org_oid, conv_oid, {"sentiment": res.output.sentiment})
                    return StepOutcome(
                        ok=True,
                        output_data=res.output.model_dump(),
                        output_preview=f"Sentiment={res.output.sentiment}, Urgency={res.output.urgency}",
                        prompt_tokens=res.usage.prompt_tokens,
                        completion_tokens=res.usage.completion_tokens,
                    )

                return _run

            runner = _make_sentiment()
            agent_key = "sentiment_analysis"
            agent_name = "Sentiment Analysis Agent"
            is_gate = False

        elif stype == "condition_check":

            def _make_cond():
                def _run(up: dict[str, dict[str, Any]]) -> StepOutcome:
                    sent_out = up.get("sentiment_analysis") or next(
                        (v for v in up.values() if "sentiment" in v), {}
                    )
                    conv = conv_repo.find_by_id(org_oid, conv_oid) if conv_oid else None
                    eval_ctx = {
                        "sentiment": str(sent_out.get("sentiment") or (conv.sentiment if conv else "")),
                        "priority": conv.priority.value if conv else "medium",
                        "channel": conv.channel if conv else "web",
                        "message_contains": message_text,
                    }
                    matched, reason = _evaluate_conditions(workflow.conditions, eval_ctx)
                    if not matched:
                        return StepOutcome(ok=False, error=f"CONDITION_NOT_MET: {reason}")
                    return StepOutcome(
                        ok=True,
                        output_data={"matched": True, **eval_ctx},
                        output_preview=reason,
                    )

                return _run

            runner = _make_cond()
            agent_key = "condition_evaluator"
            agent_name = "Condition Evaluator"
            is_gate = False

        elif stype == "set_priority":
            target_prio = str(step.config.get("priority", PriorityLevel.HIGH.value))

            def _make_prio(prio: str):
                def _run(_up: dict[str, dict[str, Any]]) -> StepOutcome:
                    if not conv_oid:
                        return StepOutcome(ok=False, error="Conversation ID is required to update priority.")
                    conv_repo.update_by_id(org_oid, conv_oid, {"priority": prio})
                    return StepOutcome(
                        ok=True,
                        output_data={"priority": prio},
                        output_preview=f"Set priority={prio}",
                    )

                return _run

            runner = _make_prio(target_prio)
            agent_key = "priority_updater"
            agent_name = "Priority Rule"
            is_gate = False

        elif stype == "notify_manager":
            target_uid = step.config.get("target_user_id") or (
                str(workflow.assigned_user_id) if workflow.assigned_user_id else None
            )

            def _make_notify(uid_hint: str | None):
                def _run(up: dict[str, dict[str, Any]]) -> StepOutcome:
                    recipients = []
                    if uid_hint:
                        u = user_repo.find_by_id(org_oid, uid_hint)
                        if u and u.is_active:
                            recipients.append(u)
                    if not recipients:
                        all_users = user_repo.find_many(org_oid, filters={"is_active": True}, limit=50)
                        recipients = [
                            u
                            for u in all_users
                            if u.role in {UserRole.MANAGER, UserRole.ORG_ADMIN, UserRole.SUPER_ADMIN}
                        ]
                    if not recipients:
                        return StepOutcome(ok=False, error="No active manager or admin found to notify.")

                    sent_info = up.get("sentiment_analysis", {})
                    for r in recipients:
                        assert r.id is not None
                        notif_repo.create(
                            org_oid,
                            Notification(
                                organization_id=org_oid,
                                user_id=r.id,
                                title=f"Workflow Alert: {workflow.name}",
                                body=(
                                    f"Negative/high-priority customer message detected "
                                    f"(sentiment={sent_info.get('sentiment', 'flagged')}). Human review requested."
                                ),
                                level="warning",
                            ),
                        )
                    return StepOutcome(
                        ok=True,
                        output_data={"notified_count": len(recipients)},
                        output_preview=f"Notified {len(recipients)} manager(s)",
                    )

                return _run

            runner = _make_notify(target_uid)
            agent_key = "notifier"
            agent_name = "Manager Notifier"
            is_gate = False

        elif stype == "suggest_reply":

            def _make_suggest():
                def _run(_up: dict[str, dict[str, Any]]) -> StepOutcome:
                    conv = conv_repo.find_by_id(org_oid, conv_oid) if conv_oid else None
                    res = AGENT_REGISTRY["customer_support"].execute(
                        context=ctx,
                        raw_input=CustomerSupportInput(
                            query=message_text or (conv.summary if conv else "Help"),
                            customer_id=str(conv.customer_id) if conv else None,
                            conversation_id=str(conv_oid) if conv_oid else None,
                        ),
                        conversation_id=conv_oid,
                        db=db,
                    )
                    if not res.ok or res.output is None:
                        return StepOutcome(ok=False, error=res.error or "Suggested reply generation failed.")
                    if conv_oid:
                        conv_repo.update_by_id(
                            org_oid,
                            conv_oid,
                            {"ai_suggestion": res.output.suggested_reply},
                        )
                    return StepOutcome(
                        ok=True,
                        output_data={"suggested_reply": res.output.suggested_reply},
                        output_preview=res.output.suggested_reply[:160],
                        prompt_tokens=res.usage.prompt_tokens,
                        completion_tokens=res.usage.completion_tokens,
                    )

                return _run

            runner = _make_suggest()
            agent_key = "customer_support"
            agent_name = "Customer Support Agent"
            is_gate = False

        elif stype == "manual_approval":

            def _make_gate():
                def _run(up: dict[str, dict[str, Any]]) -> StepOutcome:
                    reply_text = edited_reply or str(
                        up.get("suggest_reply", {}).get("suggested_reply", "")
                    )
                    return StepOutcome(
                        ok=True,
                        output_data={"approved": True, "reply": reply_text},
                        output_preview="Approved by human reviewer",
                    )

                return _run

            runner = _make_gate()
            agent_key = "human_review"
            agent_name = "Human Review Gate"
            is_gate = not bypass_approval

        elif stype == "deliver_reply":

            def _make_deliver():
                def _run(up: dict[str, dict[str, Any]]) -> StepOutcome:
                    if not conv_oid:
                        return StepOutcome(ok=False, error="Conversation ID required for delivery.")
                    reply_text = (
                        edited_reply
                        or str(up.get("human_review", {}).get("reply") or up.get("suggest_reply", {}).get("suggested_reply") or "").strip()
                    )
                    if not reply_text:
                        return StepOutcome(ok=False, error="No reply text available to deliver.")
                    send_res = send_conversation_message(
                        actor_role=actor_role,
                        actor_user_id=actor_user_id,
                        actor_name=actor_name or "Workflow Automation",
                        organization_id=org_oid,
                        conversation_id=conv_oid,
                        sender_type=MessageSender.AGENT,
                        content=reply_text,
                        channel="simulator",
                        db=db,
                    )
                    if not send_res.ok:
                        return StepOutcome(ok=False, error=send_res.message)
                    return StepOutcome(
                        ok=True,
                        output_data={"delivered_reply": reply_text},
                        output_preview=f"Delivered reply ({len(reply_text)} chars)",
                    )

                return _run

            runner = _make_deliver()
            agent_key = "channel_delivery"
            agent_name = "Internal Channel Adapter"
            is_gate = False

        else:
            agent_k = step.assigned_agent_key or "customer_support"

            def _make_generic(ak: str):
                def _run(_up: dict[str, dict[str, Any]]) -> StepOutcome:
                    if ak == "customer_support":
                        res = AGENT_REGISTRY[ak].execute(
                            context=ctx,
                            raw_input=CustomerSupportInput(
                                query=message_text or step.name,
                                conversation_id=str(conv_oid) if conv_oid else None,
                            ),
                            conversation_id=conv_oid,
                            db=db,
                        )
                        if not res.ok:
                            return StepOutcome(ok=False, error=res.error)
                        return StepOutcome(ok=True, output_data=res.output.model_dump() if res.output else {})
                    return StepOutcome(ok=True, output_preview=f"Executed {step.name}")

                return _run

            runner = _make_generic(agent_k)
            agent_key = agent_k
            agent_name = step.name
            is_gate = False

        specs.append(
            StepSpec(
                step_id=step.step_id,
                name=step.name,
                agent_key=agent_key,
                agent_name=agent_name,
                depends_on=deps,
                runner=runner,
                timeout_seconds=20.0,
                max_retries=0 if stype == "condition_check" else 1,
                is_approval_gate=is_gate,
            )
        )
    return specs


def trigger_workflow(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    workflow_id: str | ObjectId,
    conversation_id: str | ObjectId | None = None,
    message_text: str = "",
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> WorkflowRunResult:
    """Execute a custom workflow via the DAG orchestration engine and log results."""
    try:
        require_permission(actor_role, "workflows:read")
    except PermissionDeniedError as exc:
        return WorkflowRunResult(ok=False, message=str(exc), steps=[], error=str(exc))

    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    wf_oid = coerce_object_id(workflow_id, "workflow_id")
    conv_oid = coerce_object_id(conversation_id, "conversation_id") if conversation_id else None
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    workflow = WorkflowRepository(target_db[col.WORKFLOWS]).find_by_id(org_oid, wf_oid)
    if workflow is None:
        return WorkflowRunResult(ok=False, message="Workflow not found.", steps=[], error="not_found")

    agents = ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)
    agents_by_key = {a.agent_key: a for a in agents}
    default_agent_id = agents[0].id or ObjectId()
    provider = llm_provider or get_llm_provider()

    wf_exec_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    run_doc = wf_exec_repo.create(
        org_oid,
        WorkflowExecution(
            organization_id=org_oid,
            workflow_id=wf_oid,
            triggered_by=actor_oid,
            conversation_id=conv_oid,
            run_name=workflow.name,
            pipeline_type="custom_workflow",
            status=ExecutionStatus.RUNNING,
            requires_approval=workflow.requires_manual_approval,
            context_snapshot={"message_text": message_text},
            started_at=utc_now(),
        ),
    )
    assert run_doc.id is not None
    run_id = run_doc.id

    specs = _build_workflow_step_specs(
        db=target_db,
        org_oid=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        actor_user_id=actor_oid,
        actor_name=actor_name,
        workflow=workflow,
        conv_oid=conv_oid,
        message_text=message_text,
        llm_provider=provider,
    )

    lock = threading.Lock()

    def _on_step(state: StepState) -> None:
        with lock:
            repo = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS])
            agent_doc = agents_by_key.get(state.agent_key)
            agent_oid = agent_doc.id if (agent_doc and agent_doc.id) else default_agent_id
            existing = repo.find_one(org_oid, {"workflow_execution_id": run_id, "step_id": state.step_id})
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

    dag_res = execute_dag(specs, limits=ExecutionLimits(), on_step_update=_on_step)

    cond_not_met = bool(dag_res.error_message and "CONDITION_NOT_MET:" in dag_res.error_message)
    final_status = (
        ExecutionStatus.CANCELLED
        if cond_not_met
        else dag_res.status
    )
    suggest_step = next((s for s in dag_res.steps if s.step_id == "suggest_reply"), None)
    pending_reply = (
        str(suggest_step.output_data.get("suggested_reply", ""))
        if suggest_step and suggest_step.status == ExecutionStatus.SUCCEEDED
        else None
    )

    is_paused = final_status == ExecutionStatus.AWAITING_APPROVAL
    updates: dict[str, Any] = {
        "status": final_status.value,
        "current_step_id": dag_res.awaiting_step_id,
        "total_tokens": dag_res.total_tokens,
        "error_message": dag_res.error_message,
        "approval_status": "pending_approval" if is_paused else "not_required",
        "pending_reply": pending_reply,
        "step_results": [
            {"step_id": s.step_id, "name": s.name, "status": s.status.value, "error": s.error_message}
            for s in dag_res.steps
        ],
    }
    if not is_paused:
        updates["completed_at"] = utc_now()

    updated_run = wf_exec_repo.update_by_id(org_oid, run_id, updates)
    has_notify_step = any(s.step_type == "notify_manager" for s in workflow.steps)
    if is_paused and not has_notify_step:
        emit_org_notification(
            target_db,
            organization_id=org_oid,
            title=f"Approval required: {workflow.name}",
            body=f"Workflow run '{run_id}' paused at human review gate.",
            level="warning",
            preferred_user_id=actor_oid,
        )
    elif final_status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}:
        emit_org_notification(
            target_db,
            organization_id=org_oid,
            title=f"Workflow failed: {workflow.name}",
            body=(dag_res.error_message or "Workflow execution encountered an error.")[:500],
            level="error",
            preferred_user_id=actor_oid,
        )
    steps_out = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS]).find_many(
        org_oid,
        filters={"workflow_execution_id": run_id},
        sort=[("sequence_order", ASCENDING)],
        limit=100,
    )
    _write_wf_audit(
        target_db,
        organization_id=org_oid,
        actor_id=actor_oid,
        action=f"workflow.run_{final_status.value}",
        resource_type="workflow_execution",
        resource_id=str(run_id),
        details={"workflow_name": workflow.name, "condition_matched": not cond_not_met},
    )

    ok_flag = final_status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.AWAITING_APPROVAL} or cond_not_met
    msg = (
        f"Workflow '{workflow.name}' paused for human review."
        if is_paused
        else f"Workflow '{workflow.name}' skipped downstream actions (condition not met)."
        if cond_not_met
        else f"Workflow '{workflow.name}' completed."
        if final_status == ExecutionStatus.SUCCEEDED
        else f"Workflow '{workflow.name}' failed: {dag_res.error_message}"
    )
    return WorkflowRunResult(
        ok=ok_flag,
        message=msg,
        run=updated_run,
        steps=steps_out,
        condition_matched=not cond_not_met,
        error=None if cond_not_met else dag_res.error_message,
    )


def approve_workflow_run(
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
) -> WorkflowRunResult:
    """Approve or reject a workflow run paused at a manual approval step."""
    require_permission(actor_role, "conversations:reply")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    run_oid = coerce_object_id(run_id, "run_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

    wf_exec_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
    run_doc = wf_exec_repo.find_by_id(org_oid, run_oid)
    if run_doc is None:
        return WorkflowRunResult(ok=False, message="Workflow run not found.", steps=[], error="not_found")
    workflow = WorkflowRepository(target_db[col.WORKFLOWS]).find_by_id(org_oid, run_doc.workflow_id)
    if workflow is None:
        return WorkflowRunResult(ok=False, message="Workflow definition not found.", steps=[], error="not_found")

    exec_repo = AgentExecutionRepository(target_db[col.AGENT_EXECUTIONS])
    persisted = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_oid}, sort=[("sequence_order", ASCENDING)], limit=100)

    if not approve:
        for s in persisted:
            if s.id is not None and s.status in {ExecutionStatus.AWAITING_APPROVAL, ExecutionStatus.PENDING}:
                exec_repo.update_by_id(org_oid, s.id, {"status": ExecutionStatus.CANCELLED.value, "error_message": "Rejected by human reviewer."})
        updated = wf_exec_repo.update_by_id(
            org_oid,
            run_oid,
            {"status": ExecutionStatus.CANCELLED.value, "approval_status": "rejected", "completed_at": utc_now()},
        )
        return WorkflowRunResult(ok=True, message="Workflow approval rejected.", run=updated, steps=persisted)

    specs = _build_workflow_step_specs(
        db=target_db,
        org_oid=org_oid,
        actor_role=actor_role or UserRole.SUPPORT_AGENT,
        actor_user_id=actor_oid,
        actor_name=actor_name,
        workflow=workflow,
        conv_oid=run_doc.conversation_id,
        message_text=str(run_doc.context_snapshot.get("message_text", "")),
        llm_provider=llm_provider or get_llm_provider(),
        bypass_approval=True,
        edited_reply=edited_reply,
    )
    by_id = {s.step_id: s for s in persisted if s.step_id}
    states: dict[str, StepState] = {}
    for idx, spec in enumerate(specs, start=1):
        rec = by_id.get(spec.step_id)
        if rec is None:
            states[spec.step_id] = StepState(spec.step_id, spec.name, spec.agent_key, spec.agent_name, idx, spec.depends_on)
        else:
            status = ExecutionStatus.SUCCEEDED if rec.status == ExecutionStatus.AWAITING_APPROVAL else rec.status
            out_data = {"approved": True, "reply": edited_reply or run_doc.pending_reply or ""} if rec.status == ExecutionStatus.AWAITING_APPROVAL else dict(rec.output_data)
            states[spec.step_id] = StepState(
                step_id=spec.step_id,
                name=rec.step_name or spec.name,
                agent_key=rec.agent_key or spec.agent_key,
                agent_name=rec.agent_name or spec.agent_name,
                sequence_order=rec.sequence_order or idx,
                depends_on=tuple(rec.depends_on) or spec.depends_on,
                status=status,
                attempts=rec.attempts or 1,
                latency_ms=rec.latency_ms,
                prompt_tokens=rec.prompt_tokens,
                completion_tokens=rec.completion_tokens,
                output_data=out_data,
                output_preview="Approved by human reviewer" if rec.status == ExecutionStatus.AWAITING_APPROVAL else rec.output_preview,
                error_message=rec.error_message,
            )

    lock = threading.Lock()
    agents_by_key = {a.agent_key: a for a in ensure_seven_agents_for_org(organization_id=org_oid, db=target_db)}
    default_agent_id = next(iter(agents_by_key.values())).id or ObjectId()

    def _on_step(state: StepState) -> None:
        with lock:
            existing = exec_repo.find_one(org_oid, {"workflow_execution_id": run_oid, "step_id": state.step_id})
            fields = {
                "status": state.status.value,
                "attempts": state.attempts,
                "latency_ms": state.latency_ms,
                "output_preview": state.output_preview,
                "output_data": state.output_data,
                "completed_at": state.completed_at,
                "error_message": state.error_message,
            }
            if existing is not None and existing.id is not None:
                exec_repo.update_by_id(org_oid, existing.id, fields)
            else:
                exec_repo.create(
                    org_oid,
                    AgentExecution(
                        organization_id=org_oid,
                        agent_id=default_agent_id,
                        conversation_id=run_doc.conversation_id,
                        workflow_execution_id=run_oid,
                        step_id=state.step_id,
                        step_name=state.name,
                        agent_key=state.agent_key,
                        agent_name=state.agent_name,
                        sequence_order=state.sequence_order,
                        depends_on=list(state.depends_on),
                        **fields,
                    ),
                )

    dag_res = execute_dag(specs, limits=ExecutionLimits(), initial_states=states, on_step_update=_on_step)
    updated = wf_exec_repo.update_by_id(
        org_oid,
        run_oid,
        {
            "status": dag_res.status.value,
            "approval_status": "approved" if dag_res.status == ExecutionStatus.SUCCEEDED else "error",
            "completed_at": utc_now(),
            "error_message": dag_res.error_message,
        },
    )
    final_steps = exec_repo.find_many(org_oid, filters={"workflow_execution_id": run_oid}, sort=[("sequence_order", ASCENDING)], limit=100)
    return WorkflowRunResult(
        ok=(dag_res.status == ExecutionStatus.SUCCEEDED),
        message="Workflow reply approved and delivered." if dag_res.status == ExecutionStatus.SUCCEEDED else f"Resume failed: {dag_res.error_message}",
        run=updated,
        steps=final_steps,
        error=dag_res.error_message,
    )


def evaluate_and_trigger_message_workflows(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    message_content: str,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> list[WorkflowRunResult]:
    """Fire active message-triggered workflows in `organization_id` for a simulated customer message."""
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    active_wfs = WorkflowRepository(target_db[col.WORKFLOWS]).find_many(
        org_oid,
        filters={"is_active": True},
        limit=50,
    )
    results: list[WorkflowRunResult] = []
    for wf in active_wfs:
        if wf.trigger_type not in {
            WorkflowTriggerType.MESSAGE_RECEIVED.value,
            WorkflowTriggerType.NEGATIVE_MESSAGE.value,
        }:
            continue
        assert wf.id is not None
        res = trigger_workflow(
            actor_role=actor_role,
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            organization_id=org_oid,
            workflow_id=wf.id,
            conversation_id=conversation_id,
            message_text=message_content,
            llm_provider=llm_provider,
            db=target_db,
        )
        results.append(res)
    return results


def list_workflow_executions(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 25,
    db: Database | None = None,
) -> list[WorkflowExecution]:
    """List custom workflow execution logs scoped to `organization_id`."""
    require_permission(actor_role, "workflows:read")
    target_db = db if db is not None else get_database()
    return WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_many(
        organization_id,
        filters={"pipeline_type": "custom_workflow"},
        sort=[("created_at", DESCENDING)],
        limit=limit,
    )
