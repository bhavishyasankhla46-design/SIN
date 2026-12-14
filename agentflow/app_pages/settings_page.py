"""Settings page showing profile, organization details, AI provider status, integrations, and DB health."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import get_active_session, store_session, update_user_profile
from backend.channels import get_channel_adapters
from config.permissions import ROLE_DISPLAY_NAMES
from config.settings import load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, check_database_health, get_database
from database.repositories import OrganizationRepository, UserRepository, coerce_object_id
from services.integrations import get_all_integrations
from utils.helpers import kpi_card, navigate_to, render_footer, section_header, status_badge


def _load_org_metadata(organization_id: str) -> tuple[str, str, int | None]:
    """Fetch organization slug, plan tier, and active member count safely."""
    try:
        db = get_database()
        org_oid = coerce_object_id(organization_id, "organization_id")
        org = OrganizationRepository(db[col.ORGANIZATIONS]).find_by_id(org_oid)
        member_count = UserRepository(db[col.USERS]).count(org_oid, {"is_active": True})
        slug = org.slug if org else "-"
        plan = org.plan_tier.title() if org else "Starter"
        return slug, plan, member_count
    except (DatabaseConnectionError, ValueError):
        return "-", "-", None


def render_settings_page() -> None:
    """Render profile, organization, AI provider (masked key), channel integration, and DB health settings."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view workspace settings.")
        return

    settings = load_settings(require_secrets=False)
    readiness = settings.readiness_summary()
    db_health = check_database_health(settings=settings)
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)

    section_header(
        title="Workspace Settings & Integrations",
        subtitle=(
            "Profile, organization configuration, AI provider readiness, channel adapters, "
            "and MongoDB Atlas connection health. API keys and credentials are never displayed."
        ),
        eyebrow="Settings",
        badge_html=status_badge(role_label, variant="active"),
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Organization", session.organization_name, delta=role_label)
    with k2:
        kpi_card(
            "Database Health",
            "Healthy" if db_health.ok else "Unavailable",
            delta=f"{db_health.latency_ms} ms" if db_health.latency_ms is not None else "Offline",
        )
    with k3:
        kpi_card(
            "AI Provider",
            "Configured" if readiness["openai"] else "Not configured",
            delta=settings.openai_model,
        )
    with k4:
        kpi_card("SMTP Email", "Configured" if readiness["smtp"] else "Not configured")

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)

    tab_profile, tab_org, tab_ai_db, tab_channels = st.tabs(
        ["Profile", "Organization & Security", "AI Provider & Database Health", "Channel Integrations"]
    )

    with tab_profile:
        st.subheader("Your Profile")
        col_prof, col_sec = st.columns([1.4, 1.0], gap="large")
        with col_prof:
            with st.form("settings_profile_form", clear_on_submit=False):
                new_name = st.text_input("Full Name", value=session.full_name, max_chars=120)
                st.text_input("Email Address", value=session.email, disabled=True)
                st.text_input("Role", value=role_label, disabled=True)
                submitted = st.form_submit_button("Save Profile Name", type="primary", use_container_width=True)

            if submitted:
                res = update_user_profile(
                    organization_id=session.organization_id,
                    user_id=session.user_id,
                    full_name=new_name,
                )
                if res.ok:
                    store_session(session.model_copy(update={"full_name": new_name.strip()}))
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

        with col_sec:
            st.markdown(
                f"""
                <div class="af-card">
                  <p class="af-card-title">Account Security</p>
                  <p class="af-card-body">
                    Session expires: <strong>{session.expires_at.strftime("%Y-%m-%d %H:%M UTC")}</strong><br/>
                    Password storage: <strong>bcrypt salted hash</strong><br/>
                    For password changes and active permissions review, open the Profile page.
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Open Full Profile & Password Page", use_container_width=True, key="settings_go_profile"):
                navigate_to("app_pages/profile.py")

    with tab_org:
        st.subheader("Organization & Multi-Tenant Isolation")
        slug, plan_tier, member_count = _load_org_metadata(session.organization_id)
        st.markdown(
            f"""
            <div class="af-card">
              <p class="af-card-title">{session.organization_name}</p>
              <p class="af-card-body">
                <strong>Organization ID (Tenant Scope):</strong> <code>{session.organization_id}</code><br/>
                <strong>Workspace Slug:</strong> <code>{slug}</code><br/>
                <strong>Plan Tier:</strong> {plan_tier}<br/>
                <strong>Active Team Members:</strong> {member_count if member_count is not None else "Unavailable offline"}<br/>
                <strong>Environment Mode:</strong> <code>{settings.app_env}</code>
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="af-card" style="margin-top:0.75rem;">
              <p class="af-card-title">Security Hardening Controls Active</p>
              <p class="af-card-body">
                &bull; Every database query is strictly scoped by <code>organization_id</code>.<br/>
                &bull; Authentication enforces bcrypt hashing, expiring hashed reset tokens, and MongoDB login lockout.<br/>
                &bull; Knowledge Base uploads enforce extension, MIME/magic-byte, and 5 MB size limits.<br/>
                &bull; All sensitive mutations write immutable entries to <code>audit_logs</code>.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with tab_ai_db:
        col_ai, col_db = st.columns(2, gap="large")
        with col_ai:
            st.subheader("AI Provider Status")
            ai_badge = (
                status_badge("CONFIGURED", variant="active")
                if readiness["openai"]
                else status_badge("NOT CONFIGURED", variant="pending", show_dot=False)
            )
            st.markdown(
                f"""
                <div class="af-card">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">
                    <strong>OpenAI Provider Interface</strong>
                    {ai_badge}
                  </div>
                  <p class="af-card-body">
                    <strong>Configured Model:</strong> <code>{settings.openai_model}</code><br/>
                    <strong>API Key Status:</strong> {"Configured securely via server environment (key is never displayed)" if readiness["openai"] else "Not configured — set OPENAI_API_KEY in .env or st.secrets"}<br/>
                    <strong>Session Secret:</strong> {"Configured (hidden)" if readiness["session_secret"] else "Not configured"}
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with col_db:
            st.subheader("MongoDB Atlas Health")
            db_badge = (
                status_badge("CONNECTED", variant="active")
                if db_health.ok
                else status_badge("UNAVAILABLE", variant="error", show_dot=False)
            )
            st.markdown(
                f"""
                <div class="af-card">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">
                    <strong>Database Connection</strong>
                    {db_badge}
                  </div>
                  <p class="af-card-body">
                    <strong>Target Database:</strong> <code>{db_health.database}</code><br/>
                    <strong>Status:</strong> {db_health.message}<br/>
                    <strong>Connection URI:</strong> {"Configured via environment (credentials hidden)" if readiness["mongodb"] else "Missing MONGODB_URI"}
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if db_health.error:
                st.caption(f"Diagnostic: {db_health.error}")

    with tab_channels:
        st.subheader("Modular Integrations Hub")
        st.caption(
            "Integrations report Connected only after a live connectivity check succeeds. "
            "Credentials are loaded strictly from .env or st.secrets and are never displayed."
        )
        check_cache: dict[str, dict[str, str]] = st.session_state.setdefault("integration_checks", {})
        integrations = get_all_integrations(settings=settings)
        int_cols = st.columns(2, gap="medium")
        for idx, integration in enumerate(integrations):
            cached = check_cache.get(integration.integration_key)
            current = integration.status()
            state = cached["state"] if cached else current.state
            detail = cached["detail"] if cached else current.detail
            variant = "active" if state == "Connected" else ("error" if state == "Failed" else "idle")
            meta_lines = " &bull; ".join(
                f"<strong>{k}:</strong> <code>{v}</code>" for k, v in current.metadata.items()
            )
            with int_cols[idx % 2]:
                st.markdown(
                    f"""
                    <div class="af-card" style="margin-bottom:0.6rem;">
                      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;">
                        <div>
                          <p class="af-card-title" style="margin:0;">{integration.display_name}</p>
                          <span style="font-size:0.78rem;color:#A5AFC0;">{integration.category}</span>
                        </div>
                        {status_badge(state, variant=variant, show_dot=(state == "Connected"))}
                      </div>
                      <p class="af-card-body">{integration.description}</p>
                      <p class="af-card-body" style="margin-top:0.4rem;font-size:0.82rem;">{meta_lines}</p>
                      <p class="af-card-body" style="margin-top:0.35rem;font-size:0.84rem;">
                        <strong>Check detail:</strong> {detail}
                      </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"Test Connection ({integration.display_name})",
                    key=f"test_integration_{integration.integration_key}",
                    use_container_width=True,
                ):
                    with st.spinner(f"Testing {integration.display_name}..."):
                        tested = integration.test_connection()
                    check_cache[integration.integration_key] = {
                        "state": tested.state,
                        "detail": tested.detail,
                    }
                    st.rerun()

        st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
        st.subheader("Messaging Channel Adapters")
        st.caption(
            "External messaging integrations only report connected when live transport credentials and webhooks are active. "
            "Use the Conversations Messaging Simulator for end-to-end testing without external webhooks."
        )
        adapters = get_channel_adapters()
        cols = st.columns(len(adapters), gap="medium")
        for idx, adapter in enumerate(adapters):
            with cols[idx]:
                badge = (
                    status_badge("Connected", variant="active")
                    if adapter.is_connected()
                    else status_badge(adapter.status(), variant="idle", show_dot=False)
                )
                st.markdown(
                    f"""
                    <div class="af-card">
                      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.55rem;">
                        <p class="af-card-title" style="margin:0;">{adapter.display_name}</p>
                        {badge}
                      </div>
                      <p class="af-card-body">{adapter.description}</p>
                      <p class="af-card-body" style="margin-top:0.5rem;font-size:0.84rem;">
                        <strong>Transport status:</strong> {adapter.status_detail()}
                      </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    render_footer()
