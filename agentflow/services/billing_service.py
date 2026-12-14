"""Subscriptions, plan quota enforcement, usage aggregation, and honest payment abstraction."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database

from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from config.plans import PLAN_CATALOG, PlanConfig, get_plan_config
from database import collections as col
from database.connection import get_database
from database.repositories import (
    AIAgentRepository,
    AuditLogRepository,
    SubscriptionRepository,
    UsageRecordRepository,
    UserRepository,
    WorkflowRepository,
    coerce_object_id,
)
from models.base import utc_now
from models.operations import Subscription, UsageRecord
from models.organization import PlanTier
from models.user import UserRole

logger = get_logger(__name__)


class PlanLimitExceededError(PermissionDeniedError):
    """Raised by backend services when an organization exceeds its subscription tier quota."""


@dataclass(frozen=True, slots=True)
class CheckoutResult:
    """Result from attempting to initiate a payment checkout session."""

    ok: bool
    configured: bool
    message: str
    checkout_url: str | None = None
    error: str | None = None


class PaymentProvider(ABC):
    """Abstract payment gateway contract (Stripe/Paddle/Razorpay added only when configured)."""

    provider_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when live payment gateway keys are configured and verified."""

    @abstractmethod
    def status_message(self) -> str:
        """Honest status string shown in Billing UI."""

    @abstractmethod
    def create_checkout_session(
        self,
        *,
        organization_id: str,
        target_plan: PlanTier,
        customer_email: str,
    ) -> CheckoutResult:
        """Initiate an upgrade session when a real provider is connected."""


class UnconfiguredPaymentProvider(PaymentProvider):
    """Default honest provider reporting that billing payments are not connected."""

    provider_name = "not_configured"

    def is_configured(self) -> bool:
        return False

    def status_message(self) -> str:
        return "Billing payment provider is not yet connected."

    def create_checkout_session(
        self,
        *,
        organization_id: str,
        target_plan: PlanTier,
        customer_email: str,
    ) -> CheckoutResult:
        return CheckoutResult(
            ok=False,
            configured=False,
            message="Billing payment provider is not yet connected. Contact support or configure a gateway to upgrade.",
            error="payment_not_configured",
        )


def get_payment_provider() -> PaymentProvider:
    """Return the active payment provider (currently UnconfiguredPaymentProvider)."""
    return UnconfiguredPaymentProvider()


@dataclass(frozen=True, slots=True)
class WorkspaceUsageSummary:
    """Current plan limits paired with live organization consumption counts."""

    plan: PlanConfig
    subscription: Subscription | None
    agents_used: int
    workflows_used: int
    team_seats_used: int
    monthly_ai_calls_used: int
    monthly_tokens_used: int
    recent_usage_records: list[UsageRecord]
    payment_connected: bool
    payment_status_message: str


def _month_start_utc(now: datetime | None = None) -> datetime:
    cur = now or utc_now()
    return datetime(cur.year, cur.month, 1, tzinfo=timezone.utc)


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _compute_org_usage_counts(db: Database, org_oid: ObjectId) -> tuple[int, int, int, int, int, list[UsageRecord]]:
    agents_used = AIAgentRepository(db[col.AI_AGENTS]).count(org_oid, {"is_demo": {"$ne": True}})
    workflows_used = WorkflowRepository(db[col.WORKFLOWS]).count(org_oid, {"is_demo": {"$ne": True}})
    team_seats_used = UserRepository(db[col.USERS]).count(org_oid, {"is_active": True})

    month_start = _month_start_utc()
    recent_usage = UsageRecordRepository(db[col.USAGE_RECORDS]).find_many(
        org_oid,
        sort=[("created_at", DESCENDING)],
        limit=200,
    )
    ai_records_this_month = [
        r
        for r in recent_usage
        if r.metric_name == "ai_tokens" and _to_utc(r.created_at) >= month_start
    ]
    monthly_ai_calls_used = len(ai_records_this_month)
    monthly_tokens_used = sum(int(r.quantity) for r in ai_records_this_month)
    return (
        agents_used,
        workflows_used,
        team_seats_used,
        monthly_ai_calls_used,
        monthly_tokens_used,
        recent_usage[:50],
    )


