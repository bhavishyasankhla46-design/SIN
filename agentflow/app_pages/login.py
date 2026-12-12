"""Sign-in page using bcrypt verification and MongoDB rate-limited lockouts."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import login_user, store_session
from utils.helpers import navigate_to, render_footer, section_header, status_badge


def render_login_page() -> None:
    """Render the AgentFlow user sign-in page."""
    section_header(
        title="Sign In to AgentFlow",
        subtitle="Access your organization's AI agents, workflows, and team workspace.",
        eyebrow="Authentication",
        badge_html=status_badge("Organization Scoped", variant="active"),
    )

    expired_msg = st.session_state.pop("af_session_expired_notice", None)
    if expired_msg:
        st.warning(expired_msg)

    col_form, col_side = st.columns([1.3, 1], gap="large")
    with col_form:
        with st.form("af_login_form", clear_on_submit=False):
            email = st.text_input("Work Email", placeholder="you@company.com", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

        if submitted:
            result = login_user(email=email, password=password)
            if result.ok and result.session is not None:
                store_session(result.session)
                st.success(result.message)
                st.rerun()
            else:
                st.error(result.message)

    with col_side:
        st.markdown(
            """
            <div class="af-card">
              <p class="af-card-title">Security &amp; Account Links</p>
              <p class="af-card-body">
                Passwords are verified with <code>bcrypt</code>. Repeated failed attempts trigger
                a temporary MongoDB-backed lockout.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
        if st.button("Create Organization Account", use_container_width=True, key="login_to_register"):
            navigate_to("register")
        if st.button("Forgot Password?", use_container_width=True, key="login_to_reset"):
            navigate_to("reset_password")
        if st.button("Have an Invitation Token?", use_container_width=True, key="login_to_invite"):
            navigate_to("accept_invite")

    render_footer()
