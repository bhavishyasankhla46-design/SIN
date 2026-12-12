"""Authenticated Overview page with 8 real-data KPI cards, 5 Plotly charts, and demo toggle."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from backend.analytics_service import (
    clear_org_demo_records,
    compute_overview_dashboard,
    seed_org_demo_records,
)
from backend.auth_service import get_active_session
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from utils.helpers import kpi_card, navigate_to, render_footer, section_header, status_badge

_PLOTLY_LAYOUT = dict(
    paper_bgcolor="#111827",
    plot_bgcolor="#080B13",
    font=dict(color="#F8FAFC", family="Inter, Segoe UI, sans-serif"),
    margin=dict(l=24, r=18, t=36, b=28),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#A5AFC0")),
)
_COLOR_SEQ = ["#24E6D0", "#9B5CFF", "#38BDF8", "#F59E0B", "#22C55E"]


def _style_fig(fig: go.Figure, title: str) -> go.Figure:
    """Apply consistent black + neon styling to every Overview Plotly chart."""
    fig.update_layout(
        **_PLOTLY_LAYOUT,
        title=dict(text=title, font=dict(size=14, color="#F8FAFC"), x=0.02),
        xaxis=dict(gridcolor="#1E293B", linecolor="#263247", tickfont=dict(color="#A5AFC0")),
        yaxis=dict(gridcolor="#1E293B", linecolor="#263247", tickfont=dict(color="#A5AFC0")),
    )
    return fig


def _render_chart_empty_state(title: str, hint: str) -> None:
    """Display a clean empty state card when no MongoDB records back a chart yet."""
    st.markdown(
        f"""
        <div class="af-card" style="min-height:240px;display:flex;flex-direction:column;justify-content:center;">
          <p class="af-card-title">{title}</p>
          <p class="af-card-body">{hint}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_overview_page() -> None:
    """Render the Overview dashboard with 8 KPIs, 5 Plotly charts, and demo-data toggle."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view your workspace overview.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)

    col_ctrl1, col_ctrl2, col_ctrl3 = st.columns([2.2, 1.1, 1.1])
    with col_ctrl1:
        include_demo = st.toggle(
            "Include demo data (is_demo=True)",
            value=False,
            key="overview_include_demo",
            help="Toggle whether illustrative is_demo=True records in your organization are included in KPIs and charts.",
        )
    can_manage = has_permission(session.role, "customers:manage")
    with col_ctrl2:
        if can_manage and st.button("Load Demo Data", use_container_width=True, key="overview_load_demo"):
            inserted = seed_org_demo_records(
                actor_role=session.role,
                organization_id=session.organization_id,
            )
            if inserted > 0:
                st.session_state["overview_include_demo"] = True
                st.success("Seeded illustrative demo records (is_demo=True) for this workspace.")
            else:
                st.info("Demo records are already present in this workspace.")
            st.rerun()
    with col_ctrl3:
        if can_manage and st.button("Clear Demo Data", use_container_width=True, key="overview_clear_demo"):
            removed = clear_org_demo_records(
                actor_role=session.role,
                organization_id=session.organization_id,
            )
            st.info(f"Removed {removed} demo record(s) from this workspace.")
            st.rerun()

    header_badge = (
        status_badge("DEMO DATA INCLUDED", variant="demo", show_dot=False)
        if include_demo
        else status_badge(role_label, variant="active")
    )
    section_header(
        title=f"{session.organization_name} Overview",
        subtitle=(
            "Real-time workspace KPIs and charts computed from MongoDB records scoped to your organization."
            + (" Demo records (is_demo=True) are currently included." if include_demo else "")
        ),
        eyebrow="Workspace Telemetry",
        badge_html=header_badge,
    )

    try:
        with st.spinner("Computing organization telemetry from MongoDB..."):
            data = compute_overview_dashboard(
                actor_role=session.role,
                organization_id=session.organization_id,
                include_demo=include_demo,
            )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not load workspace overview metrics: {exc}")
        render_footer()
        return

    kpis = data.kpis
    charts = data.charts
    demo_pill = status_badge("DEMO", variant="demo", show_dot=False) if include_demo else ""

    # Row 1: First 4 KPI cards
    r1 = st.columns(4)
    with r1[0]:
        kpi_card(
            label="Total Customers",
            value=str(kpis.total_customers),
            delta="Organization-scoped profiles",
            delta_tone="positive" if kpis.total_customers > 0 else "neutral",
            badge_html=demo_pill,
        )
    with r1[1]:
        kpi_card(
            label="Active Conversations",
            value=str(kpis.active_conversations),
            delta="Open, pending & escalated",
            badge_html=demo_pill,
        )
    with r1[2]:
        kpi_card(
            label="Resolved Conversations",
            value=str(kpis.resolved_conversations),
            delta="Resolved & closed threads",
            delta_tone="positive" if kpis.resolved_conversations > 0 else "neutral",
            badge_html=demo_pill,
        )
    with r1[3]:
        avg_rt = f"{kpis.avg_response_time_ms:.0f} ms" if kpis.avg_response_time_ms is not None else "N/A"
        kpi_card(
            label="Avg Response Time",
            value=avg_rt,
            delta="From recorded executions" if kpis.avg_response_time_ms is not None else "No executions recorded yet",
            badge_html=demo_pill,
        )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    # Row 2: Next 4 KPI cards
    r2 = st.columns(4)
    with r2[0]:
        sat = f"{kpis.satisfaction_score:.2f} / 5" if kpis.satisfaction_score is not None else "N/A"
        kpi_card(
            label="Satisfaction Score",
            value=sat,
            delta="From rated conversations" if kpis.satisfaction_score is not None else "No ratings recorded yet",
            delta_tone="positive" if kpis.satisfaction_score is not None else "neutral",
            badge_html=demo_pill,
        )
    with r2[1]:
        kpi_card(
            label="Active AI Agents",
            value=str(kpis.active_ai_agents),
            delta="Status: active",
            badge_html=demo_pill,
        )
    with r2[2]:
        kpi_card(
            label="Pending Tasks",
            value=str(kpis.pending_tasks),
            delta="Queued & running tasks",
            badge_html=demo_pill,
        )
    with r2[3]:
        asr = f"{kpis.automation_success_rate:.1f}%" if kpis.automation_success_rate is not None else "N/A"
        kpi_card(
            label="Automation Success Rate",
            value=asr,
            delta="Succeeded vs completed runs" if kpis.automation_success_rate is not None else "No completed runs yet",
            delta_tone="positive" if kpis.automation_success_rate is not None else "neutral",
            badge_html=demo_pill,
        )

    st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)

    # Row 3: Charts 1 & 2
    c_left, c_right = st.columns(2, gap="medium")
    with c_left:
        if charts.conversations_over_time.empty:
            _render_chart_empty_state(
                "1. Conversations Over Time",
                "No conversation records found in this scope yet. Toggle Demo Data or create conversations in later steps.",
            )
        else:
            fig1 = px.area(
                charts.conversations_over_time,
                x="date",
                y="count",
                markers=True,
                color_discrete_sequence=["#24E6D0"],
            )
            st.plotly_chart(_style_fig(fig1, "1. Conversations Over Time"), use_container_width=True)

    with c_right:
        if charts.conversations_by_status_priority.empty:
            _render_chart_empty_state(
                "2. Conversations by Status & Priority",
                "Status and priority breakdown will render once conversations exist.",
            )
        else:
            fig2 = px.bar(
                charts.conversations_by_status_priority,
                x="status",
                y="count",
                color="priority",
                barmode="group",
                color_discrete_sequence=_COLOR_SEQ,
            )
            st.plotly_chart(_style_fig(fig2, "2. Conversations by Status & Priority"), use_container_width=True)

    # Row 4: Charts 3 & 4
    c3_col, c4_col = st.columns(2, gap="medium")
    with c3_col:
        if charts.customer_tags.empty:
            _render_chart_empty_state(
                "3. Customer Tags Distribution",
                "Add customers and tags on the Customers page to populate this breakdown.",
            )
        else:
            fig3 = px.bar(
                charts.customer_tags,
                x="count",
                y="tag",
                orientation="h",
                color_discrete_sequence=["#9B5CFF"],
            )
            st.plotly_chart(_style_fig(fig3, "3. Customer Tags Distribution"), use_container_width=True)

    with c4_col:
        if charts.execution_outcomes.empty:
            _render_chart_empty_state(
                "4. Automation Execution Outcomes",
                "Agent and workflow execution statuses will appear here after runs complete.",
            )
        else:
            fig4 = px.pie(
                charts.execution_outcomes,
                names="status",
                values="count",
                hole=0.55,
                color_discrete_sequence=_COLOR_SEQ,
            )
            fig4.update_layout(**_PLOTLY_LAYOUT, title=dict(text="4. Automation Execution Outcomes", font=dict(size=14, color="#F8FAFC"), x=0.02))
            st.plotly_chart(fig4, use_container_width=True)

    # Row 5: Chart 5
    if charts.latency_trend.empty:
        _render_chart_empty_state(
            "5. Agent Response Latency Trend (ms)",
            "Latency metrics appear automatically once agent executions record response timings.",
        )
    else:
        fig5 = px.line(
            charts.latency_trend,
            x="timestamp",
            y="latency_ms",
            markers=True,
            color_discrete_sequence=["#24E6D0"],
        )
        st.plotly_chart(_style_fig(fig5, "5. Agent Response Latency Trend (ms)"), use_container_width=True)

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
    b1, b2, _ = st.columns([1.2, 1.2, 3])
    with b1:
        if st.button("Manage Customers", type="primary", use_container_width=True, key="ov_to_cust"):
            navigate_to("customers")
    with b2:
        if st.button("Team Management", use_container_width=True, key="ov_to_team"):
            navigate_to("team")

    render_footer()
