"""Password reset request and token completion page."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import request_password_reset, reset_password_with_token
from config.settings import load_settings
from utils.helpers import navigate_to, render_footer, section_header, status_badge


def render_reset_password_page() -> None:
    """Render password reset request and token redemption flows."""
    settings = load_settings(require_secrets=False)
    smtp_ok = settings.is_smtp_configured()

    section_header(
        title="Reset Your Password",
        subtitle="Reset tokens are cryptographically hashed (SHA-256) and expire after 30 minutes.",
        eyebrow="Account Recovery",
        badge_html=status_badge(
            "SMTP Ready" if smtp_ok else "SMTP Not Configured",
            variant="configured" if smtp_ok else "pending",
        ),
    )

    if not smtp_ok:
        st.info(
            "SMTP email delivery is not configured (`SMTP_HOST` / `SMTP_FROM_EMAIL` unset). "
            + (
                "Because `APP_ENV` is in development mode, a reset link/token will be displayed locally after requesting."
                if settings.is_development_mode()
                else "Reset links cannot be displayed outside development mode until SMTP is configured."
            )
        )

    query_token = str(st.query_params.get("reset_token", "") or "")
    if query_token and not st.session_state.get("reset_token_input"):
        st.session_state["reset_token_input"] = query_token

    tab_request, tab_confirm = st.tabs(["1. Request Reset Link", "2. Set New Password"])

    with tab_request:
        with st.form("af_reset_request_form", clear_on_submit=False):
            email = st.text_input("Account Email", placeholder="you@company.com", key="reset_email")
            req_submitted = st.form_submit_button("Request Reset Token", type="primary", use_container_width=True)

        if req_submitted:
            res = request_password_reset(email=email, settings=settings)
            if res.ok:
                st.success(res.message)
                if res.dev_reset_token:
                    st.code(f"Development Reset Token: {res.dev_reset_token}\nDevelopment Link: {res.dev_reset_link}", language="text")
            else:
                st.error(res.message)

    with tab_confirm:
        with st.form("af_reset_confirm_form", clear_on_submit=False):
            token = st.text_input("Reset Token", key="reset_token_input")
            new_password = st.text_input("New Password (min 8 chars)", type="password", key="reset_new_pw")
            confirm_pw = st.text_input("Confirm New Password", type="password", key="reset_confirm_pw")
            confirm_submitted = st.form_submit_button("Update Password", type="primary", use_container_width=True)

        if confirm_submitted:
            if new_password != confirm_pw:
                st.error("Passwords do not match.")
            else:
                res = reset_password_with_token(token=token, new_password=new_password)
                if res.ok:
                    st.success(res.message)
                else:
                    st.error(res.message)

    if st.button("Back to Sign In", key="reset_to_login"):
        navigate_to("login")

    render_footer()
