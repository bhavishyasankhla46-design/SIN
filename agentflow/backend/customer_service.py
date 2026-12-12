"""Organization-scoped customer CRUD, search, filtering, profile, timeline, and audit logging."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from pydantic import ValidationError
from pymongo import DESCENDING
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
    DuplicateRecordError,
    PaginatedResult,
    TenantScopeError,
    coerce_object_id,
)
from models.conversation import Conversation
from models.customer import Customer, CustomerStatus
from models.operations import AuditLog
from models.user import UserRole

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class CustomerActionResult:
    """Outcome returned by customer create/update/delete operations."""

    ok: bool
    message: str
    customer: Customer | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class CustomerProfileBundle:
    """Customer details paired with scoped conversations and audit activity timeline."""

    customer: Customer
    conversations: list[Conversation]
    timeline: list[AuditLog]


def _write_customer_audit(
    db: Database,
    *,
    organization_id: ObjectId,
    actor_id: ObjectId | None,
    action: str,
    customer_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Write a customer activity entry into `audit_logs` scoped by `organization_id`."""
    try:
        AuditLogRepository(db[col.AUDIT_LOGS]).create(
            organization_id,
            {
                "actor_id": actor_id,
                "action": action,
                "resource_type": "customer",
                "resource_id": customer_id,
                "details": details or {},
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to record customer audit log (%s): %s", action, exc)


def parse_tags_input(raw_tags: str | list[str]) -> list[str]:
    """Normalize comma-separated or list tag inputs into deduplicated lowercase tags."""
    items = raw_tags.split(",") if isinstance(raw_tags, str) else raw_tags
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        tag = item.strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
    return cleaned


def create_customer(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    full_name: str,
    email: str | None = None,
    phone: str | None = None,
    company: str | None = None,
    job_title: str | None = None,
    location: str | None = None,
    status: CustomerStatus | str = CustomerStatus.ACTIVE,
    tags: str | list[str] = (),
    notes: str = "",
    is_demo: bool = False,
    db: Database | None = None,
) -> CustomerActionResult:
    """Create a new organization-scoped customer record and log an audit entry."""
    try:
        require_permission(actor_role, "customers:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        parsed_tags = parse_tags_input(list(tags) if not isinstance(tags, str) else tags)
        status_enum = CustomerStatus(status) if not isinstance(status, CustomerStatus) else status

        payload = Customer(
            organization_id=org_oid,
            full_name=full_name,
            email=email or None,
            phone=phone.strip() if phone and phone.strip() else None,
            company=company.strip() if company and company.strip() else None,
            job_title=job_title.strip() if job_title and job_title.strip() else None,
            location=location.strip() if location and location.strip() else None,
            status=status_enum,
            tags=parsed_tags,
            notes=notes.strip(),
            is_demo=is_demo,
        )

        target_db = db if db is not None else get_database()
        repo = CustomerRepository(target_db[col.CUSTOMERS])
        created = repo.create(org_oid, payload)
        assert created.id is not None

        _write_customer_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="customer.created",
            customer_id=str(created.id),
            details={"full_name": created.full_name, "email": created.email, "status": created.status.value},
        )
        return CustomerActionResult(
            ok=True,
            message=f"Customer '{created.full_name}' added.",
            customer=created,
        )
    except PermissionDeniedError as exc:
        return CustomerActionResult(ok=False, message=str(exc), error="permission_denied")
    except DuplicateRecordError:
        return CustomerActionResult(
            ok=False,
            message="A customer with this email already exists in your organization.",
            error="duplicate_email",
        )
    except (ValidationError, TenantScopeError, ValueError) as exc:
        return CustomerActionResult(ok=False, message=f"Validation error: {exc}", error="validation_error")
    except (DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        logger.error("create_customer failed: %s", exc)
        return CustomerActionResult(ok=False, message="Failed to create customer.", error=str(exc))


def update_customer(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    customer_id: str | ObjectId,
    full_name: str,
    email: str | None = None,
    phone: str | None = None,
    company: str | None = None,
    job_title: str | None = None,
    location: str | None = None,
    status: CustomerStatus | str = CustomerStatus.ACTIVE,
    tags: str | list[str] = (),
    notes: str = "",
    db: Database | None = None,
) -> CustomerActionResult:
    """Update an existing organization-scoped customer record and log changes."""
    try:
        require_permission(actor_role, "customers:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        cust_oid = coerce_object_id(customer_id, "customer_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        parsed_tags = parse_tags_input(list(tags) if not isinstance(tags, str) else tags)
        status_enum = CustomerStatus(status) if not isinstance(status, CustomerStatus) else status

        validated = Customer(
            organization_id=org_oid,
            full_name=full_name,
            email=email or None,
            phone=phone.strip() if phone and phone.strip() else None,
            company=company.strip() if company and company.strip() else None,
            job_title=job_title.strip() if job_title and job_title.strip() else None,
            location=location.strip() if location and location.strip() else None,
            status=status_enum,
            tags=parsed_tags,
            notes=notes.strip(),
        )

        target_db = db if db is not None else get_database()
        repo = CustomerRepository(target_db[col.CUSTOMERS])
        updated = repo.update_by_id(
            org_oid,
            cust_oid,
            {
                "full_name": validated.full_name,
                "email": validated.email,
                "phone": validated.phone,
                "company": validated.company,
                "job_title": validated.job_title,
                "location": validated.location,
                "status": validated.status.value,
                "tags": validated.tags,
                "notes": validated.notes,
            },
        )
        if updated is None:
            return CustomerActionResult(
                ok=False,
                message="Customer not found in your organization.",
                error="not_found",
            )

        _write_customer_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="customer.updated",
            customer_id=str(cust_oid),
            details={"full_name": updated.full_name, "status": updated.status.value, "tags": updated.tags},
        )
        return CustomerActionResult(
            ok=True,
            message=f"Customer '{updated.full_name}' updated.",
            customer=updated,
        )
    except PermissionDeniedError as exc:
        return CustomerActionResult(ok=False, message=str(exc), error="permission_denied")
    except DuplicateRecordError:
        return CustomerActionResult(
            ok=False,
            message="Another customer in your organization already uses this email.",
            error="duplicate_email",
        )
    except (ValidationError, TenantScopeError, ValueError) as exc:
        return CustomerActionResult(ok=False, message=f"Validation error: {exc}", error="validation_error")
    except (DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        logger.error("update_customer failed: %s", exc)
        return CustomerActionResult(ok=False, message="Failed to update customer.", error=str(exc))


def delete_customer(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    customer_id: str | ObjectId,
    db: Database | None = None,
) -> CustomerActionResult:
    """Delete a customer record strictly scoped to `organization_id` with audit logging."""
    try:
        require_permission(actor_role, "customers:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        cust_oid = coerce_object_id(customer_id, "customer_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        target_db = db if db is not None else get_database()
        repo = CustomerRepository(target_db[col.CUSTOMERS])
        existing = repo.find_by_id(org_oid, cust_oid)
        if existing is None:
            return CustomerActionResult(
                ok=False,
                message="Customer not found in your organization.",
                error="not_found",
            )

        deleted = repo.delete_by_id(org_oid, cust_oid)
        if not deleted:
            return CustomerActionResult(ok=False, message="Customer could not be deleted.", error="delete_failed")

        _write_customer_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="customer.deleted",
            customer_id=str(cust_oid),
            details={"full_name": existing.full_name, "email": existing.email},
        )
        return CustomerActionResult(ok=True, message=f"Customer '{existing.full_name}' deleted.")
    except PermissionDeniedError as exc:
        return CustomerActionResult(ok=False, message=str(exc), error="permission_denied")
    except (TenantScopeError, ValueError) as exc:
        return CustomerActionResult(ok=False, message=str(exc), error="invalid_id")
    except (DatabaseConnectionError, DatabaseOperationError, PyMongoError) as exc:
        logger.error("delete_customer failed: %s", exc)
        return CustomerActionResult(ok=False, message="Failed to delete customer.", error=str(exc))


def list_customers(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    search: str = "",
    status: str | None = None,
    tag: str | None = None,
    include_demo: bool = True,
    page: int = 1,
    page_size: int = 10,
    db: Database | None = None,
) -> PaginatedResult[Customer]:
    """List paginated customers scoped strictly to `organization_id`."""
    require_permission(actor_role, "customers:read")
    target_db = db if db is not None else get_database()
    repo = CustomerRepository(target_db[col.CUSTOMERS])

    filters: dict[str, Any] = {}
    if not include_demo:
        filters["is_demo"] = {"$ne": True}
    if status and status != "all":
        filters["status"] = status
    if tag and tag != "all":
        filters["tags"] = tag.strip().lower()
    if search.strip():
        pattern = re.escape(search.strip())
        regex_clause = {"$regex": pattern, "$options": "i"}
        filters["$or"] = [
            {"full_name": regex_clause},
            {"email": regex_clause},
            {"company": regex_clause},
            {"phone": regex_clause},
        ]

    return repo.paginate(
        organization_id=organization_id,
        filters=filters,
        page=page,
        page_size=page_size,
        sort=[("created_at", DESCENDING)],
    )


def list_customer_tags(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    include_demo: bool = True,
    db: Database | None = None,
) -> list[str]:
    """Return sorted unique customer tags strictly within `organization_id`."""
    require_permission(actor_role, "customers:read")
    target_db = db if db is not None else get_database()
    repo = CustomerRepository(target_db[col.CUSTOMERS])
    filters: dict[str, Any] = {} if include_demo else {"is_demo": {"$ne": True}}
    customers = repo.find_many(organization_id, filters=filters, limit=500)
    tags: set[str] = set()
    for cust in customers:
        tags.update(cust.tags)
    return sorted(tags)


def get_customer_profile(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    customer_id: str | ObjectId,
    db: Database | None = None,
) -> CustomerProfileBundle | None:
    """Load a customer's profile, scoped conversations, and audit activity timeline."""
    require_permission(actor_role, "customers:read")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    cust_oid = coerce_object_id(customer_id, "customer_id")

    customer = CustomerRepository(target_db[col.CUSTOMERS]).find_by_id(org_oid, cust_oid)
    if customer is None:
        return None

    conversations = ConversationRepository(target_db[col.CONVERSATIONS]).find_many(
        org_oid,
        filters={"customer_id": cust_oid},
        limit=50,
    )
    timeline = AuditLogRepository(target_db[col.AUDIT_LOGS]).find_many(
        org_oid,
        filters={"resource_type": "customer", "resource_id": str(cust_oid)},
        sort=[("created_at", DESCENDING)],
        limit=50,
    )
    return CustomerProfileBundle(
        customer=customer,
        conversations=conversations,
        timeline=timeline,
    )
