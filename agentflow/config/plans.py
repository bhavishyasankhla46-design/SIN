"""Central plan limits and feature entitlements configuration for Free, Starter, Pro, Enterprise."""

from __future__ import annotations

from dataclasses import dataclass

from models.organization import PlanTier


@dataclass(frozen=True, slots=True)
class PlanConfig:
    """Quota limits and entitlements for a workspace subscription tier."""

    tier: PlanTier
    display_name: str
    sample_monthly_price_usd: int
    max_agents: int
    monthly_ai_calls: int
    max_workflows: int
    max_team_seats: int
    monthly_token_quota: int
    features: tuple[str, ...]


PLAN_CATALOG: dict[PlanTier, PlanConfig] = {
    PlanTier.FREE: PlanConfig(
        tier=PlanTier.FREE,
        display_name="Free",
        sample_monthly_price_usd=0,
        max_agents=2,
        monthly_ai_calls=100,
        max_workflows=2,
        max_team_seats=2,
        monthly_token_quota=50_000,
        features=("inbox", "crm_read", "basic_analytics"),
    ),
    PlanTier.STARTER: PlanConfig(
        tier=PlanTier.STARTER,
        display_name="Starter",
        sample_monthly_price_usd=49,
        max_agents=10,
        monthly_ai_calls=1_000,
        max_workflows=10,
        max_team_seats=5,
        monthly_token_quota=250_000,
        features=("inbox", "crm_full", "basic_analytics", "ai_assistant", "workflows"),
    ),
    PlanTier.PRO: PlanConfig(
        tier=PlanTier.PRO,
        display_name="Pro",
        sample_monthly_price_usd=149,
        max_agents=25,
        monthly_ai_calls=25_000,
        max_workflows=50,
        max_team_seats=25,
        monthly_token_quota=2_500_000,
        features=(
            "inbox",
            "crm_full",
            "deep_analytics",
            "ai_assistant",
            "workflows",
            "knowledge_base",
            "webhooks",
        ),
    ),
    PlanTier.ENTERPRISE: PlanConfig(
        tier=PlanTier.ENTERPRISE,
        display_name="Enterprise",
        sample_monthly_price_usd=499,
        max_agents=9_999,
        monthly_ai_calls=1_000_000,
        max_workflows=9_999,
        max_team_seats=9_999,
        monthly_token_quota=25_000_000,
        features=("all",),
    ),
}


def get_plan_config(plan: PlanTier | str) -> PlanConfig:
    """Resolve `PlanConfig` cleanly from a `PlanTier` or lowercase tier name."""
    if isinstance(plan, PlanTier):
        return PLAN_CATALOG[plan]
    cleaned = str(plan).strip().lower()
    if cleaned == "professional":
        return PLAN_CATALOG[PlanTier.PRO]
    return PLAN_CATALOG[PlanTier(cleaned)]
