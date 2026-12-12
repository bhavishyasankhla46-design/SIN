"""Invitation acceptance page for joining an existing AgentFlow organization."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import accept_invitation, store_session
from utils.helpers import navigate_to, render_footer, section_header, status_badge


def render_accept_invite_page() -> None:
    """Render the invitation acceptance flow using a token issued by an admin/manager."""
    section_header(
        title="Accept Workspace Invitation",
        subtitle="Enter your invitation token to join your organization with your assigned role.",
        eyebrow="Team Onboarding",
        badge_html=status_badge("Token Verified", variant="active"),
    )

    query_token = str(st.query_params.get("invite_token", "") or "")
    if query_token and not st.session_state.get("accept_invite_token"):
        st.session_state["accept_invite_token"] = query_token

    with st.form("af_accept_invite_form", clear_on_submit=False):
        token = st.text_input("Invitation Token *", key="accept_invite_token")
        full_name = st.text_input("Your Full Name *", placeholder="Alex Rivera", key="accept_invite_name")
        password = st.text_input("Create Password * (min 8 chars)", type="password", key="accept_invite_pw")
        confirm_password = st.text_input("Confirm Password *", type="password", key="accept_invite_pw2")
        submitted = st.form_submit_button("Accept & Join Workspace", type="primary", use_container_width=True)

    if submitted:
        if password != confirm_password:
            st.error("Passwords do not match.")
        else:
            result = accept_invitation(
                token=token,
                full_name=full_name,
                password=password,
            )
            if result.ok and result.session is not None:
                store_session(result.session)
                st.success(result.message)
                st.rerun()
            else:
                st.error(result.message)

    if st.button("Back to Sign In", key="invite_to_login"):
        navigate_to("login")

    render_footer()
