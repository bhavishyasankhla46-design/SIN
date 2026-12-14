"""Main Streamlit entry point for AgentFlow using dynamic `st.Page` and `st.navigation`."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from app_pages.about import render_about_page
from app_pages.accept_invite import render_accept_invite_page
from app_pages.agents import render_agents_page
from app_pages.ai_assistant import render_ai_assistant_page
from app_pages.analytics import render_analytics_page
from app_pages.billing import render_billing_page
from app_pages.coming_soon import render_coming_soon_page
from app_pages.contact import render_contact_page
from app_pages.conversations import render_conversations_page
from app_pages.customers import render_customers_page
from app_pages.dashboard import render_dashboard_page
from app_pages.enquiries_admin import render_enquiries_admin_page
from app_pages.features import render_features_page
from app_pages.home import render_home_page
from app_pages.inbox import render_inbox_page
from app_pages.knowledge_base import render_knowledge_base_page
from app_pages.login import render_login_page
from app_pages.notifications import render_notifications_page
from app_pages.orchestration import render_orchestration_page
from app_pages.overview import render_overview_page
from app_pages.pricing import render_pricing_page
from app_pages.profile import render_profile_page
from app_pages.register import render_register_page
from app_pages.reset_password import render_reset_password_page
from app_pages.settings_page import render_settings_page
from app_pages.solutions import render_solutions_page
from app_pages.team import render_team_page
from app_pages.workflows import render_workflows_page
from backend.auth_service import get_active_session, logout_user
from components.ui import demo_mode_badge
from config.logging_config import configure_logging
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from config.settings import load_settings
from utils.helpers import load_css, status_badge

ASSETS_DIR: Path = Path(__file__).resolve().parent / "assets"


def _resolve_icon(svg_name: str, png_name: str) -> str | None:
    """Prefer PNG icon when available (widest Streamlit compatibility), else SVG."""
    png_path = ASSETS_DIR / png_name
    if png_path.is_file():
        return str(png_path)
    svg_path = ASSETS_DIR / svg_name
    if svg_path.is_file():
        return str(svg_path)
    return None


def main() -> None:
    """Configure page chrome, shared CSS, role-aware navigation, and run the active page."""
    settings = load_settings(require_secrets=False)
    configure_logging(settings.log_level)

    page_icon = _resolve_icon("favicon.svg", "favicon.png") or ":material/hub:"
    st.set_page_config(
        page_title="AgentFlow — Empower Your Teams. Orchestrate Intelligence.",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Apply identical black + neon design system across every page in navigation.
    load_css()

    logo_asset = _resolve_icon("logo.svg", "logo.png")
    icon_asset = _resolve_icon("favicon.svg", "favicon.png")
    if logo_asset:
        st.logo(logo_asset, icon_image=icon_asset)

    session = get_active_session()

    if session is None:
        has_reset_token = bool(st.query_params.get("reset_token"))
        has_invite_token = bool(st.query_params.get("invite_token"))

        public_pages = {
            "home": st.Page(
                render_home_page,
                title="Home",
                icon=":material/home:",
                default=not (has_reset_token or has_invite_token),
            ),
            "features": st.Page(
                render_features_page,
                title="Features",
                icon=":material/auto_awesome:",
            ),
            "solutions": st.Page(
                render_solutions_page,
                title="Solutions",
                icon=":material/hub:",
            ),
            "pricing": st.Page(
                render_pricing_page,
                title="Pricing",
                icon=":material/payments:",
            ),
            "about": st.Page(
                render_about_page,
                title="About",
                icon=":material/info:",
            ),
            "contact": st.Page(
                render_contact_page,
                title="Contact & Support",
                icon=":material/mail:",
                url_path="render_contact_page",
            ),
        }
        account_pages = {
            "login": st.Page(
                render_login_page,
                title="Sign In",
                icon=":material/login:",
            ),
            "register": st.Page(
                render_register_page,
                title="Register",
                icon=":material/person_add:",
            ),
            "reset_password": st.Page(
                render_reset_password_page,
                title="Reset Password",
                icon=":material/lock_reset:",
                default=has_reset_token,
            ),
            "accept_invite": st.Page(
                render_accept_invite_page,
                title="Accept Invite",
                icon=":material/group_add:",
                default=has_invite_token and not has_reset_token,
            ),
        }
        st.session_state["_af_pages"] = {**public_pages, **account_pages}

        with st.sidebar:
            demo_html = f" {demo_mode_badge()}" if settings.demo_mode else ""
            st.markdown(
                f"""
                <div style="padding:0.25rem 0 0.75rem 0;">
                  <div style="font-size:0.78rem;color:#A5AFC0;margin-bottom:0.4rem;">
                    Empower Your Teams. Orchestrate Intelligence.
                  </div>
                  {status_badge(settings.app_env, variant="active")}{demo_html}
                </div>
                """,
                unsafe_allow_html=True,
            )

        navigation = st.navigation(
            {
                "Public": list(public_pages.values()),
                "Account": list(account_pages.values()),
            }
        )
        navigation.run()
        return

    def _placeholder_page(
        title: str,
        eyebrow: str,
        summary: str,
        capabilities: tuple[str, ...],
        url_path: str,
        icon: str,
    ) -> st.Page:
        def _page() -> None:
            render_coming_soon_page(
                title=title,
                eyebrow=eyebrow,
                summary=summary,
                planned_capabilities=capabilities,
            )

        return st.Page(_page, title=title, icon=icon, url_path=url_path)

    role_gated_pages: list[tuple[str, st.Page, str]] = [
        (
            "overview",
            st.Page(
                render_overview_page,
                title="Overview",
                icon=":material/space_dashboard:",
                url_path="overview",
                default=True,
            ),
            "overview:read",
        ),
        (
            "command_center",
            st.Page(
                render_dashboard_page,
                title="Command Center",
                icon=":material/dashboard:",
                url_path="dashboard",
            ),
            "overview:read",
        ),
        (
            "ai_assistant",
            st.Page(
                render_ai_assistant_page,
                title="AI Assistant",
                icon=":material/smart_toy:",
                url_path="ai-assistant",
            ),
            "conversations:reply",
        ),
        (
            "ai_agents",
            st.Page(
                render_agents_page,
                title="AI Agents",
                icon=":material/psychology:",
                url_path="ai-agents",
            ),
            "agents:read",
        ),
        (
            "agent_orchestration",
            st.Page(
                render_orchestration_page,
                title="Agent Orchestration",
                icon=":material/hub:",
                url_path="agent-orchestration",
            ),
            "workflows:read",
        ),
        (
            "customers",
            st.Page(
                render_customers_page,
                title="Customers",
                icon=":material/contacts:",
                url_path="customers",
            ),
            "customers:read",
        ),
        (
            "conversations",
            st.Page(
                render_conversations_page,
                title="Conversations",
                icon=":material/forum:",
                url_path="conversations",
            ),
            "conversations:read",
        ),
        (
            "inbox",
            st.Page(
                render_inbox_page,
                title="CX Inbox",
                icon=":material/inbox:",
                url_path="inbox",
            ),
            "conversations:read",
        ),
        (
            "workflows",
            st.Page(
                render_workflows_page,
                title="Workflows",
                icon=":material/account_tree:",
                url_path="workflows",
            ),
            "workflows:read",
        ),
        (
            "knowledge_base",
            st.Page(
                render_knowledge_base_page,
                title="Knowledge Base",
                icon=":material/menu_book:",
                url_path="knowledge-base",
            ),
            "knowledge:read",
        ),
        (
            "analytics",
            st.Page(
                render_analytics_page,
                title="Analytics",
                icon=":material/monitoring:",
                url_path="analytics",
            ),
            "analytics:read",
        ),
        (
            "team",
            st.Page(
                render_team_page,
                title="Team Management",
                icon=":material/group:",
                url_path="team-management",
            ),
            "team:read",
        ),
        (
            "notifications",
            st.Page(
                render_notifications_page,
                title="Notifications",
                icon=":material/notifications:",
                url_path="notifications",
            ),
            "overview:read",
        ),
        (
            "enquiries",
            st.Page(
                render_enquiries_admin_page,
                title="Support Enquiries",
                icon=":material/support_agent:",
                url_path="enquiries",
            ),
            "enquiries.manage",
        ),
        (
            "billing",
            st.Page(
                render_billing_page,
                title="Billing & Usage",
                icon=":material/credit_card:",
                url_path="billing-usage",
            ),
            "billing:read",
        ),
        (
            "settings",
            st.Page(
                render_settings_page,
                title="Settings",
                icon=":material/settings:",
                url_path="settings",
            ),
            "settings:manage",
        ),
    ]
    workspace_pages = {
        key: page
        for key, page, req_perm in role_gated_pages
        if has_permission(session.role, req_perm)
    }
    account_profile_page = st.Page(
        render_profile_page,
        title="Profile",
        icon=":material/manage_accounts:",
        url_path="profile",
    )
    st.session_state["_af_pages"] = {**workspace_pages, "profile": account_profile_page}

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    demo_banner = f" {demo_mode_badge()}" if settings.demo_mode else ""
    with st.sidebar:
        st.markdown(
            f"""
            <div class="af-card" style="padding:0.85rem;margin-bottom:0.75rem;">
              <div style="font-size:0.75rem;color:#A5AFC0;text-transform:uppercase;letter-spacing:0.06em;">
                {html.escape(session.organization_name)}
              </div>
              <div style="font-weight:700;margin:0.2rem 0 0.35rem 0;">
                {html.escape(session.full_name)}
              </div>
              {status_badge(role_label, variant="active")}{demo_banner}
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Logout", use_container_width=True, key="sidebar_logout"):
            logout_user()
            st.rerun()

    navigation = st.navigation(
        {
            "Workspace": list(workspace_pages.values()),
            "Account": [account_profile_page],
        }
    )
    navigation.run()


if __name__ == "__main__":
    main()
