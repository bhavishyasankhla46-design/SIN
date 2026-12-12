"""Organization-scoped notification center service fed by workflows and approval gates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AssistantTaskRepository,
    AuditLogRepository,
    NotificationRepository,
    UserRepository,
    WorkflowExecutionRepository,
    coerce_object_id,
)
from models.agent import AssistantTask, ExecutionStatus
from models.operations import Notification
from models.user import UserRole
from models.workflow import WorkflowExecution

logger = get_logger(__name__)

ALLOWED_NOTIFICATION_LEVELS: frozenset[str] = frozenset({"info", "warning", "error", "success"})


@dataclass(frozen=True, slots=True)
class NotificationActionResult:
    """Structured result for notification mutations."""

    ok: bool
    message: str
    updated_count: int = 0
    notification: Notification | None = None
    error: str | None = None


def create_notification(
    *,
    organization_id: str | ObjectId,
    user_id: str | ObjectId,
    title: str,
    body: str,
    level: str = "info",
    db: Database | None = None,
) -> Notification:
    """Create a validated `Notification` record strictly scoped to `organization_id`."""
    org_oid = coerce_object_id(organization_id, "organization_id")
    user_oid = coerce_object_id(user_id, "user_id")
    clean_title = (title or "").strip()[:160]
    clean_body = (body or "").strip()[:1000]
    if not clean_title or not clean_body:
        raise ValueError("Notification title and body are required.")
    clean_level = (level or "info").strip().lower()
    if clean_level not in ALLOWED_NOTIFICATION_LEVELS:
        clean_level = "info"

    target_db = db if db is not None else get_database()
    repo = NotificationRepository(target_db[col.NOTIFICATIONS])
    return repo.create(
        org_oid,
        Notification(
            organization_id=org_oid,
            user_id=user_oid,
            title=clean_title,
            body=clean_body,
            level=clean_level,
            is_read=False,
        ),
    )


def emit_org_notification(
    db: Database,
    *,
    organization_id: str | ObjectId,
    title: str,
    body: str,
    level: str = "warning",
    preferred_user_id: str | ObjectId | None = None,
) -> list[Notification]:
    """Emit notifications to `preferred_user_id` and active Managers/Admins in `organization_id`."""
    org_oid = coerce_object_id(organization_id, "organization_id")
    recipient_ids: list[ObjectId] = []
    if preferred_user_id:
        try:
            recipient_ids.append(coerce_object_id(preferred_user_id, "preferred_user_id"))
        except ValueError:
            pass

    try:
        users = UserRepository(db[col.USERS]).find_many(
            org_oid,
            filters={"is_active": True},
            limit=100,
        )
        for usr in users:
            if usr.id is not None and usr.role in {UserRole.ORG_ADMIN, UserRole.MANAGER, UserRole.SUPER_ADMIN}:
                if usr.id not in recipient_ids:
                    recipient_ids.append(usr.id)
    except Exception as exc:
        logger.warning("Failed to enumerate manager recipients for notification: %s", exc)

    created: list[Notification] = []
    for uid in recipient_ids:
        try:
            created.append(
                create_notification(
                    organization_id=org_oid,
                    user_id=uid,
                    title=title,
                    body=body,
                    level=level,
                    db=db,
                )
            )
        except Exception as exc:
            logger.warning("Failed to persist notification for user %s: %s", uid, exc)
    return created


def list_notifications(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    user_id: str | ObjectId | None = None,
    unread_only: bool = False,
    limit: int = 100,
    db: Database | None = None,
) -> list[Notification]:
    """List notifications strictly scoped to `organization_id` (and optionally `user_id`)."""
    require_permission(actor_role, "overview:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    filters: dict[str, Any] = {}
    if user_id is not None:
        filters["user_id"] = coerce_object_id(user_id, "user_id")
    if unread_only:
        filters["is_read"] = False

    target_db = db if db is not None else get_database()
    return NotificationRepository(target_db[col.NOTIFICATIONS]).find_many(
        org_oid,
        filters=filters,
        sort=[("created_at", DESCENDING)],
        limit=max(1, min(limit, 500)),
    )


def unread_notification_count(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    user_id: str | ObjectId | None = None,
    db: Database | None = None,
) -> int:
    """Count unread notifications in `organization_id` (optionally filtered by `user_id`)."""
    require_permission(actor_role, "overview:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    filters: dict[str, Any] = {"is_read": False}
    if user_id is not None:
        filters["user_id"] = coerce_object_id(user_id, "user_id")
    target_db = db if db is not None else get_database()
    return NotificationRepository(target_db[col.NOTIFICATIONS]).count(org_oid, filters=filters)


def mark_notification_read(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    notification_id: str | ObjectId,
    is_read: bool = True,
    db: Database | None = None,
) -> NotificationActionResult:
    """Mark a single `organization_id`-scoped notification as read or unread."""
    try:
        role = require_permission(actor_role, "overview:read")
        org_oid = coerce_object_id(organization_id, "organization_id")
        notif_oid = coerce_object_id(notification_id, "notification_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()
        repo = NotificationRepository(target_db[col.NOTIFICATIONS])

        existing = repo.find_by_id(org_oid, notif_oid)
        if existing is None:
            return NotificationActionResult(ok=False, message="Notification not found.", error="not_found")
        if role == UserRole.SUPPORT_AGENT and actor_oid is not None and existing.user_id != actor_oid:
            return NotificationActionResult(
                ok=False,
                message="You can only modify notifications assigned to you.",
                error="permission_denied",
            )

        updated = repo.update_by_id(org_oid, notif_oid, {"is_read": bool(is_read)})
        if updated is None:
            return NotificationActionResult(ok=False, message="Update failed.", error="update_failed")

        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "notification.read_state_changed",
                "resource_type": "notification",
                "resource_id": str(notif_oid),
                "details": {"is_read": bool(is_read)},
            },
        )
        return NotificationActionResult(
            ok=True,
            message="Notification updated.",
            updated_count=1,
            notification=updated,
        )
    except PermissionDeniedError as exc:
        return NotificationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return NotificationActionResult(ok=False, message=str(exc), error=str(exc))


def mark_all_notifications_read(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    user_id: str | ObjectId | None = None,
    db: Database | None = None,
) -> NotificationActionResult:
    """Mark all unread notifications in scope as read."""
    try:
        role = require_permission(actor_role, "overview:read")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()

        repo = NotificationRepository(target_db[col.NOTIFICATIONS])
        filters: dict[str, Any] = {"is_read": False}
        if role == UserRole.SUPPORT_AGENT and actor_oid is not None:
            filters["user_id"] = actor_oid
        elif user_id is not None:
            filters["user_id"] = coerce_object_id(user_id, "user_id")

        modified = 0
        while True:
            batch = repo.find_many(org_oid, filters=filters, limit=500)
            if not batch:
                break
            batch_updated = 0
            for notif in batch:
                if notif.id is not None and repo.update_by_id(org_oid, notif.id, {"is_read": True}) is not None:
                    modified += 1
                    batch_updated += 1
            if batch_updated == 0:
                break

        if modified > 0:
            AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
                org_oid,
                {
                    "actor_id": actor_oid,
                    "action": "notification.mark_all_read",
                    "resource_type": "notification",
                    "resource_id": str(org_oid),
                    "details": {"marked_count": modified},
                },
            )
        return NotificationActionResult(
            ok=True,
            message=f"Marked {modified} notification(s) as read.",
            updated_count=modified,
        )
    except PermissionDeniedError as exc:
        return NotificationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return NotificationActionResult(ok=False, message=str(exc), error=str(exc))


def list_pending_approvals(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> tuple[list[WorkflowExecution], list[AssistantTask]]:
    """Return pending workflow/orchestration and assistant approvals in `organization_id`."""
    require_permission(actor_role, "overview:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()

    wf_pending = WorkflowExecutionRepository(target_db[col.WORKFLOW_EXECUTIONS]).find_many(
        org_oid,
        filters={"status": ExecutionStatus.AWAITING_APPROVAL.value},
        sort=[("created_at", DESCENDING)],
        limit=50,
    )
    task_pending = AssistantTaskRepository(target_db[col.ASSISTANT_TASKS]).find_many(
        org_oid,
        filters={"requires_approval": True, "approval_status": "pending_approval"},
        sort=[("created_at", DESCENDING)],
        limit=50,
    )
    return wf_pending, task_pending
