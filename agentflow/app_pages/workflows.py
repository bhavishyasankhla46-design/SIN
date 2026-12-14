"""Workflow Automation Builder: structured step editor, Graphviz preview, dry-run & history."""

from __future__ import annotations

import html
import json

import streamlit as st

from backend.auth_service import get_active_session, list_team_members
from backend.conversation_service import list_conversations
from backend.workflow_service import (
    approve_workflow_run,
    create_negative_sentiment_example_workflow,
    list_workflow_executions,
    list_workflows,
    toggle_workflow_active,
    trigger_workflow,
)
from components.ui import (
    empty_state,
    loading_state,
    page_header,
    render_footer,
    status_badge,
)
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from database.connection import DatabaseConnectionError
from models.agent import ExecutionStatus
from models.workflow import WorkflowStep
from services.agent_service import list_agents
from services.workflow_service import (
    WORKFLOW_ACTION_TYPES,
    WORKFLOW_TRIGGER_TYPES,
    create_structured_workflow,
    decide_workflow_approval_v2,
    run_workflow_v2,
    set_workflow_active,
)

_WF_STATUS_BADGE: dict[ExecutionStatus, str] = {
    ExecutionStatus.PENDING: "idle",
    ExecutionStatus.RUNNING: "pending",
    ExecutionStatus.AWAITING_APPROVAL: "pending",
    ExecutionStatus.SUCCEEDED: "active",
    ExecutionStatus.FAILED: "error",
    ExecutionStatus.TIMED_OUT: "error",
    ExecutionStatus.CANCELLED: "idle",
}


def _render_workflow_graphviz(trigger_type: str, condition_expr: str, steps: list[dict]) -> None:
    lines = [
        "digraph WorkflowGraph {",
        '  rankdir=LR;',
        '  bgcolor="transparent";',
        '  node [shape=box, style="rounded,filled", fillcolor="#111520", color="#263247", fontcolor="#F8FAFC", fontname="Inter"];',
        '  edge [color="#22C55E"];',
        f'  trigger [label="Trigger:\\n{trigger_type}"];',
    ]
    prev = "trigger"
    if condition_expr.strip():
        lines.append('  cond [label="Condition Guard\\n(AST Safe Eval)"];')
        lines.append(f"  {prev} -> cond;")
        prev = "cond"
    for idx, s in enumerate(steps):
        nid = f"wf_s{idx}"
        lbl = f"{s['step_id']}\\n{s['name']}\\n({s['step_type']})"
        lines.append(f'  {nid} [label="{lbl}"];')
        lines.append(f"  {prev} -> {nid};")
        prev = nid
    lines.append("}")
    st.graphviz_chart("\n".join(lines))


