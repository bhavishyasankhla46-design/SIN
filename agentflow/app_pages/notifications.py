"""Notifications page with unread filtering, read-state actions, and pending approval feed."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import get_active_session
from backend.notification_service import (
    list_notifications,
    list_pending_approvals,
    mark_all_notifications_read,
    mark_notification_read,
    unread_notification_count,
)
from config.permissions import has_permission
from database.connection import DatabaseConnectionError
from models.user import UserRole
from utils.helpers import kpi_card, navigate_to, render_footer, section_header, status_badge

_LEVEL_VARIANTS = {
    "warning": "pending",
    "error": "error",
    "success": "active",
    "info": "idle",
}


def render_notifications_page() -> None:
    """Render organization-scoped alerts fed by workflows and human approval gates."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view notifications.")
        return

    is_operator_scope = has_permission(session.role, "workflows:read") and session.role != UserRole.SUPPORT_AGENT
    filter_user_id: str | None = session.user_id

    col_f1, col_f2, col_f3 = st.columns([1.4, 1.4, 1.2])
    with col_f1:
        unread_only = st.toggle("Show unread only", value=False, key="notif_unread_only")
    with col_f2:
        if is_operator_scope:
            view_mode = st.selectbox(
                "Recipient Scope",
                options=["My Notifications", "All Organization Alerts"],
                index=0,
                key="notif_scope_select",
            )
            filter_user_id = session.user_id if view_mode == "My Notifications" else None
        else:
            st.caption("Showing alerts assigned to your account.")
    with col_f3:
        mark_all_clicked = st.button("Mark All as Read", use_container_width=True, key="notif_mark_all")

    if mark_all_clicked:
        res = mark_all_notifications_read(
            actor_role=session.role,
            actor_user_id=session.user_id,
            organization_id=session.organization_id,
            user_id=filter_user_id,
        )
        if res.ok:
            st.success(res.message)
            st.rerun()
        else:
            st.error(res.message)

    try:
        unread_total = unread_notification_count(
            actor_role=session.role,
            organization_id=session.organization_id,
            user_id=filter_user_id,
        )
        items = list_notifications(
            actor_role=session.role,
            organization_id=session.organization_id,
            user_id=filter_user_id,
            unread_only=unread_only,
            limit=100,
        )
        wf_pending, task_pending = list_pending_approvals(
            actor_role=session.role,
            organization_id=session.organization_id,
        )
    except DatabaseConnectionError as exc:
        st.error(f"Unable to load notifications: {exc}")
        return

    badge = (
        status_badge(f"{unread_total} UNREAD", variant="pending")
        if unread_total > 0
        else status_badge("ALL CAUGHT UP", variant="active")
    )
    section_header(
        title="Notifications & Approval Alerts",
        subtitle="Real-time alerts triggered by workflow escalations, failures, and pending human-in-the-loop approvals.",
        eyebrow="Alerts",
        badge_html=badge,
    )

    k1, k2, k3 = st.columns(3)
    with k1:
        kpi_card("Unread Notifications", str(unread_total))
    with k2:
        kpi_card("Pending Workflow / Pipeline Approvals", str(len(wf_pending)))
    with k3:
        kpi_card("Pending AI Assistant Approvals", str(len(task_pending)))

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)

    tab_alerts, tab_approvals = st.tabs(
        [f"Notification Feed ({len(items)})", f"Pending Approvals ({len(wf_pending) + len(task_pending)})"]
    )

    with tab_alerts:
        if not items:
            st.markdown(
                """
                <div class="af-card">
                  <p class="af-card-title">No notifications matching your filter</p>
                  <p class="af-card-body">
                    Workflow triggers (such as negative sentiment escalations) and approval gates
                    automatically create alerts here for your organization.
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            for item in items:
                notif_id = str(item.id)
                variant = _LEVEL_VARIANTS.get(item.level.lower(), "idle")
                read_label = "READ" if item.is_read else "UNREAD"
                read_variant = "idle" if item.is_read else "pending"
                ts = item.created_at.strftime("%Y-%m-%d %H:%M UTC")
                with st.container(border=True):
                    c_left, c_right = st.columns([4.2, 1.3])
                    with c_left:
                        st.markdown(
                            f"**{item.title}** &nbsp; "
                            f"{status_badge(item.level.upper(), variant=variant, show_dot=False)} &nbsp; "
                            f"{status_badge(read_label, variant=read_variant, show_dot=False)}",
                            unsafe_allow_html=True,
                        )
                        st.write(item.body)
                        st.caption(f"Created: {ts}")
                    with c_right:
                        target_state = not item.is_read
                        btn_label = "Mark Read" if target_state else "Mark Unread"
                        if st.button(btn_label, key=f"notif_toggle_{notif_id}", use_container_width=True):
                            res = mark_notification_read(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                organization_id=session.organization_id,
                                notification_id=notif_id,
                                is_read=target_state,
                            )
                            if res.ok:
                                st.rerun()
                            else:
                                st.error(res.message)

    with tab_approvals:
        if not wf_pending and not task_pending:
            st.info("No workflow pipelines or AI assistant tasks are awaiting human approval.")
        else:
            if wf_pending:
                st.subheader("Workflow & Orchestration Approval Gates")
                for wf in wf_pending:
                    with st.container(border=True):
                        c1, c2 = st.columns([3.8, 1.4])
                        with c1:
                            st.markdown(f"**{wf.run_name or wf.pipeline_type}** — Step: `{wf.current_step_id or 'approval_gate'}`")
                            if wf.pending_reply:
                                st.caption(f"Pending reply preview: {wf.pending_reply[:240]}")
                        with c2:
                            dest = "app_pages/workflows.py" if wf.pipeline_type == "custom_workflow" else "app_pages/orchestration.py"
                            btn_text = "Review in Workflows" if wf.pipeline_type == "custom_workflow" else "Review in Orchestration"
                            if st.button(btn_text, key=f"notif_go_wf_{wf.id}", use_container_width=True):
                                navigate_to(dest)

            if task_pending:
                st.subheader("AI Assistant Approval Requests")
                for task in task_pending:
                    with st.container(border=True):
                        c1, c2 = st.columns([3.8, 1.4])
                        with c1:
                            st.markdown(f"**{task.title}**")
                            if task.proposed_action:
                                st.caption(f"Proposed action: {task.proposed_action}")
                        with c2:
                            if st.button("Review in AI Assistant", key=f"notif_go_task_{task.id}", use_container_width=True):
                                navigate_to("app_pages/ai_assistant.py")

    render_footer()
