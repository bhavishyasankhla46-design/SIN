"""Customer Management page: CRUD, search, filters, tags, pagination, profile & timeline."""

from __future__ import annotations

import html

import streamlit as st

from backend.auth_service import get_active_session
from backend.customer_service import (
    create_customer,
    delete_customer,
    get_customer_profile,
    list_customer_tags,
    list_customers,
    update_customer,
)
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from models.customer import Customer, CustomerStatus
from utils.helpers import render_footer, section_header, status_badge

_STATUS_BADGE_MAP: dict[CustomerStatus, str] = {
    CustomerStatus.ACTIVE: "active",
    CustomerStatus.VIP: "medium",
    CustomerStatus.LEAD: "pending",
    CustomerStatus.INACTIVE: "idle",
}


def _render_customer_profile_panel(
    *,
    actor_role: str,
    organization_id: str,
    customer_id: str,
    can_manage: bool,
    actor_user_id: str,
) -> None:
    """Render contact details, edit form, delete confirmation, and activity timeline."""
    with st.spinner("Loading customer profile and activity timeline..."):
        bundle = get_customer_profile(
            actor_role=actor_role,
            organization_id=organization_id,
            customer_id=customer_id,
        )

    if bundle is None:
        st.warning("Selected customer was not found in your organization.")
        st.session_state.pop("selected_customer_id", None)
        return

    cust = bundle.customer
    badge = status_badge(cust.status.value, variant=_STATUS_BADGE_MAP.get(cust.status, "neutral"))
    demo_badge = status_badge("DEMO", variant="demo", show_dot=False) if cust.is_demo else ""

    st.markdown(
        f"""
        <div class="af-card" style="margin-bottom:1rem;">
          <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;">
            <h3 style="margin:0;">{html.escape(cust.full_name)}</h3>
            <div style="display:flex;gap:0.4rem;">{badge}{demo_badge}</div>
          </div>
          <p class="af-muted" style="margin:0.35rem 0 0.75rem 0;">
            {html.escape(cust.job_title or 'Customer')} {('at ' + html.escape(cust.company)) if cust.company else ''}
          </p>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:0.65rem;font-size:0.86rem;">
            <div><span class="af-muted">Email:</span><br/>{html.escape(cust.email or '—')}</div>
            <div><span class="af-muted">Phone:</span><br/>{html.escape(cust.phone or '—')}</div>
            <div><span class="af-muted">Location:</span><br/>{html.escape(cust.location or '—')}</div>
            <div><span class="af-muted">Tags:</span><br/>{html.escape(', '.join(cust.tags) if cust.tags else 'None')}</div>
          </div>
          {f'<p class="af-card-body" style="margin-top:0.75rem;"><strong>Notes:</strong> {html.escape(cust.notes)}</p>' if cust.notes else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_timeline, tab_edit, tab_delete = st.tabs(
        ["Activity Timeline", "Edit Customer", "Delete Customer"]
    )

    with tab_timeline:
        st.caption(f"Linked Conversations: {len(bundle.conversations)}")
        if bundle.conversations:
            for conv in bundle.conversations[:5]:
                st.markdown(
                    f"- **{html.escape(conv.subject)}** ({conv.status.value} • priority: {conv.priority.value})"
                )

        if not bundle.timeline:
            st.info("No audit timeline entries recorded for this customer yet.")
        else:
            for event in bundle.timeline:
                ts = event.created_at.strftime("%Y-%m-%d %H:%M UTC")
                st.markdown(
                    f"""
                    <div class="af-notice af-notice--info" style="margin:0.4rem 0;padding:0.65rem 0.9rem;">
                      <div class="af-notice-title">{html.escape(event.action)} &bull; <span class="af-mono af-muted">{ts}</span></div>
                      <div class="af-notice-body af-mono">{html.escape(str(event.details))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    with tab_edit:
        if not can_manage:
            st.info("Your role has read-only access to customer profiles.")
        else:
            with st.form(f"af_edit_customer_{customer_id}", clear_on_submit=False):
                c1, c2 = st.columns(2)
                with c1:
                    full_name = st.text_input("Full Name *", value=cust.full_name, max_chars=120)
                    email = st.text_input("Email", value=cust.email or "", max_chars=254)
                    phone = st.text_input("Phone", value=cust.phone or "", max_chars=40)
                    company = st.text_input("Company", value=cust.company or "", max_chars=120)
                with c2:
                    job_title = st.text_input("Job Title", value=cust.job_title or "", max_chars=120)
                    location = st.text_input("Location", value=cust.location or "", max_chars=120)
                    status_opts = list(CustomerStatus)
                    status_idx = status_opts.index(cust.status) if cust.status in status_opts else 0
                    status_val = st.selectbox(
                        "Status",
                        options=status_opts,
                        index=status_idx,
                        format_func=lambda s: s.value.upper(),
                    )
                    tags_str = st.text_input("Tags (comma-separated)", value=", ".join(cust.tags))
                notes = st.text_area("Notes", value=cust.notes, max_chars=2000)
                save_edit = st.form_submit_button("Save Changes", type="primary", use_container_width=True)

            if save_edit:
                res = update_customer(
                    actor_role=actor_role,
                    actor_user_id=actor_user_id,
                    organization_id=organization_id,
                    customer_id=customer_id,
                    full_name=full_name,
                    email=email,
                    phone=phone,
                    company=company,
                    job_title=job_title,
                    location=location,
                    status=status_val,
                    tags=tags_str,
                    notes=notes,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

    with tab_delete:
        if not can_manage:
            st.info("Your role does not have permission to delete customers.")
        else:
            st.warning(
                f"Deleting **{cust.full_name}** permanently removes this customer record from your organization."
            )
            confirm_key = f"confirm_delete_{customer_id}"
            confirmed = st.checkbox(
                f"I confirm I want to delete {cust.full_name}",
                key=confirm_key,
            )
            if st.button(
                "Delete Customer Permanently",
                type="primary",
                disabled=not confirmed,
                key=f"exec_delete_{customer_id}",
            ):
                res = delete_customer(
                    actor_role=actor_role,
                    actor_user_id=actor_user_id,
                    organization_id=organization_id,
                    customer_id=customer_id,
                )
                if res.ok:
                    st.session_state.pop("selected_customer_id", None)
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)


def render_customers_page() -> None:
    """Render the organization-scoped Customer Management page."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to manage customers.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_manage = has_permission(session.role, "customers:manage")

    section_header(
        title="Customer Management",
        subtitle=f"Search, filter, tag, and manage customer profiles inside {session.organization_name}.",
        eyebrow="CRM & Profiles",
        badge_html=status_badge(role_label, variant="active"),
    )

    if can_manage:
        with st.expander("+ Add New Customer", expanded=False):
            with st.form("af_create_customer_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    full_name = st.text_input("Full Name *", placeholder="Jordan Lee", max_chars=120)
                    email = st.text_input("Email", placeholder="jordan@example.com", max_chars=254)
                    phone = st.text_input("Phone", placeholder="+1 555-0100", max_chars=40)
                    company = st.text_input("Company", placeholder="Northstar Inc", max_chars=120)
                with c2:
                    job_title = st.text_input("Job Title", placeholder="VP Operations", max_chars=120)
                    location = st.text_input("Location", placeholder="Austin, TX", max_chars=120)
                    status_val = st.selectbox(
                        "Status",
                        options=list(CustomerStatus),
                        format_func=lambda s: s.value.upper(),
                    )
                    tags_str = st.text_input("Tags (comma-separated)", placeholder="enterprise, onboarding")
                notes = st.text_area("Notes", placeholder="Context or preferences...", max_chars=2000)
                create_submitted = st.form_submit_button("Create Customer", type="primary", use_container_width=True)

            if create_submitted:
                res = create_customer(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    full_name=full_name,
                    email=email,
                    phone=phone,
                    company=company,
                    job_title=job_title,
                    location=location,
                    status=status_val,
                    tags=tags_str,
                    notes=notes,
                )
                if res.ok and res.customer is not None:
                    st.session_state["selected_customer_id"] = str(res.customer.id)
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

    # Search, Status, Tag, Demo & Page Size controls
    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    with f1:
        search_query = st.text_input(
            "Search customers",
            placeholder="Name, email, company, or phone...",
            key="cust_search_input",
        )
    with f2:
        status_filter = st.selectbox(
            "Status",
            options=["all", *[s.value for s in CustomerStatus]],
            format_func=lambda v: "All Statuses" if v == "all" else v.upper(),
            key="cust_status_filter",
        )
    with f3:
        available_tags = list_customer_tags(
            actor_role=session.role,
            organization_id=session.organization_id,
            include_demo=True,
        )
        tag_filter = st.selectbox(
            "Tag",
            options=["all", *available_tags],
            format_func=lambda v: "All Tags" if v == "all" else f"#{v}",
            key="cust_tag_filter",
        )
    with f4:
        include_demo = st.toggle("Include demo", value=True, key="cust_include_demo")

    if "cust_page" not in st.session_state:
        st.session_state["cust_page"] = 1
    page_size = st.selectbox("Rows per page", options=[5, 10, 20], index=1, key="cust_page_size")

    with st.spinner("Loading customers..."):
        page_result = list_customers(
            actor_role=session.role,
            organization_id=session.organization_id,
            search=search_query,
            status=status_filter,
            tag=tag_filter,
            include_demo=include_demo,
            page=int(st.session_state["cust_page"]),
            page_size=int(page_size),
        )

    if page_result.total == 0:
        st.markdown(
            """
            <div class="af-card" style="text-align:center;padding:2rem;">
              <p class="af-card-title">No Customers Found</p>
              <p class="af-card-body">
                No customer profiles match your current search or filters. Use <strong>+ Add New Customer</strong>
                above or adjust your filters.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_footer()
        return

    col_list, col_detail = st.columns([1.25, 1.45], gap="large")

    with col_list:
        st.caption(
            f"Showing page {page_result.page} of {page_result.total_pages} ({page_result.total} total customer(s))"
        )
        for cust in page_result.items:
            cid = str(cust.id)
            badge = status_badge(cust.status.value, variant=_STATUS_BADGE_MAP.get(cust.status, "neutral"))
            demo_pill = status_badge("DEMO", variant="demo", show_dot=False) if cust.is_demo else ""
            tags_line = " ".join(f"`#{t}`" for t in cust.tags) if cust.tags else ""
            st.markdown(
                f"""
                <div class="af-card" style="padding:0.85rem 1rem;margin-bottom:0.45rem;">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;">
                    <strong>{html.escape(cust.full_name)}</strong>
                    <div style="display:flex;gap:0.35rem;">{badge}{demo_pill}</div>
                  </div>
                  <div class="af-muted" style="font-size:0.82rem;margin-top:0.2rem;">
                    {html.escape(cust.company or 'Independent')} &bull; {html.escape(cust.email or 'No email')}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            c_btn1, c_btn2 = st.columns([2, 1])
            with c_btn1:
                if tags_line:
                    st.caption(tags_line)
            with c_btn2:
                if st.button("Inspect / Edit", key=f"select_cust_{cid}", use_container_width=True):
                    st.session_state["selected_customer_id"] = cid
                    st.rerun()

        p_prev, p_info, p_next = st.columns([1, 1.4, 1])
        with p_prev:
            if st.button("Previous", disabled=not page_result.has_prev, use_container_width=True, key="cust_prev_btn"):
                st.session_state["cust_page"] = max(1, int(st.session_state["cust_page"]) - 1)
                st.rerun()
        with p_info:
            st.markdown(
                f"<div style='text-align:center;padding-top:0.45rem;' class='af-muted'>Page {page_result.page}/{page_result.total_pages}</div>",
                unsafe_allow_html=True,
            )
        with p_next:
            if st.button("Next", disabled=not page_result.has_next, use_container_width=True, key="cust_next_btn"):
                st.session_state["cust_page"] = int(st.session_state["cust_page"]) + 1
                st.rerun()

    with col_detail:
        selected_id = st.session_state.get("selected_customer_id")
        if not selected_id and page_result.items:
            selected_id = str(page_result.items[0].id)
            st.session_state["selected_customer_id"] = selected_id

        if selected_id:
            _render_customer_profile_panel(
                actor_role=session.role.value,
                organization_id=session.organization_id,
                customer_id=selected_id,
                can_manage=can_manage,
                actor_user_id=session.user_id,
            )

    render_footer()
