"""Solutions page covering six target industries and operational teams."""

from __future__ import annotations

import streamlit as st

from utils.helpers import feature_card, navigate_to, render_footer, section_header, status_badge

_SOLUTIONS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "E-commerce",
        "Retail & Order Experience",
        "Coordinate order status inquiries, return eligibility workflows, and post-purchase triage without losing customer context.",
        ("Order & return intake triage", "Knowledge-grounded policy answers", "Priority escalation for shipping issues"),
    ),
    (
        "SaaS",
        "Product Onboarding & Technical CX",
        "Route billing, permissions, and technical troubleshooting questions to specialized agents grounded in your product docs.",
        ("Workspace onboarding checklists", "Documentation search & citations", "Structured bug-report handoffs"),
    ),
    (
        "Customer Support",
        "High-Touch Support Operations",
        "Unify queue triage, sentiment monitoring, and team collaboration in one multi-tenant workspace.",
        ("Urgency & sentiment classification", "Assistant task queues", "Full agent-to-human audit history"),
    ),
    (
        "Sales",
        "Inbound Qualification & Routing",
        "Capture inbound inquiries, classify intent, enrich company context, and route qualified leads cleanly to account teams.",
        ("Structured intake validation", "Company & topic categorization", "Automated follow-up task creation"),
    ),
    (
        "Enterprise Operations",
        "Governed Multi-Team Workflows",
        "Enforce strict organization_id data isolation, role-based access, and auditable execution across departments.",
        ("Mandatory tenant isolation", "Audit logs for every action", "Provider-agnostic model policies"),
    ),
    (
        "Small Businesses",
        "Lean AI Team Coordination",
        "Launch a focused AI assistant and structured workflows in minutes without dedicated infrastructure engineering.",
        ("Quick workspace configuration", "Ready-to-use agent templates", "Predictable Starter plan structure"),
    ),
)


def render_solutions_page() -> None:
    """Render the AgentFlow Industry & Team Solutions page."""
    section_header(
        title="Solutions by Industry & Team",
        subtitle="Illustrative workflow patterns tailored to six customer-facing operating models.",
        eyebrow="Solutions",
        badge_html=status_badge("Illustrative Workflows", variant="demo", show_dot=False),
    )

    for row_start in range(0, len(_SOLUTIONS), 2):
        cols = st.columns(2, gap="medium")
        for col_widget, item in zip(cols, _SOLUTIONS[row_start : row_start + 2]):
            title, eyebrow, description, bullets = item
            with col_widget:
                feature_card(
                    title=title,
                    eyebrow=eyebrow,
                    description=description,
                    bullets=bullets,
                )
                if st.button(
                    f"Discuss {title} Solution",
                    key=f"sol_cta_{title.lower().replace(' ', '_')}",
                    use_container_width=True,
                ):
                    navigate_to("contact", prefill_subject=f"Solution Inquiry: {title}")

    render_footer()
