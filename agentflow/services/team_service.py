"""Organization-scoped Team memberships, activity feed, subscriptions, and usage tracking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database

from config.permissions import require_permission
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AuditLogRepository,
    MembershipRepository,
    SubscriptionRepository,
    UsageRecordRepository,
    coerce_object_id,
)
from models.base import utc_now
from models.operations import AuditLog, Subscription, UsageRecord
from models.organization import Membership
from models.user import UserRole


@dataclass(frozen=True, slots=True)
class BillingSnapshot:
    """Organization subscription state and recent metered usage records."""

    subscription: Subscription | None
    usage_records: list[UsageRecord]


def list_memberships(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[Membership]:
    """Return active and pending organization memberships scoped to `organization_id`."""
    require_permission(actor_role, "team:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    return MembershipRepository(target_db[col.MEMBERSHIPS]).find_many(
        org_oid,
        sort=[("created_at", DESCENDING)],
        limit=200,
    )


def get_team_activity_feed(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 30,
    db: Database | None = None,
) -> list[AuditLog]:
    """Return recent team & security audit events strictly within `organization_id`."""
    require_permission(actor_role, "team:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    return AuditLogRepository(target_db[col.AUDIT_LOGS]).find_many(
        org_oid,
        sort=[("created_at", DESCENDING)],
        limit=max(1, min(limit, 200)),
    )


def get_subscription_and_usage(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    limit: int = 50,
    db: Database | None = None,
) -> BillingSnapshot:
    """Return the workspace subscription and usage records scoped to `organization_id`."""
    require_permission(actor_role, "billing:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    sub = SubscriptionRepository(target_db[col.SUBSCRIPTIONS]).find_one(org_oid)
    usage = UsageRecordRepository(target_db[col.USAGE_RECORDS]).find_many(
        org_oid,
        sort=[("created_at", DESCENDING)],
        limit=max(1, min(limit, 200)),
    )
    return BillingSnapshot(subscription=sub, usage_records=usage)


def record_usage_metric(
    *,
    organization_id: str | ObjectId,
    metric_name: str,
    quantity: float = 1.0,
    unit: str = "count",
    actor_id: str | ObjectId | None = None,
    resource_id: str | None = None,
    ttl_days: int = 90,
    db: Database | None = None,
) -> UsageRecord:
    """Persist a metered usage event strictly scoped to `organization_id` with optional TTL."""
    org_oid = coerce_object_id(organization_id, "organization_id")
    actor_oid = coerce_object_id(actor_id, "actor_id") if actor_id else None
    target_db = db if db is not None else get_database()
    expires_at = utc_now() + timedelta(days=max(1, ttl_days))
    return UsageRecordRepository(target_db[col.USAGE_RECORDS]).create(
        org_oid,
        UsageRecord(
            organization_id=org_oid,
            metric_name=metric_name,
            quantity=quantity,
            unit=unit,
            actor_id=actor_oid,
            resource_id=resource_id,
            expires_at=expires_at,
        ),
    )
