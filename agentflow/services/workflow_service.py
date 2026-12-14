"""Safe structured Workflow Automation engine: AST condition guard, SSRF protection, dry-run & triggers."""

from __future__ import annotations

import ast
import ipaddress
import json
import socket
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from urllib.parse import urlparse

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.notification_service import create_notification, emit_org_notification
from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from config.settings import Settings, load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AgentExecutionRepository,
    AIAgentRepository,
    AuditLogRepository,
    ConversationRepository,
    DuplicateRecordError,
    WorkflowExecutionRepository,
    WorkflowRepository,
    coerce_object_id,
)
from models.agent import AgentExecution, ExecutionStatus
from models.base import utc_now
from models.conversation import ConversationStatus, PriorityLevel
from models.user import UserRole
from models.workflow import (
    Workflow,
    WorkflowCondition,
    WorkflowExecution,
    WorkflowStatus,
    WorkflowStep,
    WorkflowTriggerType,
)
from services.agent_service import run_agent_test
from services.ai_service import AIService
from services.billing_service import PlanLimitExceededError, enforce_plan_limit
from services.email_service import send_transactional_email

logger = get_logger(__name__)

MAX_CONDITION_EXPRESSION_LENGTH = 400
_ALLOWED_AST_NODES: tuple[type[ast.AST], ...] = (
    ast.Expression,
    ast.BoolOp,
    ast.UnaryOp,
    ast.Compare,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.List,
    ast.Tuple,
    ast.And,
    ast.Or,
    ast.Not,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
)

WORKFLOW_TRIGGER_TYPES: tuple[str, ...] = (
    WorkflowTriggerType.MANUAL.value,
    WorkflowTriggerType.NEW_ENQUIRY.value,
    WorkflowTriggerType.NEW_CONVERSATION.value,
    WorkflowTriggerType.WEBHOOK.value,
)

WORKFLOW_ACTION_TYPES: tuple[str, ...] = (
    "assign_conversation",
    "update_status_or_priority",
    "create_notification",
    "call_agent",
    "send_email",
    "outbound_webhook",
    "agent_assignment",
    "approval_gate",
)


class UnsafeConditionError(ValueError):
    """Raised when a workflow condition expression attempts unsafe syntax or disallowed AST nodes."""


class SSRFProtectionError(ValueError):
    """Raised when an outbound webhook URL violates HTTPS, allowlist, or private-IP SSRF rules."""


def validate_safe_condition(expression: str) -> ast.Expression:
    """Parse and strictly validate a condition expression without ever calling `eval()`."""
    cleaned = (expression or "").strip()
    if not cleaned:
        raise UnsafeConditionError("Condition expression cannot be empty.")
    if len(cleaned) > MAX_CONDITION_EXPRESSION_LENGTH:
        raise UnsafeConditionError(
            f"Condition expression exceeds {MAX_CONDITION_EXPRESSION_LENGTH} characters."
        )
    if "__" in cleaned:
        raise UnsafeConditionError("Dunder attributes or names are forbidden in condition expressions.")

    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise UnsafeConditionError(f"Invalid condition syntax: {exc.msg}") from exc

    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_AST_NODES):
            raise UnsafeConditionError(
                f"Disallowed expression construct '{type(node).__name__}' in workflow condition."
            )
    return tree


