"""Analytics page with date filters, demo/production separation, Plotly charts, CSV & report exports."""

from __future__ import annotations

from datetime import date, timedelta

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from backend.analytics_service import (
    build_analytics_csv,
    build_analytics_markdown_report,
    compute_detailed_analytics,
)
from backend.auth_service import get_active_session
from config.permissions import PermissionDeniedError, has_permission
from database.connection import DatabaseConnectionError
from utils.helpers import kpi_card, render_footer, section_header, status_badge

_PLOTLY_LAYOUT = dict(
    paper_bgcolor="#111827",
    plot_bgcolor="#080B13",
    font=dict(color="#F8FAFC", family="Inter, Segoe UI, sans-serif"),
    margin=dict(l=24, r=18, t=38, b=28),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#A5AFC0")),
)
_COLOR_SEQ = ["#24E6D0", "#9B5CFF", "#38BDF8", "#F59E0B", "#22C55E", "#F87171"]


def _style_fig(fig: go.Figure, title: str) -> go.Figure:
    """Apply consistent black + neon styling to Analytics Plotly charts."""
    fig.update_layout(
        **_PLOTLY_LAYOUT,
        title=dict(text=title, font=dict(size=14, color="#F8FAFC"), x=0.02),
        xaxis=dict(gridcolor="#1E293B", linecolor="#263247", tickfont=dict(color="#A5AFC0")),
        yaxis=dict(gridcolor="#1E293B", linecolor="#263247", tickfont=dict(color="#A5AFC0")),
    )
    return fig


