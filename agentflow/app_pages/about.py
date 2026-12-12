"""About page describing AgentFlow's mission, engineering principles, and architecture."""

from __future__ import annotations

import streamlit as st

from utils.helpers import feature_card, navigate_to, render_footer, section_header, status_badge


def render_about_page() -> None:
    """Render the AgentFlow About page."""
    section_header(
        title="Built for Coordinated, Trustworthy AI Workflows",
        subtitle="AgentFlow brings deterministic multi-tenant engineering to AI customer experience orchestration.",
        eyebrow="About AgentFlow",
        badge_html=status_badge("Architecture & Values", variant="active"),
    )

    st.markdown(
        """
        <div class="af-hero">
          <h3 style="margin:0 0 0.5rem 0;">Intelligent Agents. Seamless Workflows.</h3>
          <p class="af-card-body" style="font-size:0.96rem;">
            Customer experience teams do not need isolated chatbots that guess in the dark.
            AgentFlow coordinates a central intake assistant with specialized agents for triage,
            knowledge retrieval, sentiment monitoring, workflow automation, and analytics —
            inside strict per-organization security boundaries.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns(2, gap="medium")
    with col1:
        feature_card(
            title="Strict Tenant Isolation",
            eyebrow="Principle 01",
            description="Every tenant record carries a mandatory organization_id and passes through repository-level scope enforcement.",
            bullets=(
                "No cross-organization queries or leaks",
                "Compound MongoDB indexes prefixed by organization_id",
                "Role-based workspace governance",
            ),
        )
    with col2:
        feature_card(
            title="Provider-Agnostic AI Layer",
            eyebrow="Principle 02",
            description="AI orchestration sits behind a clean vendor interface so models and providers evolve without rewriting workflows.",
            bullets=(
                "OpenAI SDK behind an abstract provider contract",
                "Explicit failure states when keys are absent",
                "No fabricated AI responses or invented telemetry",
            ),
        )

    col3, col4 = st.columns(2, gap="medium")
    with col3:
        feature_card(
            title="Human-in-the-Loop Control",
            eyebrow="Principle 03",
            description="Sentiment and urgency checks escalate sensitive conversations directly to human operators with full context.",
            bullets=(
                "Clear status and priority badges",
                "Auditable agent and workflow execution logs",
                "Transparent handoffs without silent failures",
            ),
        )
    with col4:
        feature_card(
            title="Honest Operational Metrics",
            eyebrow="Principle 04",
            description="Analytics and diagnostics reflect actual stored records and live system health checks—never synthetic benchmarks.",
            bullets=(
                "MongoDB Atlas ping & latency checks",
                "Illustrative previews explicitly labeled DEMO",
                "Clear sample pricing disclosures",
            ),
        )

    st.markdown("<div style='height:1.25rem;'></div>", unsafe_allow_html=True)
    btn1, btn2, _ = st.columns([1.2, 1.2, 3])
    with btn1:
        if st.button("Talk to Our Team", type="primary", use_container_width=True, key="about_to_contact"):
            navigate_to("contact", prefill_subject="Architecture & Partnership Inquiry")
    with btn2:
        if st.button("Explore Features", use_container_width=True, key="about_to_features"):
            navigate_to("features")

    render_footer()