def _eval_ast_node(node: ast.AST, context: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, context)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "True":
            return True
        if node.id == "False":
            return False
        if node.id == "None":
            return None
        return context.get(node.id)
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval_ast_node(el, context) for el in node.elts]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not bool(_eval_ast_node(node.operand, context))
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(bool(_eval_ast_node(v, context)) for v in node.values)
        if isinstance(node.op, ast.Or):
            return any(bool(_eval_ast_node(v, context)) for v in node.values)
        raise UnsafeConditionError("Unsupported boolean operator.")
    if isinstance(node, ast.Compare):
        left = _eval_ast_node(node.left, context)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = _eval_ast_node(comparator, context)
            if isinstance(op, ast.Eq):
                matched = left == right
            elif isinstance(op, ast.NotEq):
                matched = left != right
            elif isinstance(op, ast.In):
                matched = left in right if right is not None else False
            elif isinstance(op, ast.NotIn):
                matched = left not in right if right is not None else True
            elif isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                if left is None or right is None:
                    matched = False
                elif isinstance(op, ast.Lt):
                    matched = left < right
                elif isinstance(op, ast.LtE):
                    matched = left <= right
                elif isinstance(op, ast.Gt):
                    matched = left > right
                else:
                    matched = left >= right
            else:
                raise UnsafeConditionError("Unsupported comparison operator.")
            if not matched:
                return False
            left = right
        return True
    raise UnsafeConditionError(f"Unsupported AST node: {type(node).__name__}")


def safe_eval_condition(expression: str | None, context: Mapping[str, Any]) -> bool:
    """Safely evaluate a validated condition string against `context` (never uses `eval()`)."""
    if not expression or not expression.strip():
        return True
    tree = validate_safe_condition(expression)
    return bool(_eval_ast_node(tree, context))


def _default_dns_resolver(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos if info[4]]


def _is_blocked_ip(ip_text: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_text.split("%")[0])
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _domain_matches_allowlist(hostname: str, allowed_domains: list[str] | tuple[str, ...]) -> bool:
    host = hostname.strip().lower().rstrip(".")
    for raw in allowed_domains:
        pat = raw.strip().lower().lstrip(".")
        if not pat:
            continue
        if host == pat or host.endswith(f".{pat}"):
            return True
    return False


