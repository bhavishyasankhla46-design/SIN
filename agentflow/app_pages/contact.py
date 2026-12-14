"""AgentFlow Contact & Support Center (`render_contact_page`): public form, tracking, and Help/FAQ."""

from __future__ import annotations

import html
import time
import uuid

import streamlit as st

from backend.auth_service import get_active_session
from components.ui import empty_state, loading_state, page_header, render_footer, status_badge
from config.help_center import list_help_categories, search_help_center
from config.permissions import has_permission
from config.settings import load_settings
from database.connection import DatabaseConnectionError, check_database_health
from models.operations import EnquiryType
from services.contact_service import (
    COMPANY_SIZES,
    CONTACT_METHODS,
    DEMO_TIME_WINDOWS,
    SUPPORT_URGENCY_LEVELS,
    submit_enquiry,
    track_enquiry,
)
from utils.helpers import kpi_card, navigate_to


def render_contact_page() -> None:
    """Render AgentFlow's Contact & Support Center with dynamic enquiry forms, tracking, and FAQs."""
    page_header(
        title="Let's build better customer experiences.",
        subtitle="Have questions about AgentFlow? Our team is ready to help you automate, orchestrate and grow.",
        eyebrow="Contact & Support Center",
        badge_html=status_badge("Support Center", variant="active"),
    )

    if "contact_form_opened_at" not in st.session_state:
        st.session_state["contact_form_opened_at"] = time.monotonic()
    if "contact_session_id" not in st.session_state:
        st.session_state["contact_session_id"] = str(uuid.uuid4())

    if st.session_state.pop("contact_reset_fields", False):
        for field_key in (
            "contact_name_input",
            "contact_email_input",
            "contact_company_input",
            "contact_job_title_input",
            "contact_subject_input",
            "contact_message_input",
            "contact_sales_req",
            "contact_sales_team",
            "contact_sales_timeline",
            "contact_tech_issue",
            "contact_tech_steps",
            "contact_partner_details",
            "contact_hp_input",
        ):
            st.session_state[field_key] = ""
        st.session_state["contact_privacy_consent"] = False

    prefill_subject = str(st.session_state.pop("contact_prefill_subject", "") or "")
    if prefill_subject:
        st.session_state["contact_subject_input"] = prefill_subject
        if "demo" in prefill_subject.lower():
            st.session_state["contact_enquiry_type"] = EnquiryType.BOOK_A_DEMO.value

    session = get_active_session()
    if session is not None and has_permission(session.role, "enquiries.manage"):
        st.info("You are signed in with enquiry management permissions.")
        if st.button("Open Admin Enquiry Triage Console", key="contact_open_admin"):
            navigate_to("app_pages/enquiries_admin.py")

    settings = load_settings(require_secrets=False)
    mongo_configured = settings.readiness_summary()["mongodb"]

    tab_submit, tab_track, tab_faq = st.tabs(
        ["Submit an Enquiry", "Track Enquiry Status", "Help Center & FAQ"]
    )

    with tab_submit:
        col_form, col_info = st.columns([1.65, 1], gap="large")
        with col_form:
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Full Name *", placeholder="Jane Doe", max_chars=120, key="contact_name_input")
            with c2:
                email = st.text_input("Business Email *", placeholder="jane@company.com", max_chars=254, key="contact_email_input")

            c3, c4, c5 = st.columns(3)
            with c3:
                company = st.text_input("Company", placeholder="Northstar Corp", max_chars=120, key="contact_company_input")
            with c4:
                job_title = st.text_input("Job Title", placeholder="Head of CX", max_chars=120, key="contact_job_title_input")
            with c5:
                company_size = st.selectbox("Company Size", options=["Prefer not to say", *COMPANY_SIZES], key="contact_company_size")

            c6, c7 = st.columns(2)
            with c6:
                enquiry_type_val = st.selectbox(
                    "Enquiry Type *",
                    options=[t.value for t in EnquiryType],
                    key="contact_enquiry_type",
                )
            with c7:
                preferred_method = st.selectbox(
                    "Preferred Contact Method",
                    options=list(CONTACT_METHODS),
                    key="contact_pref_method",
                )

            # Enquiry-type specific dynamic fields
            extra_details: dict[str, str] = {}
            if enquiry_type_val == EnquiryType.SALES.value:
                st.markdown("**Sales Inquiry Details**")
                s_req = st.text_area(
                    "Business Requirements *",
                    placeholder="Tell us about your support channels, volume, or target use cases...",
                    key="contact_sales_req",
                    height=90,
                    max_chars=1500,
                )
                sc1, sc2 = st.columns(2)
                with sc1:
                    s_team = st.text_input("Team Size", placeholder="e.g. 25 support agents", key="contact_sales_team", max_chars=120)
                with sc2:
                    s_time = st.text_input("Target Timeline", placeholder="e.g. This quarter / Q2", key="contact_sales_timeline", max_chars=120)
                extra_details = {"business_requirements": s_req, "team_size": s_team, "timeline": s_time}

            elif enquiry_type_val == EnquiryType.TECHNICAL_SUPPORT.value:
                st.markdown("**Technical Support Details**")
                t_issue = st.text_area(
                    "Issue Details *",
                    placeholder="Describe the error message, page, or behavior observed...",
                    key="contact_tech_issue",
                    height=90,
                    max_chars=1500,
                )
                t_steps = st.text_area(
                    "Steps to Reproduce",
                    placeholder="1. Open... 2. Click... 3. Observed...",
                    key="contact_tech_steps",
                    height=80,
                    max_chars=1500,
                )
                t_urg = st.selectbox("Urgency", options=list(SUPPORT_URGENCY_LEVELS), index=1, key="contact_tech_urgency")
                extra_details = {"issue_details": t_issue, "steps_to_reproduce": t_steps, "urgency": t_urg}

            elif enquiry_type_val == EnquiryType.PARTNERSHIP.value:
                st.markdown("**Partnership Details**")
                p_collab = st.text_area(
                    "Collaboration Details *",
                    placeholder="Describe integration, reseller, or technology partnership scope...",
                    key="contact_partner_details",
                    height=90,
                    max_chars=1500,
                )
                extra_details = {"collaboration_details": p_collab}

            elif enquiry_type_val == EnquiryType.BOOK_A_DEMO.value:
                st.markdown("**Demo Scheduling Preference** *(Stored as an enquiry — our team confirms availability by email; no automated calendar booking is claimed.)*")
                dc1, dc2 = st.columns(2)
                with dc1:
                    pref_date = st.date_input("Preferred Date *", key="contact_demo_date")
                with dc2:
                    pref_window = st.selectbox("Preferred Time Window", options=list(DEMO_TIME_WINDOWS), key="contact_demo_window")
                extra_details = {"preferred_date": pref_date.isoformat(), "preferred_time_window": pref_window}

            subject = st.text_input(
                "Subject *",
                placeholder="How can our team help?",
                max_chars=200,
                key="contact_subject_input",
            )
            message = st.text_area(
                "Message *",
                placeholder="Provide full context so we can route your request accurately...",
                height=140,
                max_chars=5000,
                key="contact_message_input",
            )
            # Off-screen honeypot (hidden via CSS `.st-key-contact_hp_input`)
            honeypot = st.text_input("Leave blank", key="contact_hp_input", label_visibility="collapsed")
            consent = st.checkbox(
                "I consent to AgentFlow storing and processing this enquiry to respond to my request. *",
                key="contact_privacy_consent",
            )

            if st.button("Submit Enquiry", type="primary", use_container_width=True, key="contact_submit_btn"):
                elapsed = time.monotonic() - float(st.session_state.get("contact_form_opened_at", time.monotonic()))
                with loading_state("Validating and saving your enquiry..."):
                    result = submit_enquiry(
                        name=name,
                        email=email,
                        company=company,
                        job_title=job_title,
                        company_size=None if company_size == "Prefer not to say" else company_size,
                        enquiry_type=enquiry_type_val,
                        subject=subject,
                        message=message,
                        preferred_contact_method=preferred_method,
                        privacy_consent=consent,
                        extra_details=extra_details,
                        require_consent=True,
                        strict_type_fields=True,
                        honeypot=honeypot,
                        elapsed_seconds=elapsed,
                        session_id=str(st.session_state.get("contact_session_id", "")),
                    )
                if result.ok:
                    st.success(f"{result.message}")
                    if result.email_send_status == "sent":
                        st.info(result.email_status_detail)
                    else:
                        st.caption(f"Email notification status: {result.email_status_detail}")
                    st.session_state["contact_form_opened_at"] = time.monotonic()
                    st.session_state["contact_reset_fields"] = True
                else:
                    detail = f" ({result.error})" if result.error else ""
                    st.error(f"{result.message}{detail}")

        with col_info:
            if mongo_configured:
                health = check_database_health(settings=settings)
                db_val = "Connected" if health.ok else "Unavailable"
                db_delta = f"Atlas DB: {health.database} ({health.latency_ms} ms)" if health.ok else (health.error or "Ping failed")
                db_badge = status_badge("Ready" if health.ok else "Error", variant="active" if health.ok else "error")
                db_tone = "positive" if health.ok else "negative"
            else:
                db_val = "Unconfigured"
                db_delta = "Configure MONGODB_URI in .env or st.secrets"
                db_badge = status_badge("Missing", variant="missing")
                db_tone = "neutral"

            kpi_card(
                label="Enquiry Storage",
                value=db_val,
                delta=db_delta,
                delta_tone=db_tone,
                badge_html=db_badge,
            )
            st.markdown(
                """
                <div class="af-card" style="margin-top:1rem;">
                  <p class="af-card-title">Security &amp; Email Notice</p>
                  <ul class="af-check-list">
                    <li>Unique reference ID generated (<code>AF-YYYYMMDD-XXXXXX</code>)</li>
                    <li>Input sanitization, duplicate-content hash, honeypot &amp; rate limits</li>
                    <li>Confirmation email sent only when SMTP is configured (never faked)</li>
                    <li>Track status anytime using your Enquiry ID + Business Email</li>
                  </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with tab_track:
        st.subheader("Track Your Enquiry Status")
        st.caption(
            "Enter both your Enquiry ID and the exact business email address used on submission. "
            "Internal staff notes remain private."
        )
        t_c1, t_c2 = st.columns(2)
        with t_c1:
            track_id = st.text_input("Enquiry ID", placeholder="AF-20261214-A1B2C3", key="track_enquiry_id")
        with t_c2:
            track_email = st.text_input("Business Email", placeholder="jane@company.com", key="track_enquiry_email")

        if st.button("Check Status", type="primary", key="track_check_btn"):
            try:
                with loading_state("Looking up enquiry status..."):
                    view = track_enquiry(enquiry_id=track_id, email=track_email)
                if view is None:
                    empty_state(
                        "No matching enquiry found",
                        "Verify both your Enquiry ID (e.g. AF-YYYYMMDD-XXXXXX) and business email address.",
                    )
                else:
                    st.markdown(
                        f"""
                        <div class="af-card">
                          <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
                            <strong>{html.escape(view.enquiry_id)} &mdash; {html.escape(view.subject)}</strong>
                            {status_badge(view.status, variant="info")}
                          </div>
                          <p class="af-card-body" style="margin-top:0.6rem;">
                            <strong>Category:</strong> {html.escape(view.enquiry_type)}<br/>
                            <strong>Preferred Contact:</strong> {html.escape(view.preferred_contact_method)}<br/>
                            <strong>Email Notification:</strong> {html.escape(view.email_send_status)}<br/>
                            <strong>Submitted:</strong> {view.created_at.strftime('%Y-%m-%d %H:%M UTC')}<br/>
                            <strong>Last Updated:</strong> {view.updated_at.strftime('%Y-%m-%d %H:%M UTC')}
                          </p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
            except DatabaseConnectionError as exc:
                st.error(f"Database unavailable while looking up enquiry: {exc}")

    with tab_faq:
        st.subheader("Help Center & Searchable FAQ")
        faq_c1, faq_c2 = st.columns([2, 1])
        with faq_c1:
            faq_query = st.text_input(
                "Search Help Center",
                placeholder="Search onboarding, roles, API key, RAG, tracking, security...",
                key="help_center_search",
            )
        with faq_c2:
            faq_cat = st.selectbox(
                "Topic Category",
                options=list_help_categories(),
                key="help_center_category",
            )

        articles = search_help_center(query=faq_query, category=faq_cat)
        if not articles:
            empty_state(
                "No Help Center articles matched your search",
                "Try a broader keyword or submit a question using the 'Submit an Enquiry' tab.",
            )
        else:
            for art in articles:
                with st.expander(f"[{art.category}] {art.question}", expanded=bool(faq_query.strip())):
                    st.write(art.answer)
                    st.caption(f"Tags: {', '.join(art.tags)}")

    render_footer()
