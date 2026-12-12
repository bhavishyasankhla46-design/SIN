"""Public Home page for AgentFlow covering all brand marketing and architecture sections."""

from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st

from app_pages.pricing import render_pricing_cards
from config.pricing import SAMPLE_PRICING_NOTICE
from config.settings import load_settings
from database.connection import check_database_health
from utils.helpers import (
    feature_card,
    kpi_card,
    navigate_to,
    render_footer,
    section_header,
    status_badge,
)
from utils.visuals import render_orchestration_diagram

ASSETS_DIR: Path = Path(__file__).resolve().parent.parent / "assets"


def _inline_svg_logo(svg_path: Path) -> str:
    """Read an SVG file and encode it as an inline <img> data URI for crisp rendering."""
    raw = svg_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return (
        f'<img src="data:image/svg+xml;base64,{b64}" '
        'alt="AgentFlow logo" style="height:46px;width:auto;display:block;" />'
    )


def _render_hero() -> None:
    """Render the Hero section with exact brand copy and functional CTAs."""
    logo_svg = ASSETS_DIR / "logo.svg"
    logo_html = (
        _inline_svg_logo(logo_svg)
        if logo_svg.is_file()
        else '<span style="font-size:1.4rem;font-weight:700;">AgentFlow</span>'
    )

    st.markdown(
        f"""
        <div class="af-hero">
          <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:1rem;">
            {logo_html}
            {status_badge("AI CX & Agent Orchestration", variant="active")}
          </div>
          <h1 class="af-hero-headline">
            Transform Customer Experiences with <span class="af-gradient-text">AI</span>.
          </h1>
          <p class="af-hero-subhead">
            Your intelligent AI team. Coordinated to deliver exceptional customer experiences.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    btn1, btn2, _ = st.columns([1.15, 1.15, 3.2])
    with btn1:
        if st.button("Get Started", type="primary", use_container_width=True, key="home_get_started"):
            navigate_to("register")
    with btn2:
        if st.button("Book a Demo", use_container_width=True, key="home_book_demo"):
            navigate_to("contact", prefill_subject="Book a Demo — Guided Walkthrough")


def _render_platform_overview() -> None:
    """Render Platform Overview and factual runtime readiness cards."""
    section_header(
        title="One Orchestration Control Plane for Customer Experience",
        subtitle="Built on a multi-tenant Python, Streamlit, Pydantic v2, and MongoDB Atlas architecture with strict organization_id isolation.",
        eyebrow="Platform Overview",
    )

    settings = load_settings(require_secrets=False)
    readiness = settings.readiness_summary()

    mongo_ok = readiness["mongodb"]
    if mongo_ok:
        health = check_database_health(settings=settings)
        db_value = "Healthy" if health.ok else "Unavailable"
        db_delta = (
            f"DB: {health.database} ({health.latency_ms} ms)"
            if health.ok
            else (health.error or "Ping failed")[:56]
        )
        db_badge = status_badge("Connected" if health.ok else "Error", variant="active" if health.ok else "error")
        db_tone = "positive" if health.ok else "negative"
    else:
        db_value = "Unconfigured"
        db_delta = "Configure MONGODB_URI in .env"
        db_badge = status_badge("Missing", variant="missing")
        db_tone = "neutral"

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card(
            label="Tenant Isolation",
            value="Enforced",
            delta="Scoped by organization_id",
            delta_tone="positive",
            badge_html=status_badge("Active", variant="active"),
        )
    with c2:
        kpi_card(
            label="MongoDB Atlas",
            value=db_value,
            delta=db_delta,
            delta_tone=db_tone,
            badge_html=db_badge,
        )
    with c3:
        ai_ok = readiness["openai"]
        kpi_card(
            label="AI Provider",
            value="Ready" if ai_ok else "Unconfigured",
            delta=f"Model: {settings.openai_model}" if ai_ok else "Set OPENAI_API_KEY in .env",
            delta_tone="positive" if ai_ok else "neutral",
            badge_html=status_badge("Configured" if ai_ok else "Missing", variant="configured" if ai_ok else "missing"),
        )
    with c4:
        kpi_card(
            label="Agent Topology",
            value="1 + 7",
            delta="Central assistant + 7 specialists",
            badge_html=status_badge("Architecture", variant="demo", show_dot=False),
        )


def _render_ai_assistant_and_orchestration() -> None:
    """Render AI Assistant, Multi-Agent Orchestration diagram, and CX Automation."""
    section_header(
        title="Central AI Assistant & Multi-Agent Orchestration",
        subtitle="A central assistant interprets intent and delegates seamlessly to seven specialized agents.",
        eyebrow="AI Assistant & Orchestration",
        badge_html=status_badge("7-Agent Topology", variant="active"),
    )

    col_left, col_right = st.columns(2, gap="medium")
    with col_left:
        feature_card(
            title="Central AI Assistant",
            eyebrow="Unified Frontline Coordinator",
            description="Captures customer context, checks workspace knowledge, and decides which specialist agent or workflow step should execute next.",
            bullets=(
                "Context-aware routing without losing thread history",
                "Backed by a vendor-agnostic AI provider interface",
                "Clear escalation to human teams when needed",
            ),
        )
    with col_right:
        feature_card(
            title="Customer Experience Automation",
            eyebrow="End-to-End Execution",
            description="Automates triage, priority tagging, sentiment monitoring, and follow-up task creation across your customer operations.",
            bullets=(
                "Deterministic multi-step workflow chains",
                "Urgency & sentiment-driven escalation rules",
                "Audit-logged agent and workflow executions",
            ),
        )

    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)
    render_orchestration_diagram()


def _render_features_and_solutions_preview() -> None:
    """Render concise Features and Industry Solutions previews with navigation links."""
    section_header(
        title="Core Platform Features",
        subtitle="Nine modular capabilities designed for modern customer experience teams.",
        eyebrow="Features",
    )

    f_cols = st.columns(3, gap="medium")
    with f_cols[0]:
        feature_card(
            title="Support & Assistants",
            eyebrow="Intake & Triage",
            description="Coordinate unified support queues with configurable AI assistants and role-specific prompts.",
        )
    with f_cols[1]:
        feature_card(
            title="Workflows & Sentiment",
            eyebrow="Automation & Guardrails",
            description="Chain multi-step automations with sentiment analysis that escalates urgent inquiries to humans.",
        )
    with f_cols[2]:
        feature_card(
            title="Knowledge, CRM & Analytics",
            eyebrow="Context & Telemetry",
            description="Ground replies in indexed documentation and inspect real metrics computed from tenant records.",
        )

    if st.button("View All 9 Features", key="home_all_features"):
        navigate_to("features")

    section_header(
        title="Industry Solutions",
        subtitle="Tailored coordination patterns across six customer-facing operating models.",
        eyebrow="Solutions",
    )

    s_cols = st.columns(3, gap="medium")
    solution_cards = (
        ("E-commerce & Customer Support", "Streamline order inquiries, returns triage, and escalation queues."),
        ("SaaS & Sales Teams", "Ground technical onboarding in docs and qualify inbound leads cleanly."),
        ("Enterprise & Small Businesses", "Scale from lean starter workspaces to strict enterprise governance."),
    )
    for col_widget, (title, desc) in zip(s_cols, solution_cards):
        with col_widget:
            feature_card(title=title, description=desc)

    if st.button("Explore All 6 Solutions", key="home_all_solutions"):
        navigate_to("solutions")


def _render_how_it_works() -> None:
    """Render the four-step How It Works onboarding flow."""
    section_header(
        title="How AgentFlow Works",
        subtitle="Go from isolated tickets to coordinated multi-agent workflows in four structured steps.",
        eyebrow="How It Works",
    )

    steps = (
        ("1", "Connect Workspace", "Configure your organization workspace, team roles, and knowledge documents."),
        ("2", "Configure Agents", "Define specialized AI agents with clear instructions and provider policies."),
        ("3", "Orchestrate Workflows", "Link intake, sentiment checks, and automated follow-up tasks into workflows."),
        ("4", "Monitor & Refine", "Review real conversation outcomes, audit logs, and telemetry dashboards."),
    )
    cols = st.columns(4, gap="medium")
    for col_widget, (num, title, desc) in zip(cols, steps):
        with col_widget:
            st.markdown(
                f"""
                <div class="af-card" style="height:100%;">
                  <div class="af-step-badge">{num}</div>
                  <h3 class="af-card-title">{title}</h3>
                  <p class="af-card-body">{desc}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_pricing_preview() -> None:
    """Render the Home pricing preview powered by `config/pricing.py`."""
    section_header(
        title="Sample Pricing Plans",
        subtitle=SAMPLE_PRICING_NOTICE,
        eyebrow="Pricing",
        badge_html=status_badge("Sample Pricing", variant="demo", show_dot=False),
    )
    annual = st.toggle("Annual billing (sample ~20% savings)", value=True, key="home_pricing_toggle")
    render_pricing_cards(annual=annual, key_prefix="home_pricing")


def _render_faq() -> None:
    """Render transparent FAQ items."""
    section_header(
        title="Frequently Asked Questions",
        subtitle="Direct answers on architecture, data isolation, AI providers, and sample pricing.",
        eyebrow="FAQ",
    )

    faqs = (
        (
            "How does AgentFlow isolate customer data across organizations?",
            "Every tenant document carries an organization_id field, MongoDB indexes are prefixed with organization_id, and the repository layer rejects any query or mutation lacking a matching organization scope.",
        ),
        (
            "Are the pricing numbers shown on the site final?",
            "No. All displayed dollar amounts are clearly marked as Sample Pricing for planning and illustration. Final workspace quotas and pricing are confirmed directly during onboarding.",
        ),
        (
            "Does AgentFlow fabricate AI replies when no API key is configured?",
            "Never. AI calls run behind a typed provider interface in ai/base.py. If an OpenAI API key is missing or unreachable, AgentFlow reports a clear configuration or provider status instead of generating fake output.",
        ),
        (
            "How can I test the contact form and database persistence?",
            "Configure MONGODB_URI in agentflow/.env, run python -m database.initialize, open the Contact page, and submit an inquiry—the validated document is stored in the contact_submissions collection.",
        ),
    )
    for question, answer in faqs:
        with st.expander(question):
            st.write(answer)


def render_home_page() -> None:
    """Entry function for the Home page registered in `st.navigation`."""
    _render_hero()
    _render_platform_overview()
    _render_ai_assistant_and_orchestration()
    _render_features_and_solutions_preview()
    _render_how_it_works()
    _render_pricing_preview()
    _render_faq()
    render_footer()