def validate_outbound_webhook_url(
    url: str,
    *,
    allowed_domains: list[str] | tuple[str, ...] = (),
    resolver: Callable[[str, int], list[str]] | None = None,
) -> str:
    """Validate outbound webhook URL against HTTPS, domain allowlist, and SSRF IP blocks."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise SSRFProtectionError("Outbound webhooks must use HTTPS.")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise SSRFProtectionError("Outbound webhook URL is missing a hostname.")

    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith((".local", ".internal")):
        raise SSRFProtectionError(f"Blocked internal/local hostname '{hostname}'.")

    # Block direct private/loopback/link-local IP literals immediately
    try:
        ipaddress.ip_address(hostname)
        if _is_blocked_ip(hostname):
            raise SSRFProtectionError(f"Blocked non-public IP address '{hostname}'.")
    except ValueError:
        pass

    if not allowed_domains:
        raise SSRFProtectionError(
            "Outbound webhook blocked: configure at least one allowed domain in the workflow allowlist."
        )
    if not _domain_matches_allowlist(hostname, allowed_domains):
        raise SSRFProtectionError(
            f"Domain '{hostname}' is not in the workflow's allowed webhook domains."
        )

    resolve_fn = resolver or _default_dns_resolver
    port = parsed.port or 443
    try:
        ips = resolve_fn(hostname, port)
    except OSError as exc:
        raise SSRFProtectionError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    if not ips:
        raise SSRFProtectionError(f"Hostname '{hostname}' resolved to zero IP addresses.")
    for ip in ips:
        if _is_blocked_ip(ip):
            raise SSRFProtectionError(
                f"SSRF blocked: '{hostname}' resolved to restricted IP '{ip}'."
            )
    return cleaned


def validate_workflow_definition(
    *,
    steps: list[WorkflowStep],
    condition_expression: str | None = None,
    allowed_webhook_domains: list[str] | tuple[str, ...] = (),
    resolver: Callable[[str, int], list[str]] | None = None,
) -> None:
    """Validate non-empty workflow steps, no cycles, safe condition syntax, and webhook allowlist."""
    if not steps:
        raise ValueError("Workflow must contain at least one step (empty workflows cannot be saved or activated).")

    ids = [s.step_id for s in steps]
    if len(ids) != len(set(ids)):
        raise ValueError("Workflow step_id values must be unique.")

    step_set = set(ids)
    # Build adjacency graph from depends_on + next_step_id
    adj: dict[str, list[str]] = {sid: [] for sid in ids}
    for s in steps:
        for dep in s.depends_on:
            if dep not in step_set:
                raise ValueError(f"Step '{s.step_id}' depends on unknown step '{dep}'.")
            if dep == s.step_id:
                raise ValueError(f"Cycle detected: step '{s.step_id}' depends on itself.")
            adj[dep].append(s.step_id)
        if s.next_step_id:
            if s.next_step_id not in step_set:
                raise ValueError(f"Step '{s.step_id}' links to unknown next_step_id '{s.next_step_id}'.")
            adj[s.step_id].append(s.next_step_id)

    # Cycle detection via 3-color DFS
    state: dict[str, int] = {sid: 0 for sid in ids}  # 0=unvisited, 1=visiting, 2=done

    def _dfs(node: str) -> None:
        state[node] = 1
        for nxt in adj[node]:
            if state[nxt] == 1:
                raise ValueError(f"Cycle detected involving step '{nxt}'.")
            if state[nxt] == 0:
                _dfs(nxt)
        state[node] = 2

    for sid in ids:
        if state[sid] == 0:
            _dfs(sid)

    if condition_expression and condition_expression.strip():
        validate_safe_condition(condition_expression)

    for s in steps:
        if s.step_type == "outbound_webhook":
            url = str(s.config.get("url", "")).strip()
            validate_outbound_webhook_url(
                url,
                allowed_domains=list(allowed_webhook_domains),
                resolver=resolver,
            )


@dataclass(frozen=True, slots=True)
class WorkflowResult:
    """Outcome of workflow CRUD or activation."""

    ok: bool
    message: str
    workflow: Workflow | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class WorkflowExecutionResult:
    """Outcome of running, dry-running, or approving a workflow."""

    ok: bool
    message: str
    run: WorkflowExecution | None = None
    condition_matched: bool = True
    step_logs: list[dict[str, Any]] = None  # type: ignore[assignment]
    error: str | None = None


def create_structured_workflow(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    name: str,
    description: str = "",
    trigger_type: str = WorkflowTriggerType.MANUAL.value,
    condition_expression: str | None = None,
    conditions: list[WorkflowCondition] | None = None,
    allowed_webhook_domains: list[str] | None = None,
    steps: list[WorkflowStep] | None = None,
    is_active: bool = False,
    resolver: Callable[[str, int], list[str]] | None = None,
    db: Database | None = None,
) -> WorkflowResult:
    """Validate and create a structured workflow inside `organization_id`."""
    try:
        require_permission(actor_role, "workflows:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        step_list = list(steps or [])
        domains = [d.strip().lower() for d in (allowed_webhook_domains or []) if d.strip()]
        validate_workflow_definition(
            steps=step_list,
            condition_expression=condition_expression,
            allowed_webhook_domains=domains,
            resolver=resolver,
        )

        target_db = db if db is not None else get_database()
        enforce_plan_limit(target_db, organization_id=org_oid, limit_type="workflows")
        wf = WorkflowRepository(target_db[col.WORKFLOWS]).create(
            org_oid,
            Workflow(
                organization_id=org_oid,
                name=name.strip(),
                description=description.strip(),
                trigger_type=trigger_type.strip(),
                condition_expression=condition_expression.strip() if condition_expression else None,
                conditions=list(conditions or []),
                allowed_webhook_domains=domains,
                requires_manual_approval=any(s.step_type == "approval_gate" for s in step_list),
                status=WorkflowStatus.ACTIVE if is_active else WorkflowStatus.PAUSED,
                is_active=is_active,
                steps=step_list,
            ),
        )
        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "workflow.created",
                "resource_type": "workflow",
                "resource_id": str(wf.id),
                "details": {"name": wf.name, "trigger_type": wf.trigger_type, "is_active": is_active},
            },
        )
        return WorkflowResult(ok=True, message=f"Workflow '{wf.name}' saved.", workflow=wf)
    except PlanLimitExceededError as exc:
        return WorkflowResult(ok=False, message=str(exc), error="plan_limit_exceeded")
    except PermissionDeniedError as exc:
        return WorkflowResult(ok=False, message=str(exc), error="permission_denied")
    except DuplicateRecordError:
        return WorkflowResult(ok=False, message=f"Workflow '{name}' already exists.", error="duplicate_name")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return WorkflowResult(ok=False, message=str(exc), error=str(exc))


def set_workflow_active(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    workflow_id: str | ObjectId,
    is_active: bool,
    db: Database | None = None,
) -> WorkflowResult:
    """Activate or deactivate a workflow after re-verifying permissions & validity."""
    try:
        require_permission(actor_role, "workflows:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        wf_oid = coerce_object_id(workflow_id, "workflow_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()
        repo = WorkflowRepository(target_db[col.WORKFLOWS])
        existing = repo.find_by_id(org_oid, wf_oid)
        if existing is None:
            return WorkflowResult(ok=False, message="Workflow not found in your organization.", error="not_found")
        if is_active:
            validate_workflow_definition(
                steps=existing.steps,
                condition_expression=existing.condition_expression,
                allowed_webhook_domains=existing.allowed_webhook_domains,
            )
        updated = repo.update_by_id(
            org_oid,
            wf_oid,
            {
                "is_active": is_active,
                "status": WorkflowStatus.ACTIVE.value if is_active else WorkflowStatus.PAUSED.value,
            },
        )
        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "workflow.status_changed",
                "resource_type": "workflow",
                "resource_id": str(wf_oid),
                "details": {"is_active": is_active},
            },
        )
        return WorkflowResult(
            ok=True,
            message=f"Workflow '{existing.name}' {'activated' if is_active else 'deactivated'}.",
            workflow=updated,
        )
    except PermissionDeniedError as exc:
        return WorkflowResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return WorkflowResult(ok=False, message=str(exc), error=str(exc))


def _execute_workflow_steps(
    *,
    db: Database,
    org_oid: ObjectId,
    actor_oid: ObjectId | None,
    actor_role: UserRole | str,
    workflow: Workflow,
    run_id: ObjectId,
    start_index: int,
    event_context: dict[str, Any],
    approved_step_ids: set[str],
    dry_run: bool,
    ai_service: AIService,
    settings: Settings,
    resolver: Callable[[str, int], list[str]] | None = None,
    http_post: Callable[[str, bytes, float], tuple[int, str]] | None = None,
) -> WorkflowExecutionResult:
    wf_exec_repo = WorkflowExecutionRepository(db[col.WORKFLOW_EXECUTIONS])
    step_logs: list[dict[str, Any]] = list(
        (wf_exec_repo.find_by_id(org_oid, run_id) or WorkflowExecution(organization_id=org_oid, workflow_id=workflow.id or ObjectId())).step_results
    )

    for idx in range(start_index, len(workflow.steps)):
        step = workflow.steps[idx]
        t0 = time.perf_counter()

        if step.step_type == "approval_gate" and step.step_id not in approved_step_ids:
            if dry_run:
                step_logs.append(
                    {
                        "step_id": step.step_id,
                        "name": step.name,
                        "step_type": step.step_type,
                        "status": "dry_run_simulated",
                        "detail": "DRY RUN — would pause at human approval gate.",
                        "duration_ms": 1,
                    }
                )
                continue

            step_logs.append(
                {
                    "step_id": step.step_id,
                    "name": step.name,
                    "step_type": step.step_type,
                    "status": ExecutionStatus.AWAITING_APPROVAL.value,
                    "detail": "Paused at workflow approval gate.",
                    "duration_ms": 0,
                }
            )
            paused_run = wf_exec_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "status": ExecutionStatus.AWAITING_APPROVAL.value,
                    "current_step_id": step.step_id,
                    "requires_approval": True,
                    "approval_status": "pending_approval",
                    "step_results": step_logs,
                    "context_snapshot": {
                        "event_context": event_context,
                        "resume_index": idx,
                        "approved_step_ids": sorted(approved_step_ids),
                    },
                },
            )
            emit_org_notification(
                db,
                organization_id=org_oid,
                title=f"Workflow Approval Required: {workflow.name}",
                body=f"Step '{step.name}' paused and awaits approval.",
                level="warning",
                preferred_user_id=actor_oid,
            )
            return WorkflowExecutionResult(
                ok=True,
                message=f"Workflow '{workflow.name}' paused for human approval at '{step.name}'.",
                run=paused_run,
                condition_matched=True,
                step_logs=step_logs,
            )

        status_val = ExecutionStatus.SUCCEEDED.value
        detail = ""
        err_msg: str | None = None

        if dry_run:
            detail = f"DRY RUN — simulated '{step.step_type}' with config {step.config}"
            if step.step_type == "outbound_webhook":
                try:
                    validate_outbound_webhook_url(
                        str(step.config.get("url", "")),
                        allowed_domains=workflow.allowed_webhook_domains,
                        resolver=resolver,
                    )
                    detail = f"DRY RUN — outbound webhook URL validated ({step.config.get('url')})"
                except SSRFProtectionError as exc:
                    status_val = ExecutionStatus.FAILED.value
                    err_msg = str(exc)
                    detail = err_msg
        else:
            try:
                if step.step_type == "assign_conversation":
                    conv_id = event_context.get("conversation_id")
                    target_uid = step.config.get("user_id")
                    if not conv_id or not target_uid:
                        raise ValueError("assign_conversation requires conversation_id in context and user_id in step config.")
                    ConversationRepository(db[col.CONVERSATIONS]).update_by_id(
                        org_oid,
                        coerce_object_id(conv_id, "conversation_id"),
                        {"assigned_user_id": coerce_object_id(target_uid, "user_id")},
                    )
                    detail = f"Assigned conversation {conv_id} to user {target_uid}."

                elif step.step_type == "update_status_or_priority":
                    conv_id = event_context.get("conversation_id")
                    patch: dict[str, Any] = {}
                    if step.config.get("status"):
                        patch["status"] = ConversationStatus(str(step.config["status"]).lower()).value
                    if step.config.get("priority"):
                        patch["priority"] = PriorityLevel(str(step.config["priority"]).lower()).value
                    if conv_id and patch:
                        ConversationRepository(db[col.CONVERSATIONS]).update_by_id(
                            org_oid,
                            coerce_object_id(conv_id, "conversation_id"),
                            patch,
                        )
                        detail = f"Updated conversation {conv_id}: {patch}"
                    else:
                        detail = f"Recorded target state update {patch} (no conversation_id in event context)."

                elif step.step_type == "create_notification":
                    title = str(step.config.get("title") or f"Workflow Alert: {workflow.name}")
                    body = str(step.config.get("body") or f"Triggered on {workflow.trigger_type}: {event_context.get('subject', '')}")
                    level = str(step.config.get("level") or "info")
                    target_uid = step.config.get("user_id") or actor_oid
                    if target_uid:
                        create_notification(
                            organization_id=org_oid,
                            user_id=target_uid,
                            title=title,
                            body=body,
                            level=level,
                            db=db,
                        )
                    else:
                        emit_org_notification(db, organization_id=org_oid, title=title, body=body, level=level)
                    detail = f"Notification created: {title}"

                elif step.step_type in {"call_agent", "agent_assignment"}:
                    agent_id = step.config.get("agent_id") or (str(step.agent_id) if step.agent_id else "")
                    if not agent_id:
                        raise ValueError(f"{step.step_type} requires agent_id in step config.")
                    prompt_text = str(
                        step.config.get("instruction")
                        or event_context.get("message")
                        or f"Process event: {event_context}"
                    )
                    ag_res = run_agent_test(
                        actor_role=actor_role,
                        actor_user_id=actor_oid,
                        organization_id=org_oid,
                        agent_id=agent_id,
                        user_input=prompt_text,
                        ai_service=ai_service,
                        db=db,
                    )
                    if not ag_res.ok:
                        raise RuntimeError(ag_res.error or f"Agent execution failed ({ag_res.status}).")
                    event_context["last_agent_output"] = ag_res.output
                    detail = f"Agent output ({ag_res.status}): {ag_res.output[:140]}"

                elif step.step_type == "send_email":
                    to_email = str(step.config.get("to_email") or event_context.get("email") or "").strip()
                    if not to_email:
                        raise ValueError("send_email requires 'to_email' in config or 'email' in event context.")
                    email_res = send_transactional_email(
                        to_email=to_email,
                        subject=str(step.config.get("subject") or f"[AgentFlow] {workflow.name}"),
                        body=str(step.config.get("body") or f"Workflow event update:\n{event_context}"),
                        settings=settings,
                    )
                    detail = f"Email status='{email_res.status}': {email_res.detail}"
                    if email_res.status == "failed":
                        raise RuntimeError(email_res.detail)

                elif step.step_type == "outbound_webhook":
                    target_url = validate_outbound_webhook_url(
                        str(step.config.get("url", "")),
                        allowed_domains=workflow.allowed_webhook_domains,
                        resolver=resolver,
                    )
                    timeout_s = min(15.0, max(1.0, float(step.config.get("timeout_seconds", 5.0))))
                    body_bytes = json.dumps(
                        {
                            "workflow_id": str(workflow.id),
                            "workflow_name": workflow.name,
                            "trigger": workflow.trigger_type,
                            "event": event_context,
                        },
                        default=str,
                    ).encode("utf-8")
                    if http_post is not None:
                        code, resp_text = http_post(target_url, body_bytes, timeout_s)
                    else:
                        req = urllib.request.Request(
                            target_url,
                            data=body_bytes,
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                            code = int(getattr(resp, "status", 200))
                            resp_text = resp.read(200).decode("utf-8", errors="replace")
                    if code >= 400:
                        raise RuntimeError(f"Outbound webhook returned HTTP {code}: {resp_text}")
                    detail = f"Webhook POST {target_url} -> HTTP {code}"

                elif step.step_type == "approval_gate":
                    detail = "Human approval verified."
                else:
                    detail = f"Executed step '{step.step_type}'."

            except Exception as exc:  # noqa: BLE001
                status_val = ExecutionStatus.FAILED.value
                err_msg = str(exc)
                detail = err_msg

        dur_ms = max(1, int((time.perf_counter() - t0) * 1000))
        step_logs.append(
            {
                "step_id": step.step_id,
                "name": step.name,
                "step_type": step.step_type,
                "status": status_val,
                "detail": detail,
                "error": err_msg,
                "duration_ms": dur_ms,
            }
        )
        if status_val == ExecutionStatus.FAILED.value:
            failed_run = wf_exec_repo.update_by_id(
                org_oid,
                run_id,
                {
                    "status": ExecutionStatus.FAILED.value,
                    "current_step_id": step.step_id,
                    "error_message": err_msg,
                    "step_results": step_logs,
                    "completed_at": utc_now(),
                },
            )
            return WorkflowExecutionResult(
                ok=False,
                message=f"Workflow failed at '{step.name}': {err_msg}",
                run=failed_run,
                condition_matched=True,
                step_logs=step_logs,
                error=err_msg,
            )

    done_run = wf_exec_repo.update_by_id(
        org_oid,
        run_id,
        {
            "status": ExecutionStatus.SUCCEEDED.value,
            "current_step_id": None,
            "step_results": step_logs,
            "completed_at": utc_now(),
        },
    )
    return WorkflowExecutionResult(
        ok=True,
        message=(
            f"Dry run simulated {len(workflow.steps)} step(s) for '{workflow.name}'."
            if dry_run
            else f"Workflow '{workflow.name}' completed {len(workflow.steps)} step(s)."
        ),
        run=done_run,
        condition_matched=True,
        step_logs=step_logs,
    )


def run_workflow_v2(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    workflow_id: str | ObjectId,
    event_context: dict[str, Any] | None = None,
    dry_run: bool = False,
    ai_service: AIService | None = None,
    settings: Settings | None = None,
    resolver: Callable[[str, int], list[str]] | None = None,
    http_post: Callable[[str, bytes, float], tuple[int, str]] | None = None,
    db: Database | None = None,
) -> WorkflowExecutionResult:
    """Evaluate conditions and execute (or dry-run) a structured workflow synchronously."""
    try:
        role = require_permission(actor_role, "workflows:read")
        org_oid = coerce_object_id(organization_id, "organization_id")
        wf_oid = coerce_object_id(workflow_id, "workflow_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()

        workflow = WorkflowRepository(target_db[col.WORKFLOWS]).find_by_id(org_oid, wf_oid)
        if workflow is None:
            return WorkflowExecutionResult(ok=False, message="Workflow not found in your organization.", error="not_found")

        ctx = dict(event_context or {})
        cond_ok = True
        if workflow.condition_expression:
            cond_ok = safe_eval_condition(workflow.condition_expression, ctx)

        wf_exec_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
        run_doc = wf_exec_repo.create(
            org_oid,
            WorkflowExecution(
                organization_id=org_oid,
                workflow_id=wf_oid,
                triggered_by=actor_oid,
                conversation_id=coerce_object_id(ctx["conversation_id"], "conversation_id")
                if ctx.get("conversation_id")
                else None,
                run_name=f"[DRY RUN] {workflow.name}" if dry_run else workflow.name,
                pipeline_type="structured_workflow",
                status=ExecutionStatus.RUNNING,
                requires_approval=workflow.requires_manual_approval,
                dry_run=dry_run,
                context_snapshot={"event_context": ctx, "resume_index": 0, "approved_step_ids": []},
                started_at=utc_now(),
            ),
        )
        assert run_doc.id is not None

        if not cond_ok:
            skipped_run = wf_exec_repo.update_by_id(
                org_oid,
                run_doc.id,
                {
                    "status": ExecutionStatus.CANCELLED.value,
                    "step_results": [
                        {
                            "step_id": "condition_guard",
                            "name": "Condition Evaluation",
                            "status": ExecutionStatus.CANCELLED.value,
                            "detail": f"Condition '{workflow.condition_expression}' evaluated to False.",
                            "duration_ms": 1,
                        }
                    ],
                    "completed_at": utc_now(),
                },
            )
            return WorkflowExecutionResult(
                ok=True,
                message=f"Workflow '{workflow.name}' skipped: condition evaluated to False.",
                run=skipped_run,
                condition_matched=False,
                step_logs=skipped_run.step_results if skipped_run else [],
            )

        return _execute_workflow_steps(
            db=target_db,
            org_oid=org_oid,
            actor_oid=actor_oid,
            actor_role=role,
            workflow=workflow,
            run_id=run_doc.id,
            start_index=0,
            event_context=ctx,
            approved_step_ids=set(),
            dry_run=dry_run,
            ai_service=ai_service or AIService(),
            settings=settings or load_settings(require_secrets=False),
            resolver=resolver,
            http_post=http_post,
        )
    except PermissionDeniedError as exc:
        return WorkflowExecutionResult(ok=False, message=str(exc), error="permission_denied")
    except (UnsafeConditionError, SSRFProtectionError, ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return WorkflowExecutionResult(ok=False, message=str(exc), error=str(exc))


def decide_workflow_approval_v2(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    run_id: str | ObjectId,
    approve: bool,
    ai_service: AIService | None = None,
    settings: Settings | None = None,
    db: Database | None = None,
) -> WorkflowExecutionResult:
    """Approve or reject a paused `structured_workflow` run and resume synchronously."""
    try:
        role = require_permission(actor_role, "workflows:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        run_oid = coerce_object_id(run_id, "run_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()

        exec_repo = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS])
        run = exec_repo.find_by_id(org_oid, run_oid)
        if run is None or run.pipeline_type != "structured_workflow":
            return WorkflowExecutionResult(ok=False, message="Workflow execution not found.", error="not_found")
        if run.status != ExecutionStatus.AWAITING_APPROVAL:
            return WorkflowExecutionResult(ok=False, message="Workflow execution is not awaiting approval.", error="not_awaiting_approval")

        workflow = WorkflowRepository(target_db[col.WORKFLOWS]).find_by_id(org_oid, run.workflow_id)
        if workflow is None:
            return WorkflowExecutionResult(ok=False, message="Parent workflow definition missing.", error="workflow_missing")

        snap = dict(run.context_snapshot or {})
        step_id = run.current_step_id or ""
        if not approve:
            cancelled = exec_repo.update_by_id(
                org_oid,
                run_oid,
                {
                    "status": ExecutionStatus.CANCELLED.value,
                    "approval_status": "rejected",
                    "completed_at": utc_now(),
                },
            )
            AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
                org_oid,
                {
                    "actor_id": actor_oid,
                    "action": "workflow.approval_rejected",
                    "resource_type": "workflow_execution",
                    "resource_id": str(run_oid),
                    "details": {"step_id": step_id},
                },
            )
            return WorkflowExecutionResult(ok=True, message="Workflow run rejected.", run=cancelled)

        approved_ids = set(str(x) for x in snap.get("approved_step_ids", []))
        if step_id:
            approved_ids.add(step_id)
        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "workflow.approval_approved",
                "resource_type": "workflow_execution",
                "resource_id": str(run_oid),
                "details": {"step_id": step_id},
            },
        )
        return _execute_workflow_steps(
            db=target_db,
            org_oid=org_oid,
            actor_oid=actor_oid,
            actor_role=role,
            workflow=workflow,
            run_id=run_oid,
            start_index=int(snap.get("resume_index", 0)),
            event_context=dict(snap.get("event_context", {})),
            approved_step_ids=approved_ids,
            dry_run=False,
            ai_service=ai_service or AIService(),
            settings=settings or load_settings(require_secrets=False),
        )
    except PermissionDeniedError as exc:
        return WorkflowExecutionResult(ok=False, message=str(exc), error="permission_denied")
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        return WorkflowExecutionResult(ok=False, message=str(exc), error=str(exc))


def fire_workflows_for_event(
    *,
    trigger_type: str,
    organization_id: str | ObjectId,
    actor_role: UserRole | str = UserRole.ADMIN,
    actor_user_id: str | ObjectId | None = None,
    event_context: dict[str, Any] | None = None,
    ai_service: AIService | None = None,
    settings: Settings | None = None,
    db: Database | None = None,
) -> list[WorkflowExecutionResult]:
    """Trigger all active workflows inside `organization_id` matching `trigger_type`."""
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    matching = WorkflowRepository(target_db[col.WORKFLOWS]).find_many(
        org_oid,
        filters={"is_active": True, "trigger_type": trigger_type.strip()},
        limit=50,
    )
    results: list[WorkflowExecutionResult] = []
    for wf in matching:
        if wf.id is None:
            continue
        results.append(
            run_workflow_v2(
                actor_role=actor_role,
                actor_user_id=actor_user_id,
                organization_id=org_oid,
                workflow_id=wf.id,
                event_context=event_context,
                dry_run=False,
                ai_service=ai_service,
                settings=settings,
                db=target_db,
            )
        )
    return results
