"""Agent Orchestration console: multi-agent sequences, approvals queue, retries, & CX pipeline."""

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
from components.ui import (
    empty_state,
    loading_state,
    metric_card,
    page_header,
    render_footer,
    status_badge,
)
from config.permissions import has_permission
from database.connection import DatabaseConnectionError
from models.agent import ExecutionStatus
from services.agent_service import (
    AgentSequenceStep,
    decide_orchestrator_approval,
    get_sequence_run_executions,
    list_agent_sequence_runs,
    list_agents,
    list_pending_orchestrator_approvals,
    resume_agent_orchestrator,
    run_agent_orchestrator,
)
from services.ai_service import AIService
from utils.helpers import navigate_to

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


def _render_sequence_graphviz(steps: list[dict[str, str]]) -> None:
    if not steps:
        return
    dot_lines = [
        'digraph OrchestratorFlow {',
        '  rankdir=LR;',
        '  bgcolor="transparent";',
        '  node [shape=box, style="rounded,filled", fillcolor="#111520", color="#263247", fontcolor="#F8FAFC", fontname="Inter"];',
        '  edge [color="#9B5CFF"];',
        '  start [label="Initial Task"];',
    ]
    prev = "start"
    for idx, st_obj in enumerate(steps):
        nid = f"s{idx}"
        lbl = f"{st_obj['step_id']}\\n({st_obj.get('agent_name', 'Agent')})"
        if st_obj.get("requires_approval"):
            lbl += "\\n[Approval Gate]"
        dot_lines.append(f'  {nid} [label="{lbl}"];')
        dot_lines.append(f"  {prev} -> {nid};")
        prev = nid
    dot_lines.append("}")
    st.graphviz_chart("\n".join(dot_lines))


