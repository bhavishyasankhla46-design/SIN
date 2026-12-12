"""User profile, password change, session status, and OIDC evaluation note."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import (
    change_user_password,
    get_active_session,
    store_session,
    update_user_profile,
)
from config.permissions import PERMISSIONS_MATRIX, ROLE_DISPLAY_NAMES
from utils.helpers import render_footer, section_header, status_badge


def render_profile_page() -> None:
    """Render the signed-in user's profile and password settings."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view your profile.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    section_header(
        title="Your Profile & Security",
        subtitle=f"Account settings for {session.email} inside {session.organization_name}.",
        eyebrow="Account",
        badge_html=status_badge(role_label, variant="active"),
    )

    col_profile, col_pw = st.columns(2, gap="large")
    with col_profile:
        st.subheader("Profile Details")
        with st.form("af_profile_form", clear_on_submit=False):
            full_name = st.text_input("Full Name", value=session.full_name, max_chars=120)
            st.text_input("Email", value=session.email, disabled=True)
            st.text_input("Organization", value=f"{session.organization_name} ({session.organization_id})", disabled=True)
            st.text_input("Session Expires (UTC)", value=session.expires_at.strftime("%Y-%m-%d %H:%M UTC"), disabled=True)
            save_profile = st.form_submit_button("Save Profile", type="primary", use_container_width=True)

        if save_profile:
            res = update_user_profile(
                organization_id=session.organization_id,
                user_id=session.user_id,
                full_name=full_name,
            )
            if res.ok:
                updated_session = session.model_copy(update={"full_name": full_name.strip()})
                store_session(updated_session)
                st.success(res.message)
                st.rerun()
            else:
                st.error(res.message)

    with col_pw:
        st.subheader("Change Password")
        with st.form("af_change_pw_form", clear_on_submit=True):
            current_pw = st.text_input("Current Password", type="password")
            new_pw = st.text_input("New Password (min 8 chars)", type="password")
            confirm_pw = st.text_input("Confirm New Password", type="password")
            save_pw = st.form_submit_button("Update Password", use_container_width=True)

        if save_pw:
            if new_pw != confirm_pw:
                st.error("New passwords do not match.")
            else:
                res = change_user_password(
                    organization_id=session.organization_id,
                    user_id=session.user_id,
                    current_password=current_pw,
                    new_password=new_pw,
                )
                if res.ok:
                    st.success(res.message)
                else:
                    st.error(res.message)

    st.divider()
    perms = sorted(PERMISSIONS_MATRIX.get(session.role, frozenset()))
    st.markdown(
        f"""
        <div class="af-card">
          <p class="af-card-title">Role Permissions ({role_label})</p>
          <p class="af-card-body af-mono" style="margin-bottom:0.75rem;">
            {', '.join(perms)}
          </p>
          <p class="af-card-title" style="margin-top:0.5rem;">Note on Streamlit Native OIDC (<code>st.login()</code>)</p>
          <p class="af-card-body">
            Streamlit's native OIDC login (<code>st.login()</code> / <code>st.user</code>) is worth adding later as an
            <strong>optional Enterprise SSO layer</strong> (e.g., Okta, Microsoft Entra ID, Google Workspace), while keeping
            <code>bcrypt</code> + MongoDB sessions as the core so self-serve organizations work without external IdP setup
            and <code>organization_id</code> RBAC stays authoritative in MongoDB.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_footer()
