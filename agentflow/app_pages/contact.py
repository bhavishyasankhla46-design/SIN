"""Contact page with validated, spam-protected inquiry form saving to `contact_submissions`."""

from __future__ import annotations

import time

import streamlit as st

from backend.contact_service import submit_contact_form
from config.settings import load_settings
from database.connection import check_database_health
from utils.helpers import kpi_card, render_footer, section_header, status_badge

_MIN_HUMAN_FORM_SECONDS = 1.5


def render_contact_page() -> None:
    """Render the AgentFlow Contact & Demo Request page."""
    section_header(
        title="Contact & Book a Demo",
        subtitle="Send an inquiry directly to our team. Validated submissions are stored in MongoDB `contact_submissions`.",
        eyebrow="Get In Touch",
        badge_html=status_badge("Live Form", variant="active"),
    )

    if "contact_form_opened_at" not in st.session_state:
        st.session_state["contact_form_opened_at"] = time.monotonic()

    prefill_subject = str(st.session_state.pop("contact_prefill_subject", "") or "")
    if prefill_subject:
        st.session_state["contact_subject_input"] = prefill_subject

    settings = load_settings(require_secrets=False)
    mongo_configured = settings.readiness_summary()["mongodb"]

    col_form, col_info = st.columns([1.6, 1], gap="large")

    with col_form:
        with st.form("agentflow_contact_form", clear_on_submit=False):
            name = st.text_input(
                "Full Name *",
                placeholder="Jane Doe",
                max_chars=120,
                key="contact_name_input",
            )
            email = st.text_input(
                "Work Email *",
                placeholder="jane@company.com",
                max_chars=254,
                key="contact_email_input",
            )
            company = st.text_input(
                "Company (Optional)",
                placeholder="Your Organization",
                max_chars=120,
                key="contact_company_input",
            )
            subject = st.text_input(
                "Subject *",
                placeholder="Book a Demo / Workspace Onboarding",
                max_chars=200,
                key="contact_subject_input",
            )
            message = st.text_area(
                "Message *",
                placeholder="Tell us about your customer experience workflows, volume, or timeline...",
                height=150,
                max_chars=5000,
                key="contact_message_input",
            )
            submitted = st.form_submit_button(
                "Send Message",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            elapsed = time.monotonic() - float(
                st.session_state.get("contact_form_opened_at", time.monotonic())
            )
            if elapsed < _MIN_HUMAN_FORM_SECONDS:
                st.error(
                    "Submission arrived too quickly. Please review your details and submit again."
                )
            else:
                result = submit_contact_form(
                    name=name,
                    email=email,
                    company=company,
                    subject=subject,
                    message=message,
                )
                if result.ok:
                    st.success(
                        f"{result.message} Reference ID: `{result.submission_id}`"
                    )
                    st.session_state["contact_form_opened_at"] = time.monotonic()
                else:
                    detail = f" ({result.error})" if result.error else ""
                    st.error(f"{result.message}{detail}")

    with col_info:
        if mongo_configured:
            health = check_database_health(settings=settings)
            db_val = "Connected" if health.ok else "Unavailable"
            db_delta = (
                f"Atlas DB: {health.database} ({health.latency_ms} ms)"
                if health.ok
                else (health.error or "Ping failed")
            )
            db_badge = status_badge(
                "Ready" if health.ok else "Error",
                variant="active" if health.ok else "error",
            )
            db_tone = "positive" if health.ok else "negative"
        else:
            db_val = "Unconfigured"
            db_delta = "Set MONGODB_URI in .env to persist inquiries"
            db_badge = status_badge("Missing", variant="missing")
            db_tone = "neutral"

        kpi_card(
            label="Submission Storage",
            value=db_val,
            delta=db_delta,
            delta_tone=db_tone,
            badge_html=db_badge,
        )

        st.markdown(
            """
            <div class="af-card" style="margin-top:1rem;">
              <p class="af-card-title">Spam &amp; Validation Protections</p>
              <ul class="af-check-list">
                <li>Pydantic v2 schema &amp; email format validation</li>
                <li>MongoDB TTL rate-limiting (max 3 inquiries / 15 min per email)</li>
                <li>Link-flood and rapid-burst submission guards</li>
                <li>Persisted cleanly to <code>contact_submissions</code></li>
              </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    render_footer()