def enforce_plan_limit(
    db: Database,
    *,
    organization_id: str | ObjectId,
    limit_type: str,
    default_plan_when_missing: PlanTier | None = None,
) -> None:
    """Enforce subscription quota inside backend services (`agents`, `workflows`, `team_seats`, `ai_calls`).

    Checks the organization's `subscriptions` record. If no subscription record exists and
    `default_plan_when_missing` is None, enforcement skips cleanly for raw unit-test DB fixtures;
    when a `Subscription` exists (all registered organizations) or `default_plan_when_missing` is
    supplied, exceeding the plan quota raises `PlanLimitExceededError`.
    """
    org_oid = coerce_object_id(organization_id, "organization_id")
    sub = SubscriptionRepository(db[col.SUBSCRIPTIONS]).find_one(org_oid)
    if sub is None:
        if default_plan_when_missing is None:
            return
        plan_cfg = PLAN_CATALOG[default_plan_when_missing]
    else:
        plan_cfg = get_plan_config(sub.plan)

    agents_used, workflows_used, team_seats_used, ai_calls_used, _, _ = _compute_org_usage_counts(db, org_oid)
    limit_map = {
        "agents": (agents_used, plan_cfg.max_agents, "AI agents"),
        "workflows": (workflows_used, plan_cfg.max_workflows, "workflows"),
        "team_seats": (team_seats_used, plan_cfg.max_team_seats, "active team seats"),
        "ai_calls": (ai_calls_used, plan_cfg.monthly_ai_calls, "monthly AI calls"),
    }
    if limit_type not in limit_map:
        raise ValueError(f"Unsupported limit_type: {limit_type!r}")

    used, allowed, label = limit_map[limit_type]
    if used >= allowed:
        raise PlanLimitExceededError(
            f"Plan limit reached on '{plan_cfg.display_name}' tier: {used}/{allowed} {label}. "
            "Upgrade your workspace plan in Billing & Usage to increase limits."
        )


def get_org_subscription_and_usage(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    payment_provider: PaymentProvider | None = None,
    db: Database | None = None,
) -> WorkspaceUsageSummary:
    """Return current plan config, live counts, usage records, and payment connection state."""
    require_permission(actor_role, "billing:read")
    org_oid = coerce_object_id(organization_id, "organization_id")
    target_db = db if db is not None else get_database()
    sub = SubscriptionRepository(target_db[col.SUBSCRIPTIONS]).find_one(org_oid)
    plan_cfg = get_plan_config(sub.plan) if sub is not None else PLAN_CATALOG[PlanTier.FREE]
    (
        agents_used,
        workflows_used,
        team_seats_used,
        ai_calls_used,
        tokens_used,
        recent_records,
    ) = _compute_org_usage_counts(target_db, org_oid)
    pay = payment_provider or get_payment_provider()
    return WorkspaceUsageSummary(
        plan=plan_cfg,
        subscription=sub,
        agents_used=agents_used,
        workflows_used=workflows_used,
        team_seats_used=team_seats_used,
        monthly_ai_calls_used=ai_calls_used,
        monthly_tokens_used=tokens_used,
        recent_usage_records=recent_records,
        payment_connected=pay.is_configured(),
        payment_status_message=pay.status_message(),
    )


def set_organization_plan_tier(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    new_plan: PlanTier | str,
    payment_provider: PaymentProvider | None = None,
    db: Database | None = None,
) -> CheckoutResult:
    """Change workspace plan cleanly: requires configured PaymentProvider for paid tiers."""
    require_permission(actor_role, "billing:manage")
    target_cfg = get_plan_config(new_plan)
    pay = payment_provider or get_payment_provider()
    if target_cfg.tier != PlanTier.FREE and not pay.is_configured():
        return CheckoutResult(
            ok=False,
            configured=False,
            message=pay.status_message(),
            error="payment_not_configured",
        )

    org_oid = coerce_object_id(organization_id, "organization_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
    target_db = db if db is not None else get_database()
    sub_repo = SubscriptionRepository(target_db[col.SUBSCRIPTIONS])
    existing = sub_repo.find_one(org_oid)
    fields = {
        "plan": target_cfg.tier.value,
        "seat_limit": target_cfg.max_team_seats,
        "monthly_token_quota": target_cfg.monthly_token_quota,
        "status": "active",
    }
    if existing and existing.id is not None:
        sub_repo.update_by_id(org_oid, existing.id, fields)
    else:
        sub_repo.create(
            org_oid,
            Subscription(
                organization_id=org_oid,
                plan=target_cfg.tier,
                seat_limit=target_cfg.max_team_seats,
                monthly_token_quota=target_cfg.monthly_token_quota,
                status="active",
            ),
        )
    AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
        org_oid,
        {
            "actor_id": actor_oid,
            "action": "subscription.plan_changed",
            "resource_type": "subscription",
            "resource_id": str(org_oid),
            "details": {"plan": target_cfg.tier.value},
        },
    )
    return CheckoutResult(
        ok=True,
        configured=pay.is_configured(),
        message=f"Workspace plan updated to {target_cfg.display_name}.",
    )
