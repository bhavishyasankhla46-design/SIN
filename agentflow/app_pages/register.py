"""Organization & Organization Admin registration page."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import register_organization_admin, store_session
from utils.helpers import navigate_to, render_footer, section_header, status_badge


def render_register_page() -> None:
    """Render workspace registration creating an Organization and Organization Admin."""
    section_header(
        title="Create Your AgentFlow Workspace",
        subtitle="Creates a dedicated organization tenant and assigns you as Organization Admin.",
        eyebrow="Onboarding",
        badge_html=status_badge("Organization Admin", variant="active"),
    )

    col_form, col_info = st.columns([1.3, 1], gap="large")
    with col_form:
        with st.form("af_register_form", clear_on_submit=False):
            org_name = st.text_input(
                "Organization Name *",
                placeholder="Acme Customer Ops",
                max_chars=120,
                key="reg_org_name",
            )
            full_name = st.text_input(
                "Your Full Name *",
                placeholder="Jane Doe",
                max_chars=120,
                key="reg_full_name",
            )
            email = st.text_input(
                "Work Email *",
                placeholder="jane@company.com",
                max_chars=254,
                key="reg_email",
            )
            password = st.text_input(
                "Password * (min 8 characters)",
                type="password",
                key="reg_password",
            )
            confirm_password = st.text_input(
                "Confirm Password *",
                type="password",
                key="reg_confirm_password",
            )
            submitted = st.form_submit_button(
                "Create Organization & Sign In",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            if password != confirm_password:
                st.error("Passwords do not match.")
            else:
                result = register_organization_admin(
                    organization_name=org_name,
                    full_name=full_name,
                    email=email,
                    password=password,
                )
                if result.ok and result.session is not None:
                    store_session(result.session)
                    st.success(result.message)
                    st.rerun()
                else:
                    detail = f" ({result.error})" if result.error and result.error not in {"duplicate_email", "weak_password"} else ""
                    st.error(f"{result.message}{detail}")

    with col_info:
        st.markdown(
            """
            <div class="af-card">
              <p class="af-card-title">What Gets Created</p>
              <ul class="af-check-list">
                <li>Isolated tenant record in <code>organizations</code></li>
                <li>Your user account with <strong>Organization Admin</strong> role</li>
                <li><code>bcrypt</code> password hash &amp; timed session</li>
                <li>Audit trail event in <code>audit_logs</code></li>
              </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
        if st.button("Already have an account? Sign In", use_container_width=True, key="reg_to_login"):
            navigate_to("login")

    render_footer()
