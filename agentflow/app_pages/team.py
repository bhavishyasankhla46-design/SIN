"""Team Management page: members, invitations, role changes, deactivation, and audit logs."""

from __future__ import annotations

import html

import streamlit as st

from backend.auth_service import (
    change_member_role,
    create_invitation,
    get_active_session,
    list_invitations,
    list_recent_audit_logs,
    list_team_members,
    revoke_invitation,
    set_member_active,
)
from config.permissions import ASSIGNABLE_ORG_ROLES, ROLE_DISPLAY_NAMES, has_permission
from config.settings import load_settings
from models.organization import InvitationStatus
from models.user import UserRole
from services.team_service import get_team_activity_feed
from utils.helpers import render_footer, section_header, status_badge


def render_team_page() -> None:
    """Render organization-scoped Team Management, Invitations, and Audit Logs."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Team Management.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    section_header(
        title=f"Team Management — {session.organization_name}",
        subtitle="Manage members, role permissions, invitations, and security audit logs within your organization.",
        eyebrow="Access Control",
        badge_html=status_badge(role_label, variant="active"),
    )

    if not has_permission(session.role, "team:read"):
        st.warning(
            f"Your role ({role_label}) does not have `team:read` permission. "
            "Contact an Organization Admin or Manager if you need access."
        )
        render_footer()
        return

    settings = load_settings(require_secrets=False)
    can_invite = has_permission(session.role, "team:invite")
    can_change_role = has_permission(session.role, "team:change_role")
    can_deactivate = has_permission(session.role, "team:deactivate")
    can_view_audit = has_permission(session.role, "audit_logs:read")

    members = list_team_members(actor_role=session.role, organization_id=session.organization_id)
    invitations = list_invitations(actor_role=session.role, organization_id=session.organization_id)

    st.subheader(f"Organization Members ({len(members)})")
    for member in members:
        member_id = str(member.id)
        member_role_label = ROLE_DISPLAY_NAMES.get(member.role, member.role.value)
        state_badge = status_badge(
            "Active" if member.is_active else "Inactive",
            variant="active" if member.is_active else "error",
        )
        with st.container():
            col_info, col_role, col_status = st.columns([2.2, 1.5, 1.1])
            with col_info:
                st.markdown(
                    f"""
                    <div class="af-card" style="padding:0.85rem 1rem;">
                      <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;">
                        <strong>{html.escape(member.full_name)}</strong>
                        {state_badge}
                      </div>
                      <div class="af-muted" style="font-size:0.84rem;margin-top:0.2rem;">
                        {html.escape(member.email)} &bull; Role: <strong>{html.escape(member_role_label)}</strong>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with col_role:
                if can_change_role and member.role != UserRole.SUPER_ADMIN:
                    role_options = list(ASSIGNABLE_ORG_ROLES)
                    current_idx = role_options.index(member.role) if member.role in role_options else 2
                    selected_role = st.selectbox(
                        "Role",
                        options=role_options,
                        index=current_idx,
                        format_func=lambda r: ROLE_DISPLAY_NAMES.get(r, r.value),
                        key=f"role_select_{member_id}",
                        label_visibility="collapsed",
                    )
                    if st.button("Save Role", key=f"save_role_{member_id}", use_container_width=True):
                        res = change_member_role(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            target_user_id=member_id,
                            new_role=selected_role,
                        )
                        if res.ok:
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.error(res.message)
                else:
                    st.caption(f"Role: {member_role_label}")

            with col_status:
                if can_deactivate and member_id != session.user_id:
                    action_label = "Deactivate" if member.is_active else "Reactivate"
                    if st.button(action_label, key=f"toggle_active_{member_id}", use_container_width=True):
                        res = set_member_active(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            target_user_id=member_id,
                            is_active=not member.is_active,
                        )
                        if res.ok:
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.error(res.message)
                elif member_id == session.user_id:
                    st.caption("Current user")

    st.divider()
    col_invite, col_pending = st.columns([1.1, 1.3], gap="large")

    with col_invite:
        st.subheader("Invite Team Member")
        if can_invite:
            allowed_invite_roles = (
                list(ASSIGNABLE_ORG_ROLES)
                if session.role in {UserRole.ORG_ADMIN, UserRole.SUPER_ADMIN}
                else [UserRole.MANAGER, UserRole.SUPPORT_AGENT]
            )
            with st.form("af_invite_member_form", clear_on_submit=False):
                invite_email = st.text_input("Invitee Email *", placeholder="teammate@company.com")
                invite_role = st.selectbox(
                    "Assigned Role *",
                    options=allowed_invite_roles,
                    format_func=lambda r: ROLE_DISPLAY_NAMES.get(r, r.value),
                )
                send_invite = st.form_submit_button("Send Invitation", type="primary", use_container_width=True)

            if send_invite:
                inv_res = create_invitation(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    invitee_email=invite_email,
                    role=invite_role,
                    settings=settings,
                )
                if inv_res.ok:
                    st.success(inv_res.message)
                    if inv_res.dev_invite_token:
                        st.code(
                            f"Development Invite Token: {inv_res.dev_invite_token}\n"
                            f"Development Invite Link: {inv_res.dev_invite_link}",
                            language="text",
                        )
                else:
                    st.error(inv_res.message)
        else:
            st.info("You do not have permission to invite members.")

    with col_pending:
        st.subheader(f"Invitations ({len(invitations)})")
        if not invitations:
            st.caption("No invitations created for this organization yet.")
        else:
            for inv in invitations:
                inv_id = str(inv.id)
                variant = {
                    InvitationStatus.PENDING: "pending",
                    InvitationStatus.ACCEPTED: "active",
                    InvitationStatus.REVOKED: "error",
                    InvitationStatus.EXPIRED: "idle",
                }.get(inv.status, "neutral")
                c_left, c_right = st.columns([2.2, 1])
                with c_left:
                    st.markdown(
                        f"**{html.escape(inv.email)}** &mdash; {ROLE_DISPLAY_NAMES.get(inv.role, inv.role.value)} "
                        f"{status_badge(inv.status.value, variant=variant)}",
                        unsafe_allow_html=True,
                    )
                with c_right:
                    if can_invite and inv.status == InvitationStatus.PENDING:
                        if st.button("Revoke", key=f"revoke_inv_{inv_id}", use_container_width=True):
                            rev = revoke_invitation(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                organization_id=session.organization_id,
                                invitation_id=inv_id,
                            )
                            if rev.ok:
                                st.success(rev.message)
                                st.rerun()
                            else:
                                st.error(rev.message)

    st.divider()
    st.subheader("Team Activity Feed")
    activity_logs = (
        list_recent_audit_logs(
            actor_role=session.role,
            organization_id=session.organization_id,
            limit=20,
        )
        if can_view_audit
        else get_team_activity_feed(
            actor_role=session.role,
            organization_id=session.organization_id,
            limit=20,
        )
    )
    if not activity_logs:
        st.caption("No team activity events recorded yet.")
    else:
        rows_html = "".join(
            f"""
            <tr>
              <td class="af-mono">{html.escape(log.created_at.strftime('%Y-%m-%d %H:%M UTC'))}</td>
              <td><strong>{html.escape(log.action)}</strong></td>
              <td class="af-muted">{html.escape(log.resource_type)}</td>
              <td class="af-muted af-mono">{html.escape(str(log.details))}</td>
            </tr>
            """
            for log in activity_logs
        )
        st.markdown(
            f"""
            <div class="af-table-wrap">
              <table class="af-table">
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Action</th>
                    <th>Resource</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>{rows_html}</tbody>
              </table>
            </div>
            """,
            unsafe_allow_html=True,
        )

    render_footer()
