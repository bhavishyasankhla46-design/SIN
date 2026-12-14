"""Admin Contact Management page (`enquiries.manage`): triage, notes, resolution time, CSV & audits."""

from __future__ import annotations

import html
from datetime import date

import streamlit as st

from backend.auth_service import get_active_session, list_recent_audit_logs, list_team_members
from components.ui import empty_state, error_state, loading_state, metric_card, page_header, render_footer, status_badge
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from database.connection import DatabaseConnectionError
from models.operations import EnquiryPriority, EnquiryStatus, EnquiryType
from services.contact_service import (
    export_enquiries_csv,
    get_enquiry_detail_admin,
    list_enquiries_admin,
    update_enquiry_admin,
)

_STATUS_BADGE_MAP: dict[str, str] = {
    EnquiryStatus.NEW.value: "pending",
    EnquiryStatus.IN_PROGRESS.value: "info",
    EnquiryStatus.RESOLVED.value: "active",
    EnquiryStatus.CLOSED.value: "idle",
}
_PRIORITY_BADGE_MAP: dict[str, str] = {
    EnquiryPriority.LOW.value: "low",
    EnquiryPriority.MEDIUM.value: "medium",
    EnquiryPriority.HIGH.value: "high",
    EnquiryPriority.CRITICAL.value: "critical",
}


