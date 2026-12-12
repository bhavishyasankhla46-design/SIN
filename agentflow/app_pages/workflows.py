"""Workflows automation builder, activation toggles, example template, and execution logs."""

from __future__ import annotations

import html

import streamlit as st

from backend.auth_service import get_active_session, list_team_members
from backend.conversation_service import list_conversations
from backend.workflow_service import (
    VALID_ACTION_TYPES,
    VALID_CONDITION_FIELDS,
    VALID_CONDITION_OPERATORS,
    approve_workflow_run,
    create_negative_sentiment_example_workflow,
    create_workflow,
    list_workflow_executions,
    list_workflows,
    toggle_workflow_active,
    trigger_workflow,
)
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from models.agent import ExecutionStatus
from models.workflow import WorkflowCondition, WorkflowStep, WorkflowTriggerType
from utils.helpers import render_footer, section_header, status_badge

_WF_STATUS_BADGE: dict[ExecutionStatus, str] = {
    ExecutionStatus.PENDING: "idle",
    ExecutionStatus.RUNNING: "pending",
    ExecutionStatus.AWAITING_APPROVAL: "pending",
    ExecutionStatus.SUCCEEDED: "active",
    ExecutionStatus.FAILED: "error",
    ExecutionStatus.TIMED_OUT: "error",
    ExecutionStatus.CANCELLED: "idle",
}


