"""Centralized pricing configuration dictionary for AgentFlow (sample pricing)."""

from __future__ import annotations

from typing import TypedDict


class PricingTierConfig(TypedDict):
    """Structured definition for a single pricing tier."""

    key: str
    name: str
    badge: str
    tagline: str
    monthly_price_usd: int
    yearly_price_usd: int
    billing_note: str
    cta_label: str
    highlighted: bool
    highlights: tuple[str, ...]


SAMPLE_PRICING_NOTICE: str = (
    "Sample pricing shown for planning and illustration only. "
    "Final workspace quotas and commercial terms are confirmed during onboarding."
)

YEARLY_DISCOUNT_NOTE: str = "Save ~20% with annual billing (sample rates)"

PRICING_PLANS: dict[str, PricingTierConfig] = {
    "starter": {
        "key": "starter",
        "name": "Starter",
        "badge": "Sample Pricing",
        "tagline": "For small teams launching their first AI support workflows.",
        "monthly_price_usd": 49,
        "yearly_price_usd": 39,
        "billing_note": "per workspace / month (sample)",
        "cta_label": "Start with Starter",
        "highlighted": False,
        "highlights": (
            "Up to 3 specialized AI agents",
            "1 organization workspace with RBAC",
            "Knowledge base indexing & citations",
            "Standard email & web intake routing",
            "Conversation history & basic analytics",
        ),
    },
    "professional": {
        "key": "professional",
        "name": "Professional",
        "badge": "Recommended • Sample",
        "tagline": "For growing CX teams orchestrating multi-agent workflows.",
        "monthly_price_usd": 149,
        "yearly_price_usd": 119,
        "billing_note": "per workspace / month (sample)",
        "cta_label": "Choose Professional",
        "highlighted": True,
        "highlights": (
            "All 7 specialized agent templates",
            "Multi-step workflow automation builder",
            "Real-time sentiment & escalation routing",
            "Team collaboration & internal notes",
            "Extended analytics & audit logs",
        ),
    },
    "enterprise": {
        "key": "enterprise",
        "name": "Enterprise",
        "badge": "Sample Pricing",
        "tagline": "For high-volume operations needing strict governance and scale.",
        "monthly_price_usd": 499,
        "yearly_price_usd": 399,
        "billing_note": "per workspace / month (sample)",
        "cta_label": "Contact Enterprise Team",
        "highlighted": False,
        "highlights": (
            "Unlimited custom agent topologies",
            "Dedicated tenant isolation & custom SLAs",
            "Provider abstraction with custom model routing",
            "Full compliance audit log retention",
            "Guided onboarding & architecture review",
        ),
    },
}

PRICING_COMPARISON_ROWS: tuple[dict[str, str], ...] = (
    {
        "feature": "Specialized AI Agents",
        "starter": "Up to 3",
        "professional": "Up to 15 (7 templates)",
        "enterprise": "Unlimited",
    },
    {
        "feature": "Multi-Agent Orchestration",
        "starter": "Sequential basics",
        "professional": "Full conditional routing",
        "enterprise": "Custom topologies & SLAs",
    },
    {
        "feature": "Tenant Organization Isolation",
        "starter": "Included",
        "professional": "Included",
        "enterprise": "Included + Dedicated review",
    },
    {
        "feature": "Sentiment & Escalation Rules",
        "starter": "Standard thresholds",
        "professional": "Real-time priority routing",
        "enterprise": "Custom policies & webhooks",
    },
    {
        "feature": "Knowledge Base Management",
        "starter": "Up to 100 documents",
        "professional": "Up to 2,500 documents",
        "enterprise": "Unlimited documents",
    },
    {
        "feature": "Analytics & Telemetry",
        "starter": "Core summary metrics",
        "professional": "Interactive trend dashboards",
        "enterprise": "Full export & audit trails",
    },
    {
        "feature": "Support & Onboarding",
        "starter": "Documentation & email",
        "professional": "Priority onboarding",
        "enterprise": "Dedicated solutions architect",
    },
)