def render_enquiries_admin_page() -> None:
    """Render Admin Contact & Support Enquiry triage console (login + `enquiries.manage`)."""
    session = get_active_session()
    if session is None:
        st.warning("Authentication required. Please sign in to view customer enquiries.")
        return

    if not has_permission(session.role, "enquiries.manage"):
        st.error(
            "Access denied: your role does not hold the `enquiries.manage` permission. "
            "Unauthorized users cannot access private customer enquiry records."
        )
        render_footer()
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    page_header(
        title="Enquiries & Support Triage",
        subtitle="Search, prioritize, assign, add private internal notes, track resolution times, and export CSV.",
        eyebrow="Admin Contact Management",
        badge_html=status_badge(role_label, variant="active"),
    )

    # Filter controls
    f1, f2, f3, f4 = st.columns([1.8, 1.0, 1.0, 1.0])
    with f1:
        search = st.text_input(
            "Search (ID, name, email, company, subject)",
            placeholder="AF-2026... or email",
            key="enq_admin_search",
        )
    with f2:
        type_filter = st.selectbox(
            "Category",
            options=["all", *(t.value for t in EnquiryType)],
            key="enq_admin_type",
        )
    with f3:
        status_filter = st.selectbox(
            "Status",
            options=["all", *(s.value for s in EnquiryStatus)],
            key="enq_admin_status",
        )
    with f4:
        priority_filter = st.selectbox(
            "Priority",
            options=["all", *(p.value for p in EnquiryPriority)],
            key="enq_admin_priority",
        )

    page_num = int(st.session_state.get("enq_admin_page", 1))
    try:
        with loading_state("Loading customer enquiries..."):
            page_result = list_enquiries_admin(
                actor_role=session.role,
                search=search,
                enquiry_type=type_filter,
                status=status_filter,
                priority=priority_filter,
                page=page_num,
                page_size=12,
            )
            csv_bytes = export_enquiries_csv(
                actor_role=session.role,
                search=search,
                enquiry_type=type_filter,
                status=status_filter,
                priority=priority_filter,
            )
            team_members = list_team_members(
                actor_role=session.role,
                organization_id=session.organization_id,
            )
    except DatabaseConnectionError as exc:
        error_state("Unable to load enquiries from MongoDB.", str(exc))
        render_footer()
        return

    k1, k2, k3 = st.columns([1.2, 1.2, 1.4])
    with k1:
        metric_card("Matching Enquiries", str(page_result.total))
    with k2:
        open_in_page = sum(
            1 for item in page_result.items if item.status in {EnquiryStatus.NEW.value, EnquiryStatus.IN_PROGRESS.value}
        )
        metric_card("Open on Current Page", str(open_in_page))
    with k3:
        st.download_button(
            "Export Filtered Enquiries CSV",
            data=csv_bytes,
            file_name=f"agentflow_enquiries_{date.today().isoformat()}.csv",
            mime="text/csv",
            use_container_width=True,
            key="enq_export_csv",
        )

    if not page_result.items:
        empty_state(
            title="No enquiries match your current filters",
            description="Adjust search/filter criteria or submit an enquiry on the public Contact & Support Center page.",
            render=True,
        )
        render_footer()
        return

    col_list, col_detail = st.columns([1.25, 1.45], gap="large")

    with col_list:
        st.subheader(f"Enquiry Queue (Page {page_result.page}/{max(1, page_result.total_pages)})")
        for item in page_result.items:
            eid = item.enquiry_id or str(item.id)
            st_badge = status_badge(item.status, variant=_STATUS_BADGE_MAP.get(item.status, "neutral"))
            pr_badge = status_badge(item.priority, variant=_PRIORITY_BADGE_MAP.get(item.priority, "medium"), show_dot=False)
            with st.container(border=True):
                st.markdown(
                    f"**`{html.escape(eid)}`** &mdash; {html.escape(item.subject)}<br/>"
                    f"{st_badge} {pr_badge}",
                    unsafe_allow_html=True,
                )
                st.caption(
                    f"{item.name} ({item.email}) • {item.enquiry_type} • "
                    f"{item.created_at.strftime('%Y-%m-%d %H:%M UTC')}"
                )
                if st.button("Open Detail", key=f"enq_open_{eid}", use_container_width=True):
                    st.session_state["enq_selected_id"] = eid

        p_col1, p_col2 = st.columns(2)
        with p_col1:
            if page_result.has_prev and st.button("Previous Page", key="enq_prev_page", use_container_width=True):
                st.session_state["enq_admin_page"] = max(1, page_num - 1)
                st.rerun()
        with p_col2:
            if page_result.has_next and st.button("Next Page", key="enq_next_page", use_container_width=True):
                st.session_state["enq_admin_page"] = page_num + 1
                st.rerun()

    with col_detail:
        selected_id = str(
            st.session_state.get("enq_selected_id")
            or (page_result.items[0].enquiry_id if page_result.items else "")
        )
        detail = get_enquiry_detail_admin(actor_role=session.role, enquiry_id=selected_id) if selected_id else None
        if detail is None:
            empty_state("Select an enquiry", "Choose any enquiry on the left to triage and update it.")
        else:
            st.subheader(f"Enquiry {detail.enquiry_id}")
            st.markdown(
                f"""
                <div class="af-card">
                  <p class="af-card-title">{html.escape(detail.subject)}</p>
                  <p class="af-card-body">
                    <strong>From:</strong> {html.escape(detail.name)} ({html.escape(detail.email)})<br/>
                    <strong>Company:</strong> {html.escape(detail.company or '-')} ({html.escape(detail.company_size or 'N/A')})<br/>
                    <strong>Job Title:</strong> {html.escape(detail.job_title or '-')}<br/>
                    <strong>Category:</strong> {html.escape(detail.enquiry_type)} |
                    <strong>Preferred Contact:</strong> {html.escape(detail.preferred_contact_method)}<br/>
                    <strong>Confirmation Email:</strong> {html.escape(detail.email_send_status)}<br/>
                    <strong>Resolution Time:</strong> {f"{detail.resolution_time_minutes:.1f} min" if detail.resolution_time_minutes is not None else "Open"}
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.write("**Customer Message:**")
            st.info(detail.message)
            if detail.extra_details:
                with st.expander("Category-Specific Details", expanded=True):
                    for k, v in detail.extra_details.items():
                        st.markdown(f"- **{k.replace('_', ' ').title()}:** {v}")

            assignee_options: dict[str, str | None] = {"Unassigned": None}
            for m in team_members:
                if m.id is not None and m.is_active:
                    assignee_options[f"{m.full_name} ({m.email})"] = str(m.id)

            current_assignee_label = next(
                (lbl for lbl, uid in assignee_options.items() if uid == (str(detail.assigned_to) if detail.assigned_to else None)),
                "Unassigned",
            )

            with st.form(f"enq_update_form_{detail.enquiry_id}"):
                u1, u2 = st.columns(2)
                with u1:
                    new_status = st.selectbox(
                        "Workflow Status",
                        options=[s.value for s in EnquiryStatus],
                        index=[s.value for s in EnquiryStatus].index(detail.status)
                        if detail.status in [s.value for s in EnquiryStatus]
                        else 0,
                    )
                with u2:
                    new_priority = st.selectbox(
                        "Priority",
                        options=[p.value for p in EnquiryPriority],
                        index=[p.value for p in EnquiryPriority].index(detail.priority)
                        if detail.priority in [p.value for p in EnquiryPriority]
                        else 1,
                    )
                chosen_assignee_label = st.selectbox(
                    "Assign To Team Member",
                    options=list(assignee_options.keys()),
                    index=list(assignee_options.keys()).index(current_assignee_label),
                )
                internal_note = st.text_area(
                    "Add Internal Staff Note (Never Visible to Customer)",
                    placeholder="Internal triage context, escalation owner, next steps...",
                    max_chars=2000,
                )
                save_btn = st.form_submit_button("Save Triage Update", type="primary", use_container_width=True)

            if save_btn:
                chosen_uid = assignee_options[chosen_assignee_label]
                res = update_enquiry_admin(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    actor_name=session.full_name,
                    organization_id=session.organization_id,
                    enquiry_id=detail.enquiry_id or selected_id,
                    status=new_status,
                    priority=new_priority,
                    assigned_to=chosen_uid,
                    assigned_to_name=chosen_assignee_label if chosen_uid else None,
                    clear_assignee=chosen_uid is None,
                    new_internal_note=internal_note,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

            st.subheader(f"Internal Notes ({len(detail.internal_notes)})")
            if not detail.internal_notes:
                st.caption("No internal notes recorded yet.")
            else:
                for note in reversed(detail.internal_notes):
                    st.markdown(
                        f"- **{html.escape(str(note.get('author_name', 'Staff')))}** "
                        f"(`{html.escape(str(note.get('created_at', ''))[:19])}`): "
                        f"{html.escape(str(note.get('note', '')))}",
                    )

    if has_permission(session.role, "audit_logs:read"):
        with st.expander("Recent Enquiry Audit Logs"):
            logs = [
                lg
                for lg in list_recent_audit_logs(
                    actor_role=session.role,
                    organization_id=session.organization_id,
                    limit=30,
                )
                if lg.resource_type == "enquiry"
            ]
            if not logs:
                st.caption("No enquiry triage audit events yet.")
            else:
                for lg in logs[:10]:
                    st.caption(
                        f"{lg.created_at.strftime('%Y-%m-%d %H:%M UTC')} — `{lg.action}` on `{lg.resource_id}`: {lg.details}"
                    )

    render_footer()