def _render_empty_card(title: str, hint: str) -> None:
    st.markdown(
        f"""
        <div class="af-card" style="min-height:220px;display:flex;flex-direction:column;justify-content:center;">
          <p class="af-card-title">{title}</p>
          <p class="af-card-body">{hint}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_analytics_page() -> None:
    """Render organization-scoped CX, agent, team, workflow, and automation analytics."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view workspace analytics.")
        return

    if not has_permission(session.role, "analytics:read"):
        st.warning(
            "Your role (`Support Agent`) does not include Analytics access. "
            "Contact an Organization Admin or Manager if you need deep telemetry permissions."
        )
        return

    # Filter bar: Date window + explicit Production vs Demo separation
    col_scope, col_window, col_dates = st.columns([1.4, 1.2, 1.8])
    with col_scope:
        scope_label = st.selectbox(
            "Data Scope (Production vs Demo)",
            options=["Production Only", "Demo Only (is_demo=True)", "Combined (Labeled)"],
            index=0,
            key="analytics_data_scope",
            help="Production records and illustrative is_demo=True records are stored and queried separately.",
        )
        scope_map = {
            "Production Only": "production",
            "Demo Only (is_demo=True)": "demo",
            "Combined (Labeled)": "all",
        }
        data_scope = scope_map[scope_label]

    with col_window:
        preset = st.selectbox(
            "Date Window",
            options=["Last 30 Days", "Last 7 Days", "All Time", "Custom Range"],
            index=0,
            key="analytics_date_preset",
        )

    today = date.today()
    start_dt: date | None = None
    end_dt: date | None = None
    with col_dates:
        if preset == "Last 7 Days":
            start_dt = today - timedelta(days=7)
            end_dt = today
            st.caption(f"Window: **{start_dt.isoformat()}** to **{end_dt.isoformat()}**")
        elif preset == "Last 30 Days":
            start_dt = today - timedelta(days=30)
            end_dt = today
            st.caption(f"Window: **{start_dt.isoformat()}** to **{end_dt.isoformat()}**")
        elif preset == "Custom Range":
            c_d1, c_d2 = st.columns(2)
            with c_d1:
                start_dt = st.date_input("From", value=today - timedelta(days=14), key="analytics_from_date")
            with c_d2:
                end_dt = st.date_input("To", value=today, key="analytics_to_date")
        else:
            st.caption("Showing all recorded timestamps in your organization.")

    badge_html = (
        status_badge("PRODUCTION DATA", variant="active")
        if data_scope == "production"
        else status_badge("DEMO DATA", variant="demo", show_dot=False)
        if data_scope == "demo"
        else status_badge("PRODUCTION + DEMO", variant="demo", show_dot=False)
    )
    section_header(
        title="Workspace Analytics & Telemetry",
        subtitle=(
            "Real-time satisfaction, conversation volume, response times, resolution rates, "
            "sentiment distribution, agent, team, workflow, and automation metrics."
        ),
        eyebrow="Deep Telemetry",
        badge_html=badge_html,
    )

    if start_dt and end_dt and start_dt > end_dt:
        st.error("Start date cannot be after end date.")
        return

    with st.spinner("Computing organization analytics..."):
        try:
            report = compute_detailed_analytics(
                actor_role=session.role,
                organization_id=session.organization_id,
                start_date=start_dt,
                end_date=end_dt,
                data_scope=data_scope,
            )
        except (PermissionDeniedError, ValueError, DatabaseConnectionError) as exc:
            st.error(f"Could not load analytics: {exc}")
            return

    m = report.metrics
    if data_scope in {"demo", "all"}:
        st.info(
            f"Data separation status — Production records in org: **{m.production_record_count}** | "
            f"Illustrative demo (`is_demo=True`) records in org: **{m.demo_record_count}**."
        )
    else:
        st.caption(
            f"Showing strictly **Production** records ({m.production_record_count} operational items). "
            f"{m.demo_record_count} demo record(s) excluded."
        )

    # Export actions right below header
    exp_c1, exp_c2, _ = st.columns([1.2, 1.3, 2.5])
    csv_bytes = build_analytics_csv(report)
    md_report = build_analytics_markdown_report(
        report,
        organization_name=session.organization_name,
    )
    with exp_c1:
        st.download_button(
            "Export CSV Summary",
            data=csv_bytes,
            file_name=f"agentflow_analytics_{data_scope}_{today.isoformat()}.csv",
            mime="text/csv",
            use_container_width=True,
            key="analytics_export_csv",
        )
    with exp_c2:
        st.download_button(
            "Download Report (.md)",
            data=md_report.encode("utf-8"),
            file_name=f"agentflow_report_{data_scope}_{today.isoformat()}.md",
            mime="text/markdown",
            use_container_width=True,
            key="analytics_export_md",
        )

    # Top KPI rows (8 metrics covering satisfaction, volume, latency, resolution, agents, workflows, automation, tokens)
    r1 = st.columns(4)
    with r1[0]:
        kpi_card(
            "Conversation Volume",
            f"{m.total_conversations:,}",
            delta=f"{m.resolved_conversations} resolved",
        )
    with r1[1]:
        kpi_card(
            "Resolution Rate",
            f"{m.resolution_rate:.1f}%" if m.resolution_rate is not None else "No data",
            delta=f"{m.resolved_conversations}/{m.total_conversations} closed" if m.total_conversations else None,
        )
    with r1[2]:
        kpi_card(
            "Avg Response Time",
            f"{m.avg_response_time_ms:,.0f} ms" if m.avg_response_time_ms is not None else "No data",
        )
    with r1[3]:
        kpi_card(
            "Satisfaction Score",
            f"{m.satisfaction_score:.2f} / 5" if m.satisfaction_score is not None else "No ratings yet",
        )

    r2 = st.columns(4)
    with r2[0]:
        kpi_card("Agent Executions", f"{m.total_agent_executions:,}")
    with r2[1]:
        kpi_card("Workflow Runs", f"{m.total_workflow_executions:,}")
    with r2[2]:
        kpi_card(
            "Automation Success",
            f"{m.automation_success_rate:.1f}%" if m.automation_success_rate is not None else "No runs",
        )
    with r2[3]:
        kpi_card(
            "AI Usage & Est. Cost",
            f"{m.total_tokens:,} tok",
            delta=f"{m.ai_calls_count} calls • ${m.estimated_cost_usd:.4f} (estimate)",
        )

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)

    # Charts Row 1: Volume Over Time & Sentiment Distribution
    ch1, ch2 = st.columns([1.45, 1])
    with ch1:
        if report.volume_by_day.empty:
            _render_empty_card(
                "Conversation Volume Over Time",
                "No conversations matched the selected scope and date window.",
            )
        else:
            fig_vol = px.bar(
                report.volume_by_day,
                x="date",
                y="conversations",
                color="data_origin",
                barmode="stack",
                color_discrete_map={"production": "#24E6D0", "demo": "#F59E0B"},
            )
            st.plotly_chart(_style_fig(fig_vol, "Conversation Volume Over Time"), use_container_width=True)

    with ch2:
        if report.sentiment_distribution.empty:
            _render_empty_card(
                "Sentiment Distribution",
                "Analyze conversations in the Inbox or Orchestration pipeline to populate sentiment counts.",
            )
        else:
            fig_sent = px.pie(
                report.sentiment_distribution,
                names="sentiment",
                values="count",
                hole=0.52,
                color_discrete_sequence=_COLOR_SEQ,
            )
            fig_sent.update_traces(textfont_color="#F8FAFC")
            st.plotly_chart(_style_fig(fig_sent, "Sentiment Distribution"), use_container_width=True)

    # Charts Row 2: Response Time Trend & Automation Summary
    ch3, ch4 = st.columns([1.3, 1.1])
    with ch3:
        if report.response_time_by_day.empty:
            _render_empty_card(
                "Response Time Trend (ms)",
                "Send agent replies or execute AI tasks to record latency measurements.",
            )
        else:
            fig_rt = px.line(
                report.response_time_by_day,
                x="date",
                y="avg_response_time_ms",
                markers=True,
                color_discrete_sequence=["#9B5CFF"],
            )
            st.plotly_chart(_style_fig(fig_rt, "Average Response Time Trend (ms)"), use_container_width=True)

    with ch4:
        has_auto = not report.automation_summary.empty and int(report.automation_summary["total"].sum()) > 0
        if not has_auto:
            _render_empty_card(
                "Automation Metrics",
                "No agent or workflow runs exist in this scope and date window.",
            )
        else:
            fig_auto = px.bar(
                report.automation_summary,
                x="category",
                y=["succeeded", "failed"],
                barmode="group",
                color_discrete_sequence=["#24E6D0", "#F87171"],
            )
            st.plotly_chart(_style_fig(fig_auto, "Automation Outcomes (Agent vs Workflow)"), use_container_width=True)

    # Detailed Breakdowns: AI Usage, Agents, Workflows, Team
    ai_usage_df = getattr(report, "ai_usage_by_day", None)
    if ai_usage_df is not None and not ai_usage_df.empty:
        fig_ai = px.bar(
            ai_usage_df,
            x="date",
            y="total_tokens",
            hover_data=["calls", "estimated_cost_usd"],
            color_discrete_sequence=["#24E6D0"],
        )
        st.plotly_chart(
            _style_fig(fig_ai, "AI Token Usage by Day (Cost is an Estimate)"),
            use_container_width=True,
        )

    tab_agents, tab_workflows, tab_team = st.tabs(
        ["AI Agent Metrics", "Workflow Metrics", "Team Performance"]
    )
    with tab_agents:
        if report.agent_metrics.empty:
            st.info("No AI agent executions in the selected filter.")
        else:
            fig_ag = px.bar(
                report.agent_metrics,
                x="agent_name",
                y="executions",
                color="success_rate",
                color_continuous_scale=["#9B5CFF", "#24E6D0"],
            )
            st.plotly_chart(_style_fig(fig_ag, "Executions by AI Agent"), use_container_width=True)
            st.dataframe(report.agent_metrics, use_container_width=True, hide_index=True)

    with tab_workflows:
        if report.workflow_metrics.empty:
            st.info("No workflow executions in the selected filter.")
        else:
            fig_wf = px.bar(
                report.workflow_metrics,
                x="workflow_name",
                y="runs",
                color="success_rate",
                color_continuous_scale=["#9B5CFF", "#24E6D0"],
            )
            st.plotly_chart(_style_fig(fig_wf, "Runs by Workflow / Pipeline"), use_container_width=True)
            st.dataframe(report.workflow_metrics, use_container_width=True, hide_index=True)

    with tab_team:
        if report.team_metrics.empty:
            st.info("No team conversation assignments recorded in the selected filter.")
        else:
            st.dataframe(report.team_metrics, use_container_width=True, hide_index=True)

    render_footer()
