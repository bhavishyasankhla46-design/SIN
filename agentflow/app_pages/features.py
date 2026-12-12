"""Features page covering all nine AgentFlow platform capabilities."""

from __future__ import annotations

import streamlit as st

from utils.helpers import feature_card, navigate_to, render_footer, section_header, status_badge

_FEATURES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "Support",
        "Unified Omnichannel Support",
        "Route inbound customer requests across web and email queues with clear SLA status tracking and tenant-scoped history.",
        ("Structured conversation threading", "Priority & SLA status badges", "Seamless human escalation"),
    ),
    (
        "Assistants",
        "Central & Specialized Assistants",
        "Deploy a central intake assistant backed by configurable specialist agents with strict system prompts and model policies.",
        ("Role-specific agent instructions", "Configurable temperature & provider", "Explicit fallback handling"),
    ),
    (
        "Orchestration",
        "Multi-Agent Orchestration",
        "Coordinate up to seven specialized agents from a single control plane so complex customer issues reach the right capability.",
        ("Deterministic step routing", "Context handoff across agents", "Full execution audit logs"),
    ),
    (
        "Workflow Automation",
        "Visual & Rule-Based Workflows",
        "Automate intake triage, follow-up tasks, and structured escalations using multi-step workflow definitions.",
        ("Trigger-based step chains", "Execution status tracking", "Idempotent task retries"),
    ),
    (
        "Sentiment Analysis",
        "Tone & Urgency Detection",
        "Identify frustrated or time-sensitive inquiries early so high-priority conversations surface immediately for review.",
        ("Priority level classification", "Escalation policy hooks", "Transparent confidence signals"),
    ),
    (
        "Customer Management",
        "Tenant-Scoped Customer Profiles",
        "Maintain unified customer records, company context, and interaction timelines isolated per organization_id.",
        ("Organization-scoped CRM records", "Searchable tags & metadata", "Deduplicated contact profiles"),
    ),
    (
        "Collaboration",
        "Human-in-the-Loop Teamwork",
        "Equip support and operations teams with role-based workspaces, invitations, notifications, and shared thread context.",
        ("Role-based access permissions", "Workspace member invitations", "In-app notifications & audit trail"),
    ),
    (
        "Analytics",
        "Real-Data Operational Telemetry",
        "Track real conversation volumes, agent latency, token usage, and workflow completion rates computed from stored records.",
        ("Pandas & Plotly visualizations", "Zero invented statistics", "Tenant-isolated metric queries"),
    ),
    (
        "Knowledge Management",
        "Grounded Knowledge Base",
        "Organize help articles, runbooks, and product documentation so agents ground answers in verified tenant knowledge.",
        ("Full-text MongoDB indexing", "Document status lifecycle", "Tagged retrieval context"),
    ),
)


def render_features_page() -> None:
    """Render the AgentFlow Features page."""
    section_header(
        title="Platform Capabilities",
        subtitle="Nine modular pillars engineered to coordinate intelligent agents and customer workflows.",
        eyebrow="Features",
        badge_html=status_badge("9 Core Modules", variant="active"),
    )

    for row_start in range(0, len(_FEATURES), 3):
        cols = st.columns(3, gap="medium")
        for col_widget, item in zip(cols, _FEATURES[row_start : row_start + 3]):
            title, eyebrow, description, bullets = item
            with col_widget:
                feature_card(
                    title=title,
                    eyebrow=eyebrow,
                    description=description,
                    bullets=bullets,
                )

    st.markdown("<div style='height:1.25rem;'></div>", unsafe_allow_html=True)
    cta_col1, cta_col2, _ = st.columns([1.2, 1.2, 3])
    with cta_col1:
        if st.button("Explore Solutions", type="primary", use_container_width=True, key="feat_to_sol"):
            navigate_to("solutions")
    with cta_col2:
        if st.button("Book a Demo", use_container_width=True, key="feat_to_contact"):
            navigate_to("contact", prefill_subject="Book a Demo — Features Walkthrough")

    render_footer()
