"""Organization-scoped conversation inbox, simulator messaging, assignment, and lifecycle service."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pydantic import ValidationError
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AuditLogRepository,
    ConversationRepository,
    CustomerRepository,
    DatabaseOperationError,
    MessageRepository,
    PaginatedResult,
    TenantScopeError,
    UserRepository,
    coerce_object_id,
)
from models.base import utc_now
from models.conversation import (
    Conversation,
    ConversationStatus,
    Message,
    MessageSender,
    PriorityLevel,
)
from models.customer import Customer
from models.user import User, UserRole

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ConversationActionResult:
    """Structured outcome returned by conversation write operations."""

    ok: bool
    message: str
    conversation: Conversation | None = None
    sent_message: Message | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ConversationDetailBundle:
    """Full conversation context: thread metadata, customer, assignee, and messages."""

    conversation: Conversation
    customer: Customer | None
    assigned_user: User | None
    messages: list[Message]
    avg_response_time_ms: float | None


def _ensure_utc_dt(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _write_conversation_audit(
    db: Database,
    *,
    organization_id: ObjectId,
    actor_id: ObjectId | None,
    action: str,
    conversation_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Persist an organization-scoped audit event for conversation actions."""
    try:
        AuditLogRepository(db[col.AUDIT_LOGS]).create(
            organization_id,
            {
                "actor_id": actor_id,
                "action": action,
                "resource_type": "conversation",
                "resource_id": conversation_id,
                "details": details or {},
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to write conversation audit log (%s): %s", action, exc)


def _compute_reply_response_time_ms(
    messages: list[Message],
    reply_timestamp: datetime,
) -> int | None:
    """Compute milliseconds elapsed since the most recent unanswered customer message."""
    if not messages:
        return None
    ordered = sorted(messages, key=lambda m: _ensure_utc_dt(m.created_at))
    latest_customer_msg: Message | None = None
    for msg in ordered:
        if msg.sender_type == MessageSender.CUSTOMER:
            latest_customer_msg = msg
        elif msg.sender_type in {MessageSender.HUMAN, MessageSender.AGENT}:
            latest_customer_msg = None

    if latest_customer_msg is None:
        return None

    delta_ms = int(
        (_ensure_utc_dt(reply_timestamp) - _ensure_utc_dt(latest_customer_msg.created_at)).total_seconds()
        * 1000.0
    )
    return max(0, delta_ms)


def create_conversation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    customer_id: str | ObjectId,
    subject: str,
    initial_message: str,
    channel: str = "web",
    team: str = "Support",
    priority: PriorityLevel | str = PriorityLevel.MEDIUM,
    assigned_user_id: str | ObjectId | None = None,
    is_demo: bool = False,
    db: Database | None = None,
) -> ConversationActionResult:
    """Create a new tenant-scoped conversation and initial customer message."""
    try:
        require_permission(actor_role, "conversations:reply")
        org_oid = coerce_object_id(organization_id, "organization_id")
        cust_oid = coerce_object_id(customer_id, "customer_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        assignee_oid = coerce_object_id(assigned_user_id, "assigned_user_id") if assigned_user_id else None

        target_db = db if db is not None else get_database()
        customer = CustomerRepository(target_db[col.CUSTOMERS]).find_by_id(org_oid, cust_oid)
        if customer is None:
            return ConversationActionResult(
                ok=False,
                message="Selected customer was not found in your organization.",
                error="customer_not_found",
            )

        if assignee_oid is not None:
            assignee = UserRepository(target_db[col.USERS]).find_by_id(org_oid, assignee_oid)
            if assignee is None or not assignee.is_active:
                return ConversationActionResult(
                    ok=False,
                    message="Assigned support agent was not found or is inactive in your organization.",
                    error="assignee_invalid",
                )

        priority_enum = PriorityLevel(priority) if not isinstance(priority, PriorityLevel) else priority
        now = utc_now()

        conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
        conv = conv_repo.create(
            org_oid,
            Conversation(
                organization_id=org_oid,
                customer_id=cust_oid,
                assigned_user_id=assignee_oid,
                subject=subject,
                summary=initial_message.strip()[:240],
                channel=channel.strip() or "web",
                team=team.strip() or "Support",
                status=ConversationStatus.OPEN,
                priority=priority_enum,
                sentiment=None,
                ai_suggestion=None,
                last_message_at=now,
                created_at=now,
                updated_at=now,
                is_demo=is_demo,
            ),
        )
        assert conv.id is not None

        msg_repo = MessageRepository(target_db[col.MESSAGES])
        msg = msg_repo.create(
            org_oid,
            Message(
                organization_id=org_oid,
                conversation_id=conv.id,
                sender_type=MessageSender.CUSTOMER,
                sender_id=cust_oid,
                sender_name=customer.full_name,
                channel=channel.strip() or "simulator",
                content=initial_message,
                created_at=now,
                updated_at=now,
                is_demo=is_demo,
            ),
        )

        _write_conversation_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="conversation.created",
            conversation_id=str(conv.id),
            details={"subject": conv.subject, "priority": conv.priority.value, "channel": conv.channel},
        )
        return ConversationActionResult(
            ok=True,
            message=f"Conversation '{conv.subject}' created.",
            conversation=conv,
            sent_message=msg,
        )
    except PermissionDeniedError as exc:
        return ConversationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (ValidationError, TenantScopeError, ValueError) as exc:
        return ConversationActionResult(ok=False, message=f"Validation error: {exc}", error="validation_error")
    except (DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        logger.error("create_conversation failed: %s", exc)
        return ConversationActionResult(ok=False, message="Failed to create conversation.", error=str(exc))


def send_conversation_message(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    sender_type: MessageSender | str,
    content: str,
    channel: str = "simulator",
    message_timestamp: datetime | None = None,
    db: Database | None = None,
) -> ConversationActionResult:
    """Append a customer or agent message to a conversation and compute response time."""
    try:
        require_permission(actor_role, "conversations:reply")
        org_oid = coerce_object_id(organization_id, "organization_id")
        conv_oid = coerce_object_id(conversation_id, "conversation_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        sender_enum = MessageSender(sender_type) if not isinstance(sender_type, MessageSender) else sender_type

        cleaned_content = content.strip()
        if not cleaned_content:
            return ConversationActionResult(ok=False, message="Message content cannot be empty.", error="empty_message")

        target_db = db if db is not None else get_database()
        conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
        conv = conv_repo.find_by_id(org_oid, conv_oid)
        if conv is None:
            return ConversationActionResult(
                ok=False,
                message="Conversation not found in your organization.",
                error="not_found",
            )

        msg_repo = MessageRepository(target_db[col.MESSAGES])
        prior_messages = msg_repo.find_many(
            org_oid,
            filters={"conversation_id": conv_oid},
            sort=[("created_at", ASCENDING)],
            limit=500,
        )

        now = _ensure_utc_dt(message_timestamp) if message_timestamp is not None else utc_now()
        response_time_ms: int | None = None
        sender_id: ObjectId | None = None
        sender_label = actor_name

        if sender_enum == MessageSender.CUSTOMER:
            sender_id = conv.customer_id
            customer = CustomerRepository(target_db[col.CUSTOMERS]).find_by_id(org_oid, conv.customer_id)
            sender_label = customer.full_name if customer else "Customer"
        else:
            sender_id = actor_oid
            if sender_enum in {MessageSender.HUMAN, MessageSender.AGENT}:
                response_time_ms = _compute_reply_response_time_ms(prior_messages, now)

        new_msg = msg_repo.create(
            org_oid,
            Message(
                organization_id=org_oid,
                conversation_id=conv_oid,
                sender_type=sender_enum,
                sender_id=sender_id,
                sender_name=sender_label,
                channel=channel,
                content=cleaned_content,
                response_time_ms=response_time_ms,
                created_at=now,
                updated_at=now,
                is_demo=conv.is_demo,
            ),
        )

        conv_updates: dict[str, Any] = {"last_message_at": now}
        if response_time_ms is not None:
            conv_updates["last_response_time_ms"] = response_time_ms
            if conv.first_response_time_ms is None:
                conv_updates["first_response_time_ms"] = response_time_ms
        if sender_enum == MessageSender.CUSTOMER and conv.status == ConversationStatus.RESOLVED:
            conv_updates["status"] = ConversationStatus.OPEN.value
        elif sender_enum == MessageSender.HUMAN and conv.status == ConversationStatus.OPEN:
            conv_updates["status"] = ConversationStatus.PENDING.value

        updated_conv = conv_repo.update_by_id(org_oid, conv_oid, conv_updates)
        _write_conversation_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="conversation.message_sent",
            conversation_id=str(conv_oid),
            details={"sender_type": sender_enum.value, "response_time_ms": response_time_ms},
        )
        return ConversationActionResult(
            ok=True,
            message="Message sent.",
            conversation=updated_conv or conv,
            sent_message=new_msg,
        )
    except PermissionDeniedError as exc:
        return ConversationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (ValidationError, TenantScopeError, ValueError) as exc:
        return ConversationActionResult(ok=False, message=f"Validation error: {exc}", error="validation_error")
    except (DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        logger.error("send_conversation_message failed: %s", exc)
        return ConversationActionResult(ok=False, message="Failed to send message.", error=str(exc))


def assign_conversation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    assigned_user_id: str | ObjectId | None,
    db: Database | None = None,
) -> ConversationActionResult:
    """Assign (or unassign) a conversation to an active user in the same organization."""
    try:
        require_permission(actor_role, "conversations:reply")
        org_oid = coerce_object_id(organization_id, "organization_id")
        conv_oid = coerce_object_id(conversation_id, "conversation_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()

        assignee_oid: ObjectId | None = None
        assignee_name = "Unassigned"
        if assigned_user_id is not None and str(assigned_user_id).strip():
            assignee_oid = coerce_object_id(assigned_user_id, "assigned_user_id")
            assignee = UserRepository(target_db[col.USERS]).find_by_id(org_oid, assignee_oid)
            if assignee is None or not assignee.is_active:
                return ConversationActionResult(
                    ok=False,
                    message="Selected support agent is not active in your organization.",
                    error="assignee_invalid",
                )
            assignee_name = assignee.full_name

        conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
        updated = conv_repo.update_by_id(org_oid, conv_oid, {"assigned_user_id": assignee_oid})
        if updated is None:
            return ConversationActionResult(ok=False, message="Conversation not found.", error="not_found")

        _write_conversation_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="conversation.assigned",
            conversation_id=str(conv_oid),
            details={"assigned_user_id": str(assignee_oid) if assignee_oid else None, "assignee_name": assignee_name},
        )
        return ConversationActionResult(
            ok=True,
            message=f"Assigned conversation to {assignee_name}.",
            conversation=updated,
        )
    except PermissionDeniedError as exc:
        return ConversationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (TenantScopeError, ValueError, DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        return ConversationActionResult(ok=False, message=f"Failed to assign conversation: {exc}", error=str(exc))


def update_conversation_priority(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    priority: PriorityLevel | str,
    db: Database | None = None,
) -> ConversationActionResult:
    """Update conversation priority level strictly within `organization_id`."""
    try:
        require_permission(actor_role, "conversations:reply")
        org_oid = coerce_object_id(organization_id, "organization_id")
        conv_oid = coerce_object_id(conversation_id, "conversation_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        priority_enum = PriorityLevel(priority) if not isinstance(priority, PriorityLevel) else priority

        target_db = db if db is not None else get_database()
        updated = ConversationRepository(target_db[col.CONVERSATIONS]).update_by_id(
            org_oid,
            conv_oid,
            {"priority": priority_enum.value},
        )
        if updated is None:
            return ConversationActionResult(ok=False, message="Conversation not found.", error="not_found")

        _write_conversation_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="conversation.priority_changed",
            conversation_id=str(conv_oid),
            details={"priority": priority_enum.value},
        )
        return ConversationActionResult(
            ok=True,
            message=f"Priority updated to {priority_enum.value.upper()}.",
            conversation=updated,
        )
    except PermissionDeniedError as exc:
        return ConversationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (TenantScopeError, ValueError, DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        return ConversationActionResult(ok=False, message=f"Failed to update priority: {exc}", error=str(exc))


def set_conversation_status(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    new_status: ConversationStatus | str,
    db: Database | None = None,
) -> ConversationActionResult:
    """Transition conversation status (e.g. open, pending, resolved) with system message & audit."""
    try:
        require_permission(actor_role, "conversations:reply")
        org_oid = coerce_object_id(organization_id, "organization_id")
        conv_oid = coerce_object_id(conversation_id, "conversation_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        status_enum = ConversationStatus(new_status) if not isinstance(new_status, ConversationStatus) else new_status

        target_db = db if db is not None else get_database()
        conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
        existing = conv_repo.find_by_id(org_oid, conv_oid)
        if existing is None:
            return ConversationActionResult(ok=False, message="Conversation not found.", error="not_found")

        updated = conv_repo.update_by_id(org_oid, conv_oid, {"status": status_enum.value})
        if updated is None:
            return ConversationActionResult(ok=False, message="Conversation not found.", error="not_found")

        action_name = (
            "conversation.resolved"
            if status_enum == ConversationStatus.RESOLVED
            else "conversation.reopened"
            if status_enum == ConversationStatus.OPEN and existing.status in {ConversationStatus.RESOLVED, ConversationStatus.CLOSED}
            else "conversation.status_changed"
        )
        MessageRepository(target_db[col.MESSAGES]).create(
            org_oid,
            Message(
                organization_id=org_oid,
                conversation_id=conv_oid,
                sender_type=MessageSender.SYSTEM,
                sender_id=actor_oid,
                sender_name="System",
                channel="simulator",
                content=f"Conversation status changed from {existing.status.value} to {status_enum.value}.",
                is_demo=existing.is_demo,
            ),
        )
        _write_conversation_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action=action_name,
            conversation_id=str(conv_oid),
            details={"previous_status": existing.status.value, "new_status": status_enum.value},
        )
        return ConversationActionResult(
            ok=True,
            message=f"Conversation marked as {status_enum.value}.",
            conversation=updated,
        )
    except PermissionDeniedError as exc:
        return ConversationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (TenantScopeError, ValueError, DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        return ConversationActionResult(ok=False, message=f"Failed to update status: {exc}", error=str(exc))


def resolve_conversation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    db: Database | None = None,
) -> ConversationActionResult:
    """Resolve an active conversation."""
    return set_conversation_status(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        conversation_id=conversation_id,
        new_status=ConversationStatus.RESOLVED,
        db=db,
    )


def reopen_conversation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    db: Database | None = None,
) -> ConversationActionResult:
    """Reopen a resolved or closed conversation."""
    return set_conversation_status(
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        conversation_id=conversation_id,
        new_status=ConversationStatus.OPEN,
        db=db,
    )


def takeover_conversation(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId,
    actor_name: str | None = None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    db: Database | None = None,
) -> ConversationActionResult:
    """Hand over a conversation to a human operator and assign it to them."""
    try:
        require_permission(actor_role, "conversations:reply")
        org_oid = coerce_object_id(organization_id, "organization_id")
        conv_oid = coerce_object_id(conversation_id, "conversation_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id")

        target_db = db if db is not None else get_database()
        conv_repo = ConversationRepository(target_db[col.CONVERSATIONS])
        existing = conv_repo.find_by_id(org_oid, conv_oid)
        if existing is None:
            return ConversationActionResult(ok=False, message="Conversation not found.", error="not_found")

        now = utc_now()
        updates: dict[str, Any] = {
            "human_takeover": True,
            "taken_over_by": actor_oid,
            "taken_over_at": now,
            "assigned_user_id": actor_oid,
        }
        if existing.status == ConversationStatus.RESOLVED:
            updates["status"] = ConversationStatus.OPEN.value

        updated = conv_repo.update_by_id(org_oid, conv_oid, updates)
        operator_label = actor_name or "Human Agent"
        MessageRepository(target_db[col.MESSAGES]).create(
            org_oid,
            Message(
                organization_id=org_oid,
                conversation_id=conv_oid,
                sender_type=MessageSender.SYSTEM,
                sender_id=actor_oid,
                sender_name="System",
                channel="simulator",
                content=f"Human takeover activated by {operator_label}.",
                created_at=now,
                updated_at=now,
                is_demo=existing.is_demo,
            ),
        )
        _write_conversation_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="conversation.human_takeover",
            conversation_id=str(conv_oid),
            details={"taken_over_by": str(actor_oid)},
        )
        return ConversationActionResult(
            ok=True,
            message=f"Human takeover active ({operator_label}).",
            conversation=updated or existing,
        )
    except PermissionDeniedError as exc:
        return ConversationActionResult(ok=False, message=str(exc), error="permission_denied")
    except (TenantScopeError, ValueError, DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        return ConversationActionResult(ok=False, message=f"Human takeover failed: {exc}", error=str(exc))


def list_conversations(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    status: str | None = None,
    priority: str | None = None,
    team: str | None = None,
    assigned_user_id: str | ObjectId | None = None,
    search: str = "",
    include_demo: bool = True,
    page: int = 1,
    page_size: int = 20,
    db: Database | None = None,
) -> PaginatedResult[Conversation]:
    """List paginated conversations strictly scoped to `organization_id`."""
    require_permission(actor_role, "conversations:read")
    target_db = db if db is not None else get_database()
    repo = ConversationRepository(target_db[col.CONVERSATIONS])

    filters: dict[str, Any] = {}
    if not include_demo:
        filters["is_demo"] = {"$ne": True}
    if status and status != "all":
        filters["status"] = status
    if priority and priority != "all":
        filters["priority"] = priority
    if team and team != "all":
        filters["team"] = team
    if assigned_user_id:
        filters["assigned_user_id"] = coerce_object_id(assigned_user_id, "assigned_user_id")
    if search.strip():
        pattern = re.escape(search.strip())
        regex_clause = {"$regex": pattern, "$options": "i"}
        filters["$or"] = [
            {"subject": regex_clause},
            {"summary": regex_clause},
            {"channel": regex_clause},
        ]

    return repo.paginate(
        organization_id=organization_id,
        filters=filters,
        page=page,
        page_size=page_size,
        sort=[("updated_at", DESCENDING)],
    )


def get_conversation_detail(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    conversation_id: str | ObjectId,
    db: Database | None = None,
) -> ConversationDetailBundle | None:
    """Load a conversation thread, linked customer, assignee, messages, and avg response time."""
    require_permission(actor_role, "conversations:read")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    conv_oid = coerce_object_id(conversation_id, "conversation_id")

    conv = ConversationRepository(target_db[col.CONVERSATIONS]).find_by_id(org_oid, conv_oid)
    if conv is None:
        return None

    customer = CustomerRepository(target_db[col.CUSTOMERS]).find_by_id(org_oid, conv.customer_id)
    assigned_user = (
        UserRepository(target_db[col.USERS]).find_by_id(org_oid, conv.assigned_user_id)
        if conv.assigned_user_id is not None
        else None
    )
    messages = MessageRepository(target_db[col.MESSAGES]).find_many(
        org_oid,
        filters={"conversation_id": conv_oid},
        sort=[("created_at", ASCENDING)],
        limit=500,
    )
    rt_values = [m.response_time_ms for m in messages if m.response_time_ms is not None]
    avg_rt = round(sum(rt_values) / len(rt_values), 1) if rt_values else (
        float(conv.first_response_time_ms) if conv.first_response_time_ms is not None else None
    )

    return ConversationDetailBundle(
        conversation=conv,
        customer=customer,
        assigned_user=assigned_user,
        messages=messages,
        avg_response_time_ms=avg_rt,
    )


def list_assignable_agents(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[User]:
    """List active users in `organization_id` eligible for conversation assignment."""
    require_permission(actor_role, "conversations:read")
    target_db = db if db is not None else get_database()
    return UserRepository(target_db[col.USERS]).find_many(
        organization_id,
        filters={"is_active": True},
        limit=200,
    )