def render_workflows_page() -> None:
    """Render structured workflow builder, Graphviz preview, dry-run/run controls, and history."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Workflows.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_manage = has_permission(session.role, "workflows:manage")

    page_header(
        title="Workflow Automation Builder",
        subtitle="Build trigger-condition-action workflows using synchronous step execution and safe expression checks.",
        eyebrow="Automation",
        badge_html=status_badge(role_label, variant="active"),
    )

    st.info(
        "**Streamlit Execution Note:** Native background cron schedules cannot run inside Streamlit. "
        "AgentFlow supports `manual`, `new_enquiry`, `new_conversation`, and `webhook` triggers; scheduled runs "
        "require an external cron calling `POST /api/webhooks/workflows/{organization_id}/{workflow_id}`."
    )

    team_members = (
        list_team_members(actor_role=session.role, organization_id=session.organization_id)
        if has_permission(session.role, "team:read")
        else []
    )
    try:
        org_agents = list_agents(actor_role=session.role, organization_id=session.organization_id, include_demo=True)
    except DatabaseConnectionError:
        org_agents = []

    convs_page = list_conversations(
        actor_role=session.role,
        organization_id=session.organization_id,
        include_demo=True,
        page=1,
        page_size=50,
    )
    workflows = list_workflows(actor_role=session.role, organization_id=session.organization_id)
    executions = list_workflow_executions(actor_role=session.role, organization_id=session.organization_id, limit=30)

    tab_builder, tab_catalog, tab_history = st.tabs(
        [
            "Structured Step Builder",
            f"Workflows ({len(workflows)})",
            f"Execution History ({len(executions)})",
        ]
    )

    # TAB 1: Structured Step Editor (add, reorder, remove, edit + Graphviz preview)
    with tab_builder:
        if can_manage:
            c_ex1, c_ex2 = st.columns([2.2, 1])
            with c_ex1:
                st.caption("Quick Start: install the Negative Customer Message -> High Priority -> Notify -> Human Review template.")
            with c_ex2:
                if st.button("Install Negative-Message Example", use_container_width=True, key="wf_install_ex"):
                    res = create_negative_sentiment_example_workflow(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        notify_user_id=session.user_id,
                    )
                    if res.ok:
                        st.success(res.message)
                        st.rerun()
                    else:
                        st.error(res.message)

            steps_state_key = f"wf_builder_steps_{session.organization_id}"
            if steps_state_key not in st.session_state:
                st.session_state[steps_state_key] = []

            w1, w2 = st.columns(2)
            with w1:
                wf_name = st.text_input("Workflow Name *", placeholder="New Enquiry VIP Triage", key="wf_b_name", max_chars=120)
                wf_trigger = st.selectbox("Trigger Type *", options=list(WORKFLOW_TRIGGER_TYPES), key="wf_b_trig")
            with w2:
                wf_cond = st.text_input(
                    "Safe Condition Expression (Optional — AST validated, never eval)",
                    placeholder="priority == 'high' and team in ['Sales', 'Support']",
                    key="wf_b_cond",
                    max_chars=400,
                )
                wf_domains_raw = st.text_input(
                    "Allowed Outbound Webhook Domains (comma-separated, HTTPS only)",
                    placeholder="hooks.partner.example",
                    key="wf_b_domains",
                )

            with st.expander("+ Add / Configure Step", expanded=True):
                sc1, sc2 = st.columns(2)
                with sc1:
                    s_type = st.selectbox("Action / Step Type", options=list(WORKFLOW_ACTION_TYPES), key="wf_step_type")
                with sc2:
                    s_name = st.text_input("Step Label", value=s_type.replace("_", " ").title(), key="wf_step_name")

                step_cfg: dict = {}
                if s_type == "assign_conversation":
                    opts = {str(u.id): u.full_name for u in team_members if u.id is not None and u.is_active}
                    if opts:
                        chosen_u = st.selectbox("Assign User", options=list(opts.keys()), format_func=lambda k: opts[k], key="wf_cfg_uid")
                        step_cfg["user_id"] = chosen_u
                elif s_type == "update_status_or_priority":
                    uc1, uc2 = st.columns(2)
                    with uc1:
                        step_cfg["status"] = st.selectbox("Status", options=["", "open", "pending", "escalated", "resolved"], key="wf_cfg_st")
                    with uc2:
                        step_cfg["priority"] = st.selectbox("Priority", options=["", "low", "medium", "high", "critical"], key="wf_cfg_pr")
                elif s_type == "create_notification":
                    step_cfg["title"] = st.text_input("Notification Title", value="Workflow Alert", key="wf_cfg_ntitle")
                    step_cfg["level"] = st.selectbox("Level", options=["info", "warning", "error", "success"], key="wf_cfg_nlevel")
                elif s_type in {"call_agent", "agent_assignment"} and org_agents:
                    ag_opts = {str(a.id): a.name for a in org_agents if a.id is not None}
                    step_cfg["agent_id"] = st.selectbox("Select Agent", options=list(ag_opts.keys()), format_func=lambda k: ag_opts[k], key="wf_cfg_aid")
                    step_cfg["instruction"] = st.text_input("Agent Instruction (Optional)", key="wf_cfg_ainstr")
                elif s_type == "send_email":
                    step_cfg["to_email"] = st.text_input("Recipient Email (or event context email)", key="wf_cfg_email")
                    step_cfg["subject"] = st.text_input("Email Subject", value="[AgentFlow] Workflow Notification", key="wf_cfg_esubj")
                elif s_type == "outbound_webhook":
                    step_cfg["url"] = st.text_input("HTTPS Webhook URL", placeholder="https://hooks.partner.example/event", key="wf_cfg_url")
                    step_cfg["timeout_seconds"] = st.number_input("Timeout (sec)", min_value=1.0, max_value=15.0, value=5.0, key="wf_cfg_wto")

                if st.button("Add Step to Workflow", key="wf_add_step_btn"):
                    idx_n = len(st.session_state[steps_state_key]) + 1
                    st.session_state[steps_state_key].append(
                        {
                            "step_id": f"step_{idx_n}",
                            "name": s_name.strip() or s_type,
                            "step_type": s_type,
                            "config": step_cfg,
                        }
                    )
                    st.rerun()

            draft_steps: list[dict] = st.session_state[steps_state_key]
            if not draft_steps:
                empty_state("No workflow steps added yet", "Add one or more action/approval steps above to preview and save.")
            else:
                st.subheader(f"Flow Preview & Step Order ({len(draft_steps)})")
                _render_workflow_graphviz(wf_trigger, wf_cond, draft_steps)
                for idx, st_item in enumerate(draft_steps):
                    r1, r2, r3, r4 = st.columns([3.2, 0.7, 0.7, 0.7])
                    with r1:
                        st.markdown(f"**{idx + 1}. {html.escape(st_item['name'])}** (`{st_item['step_type']}`)")
                        st.caption(f"Config: {st_item['config']}")
                    with r2:
                        if idx > 0 and st.button("Up", key=f"wf_up_{idx}"):
                            draft_steps[idx - 1], draft_steps[idx] = draft_steps[idx], draft_steps[idx - 1]
                            st.rerun()
                    with r3:
                        if idx < len(draft_steps) - 1 and st.button("Down", key=f"wf_dn_{idx}"):
                            draft_steps[idx + 1], draft_steps[idx] = draft_steps[idx], draft_steps[idx + 1]
                            st.rerun()
                    with r4:
                        if st.button("Remove", key=f"wf_rm_{idx}"):
                            draft_steps.pop(idx)
                            st.rerun()

                start_active = st.checkbox("Activate immediately after validation", value=False, key="wf_b_active")
                if st.button("Validate & Save Workflow", type="primary", key="wf_b_save"):
                    model_steps = [
                        WorkflowStep(
                            step_id=s["step_id"],
                            name=s["name"],
                            step_type=s["step_type"],
                            depends_on=[draft_steps[i - 1]["step_id"]] if i > 0 else [],
                            config=s["config"],
                        )
                        for i, s in enumerate(draft_steps)
                    ]
                    domains = [d.strip() for d in wf_domains_raw.split(",") if d.strip()]
                    c_res = create_structured_workflow(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        name=wf_name,
                        trigger_type=wf_trigger,
                        condition_expression=wf_cond or None,
                        allowed_webhook_domains=domains,
                        steps=model_steps,
                        is_active=start_active,
                    )
                    if c_res.ok:
                        st.session_state[steps_state_key] = []
                        st.success(c_res.message)
                        st.rerun()
                    else:
                        st.error(c_res.message)
        else:
            st.warning("Read-only access: `workflows:manage` permission is required to build workflows.")

    # TAB 2: Workflows Catalog & Run Now / Dry-Run
    with tab_catalog:
        if not workflows:
            empty_state("No workflows configured", "Build a workflow in the Structured Step Builder tab.")
        else:
            for wf in workflows:
                wid = str(wf.id)
                badge = status_badge("ACTIVE" if wf.is_active else "INACTIVE", variant="active" if wf.is_active else "paused")
                with st.container(border=True):
                    st.markdown(
                        f"**{html.escape(wf.name)}** &nbsp; {badge} &nbsp; "
                        f"Trigger: `{html.escape(wf.trigger_type)}`",
                        unsafe_allow_html=True,
                    )
                    if wf.condition_expression:
                        st.caption(f"Condition: `{wf.condition_expression}`")

                    c_b1, c_b2, c_b3 = st.columns(3)
                    with c_b1:
                        if can_manage:
                            lbl = "Deactivate" if wf.is_active else "Activate"
                            if st.button(lbl, key=f"wf_toggle_{wid}", use_container_width=True):
                                t_res = (
                                    set_workflow_active(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        organization_id=session.organization_id,
                                        workflow_id=wid,
                                        is_active=not wf.is_active,
                                    )
                                    if wf.condition_expression or any(s.step_type in WORKFLOW_ACTION_TYPES for s in wf.steps)
                                    else toggle_workflow_active(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        organization_id=session.organization_id,
                                        workflow_id=wid,
                                        is_active=not wf.is_active,
                                    )
                                )
                                if t_res.ok:
                                    st.success(t_res.message)
                                    st.rerun()
                                else:
                                    st.error(t_res.message)

                    with c_b2:
                        dry_flag = st.checkbox("Dry-run mode", value=True, key=f"wf_dry_{wid}")
                    with c_b3:
                        if st.button("Run Now", type="primary", key=f"wf_run_{wid}", use_container_width=True):
                            event_json = st.session_state.get(f"wf_ctx_{wid}", "{}")
                            try:
                                ctx_dict = json.loads(event_json)
                            except Exception:
                                ctx_dict = {}
                            with loading_state(f"Running '{wf.name}'..."):
                                if any(s.step_type in {"sentiment_analysis", "condition_check", "notify_manager", "manual_approval"} for s in wf.steps):
                                    conv_id = convs_page.items[0].id if convs_page.items else None
                                    leg_res = trigger_workflow(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        actor_name=session.full_name,
                                        organization_id=session.organization_id,
                                        workflow_id=wid,
                                        conversation_id=conv_id,
                                        message_text=str(ctx_dict.get("message", "Sample manual test event.")),
                                    )
                                    if leg_res.ok:
                                        st.success(leg_res.message)
                                    else:
                                        st.error(leg_res.message)
                                else:
                                    v2_res = run_workflow_v2(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        organization_id=session.organization_id,
                                        workflow_id=wid,
                                        event_context=ctx_dict,
                                        dry_run=dry_flag,
                                    )
                                    if v2_res.ok:
                                        st.success(v2_res.message)
                                    else:
                                        st.error(v2_res.message)
                            st.rerun()

                    st.text_input(
                        "Test Event JSON Context",
                        value='{"priority": "high", "team": "Support", "subject": "Manual test"}',
                        key=f"wf_ctx_{wid}",
                    )

    # TAB 3: Execution History
    with tab_history:
        if not executions:
            empty_state("No workflow executions yet", "Run or dry-run a workflow to inspect step-by-step execution logs.")
        else:
            for ex in executions:
                eid = str(ex.id)
                st_b = status_badge(ex.status.value.replace("_", " "), variant=_WF_STATUS_BADGE.get(ex.status, "neutral"))
                dry_b = f" {status_badge('DRY RUN', variant='info', show_dot=False)}" if ex.dry_run else ""
                with st.expander(f"{ex.run_name} — {ex.status.value.upper()}{' [DRY RUN]' if ex.dry_run else ''}", expanded=False):
                    st.markdown(f"{st_b}{dry_b}", unsafe_allow_html=True)
                    if ex.error_message:
                        st.error(ex.error_message)
                    if ex.status == ExecutionStatus.AWAITING_APPROVAL and can_manage:
                        a1, a2 = st.columns(2)
                        with a1:
                            if st.button("Approve & Resume", type="primary", key=f"wf_app_yes_{eid}"):
                                if ex.pipeline_type == "structured_workflow":
                                    decide_workflow_approval_v2(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        organization_id=session.organization_id,
                                        run_id=eid,
                                        approve=True,
                                    )
                                else:
                                    approve_workflow_run(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        actor_name=session.full_name,
                                        organization_id=session.organization_id,
                                        run_id=eid,
                                        approve=True,
                                    )
                                st.rerun()
                        with a2:
                            if st.button("Reject", key=f"wf_app_no_{eid}"):
                                if ex.pipeline_type == "structured_workflow":
                                    decide_workflow_approval_v2(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        organization_id=session.organization_id,
                                        run_id=eid,
                                        approve=False,
                                    )
                                else:
                                    approve_workflow_run(
                                        actor_role=session.role,
                                        actor_user_id=session.user_id,
                                        actor_name=session.full_name,
                                        organization_id=session.organization_id,
                                        run_id=eid,
                                        approve=False,
                                    )
                                st.rerun()
                    if ex.step_results:
                        st.dataframe(ex.step_results, use_container_width=True, hide_index=True)

    render_footer()
