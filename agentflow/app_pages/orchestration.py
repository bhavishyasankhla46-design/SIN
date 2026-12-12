"""Agent Orchestration monitor page showing DAG sequence, dependencies, approvals, and reruns."""

from __future__ import annotations

import html

import streamlit as st

from ai.llm_provider import get_llm_provider
from ai.orchestrator import (
    approve_or_reject_pipeline_run,
    get_orchestration_run_detail,
    list_orchestration_runs,
    rerun_failed_pipeline_steps,
    run_standard_cx_pipeline,
)
from backend.auth_service import get_active_session
from backend.conversation_service import list_conversations
from models.agent import ExecutionStatus
from utils.helpers import kpi_card, navigate_to, render_footer, section_header, status_badge

_RUN_STATUS_BADGE: dict[ExecutionStatus, str] = {
    ExecutionStatus.PENDING: "idle",
    ExecutionStatus.QUEUED: "idle",
    ExecutionStatus.RUNNING: "pending",
    ExecutionStatus.AWAITING_APPROVAL: "pending",
    ExecutionStatus.SUCCEEDED: "active",
    ExecutionStatus.FAILED: "error",
    ExecutionStatus.TIMED_OUT: "error",
    ExecutionStatus.CANCELLED: "idle",
}


def render_orchestration_page() -> None:
    """Render the Multi-Agent Orchestration visual monitor and approval console."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Agent Orchestration.")
        return

    provider_ready = get_llm_provider().is_configured()
    section_header(
        title="Multi-Agent Orchestration Monitor",
        subtitle="Inspect DAG execution sequence, dependencies, step durations, errors, human approvals, and failed-step reruns.",
        eyebrow="Orchestration Engine",
        badge_html=status_badge(
            "OpenAI Ready" if provider_ready else "OpenAI Not Configured",
            variant="active" if provider_ready else "missing",
        ),
    )

    if not provider_ready:
        st.info(
            "OpenAI API key is not configured (`OPENAI_API_KEY` missing). Running the pipeline will fail honestly "
            "at the AI step with the exact missing-key error, and you can inspect or rerun failed steps once configured."
        )

    # Pipeline trigger bar
    convs_page = list_conversations(
        actor_role=session.role,
        organization_id=session.organization_id,
        include_demo=True,
        page=1,
        page_size=50,
    )
    with st.expander("Trigger Standard CX Pipeline", expanded=False):
        if not convs_page.items:
            st.info("Create a conversation in the Unified Inbox first to run the CX pipeline.")
            if st.button("Open Conversations", key="orch_to_conv"):
                navigate_to("conversations")
        else:
            conv_opts = {
                str(c.id): f"{c.subject} ({c.status.value} • {c.priority.value})"
                for c in convs_page.items
            }
            c1, c2, c3 = st.columns([2, 1.1, 1])
            with c1:
                chosen_conv = st.selectbox(
                    "Target Conversation",
                    options=list(conv_opts.keys()),
                    format_func=lambda cid: conv_opts[cid],
                    key="orch_target_conv",
                )
            with c2:
                req_approval = st.checkbox("Require approval gate", value=True, key="orch_req_approval")
            with c3:
                st.markdown("<div style='height:1.65rem;'></div>", unsafe_allow_html=True)
                if st.button("Run CX Pipeline", type="primary", use_container_width=True, key="orch_run_btn"):
                    with st.spinner("Executing multi-agent DAG pipeline..."):
                        bundle = run_standard_cx_pipeline(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            actor_name=session.full_name,
                            organization_id=session.organization_id,
                            conversation_id=chosen_conv,
                            require_approval=req_approval,
                        )
                    if bundle.run and bundle.run.id:
                        st.session_state["selected_orchestration_run_id"] = str(bundle.run.id)
                    if bundle.ok:
                        st.success(bundle.message)
                    else:
                        st.error(bundle.message)
                    st.rerun()

    runs = list_orchestration_runs(
        actor_role=session.role,
        organization_id=session.organization_id,
        limit=25,
    )
    if not runs:
        st.markdown(
            """
            <div class="af-card" style="text-align:center;padding:2rem;">
              <p class="af-card-title">No Orchestration Runs Yet</p>
              <p class="af-card-body">
                Trigger the standard CX pipeline from <strong>Conversations</strong> or using
                <strong>Trigger Standard CX Pipeline</strong> above.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_footer()
        return

    col_runs, col_detail = st.columns([1.05, 1.95], gap="large")

    with col_runs:
        st.subheader(f"Pipeline Runs ({len(runs)})")
        for r in runs:
            rid = str(r.id)
            badge = status_badge(r.status.value.replace("_", " "), variant=_RUN_STATUS_BADGE.get(r.status, "neutral"))
            st.markdown(
                f"""
                <div class="af-card" style="padding:0.8rem 0.95rem;margin-bottom:0.4rem;">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;">
                    <strong>{html.escape(r.run_name)}</strong>
                    {badge}
                  </div>
                  <div class="af-muted af-mono" style="font-size:0.76rem;margin-top:0.25rem;">
                    Tokens: {r.total_tokens}/{r.max_tokens} &bull; {r.created_at.strftime('%m-%d %H:%M UTC')}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Inspect Run", key=f"inspect_run_{rid}", use_container_width=True):
                st.session_state["selected_orchestration_run_id"] = rid
                st.rerun()

    with col_detail:
        selected_rid = st.session_state.get("selected_orchestration_run_id")
        if not selected_rid and runs:
            selected_rid = str(runs[0].id)
            st.session_state["selected_orchestration_run_id"] = selected_rid

        detail = get_orchestration_run_detail(
            actor_role=session.role,
            organization_id=session.organization_id,
            run_id=str(selected_rid),
        )
        if detail is None or detail.run is None:
            st.warning("Selected orchestration run was not found.")
            render_footer()
            return

        run = detail.run
        steps = detail.steps
        total_steps = len(steps) or 1
        succeeded_steps = sum(1 for s in steps if s.status == ExecutionStatus.SUCCEEDED)
        total_duration_ms = sum(s.latency_ms for s in steps)
        active_task_step = next(
            (s for s in steps if s.status in {ExecutionStatus.RUNNING, ExecutionStatus.AWAITING_APPROVAL}),
            None,
        )
        current_task_label = (
            f"{active_task_step.step_name} ({active_task_step.agent_name})"
            if active_task_step
            else run.status.value.replace("_", " ").title()
        )

        # Top KPIs for selected run
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            kpi_card(
                label="Run Status",
                value=run.status.value.replace("_", " ").upper(),
                badge_html=status_badge(
                    run.status.value.replace("_", " "),
                    variant=_RUN_STATUS_BADGE.get(run.status, "neutral"),
                ),
            )
        with k2:
            kpi_card(
                label="Progress",
                value=f"{succeeded_steps}/{total_steps}",
                delta=f"Current: {current_task_label[:32]}",
            )
        with k3:
            kpi_card(
                label="Step Duration",
                value=f"{total_duration_ms} ms",
                delta=f"Limit: {run.max_duration_seconds:.0f}s",
            )
        with k4:
            kpi_card(
                label="Tokens Used",
                value=str(run.total_tokens),
                delta=f"Budget: {run.max_tokens}",
            )

        st.progress(min(1.0, succeeded_steps / total_steps))

        if run.error_message:
            st.error(f"Pipeline failure reason: {run.error_message}")

        # Human Approval Gate UI
        if run.status == ExecutionStatus.AWAITING_APPROVAL:
            st.markdown(
                """
                <div class="af-notice af-notice--warning">
                  <div class="af-notice-title">Human Approval Gate Paused</div>
                  <div class="af-notice-body">
                    Review or refine the combined reply below before delivering it through the internal channel
                    and updating conversation analytics.
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            edited_reply = st.text_area(
                "Proposed Reply",
                value=run.pending_reply or "",
                height=120,
                key=f"orch_edit_reply_{run.id}",
            )
            a_col1, a_col2 = st.columns(2)
            with a_col1:
                if st.button("Approve & Deliver Reply", type="primary", use_container_width=True, key=f"orch_approve_{run.id}"):
                    with st.spinner("Delivering reply and completing downstream steps..."):
                        res = approve_or_reject_pipeline_run(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            actor_name=session.full_name,
                            organization_id=session.organization_id,
                            run_id=str(run.id),
                            approve=True,
                            edited_reply=edited_reply,
                        )
                    if res.ok:
                        st.success(res.message)
                    else:
                        st.error(res.message)
                    st.rerun()
            with a_col2:
                if st.button("Reject & Cancel", use_container_width=True, key=f"orch_reject_{run.id}"):
                    res = approve_or_reject_pipeline_run(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        actor_name=session.full_name,
                        organization_id=session.organization_id,
                        run_id=str(run.id),
                        approve=False,
                    )
                    st.info(res.message)
                    st.rerun()

        # Rerun button for failed / timed_out runs
        if run.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}:
            if st.button("Rerun Failed Steps", type="primary", key=f"orch_rerun_{run.id}"):
                with st.spinner("Rerunning failed and cancelled steps..."):
                    res = rerun_failed_pipeline_steps(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        actor_name=session.full_name,
                        organization_id=session.organization_id,
                        run_id=str(run.id),
                    )
                if res.ok:
                    st.success(res.message)
                else:
                    st.error(res.message)
                st.rerun()

        # Execution sequence & dependency table
        st.subheader("Execution Sequence & Dependencies")
        rows_html = ""
        for step in steps:
            deps = ", ".join(step.depends_on) if step.depends_on else "root"
            st_badge = status_badge(
                step.status.value.replace("_", " "),
                variant=_RUN_STATUS_BADGE.get(step.status, "neutral"),
            )
            detail_text = step.error_message or step.output_preview or "—"
            tok = step.prompt_tokens + step.completion_tokens
            rows_html += f"""
            <tr>
              <td class="af-mono">{step.sequence_order}</td>
              <td><strong>{html.escape(step.step_name or step.step_id or '')}</strong></td>
              <td class="af-muted">{html.escape(step.agent_name or step.agent_key or '')}</td>
              <td class="af-mono af-muted">{html.escape(deps)}</td>
              <td>{st_badge}</td>
              <td class="af-mono">{step.latency_ms} ms ({step.attempts}x)</td>
              <td class="af-mono">{tok}</td>
              <td class="af-muted">{html.escape(detail_text[:160])}</td>
            </tr>
            """

        st.markdown(
            f"""
            <div class="af-table-wrap">
              <table class="af-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Step</th>
                    <th>Agent</th>
                    <th>Depends On</th>
                    <th>Status</th>
                    <th>Duration</th>
                    <th>Tokens</th>
                    <th>Output / Error</th>
                  </tr>
                </thead>
                <tbody>{rows_html}</tbody>
              </table>
            </div>
            """,
            unsafe_allow_html=True,
        )

    render_footer()