def render_workflows_page() -> None:
    """Render the Workflow Automation builder, template loader, and execution logs."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Workflows.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_manage = has_permission(session.role, "workflows:manage")

    section_header(
        title="Workflow Automation Builder",
        subtitle="Build trigger-condition-action workflows powered by the DAG orchestration engine.",
        eyebrow="Automation",
        badge_html=status_badge(role_label, variant="active"),
    )

    if can_manage:
        c_ex1, c_ex2 = st.columns([2.2, 1])
        with c_ex1:
            st.markdown(
                """
                <div class="af-card" style="padding:0.9rem 1rem;">
                  <strong>Example Template:</strong> Negative customer message &rarr; Sentiment Analysis &rarr;
                  High Priority &rarr; Notify Manager &rarr; Suggested Response &rarr; Human Review.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_ex2:
            if st.button("Install Negative-Message Example", type="primary", use_container_width=True, key="wf_install_ex"):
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

        with st.expander("+ Create Custom Workflow", expanded=False):
            team_members = (
                list_team_members(actor_role=session.role, organization_id=session.organization_id)
                if has_permission(session.role, "team:read")
                else []
            )
            member_map = {"": "Auto (Organization Manager/Admin)", **{str(u.id): u.full_name for u in team_members if u.is_active}}

            with st.form("af_create_workflow_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    wf_name = st.text_input("Workflow Name *", placeholder="VIP Escalation Flow", max_chars=120)
                    trigger_type = st.selectbox(
                        "Trigger *",
                        options=[t.value for t in WorkflowTriggerType],
                    )
                    cond_field = st.selectbox("Condition Field", options=sorted(VALID_CONDITION_FIELDS))
                    cond_op = st.selectbox("Condition Operator", options=sorted(VALID_CONDITION_OPERATORS))
                    cond_val = st.text_input("Condition Value (comma-separated for 'in')", value="negative, frustrated")
                with c2:
                    wf_desc = st.text_area("Description", placeholder="Describe when and how this workflow runs...", height=80)
                    selected_actions = st.multiselect(
                        "Ordered Actions *",
                        options=sorted(VALID_ACTION_TYPES),
                        default=["sentiment_analysis", "condition_check", "set_priority", "notify_manager", "suggest_reply", "manual_approval"],
                    )
                    assignee = st.selectbox(
                        "Assigned Manager / Agent",
                        options=list(member_map.keys()),
                        format_func=lambda k: member_map[k],
                    )
                    req_approval = st.checkbox("Require manual approval", value=True)
                    start_active = st.checkbox("Activate immediately", value=True)

                create_btn = st.form_submit_button("Create Workflow", type="primary", use_container_width=True)

            if create_btn:
                parsed_val: str | list[str] = (
                    [v.strip() for v in cond_val.split(",") if v.strip()]
                    if cond_op == "in"
                    else cond_val.strip()
                )
                conditions = [WorkflowCondition(field=cond_field, operator=cond_op, value=parsed_val)] if cond_val.strip() else []
                steps = [
                    WorkflowStep(
                        step_id=f"{act}_{idx}",
                        name=act.replace("_", " ").title(),
                        step_type=act,
                        depends_on=[f"{selected_actions[idx - 1]}_{idx - 1}"] if idx > 0 else [],
                    )
                    for idx, act in enumerate(selected_actions)
                ]
                res = create_workflow(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    name=wf_name,
                    description=wf_desc,
                    trigger_type=trigger_type,
                    conditions=conditions,
                    steps=steps,
                    assigned_user_id=assignee or None,
                    requires_manual_approval=req_approval,
                    is_active=start_active,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

    workflows = list_workflows(actor_role=session.role, organization_id=session.organization_id)
    convs_page = list_conversations(
        actor_role=session.role,
        organization_id=session.organization_id,
        include_demo=True,
        page=1,
        page_size=50,
    )

    st.subheader(f"Configured Workflows ({len(workflows)})")
    if not workflows:
        st.info("No workflows configured yet. Click 'Install Negative-Message Example' or create a custom workflow above.")
    else:
        for wf in workflows:
            wid = str(wf.id)
            badge = status_badge("Active" if wf.is_active else "Paused", variant="active" if wf.is_active else "paused")
            step_chain = " → ".join(s.name for s in wf.steps)
            cond_summary = ", ".join(f"{c.field} {c.operator} {c.value}" for c in wf.conditions) or "Always"

            c_info, c_act, c_run = st.columns([2.2, 0.9, 1.3])
            with c_info:
                st.markdown(
                    f"""
                    <div class="af-card" style="padding:0.85rem 1rem;">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;">
                        <strong>{html.escape(wf.name)}</strong>
                        {badge}
                      </div>
                      <div class="af-muted" style="font-size:0.82rem;margin-top:0.25rem;">
                        Trigger: <code>{html.escape(wf.trigger_type)}</code> &bull; Conditions: <code>{html.escape(cond_summary)}</code>
                      </div>
                      <div class="af-muted" style="font-size:0.78rem;margin-top:0.25rem;">
                        Steps: {html.escape(step_chain)}
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c_act:
                if can_manage:
                    lbl = "Deactivate" if wf.is_active else "Activate"
                    if st.button(lbl, key=f"wf_toggle_{wid}", use_container_width=True):
                        res = toggle_workflow_active(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            workflow_id=wid,
                            is_active=not wf.is_active,
                        )
                        if res.ok:
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.error(res.message)
            with c_run:
                if convs_page.items:
                    conv_map = {str(c.id): c.subject[:35] for c in convs_page.items}
                    chosen_c = st.selectbox(
                        "Test conversation",
                        options=list(conv_map.keys()),
                        format_func=lambda cid: conv_map[cid],
                        key=f"wf_test_conv_{wid}",
                        label_visibility="collapsed",
                    )
                    if st.button("Run Workflow", key=f"wf_run_{wid}", use_container_width=True):
                        with st.spinner(f"Executing '{wf.name}'..."):
                            run_res = trigger_workflow(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                actor_name=session.full_name,
                                organization_id=session.organization_id,
                                workflow_id=wid,
                                conversation_id=chosen_c,
                            )
                        if run_res.ok:
                            st.success(run_res.message)
                        else:
                            st.error(run_res.message)
                        st.rerun()

    st.divider()
    st.subheader("Workflow Execution Logs & Failure Reports")
    runs = list_workflow_executions(actor_role=session.role, organization_id=session.organization_id, limit=20)
    if not runs:
        st.caption("No workflow executions logged yet.")
    else:
        for run in runs:
            rid = str(run.id)
            badge = status_badge(run.status.value.replace("_", " "), variant=_WF_STATUS_BADGE.get(run.status, "neutral"))
            with st.expander(f"{run.run_name} — {run.status.value.upper()} ({run.created_at.strftime('%m-%d %H:%M UTC')})"):
                st.markdown(badge, unsafe_allow_html=True)
                if run.error_message:
                    st.error(f"Failure / Stop Report: {run.error_message}")
                if run.step_results:
                    st.json(run.step_results)
                if run.status == ExecutionStatus.AWAITING_APPROVAL:
                    edited = st.text_area("Proposed Reply for Review", value=run.pending_reply or "", key=f"wf_edit_rep_{rid}")
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Approve & Deliver", type="primary", key=f"wf_app_{rid}", use_container_width=True):
                            res = approve_workflow_run(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                actor_name=session.full_name,
                                organization_id=session.organization_id,
                                run_id=rid,
                                approve=True,
                                edited_reply=edited,
                            )
                            st.success(res.message) if res.ok else st.error(res.message)
                            st.rerun()
                    with b2:
                        if st.button("Reject", key=f"wf_rej_{rid}", use_container_width=True):
                            res = approve_workflow_run(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                actor_name=session.full_name,
                                organization_id=session.organization_id,
                                run_id=rid,
                                approve=False,
                            )
                            st.info(res.message)
                            st.rerun()

    render_footer()