def render_orchestration_page() -> None:
    """Render synchronous multi-agent orchestrator, approvals queue, execution monitor, & CX pipeline."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Agent Orchestration.")
        return

    provider_ready = get_llm_provider().is_configured()
    can_manage = has_permission(session.role, "workflows:manage")

    page_header(
        title="Multi-Agent Orchestration Monitor",
        subtitle=(
            "Build ordered multi-agent handoff sequences with step timeouts, retries, failure policies "
            "(stop/skip/escalate), human approval gates, and synchronous step-by-step persistence."
        ),
        eyebrow="Orchestration Engine",
        badge_html=status_badge(
            "AI Ready" if provider_ready else "AI not configured",
            variant="active" if provider_ready else "missing",
        ),
    )

    if not provider_ready:
        st.info(
            "AI provider key is not configured (`OPENAI_API_KEY` missing). Runs execute synchronously "
            "with honest failure or `[DEMO DATA]` mode when `DEMO_MODE=true`, and can be retried/resumed later."
        )

    try:
        agents = list_agents(actor_role=session.role, organization_id=session.organization_id, include_demo=True)
    except DatabaseConnectionError:
        agents = []

    try:
        pending_approvals = list_pending_orchestrator_approvals(
            actor_role=session.role,
            organization_id=session.organization_id,
        )
        seq_runs = list_agent_sequence_runs(
            actor_role=session.role,
            organization_id=session.organization_id,
            limit=25,
        )
    except DatabaseConnectionError:
        pending_approvals = []
        seq_runs = []

    tab_seq, tab_queue, tab_monitor, tab_cx = st.tabs(
        [
            "Multi-Agent Sequence Builder",
            f"Approvals Queue ({len(pending_approvals)})",
            f"Execution Monitor ({len(seq_runs)})",
            "Standard CX Pipeline",
        ]
    )

    # TAB 1: Ordered Multi-Agent Orchestrator Builder
    with tab_seq:
        st.caption(
            "Streamlit executes steps synchronously one hop at a time and persists state after every step, "
            "allowing runs to pause cleanly on approvals or failures and resume later."
        )
        draft_key = f"orch_seq_steps_{session.organization_id}"
        if draft_key not in st.session_state:
            st.session_state[draft_key] = []

        if not agents:
            empty_state(
                "No AI Agents registered yet",
                "Create specialized agents in AI Agents first, then sequence them here.",
                action_label="Open AI Agents",
                target_page="app_pages/agents.py",
                key="orch_need_agents",
            )
        else:
            agent_map = {str(a.id): a for a in agents if a.id is not None}
            with st.expander("+ Add Agent Step to Sequence", expanded=True):
                ac1, ac2, ac3 = st.columns([1.4, 1.0, 1.0])
                with ac1:
                    chosen_aid = st.selectbox(
                        "Assign Agent",
                        options=list(agent_map.keys()),
                        format_func=lambda aid: f"{agent_map[aid].name} ({agent_map[aid].role_type})",
                        key="orch_add_aid",
                    )
                with ac2:
                    policy = st.selectbox("Failure Policy", options=["stop", "skip", "escalate"], key="orch_add_policy")
                with ac3:
                    req_app = st.checkbox("Approval Gate Before Step", value=False, key="orch_add_app")

                ac4, ac5, ac6 = st.columns(3)
                with ac4:
                    timeout_s = st.number_input("Timeout (sec)", min_value=1.0, max_value=120.0, value=20.0, key="orch_add_to")
                with ac5:
                    retries = st.number_input("Max Retries", min_value=0, max_value=5, value=1, key="orch_add_ret")
                with ac6:
                    backoff = st.number_input("Backoff (sec)", min_value=0.0, max_value=5.0, value=0.2, step=0.1, key="orch_add_bo")

                instruction = st.text_area(
                    "Step Task Instruction",
                    placeholder="Analyze customer intent and summarize next actions for downstream agents...",
                    height=80,
                    key="orch_add_instr",
                )
                if st.button("Add Step to Sequence", key="orch_add_step_btn"):
                    if not instruction.strip():
                        st.error("Step task instruction is required.")
                    else:
                        idx_num = len(st.session_state[draft_key]) + 1
                        ag = agent_map[chosen_aid]
                        st.session_state[draft_key].append(
                            {
                                "step_id": f"step_{idx_num}",
                                "agent_id": chosen_aid,
                                "agent_name": ag.name,
                                "task_instruction": instruction.strip(),
                                "timeout_seconds": float(timeout_s),
                                "max_retries": int(retries),
                                "backoff_seconds": float(backoff),
                                "failure_policy": policy,
                                "requires_approval": req_app,
                            }
                        )
                        st.rerun()

            draft_steps: list[dict] = st.session_state[draft_key]
            if not draft_steps:
                empty_state("Sequence has no steps yet", "Add one or more agent steps above to compose your orchestrator.")
            else:
                st.subheader(f"Configured Sequence ({len(draft_steps)} steps)")
                _render_sequence_graphviz(draft_steps)
                for idx, st_obj in enumerate(draft_steps):
                    c1, c2, c3 = st.columns([3.5, 0.7, 0.7])
                    with c1:
                        st.markdown(
                            f"**{idx + 1}. `{st_obj['step_id']}` -> {html.escape(st_obj['agent_name'])}** "
                            f"(policy=`{st_obj['failure_policy']}`, retries=`{st_obj['max_retries']}`, "
                            f"timeout=`{st_obj['timeout_seconds']}s`{', APPROVAL GATE' if st_obj['requires_approval'] else ''})"
                        )
                        st.caption(st_obj["task_instruction"])
                    with c2:
                        if idx > 0 and st.button("Up", key=f"seq_up_{idx}"):
                            draft_steps[idx - 1], draft_steps[idx] = draft_steps[idx], draft_steps[idx - 1]
                            st.rerun()
                    with c3:
                        if st.button("Remove", key=f"seq_rm_{idx}"):
                            draft_steps.pop(idx)
                            st.rerun()

                seq_name = st.text_input("Orchestrator Run Name", value="3-Agent Handoff Pipeline", key="orch_run_name")
                init_input = st.text_area(
                    "Initial Task Context",
                    placeholder="Enter the customer message, lead, or research request...",
                    height=90,
                    key="orch_init_input",
                )
                if st.button("Run Orchestrator Step-by-Step", type="primary", key="orch_exec_seq_btn"):
                    specs = [
                        AgentSequenceStep(
                            step_id=s["step_id"],
                            agent_id=s["agent_id"],
                            task_instruction=s["task_instruction"],
                            timeout_seconds=s["timeout_seconds"],
                            max_retries=s["max_retries"],
                            backoff_seconds=s["backoff_seconds"],
                            failure_policy=s["failure_policy"],
                            requires_approval=s["requires_approval"],
                        )
                        for s in draft_steps
                    ]
                    with loading_state("Executing multi-agent sequence synchronously..."):
                        res = run_agent_orchestrator(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            run_name=seq_name,
                            ordered_steps=specs,
                            initial_input=init_input,
                            ai_service=AIService(),
                        )
                    if res.ok:
                        st.success(res.message)
                    else:
                        st.error(res.message)

    # TAB 2: Approvals Queue
    with tab_queue:
        if not pending_approvals:
            empty_state("Approvals Queue is empty", "Sensitive steps and escalated failures awaiting human review appear here.")
        else:
            for item in pending_approvals:
                rid = str(item.id)
                with st.container(border=True):
                    st.markdown(
                        f"**{html.escape(item.run_name)}** (`{rid}`) &mdash; "
                        f"Paused at step `{html.escape(str(item.current_step_id or '-'))}`"
                    )
                    if item.error_message:
                        st.warning(item.error_message)
                    reason = st.text_input("Decision Reason / Note", key=f"seq_app_reason_{rid}")
                    if can_manage:
                        b1, b2 = st.columns(2)
                        with b1:
                            if st.button("Approve & Resume", type="primary", key=f"seq_app_yes_{rid}", use_container_width=True):
                                dec = decide_orchestrator_approval(
                                    actor_role=session.role,
                                    actor_user_id=session.user_id,
                                    organization_id=session.organization_id,
                                    run_id=rid,
                                    approve=True,
                                    reason=reason,
                                )
                                if dec.ok:
                                    st.success(dec.message)
                                    st.rerun()
                                else:
                                    st.error(dec.message)
                        with b2:
                            if st.button("Reject & Cancel", key=f"seq_app_no_{rid}", use_container_width=True):
                                dec = decide_orchestrator_approval(
                                    actor_role=session.role,
                                    actor_user_id=session.user_id,
                                    organization_id=session.organization_id,
                                    run_id=rid,
                                    approve=False,
                                    reason=reason,
                                )
                                st.info(dec.message)
                                st.rerun()
                    else:
                        st.caption("Requires `workflows:manage` permission to approve or reject.")

    # TAB 3: Execution Monitor & Detailed Hop Log
    with tab_monitor:
        if not seq_runs:
            empty_state("No sequence runs yet", "Run an orchestrator sequence to view its live status timeline and hop log.")
        else:
            run_opts = {str(r.id): f"{r.run_name} ({r.status.value})" for r in seq_runs}
            sel_seq_rid = st.selectbox("Select Run", options=list(run_opts.keys()), format_func=lambda k: run_opts[k], key="seq_mon_select")
            chosen_run = next((r for r in seq_runs if str(r.id) == sel_seq_rid), seq_runs[0])
            hops = get_sequence_run_executions(
                actor_role=session.role,
                organization_id=session.organization_id,
                run_id=sel_seq_rid,
            )
            mc1, mc2, mc3 = st.columns(3)
            with mc1:
                metric_card("Status", chosen_run.status.value.upper())
            with mc2:
                metric_card("Hops Logged", str(len(hops)))
            with mc3:
                metric_card("Total Tokens", f"{chosen_run.total_tokens:,}")

            if chosen_run.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT} and can_manage:
                if st.button("Manual Retry / Resume from Failed Step", type="primary", key=f"seq_retry_{sel_seq_rid}"):
                    with loading_state("Resuming sequence from failed step..."):
                        r_res = resume_agent_orchestrator(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            run_id=sel_seq_rid,
                        )
                    if r_res.ok:
                        st.success(r_res.message)
                    else:
                        st.error(r_res.message)
                    st.rerun()

            if hops:
                rows = [
                    {
                        "Order": h.sequence_order,
                        "Step": h.step_id or h.step_name,
                        "Agent": h.agent_name or h.agent_key,
                        "Handoff From": str((h.output_data or {}).get("handoff_from", "-")),
                        "Status": h.status.value,
                        "Attempts": h.attempts,
                        "Input": h.input_preview[:90],
                        "Output": h.output_preview[:90],
                        "Tokens": h.prompt_tokens + h.completion_tokens,
                        "Duration (ms)": h.latency_ms,
                        "Error": h.error_message or "",
                    }
                    for h in hops
                ]
                st.dataframe(rows, use_container_width=True, hide_index=True)

    # TAB 4: Existing Standard CX Pipeline Monitor (preserved cleanly)
    with tab_cx:
        convs_page = list_conversations(
            actor_role=session.role,
            organization_id=session.organization_id,
            include_demo=True,
            page=1,
            page_size=50,
        )
        with st.expander("Trigger Standard CX Pipeline", expanded=False):
            if not convs_page.items:
                st.info("Create a conversation in Conversations or CX Inbox first to run the CX pipeline.")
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
            empty_state(
                "No Standard CX Pipeline Runs Yet",
                "Trigger the standard CX pipeline above or from Conversations.",
            )
        else:
            col_runs, col_detail = st.columns([1.05, 1.95], gap="large")
            with col_runs:
                for r in runs:
                    rid = str(r.id)
                    if st.button(f"{r.run_name} ({r.status.value})", key=f"inspect_run_{rid}", use_container_width=True):
                        st.session_state["selected_orchestration_run_id"] = rid
            with col_detail:
                selected_rid = str(st.session_state.get("selected_orchestration_run_id") or runs[0].id)
                detail = get_orchestration_run_detail(
                    actor_role=session.role,
                    organization_id=session.organization_id,
                    run_id=selected_rid,
                )
                if detail and detail.run:
                    run = detail.run
                    if run.status == ExecutionStatus.AWAITING_APPROVAL:
                        edited = st.text_area("Proposed Reply", value=run.pending_reply or "", key=f"orch_edit_reply_{run.id}")
                        if st.button("Approve & Deliver Reply", type="primary", key=f"orch_approve_{run.id}"):
                            approve_or_reject_pipeline_run(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                actor_name=session.full_name,
                                organization_id=session.organization_id,
                                run_id=str(run.id),
                                approve=True,
                                edited_reply=edited,
                            )
                            st.rerun()
                    elif run.status in {ExecutionStatus.FAILED, ExecutionStatus.TIMED_OUT}:
                        if st.button("Rerun Failed Steps", key=f"orch_rerun_{run.id}"):
                            rerun_failed_pipeline_steps(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                actor_name=session.full_name,
                                organization_id=session.organization_id,
                                run_id=str(run.id),
                            )
                            st.rerun()
                    st.dataframe(
                        [
                            {
                                "Step": s.step_name,
                                "Agent": s.agent_name,
                                "Status": s.status.value,
                                "Tokens": s.prompt_tokens + s.completion_tokens,
                                "Latency (ms)": s.latency_ms,
                                "Error": s.error_message or "",
                            }
                            for s in detail.steps
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )

    render_footer()
