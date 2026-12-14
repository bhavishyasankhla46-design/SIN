"""AgentFlow Command Center (`app_pages/dashboard.py`): real DB metrics, Plotly charts & feed."""

from __future__ import annotations

from datetime import date, timedelta

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from backend.auth_service import get_active_session
from components.ui import (
    empty_state,
    error_state,
    loading_state,
    metric_card,
    page_header,
    render_footer,
    status_badge,
)
from config.permissions import ROLE_DISPLAY_NAMES
from config.settings import load_settings
from database.connection import DatabaseConnectionError
from services.dashboard_service import compute_command_center

_PLOTLY_LAYOUT = dict(
    paper_bgcolor="#111520",
    plot_bgcolor="#06080E",
    font=dict(color="#F8FAFC", family="Inter, Segoe UI, sans-serif"),
    margin=dict(l=24, r=18, t=38, b=28),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#A5AFC0")),
)
_COLOR_SEQ = ["#22C55E", "#9B5CFF", "#38BDF8", "#F59E0B", "#EF4444"]


def _style_fig(fig: go.Figure, title: str) -> go.Figure:
    fig.update_layout(
        **_PLOTLY_LAYOUT,
        title=dict(text=title, font=dict(size=14, color="#F8FAFC"), x=0.02),
        xaxis=dict(gridcolor="#1E293B", linecolor="#263247", tickfont=dict(color="#A5AFC0")),
        yaxis=dict(gridcolor="#1E293B", linecolor="#263247", tickfont=dict(color="#A5AFC0")),
    )
    return fig


def render_dashboard_page() -> None:
    """Render the real-data Command Center with date-range filtering, Plotly charts & activity feed."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access the Command Center.")
        return

    cfg = load_settings(require_secrets=False)
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)

    c_filt1, c_filt2, c_filt3 = st.columns([1.2, 1.5, 1.1])
    with c_filt1:
        preset = st.selectbox(
            "Date Range",
            options=["Last 30 Days", "Last 7 Days", "All Time", "Custom Range"],
            index=0,
            key="cmd_date_preset",
        )
    today = date.today()
    start_dt: date | None = None
    end_dt: date | None = None
    with c_filt2:
        if preset == "Last 7 Days":
            start_dt, end_dt = today - timedelta(days=7), today
            st.caption(f"Window: **{start_dt.isoformat()}** to **{end_dt.isoformat()}**")
        elif preset == "Last 30 Days":
            start_dt, end_dt = today - timedelta(days=30), today
            st.caption(f"Window: **{start_dt.isoformat()}** to **{end_dt.isoformat()}**")
        elif preset == "Custom Range":
            d1, d2 = st.columns(2)
            with d1:
                start_dt = st.date_input("From", value=today - timedelta(days=14), key="cmd_from_date")
            with d2:
                end_dt = st.date_input("To", value=today, key="cmd_to_date")
        else:
            st.caption("Showing all recorded timestamps in your workspace.")
    with c_filt3:
        include_demo = st.toggle(
            "Include Demo Data",
            value=cfg.demo_mode,
            key="cmd_include_demo",
        )

    page_header(
        title=f"{session.organization_name} Command Center",
        subtitle="Live operational telemetry computed strictly from organization-scoped database collections.",
        eyebrow="Command Center",
        badge_html=status_badge(role_label, variant="active"),
    )

    if start_dt and end_dt and start_dt > end_dt:
        error_state("Start date cannot be after end date.")
        render_footer()
        return

    try:
        with loading_state("Loading Command Center telemetry..."):
            data = compute_command_center(
                actor_role=session.role,
                organization_id=session.organization_id,
                start_date=start_dt,
                end_date=end_dt,
                include_demo=include_demo,
            )
    except (ValueError, DatabaseConnectionError) as exc:
        error_state("Could not compute Command Center metrics.", str(exc))
        render_footer()
        return

    m = data.metrics
    r1 = st.columns(3)
    with r1[0]:
        metric_card("Active Agents", f"{m.active_agents:,}")
    with r1[1]:
        metric_card("Total Conversations", f"{m.total_conversations:,}")
    with r1[2]:
        metric_card("Tasks Completed", f"{m.tasks_completed:,}")

    r2 = st.columns(3)
    with r2[0]:
        metric_card("Pending Tasks", f"{m.pending_tasks:,}")
    with r2[1]:
        metric_card("Workflow Activity", f"{m.workflow_activity:,}")
    with r2[2]:
        metric_card(
            "Automation Success Rate",
            f"{m.automation_success_rate:.1f}%" if m.automation_success_rate is not None else "No completed runs",
        )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    ch1, ch2 = st.columns(2, gap="large")
    with ch1:
        if data.conversations_by_day.empty:
            empty_state(
                "No conversations in selected window",
                "Create a conversation in CX Inbox or adjust the date filter above.",
                action_label="Open CX Inbox",
                target_page="app_pages/inbox.py",
                key="cmd_empty_inbox",
            )
        else:
            fig_conv = px.area(
                data.conversations_by_day,
                x="date",
                y="count",
                markers=True,
                color_discrete_sequence=["#22C55E"],
            )
            st.plotly_chart(_style_fig(fig_conv, "Conversations Over Time"), use_container_width=True)

    with ch2:
        if data.automation_outcomes.empty:
            empty_state(
                "No automation runs recorded",
                "Run an AI Agent test or Workflow execution to inspect outcome breakdowns here.",
                action_label="Open AI Agents",
                target_page="app_pages/agents.py",
                key="cmd_empty_agents",
            )
        else:
            fig_out = px.bar(
                data.automation_outcomes,
                x="status",
                y="count",
                color="status",
                color_discrete_sequence=_COLOR_SEQ,
            )
            st.plotly_chart(_style_fig(fig_out, "Agent & Workflow Execution Outcomes"), use_container_width=True)

    st.subheader("Recent Activity Feed")
    if not data.recent_activity:
        empty_state(
            "No recent activity yet",
            "Customer conversations, agent runs, workflow runs, and audit events appear here automatically.",
        )
    else:
        st.dataframe(data.recent_activity, use_container_width=True, hide_index=True)

    render_footer()
