"""Customer Experience Inbox (`app_pages/inbox.py`): triage, AI draft + edit/send, handoff, & webhook docs."""

from __future__ import annotations

import html

import streamlit as st

from backend.auth_service import get_active_session
from backend.channels import get_channel_adapters
from backend.conversation_service import (
    assign_conversation,
    create_conversation,
    get_conversation_detail,
    list_assignable_agents,
    list_conversations,
    reopen_conversation,
    resolve_conversation,
    send_conversation_message,
    takeover_conversation,
    update_conversation_priority,
)
from backend.customer_service import create_customer, list_customers
from components.ui import (
    empty_state,
    error_state,
    loading_state,
    page_header,
    render_footer,
    status_badge,
)
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from config.settings import load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import ConversationRepository, coerce_object_id
from models.conversation import ConversationStatus, MessageSender, PriorityLevel
from services.ai_service import AIService

_TEAM_OPTIONS: tuple[str, ...] = ("Support", "Sales", "Technical Support", "Onboarding", "Billing")
_STATUS_BADGE: dict[ConversationStatus, str] = {
    ConversationStatus.OPEN: "active",
    ConversationStatus.PENDING: "pending",
    ConversationStatus.ESCALATED: "error",
    ConversationStatus.RESOLVED: "resolved",
    ConversationStatus.CLOSED: "idle",
}


def render_inbox_page() -> None:
    """Render the unified CX Inbox with search/filters, AI drafts, human handoff, and ingestion."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access the Customer Experience Inbox.")
        return

    cfg = load_settings(require_secrets=False)
    ai_svc = AIService(settings=cfg)
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_reply = has_permission(session.role, "conversations:reply")

    page_header(
        title="Customer Experience Inbox",
        subtitle="Manage multi-team conversations, review AI reply suggestions, perform human handoff, and ingest webhooks.",
        eyebrow="CX Inbox",
        badge_html=status_badge(role_label, variant="active"),
    )

    with st.expander("Webhook Ingestion API & Channel Status (Read-Only)", expanded=False):
        adapters = get_channel_adapters()
        ch_cols = st.columns(len(adapters))
        for idx, ad in enumerate(adapters):
            with ch_cols[idx]:
                st.markdown(
                    f"**{ad.display_name}**: "
                    + status_badge(ad.status(), variant="idle", show_dot=False),
                    unsafe_allow_html=True,
                )
        st.caption(
            "External messaging channels are not connected. Use the FastAPI webhook endpoint below "
            "or the manual New Conversation form to ingest threads."
        )
        st.code(
            f"POST /api/webhooks/conversations/{session.organization_id}\n"
            "Header: X-AgentFlow-Webhook-Secret: <AGENTFLOW_WEBHOOK_SECRET>\n"
            'Body: {"customer_name":"Jane Doe","customer_email":"jane@company.com",'
            '"subject":"Webhook Ticket","message":"Need help with API key","team":"Support","priority":"high"}',
            language="json",
        )

    try:
        with loading_state("Loading workspace inbox..."):
            customers_page = list_customers(
                actor_role=session.role,
                organization_id=session.organization_id,
                include_demo=True,
                page=1,
                page_size=50,
            )
            team_users = list_assignable_agents(
                actor_role=session.role,
                organization_id=session.organization_id,
            )
    except DatabaseConnectionError as exc:
        error_state("Unable to connect to database for inbox.", str(exc))
        render_footer()
        return

    if can_reply:
        with st.expander("New Conversation (Manual Creation)", expanded=False):
            cust_map = {f"{c.full_name} ({c.email or 'no email'})": str(c.id) for c in customers_page.items}
            cust_choices = ["+ Create New Customer Inline", *cust_map.keys()]
            with st.form("inbox_new_conv_form"):
                sel_cust = st.selectbox("Customer *", options=cust_choices)
                ic1, ic2 = st.columns(2)
                with ic1:
                    inline_name = st.text_input("New Customer Name (if creating inline)")
                with ic2:
                    inline_email = st.text_input("New Customer Email (if creating inline)")
                ic3, ic4, ic5 = st.columns(3)
                with ic3:
                    new_subj = st.text_input("Subject *", max_chars=240)
                with ic4:
                    new_team = st.selectbox("Team", options=list(_TEAM_OPTIONS))
                with ic5:
                    new_prio = st.selectbox("Priority", options=[p.value for p in PriorityLevel], index=1)
                new_msg = st.text_area("Initial Customer Message *", height=90, max_chars=5000)
                create_btn = st.form_submit_button("Create Conversation", type="primary", use_container_width=True)

            if create_btn:
                target_cust_id = cust_map.get(sel_cust)
                if target_cust_id is None:
                    c_res = create_customer(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        full_name=inline_name,
                        email=inline_email,
                    )
                    if not c_res.ok or c_res.customer is None:
                        st.error(c_res.message)
                        target_cust_id = None
                    else:
                        target_cust_id = str(c_res.customer.id)

                if target_cust_id:
                    conv_res = create_conversation(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        customer_id=target_cust_id,
                        subject=new_subj,
                        initial_message=new_msg,
                        channel="manual",
                        team=new_team,
                        priority=new_prio,
                    )
                    if conv_res.ok and conv_res.conversation is not None:
                        st.session_state["inbox_selected_conv_id"] = str(conv_res.conversation.id)
                        st.success(conv_res.message)
                        st.rerun()
                    else:
                        st.error(conv_res.message)

    # Search & filter bar
    f1, f2, f3, f4, f5 = st.columns([1.6, 0.9, 0.9, 0.9, 1.1])
    with f1:
        search = st.text_input("Search", placeholder="Subject, summary, channel...", key="inbox_search")
    with f2:
        status_flt = st.selectbox("Status", options=["all", *(s.value for s in ConversationStatus)], key="inbox_flt_status")
    with f3:
        prio_flt = st.selectbox("Priority", options=["all", *(p.value for p in PriorityLevel)], key="inbox_flt_prio")
    with f4:
        team_flt = st.selectbox("Team", options=["all", *_TEAM_OPTIONS], key="inbox_flt_team")
    with f5:
        assignee_choices: dict[str, str | None] = {"all": None}
        for u in team_users:
            if u.id is not None:
                assignee_choices[u.full_name] = str(u.id)
        assignee_flt_lbl = st.selectbox("Assignee", options=list(assignee_choices.keys()), key="inbox_flt_assignee")

    page_num = int(st.session_state.get("inbox_page_num", 1))
    conv_page = list_conversations(
        actor_role=session.role,
        organization_id=session.organization_id,
        status=status_flt,
        priority=prio_flt,
        team=team_flt,
        assigned_user_id=assignee_choices[assignee_flt_lbl],
        search=search,
        include_demo=cfg.demo_mode or True,
        page=page_num,
        page_size=12,
    )

    if not conv_page.items:
        empty_state(
            "No conversations match your filters",
            "Create a new conversation above or adjust your search/filter selections.",
        )
        render_footer()
        return

    col_list, col_thread = st.columns([1.15, 1.85], gap="large")
    with col_list:
        st.subheader(f"Conversations ({conv_page.total})")
        for conv in conv_page.items:
            cid = str(conv.id)
            st_b = status_badge(conv.status.value, variant=_STATUS_BADGE.get(conv.status, "neutral"))
            pr_b = status_badge(conv.priority.value, variant=conv.priority.value, show_dot=False)
            handoff_b = status_badge("Human Takeover", variant="pending", show_dot=False) if conv.human_takeover else ""
            with st.container(border=True):
                st.markdown(
                    f"**{html.escape(conv.subject)}**<br/>{st_b} {pr_b} {handoff_b}",
                    unsafe_allow_html=True,
                )
                st.caption(f"Team: {conv.team} • Channel: {conv.channel}")
                if st.button("Open Thread", key=f"inbox_open_{cid}", use_container_width=True):
                    st.session_state["inbox_selected_conv_id"] = cid

        pg1, pg2 = st.columns(2)
        with pg1:
            if conv_page.has_prev and st.button("Prev", key="inbox_prev", use_container_width=True):
                st.session_state["inbox_page_num"] = max(1, page_num - 1)
                st.rerun()
        with pg2:
            if conv_page.has_next and st.button("Next", key="inbox_next", use_container_width=True):
                st.session_state["inbox_page_num"] = page_num + 1
                st.rerun()

    with col_thread:
        selected_id = str(st.session_state.get("inbox_selected_conv_id") or conv_page.items[0].id)
        bundle = get_conversation_detail(
            actor_role=session.role,
            organization_id=session.organization_id,
            conversation_id=selected_id,
        )
        if bundle is None:
            empty_state("Select a conversation", "Choose a thread on the left to inspect history and reply.")
            render_footer()
            return

        conv = bundle.conversation
        cust = bundle.customer
        cid = str(conv.id)

        # Customer profile & triage controls
        if cust:
            st.markdown(
                f"""
                <div class="af-card" style="margin-bottom:0.75rem;">
                  <strong>Customer: {html.escape(cust.full_name)}</strong>
                  <span class="af-muted"> &bull; {html.escape(cust.email or 'No email')} &bull; {html.escape(cust.company or 'No company')}</span><br/>
                  <span class="af-muted" style="font-size:0.84rem;">
                    Status: {html.escape(cust.status.value)} | Tags: {html.escape(', '.join(cust.tags) or 'none')} |
                    Team: {html.escape(conv.team)}
                  </span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        if conv.human_takeover:
            st.warning("HUMAN HANDOFF ACTIVE — AI suggestions and automated replies are paused on this thread.")

        if can_reply:
            ctrl1, ctrl2, ctrl3, ctrl4 = st.columns(4)
            with ctrl1:
                new_p = st.selectbox(
                    "Priority",
                    options=[p.value for p in PriorityLevel],
                    index=[p.value for p in PriorityLevel].index(conv.priority.value),
                    key=f"inbox_p_{cid}",
                )
                if st.button("Set Priority", key=f"inbox_set_p_{cid}", use_container_width=True):
                    update_conversation_priority(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        conversation_id=cid,
                        priority=new_p,
                    )
                    st.rerun()
            with ctrl2:
                u_opts: dict[str, str] = {f"{u.full_name}": str(u.id) for u in team_users if u.id is not None}
                if u_opts:
                    chosen_u = st.selectbox("Assignee", options=list(u_opts.keys()), key=f"inbox_u_{cid}")
                    if st.button("Assign", key=f"inbox_assign_{cid}", use_container_width=True):
                        assign_conversation(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            conversation_id=cid,
                            assigned_user_id=u_opts[chosen_u],
                        )
                        st.rerun()
            with ctrl3:
                if conv.status in {ConversationStatus.RESOLVED, ConversationStatus.CLOSED}:
                    if st.button("Reopen", key=f"inbox_reopen_{cid}", use_container_width=True):
                        reopen_conversation(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            conversation_id=cid,
                        )
                        st.rerun()
                else:
                    if st.button("Resolve", key=f"inbox_resolve_{cid}", use_container_width=True):
                        resolve_conversation(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            conversation_id=cid,
                        )
                        st.rerun()
            with ctrl4:
                if not conv.human_takeover:
                    if st.button("Hand Off to Human", key=f"inbox_handoff_{cid}", use_container_width=True):
                        res = takeover_conversation(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            actor_name=session.full_name,
                            organization_id=session.organization_id,
                            conversation_id=cid,
                        )
                        if res.ok:
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.error(res.message)

        st.subheader("Conversation History")
        for msg in bundle.messages:
            ts = msg.created_at.strftime("%Y-%m-%d %H:%M UTC")
            with st.container(border=True):
                st.caption(f"{msg.sender_name or msg.sender_type.value} ({msg.sender_type.value}) • {ts} • via {msg.channel}")
                st.write(msg.content)

        # AI Reply Suggestion + Human Edit & Send
        if can_reply:
            st.subheader("Reply & AI Suggestion")
            draft_key = f"inbox_draft_text_{cid}"
            if draft_key not in st.session_state:
                st.session_state[draft_key] = conv.ai_suggestion or ""

            if not conv.human_takeover:
                if st.button("Generate AI Reply Suggestion", key=f"inbox_gen_ai_{cid}"):
                    history_txt = "\n".join(
                        f"{m.sender_type.value}: {m.content}" for m in bundle.messages[-8:]
                    )
                    prompt = (
                        f"Subject: {conv.subject}\n"
                        f"Customer: {cust.full_name if cust else 'Customer'}\n"
                        f"History:\n{history_txt}\n\n"
                        "Draft a concise, helpful reply."
                    )
                    with loading_state("Generating AI reply suggestion..."):
                        ai_res = ai_svc.generate_response(
                            user_prompt=prompt,
                            prompt_key="inbox_reply_draft",
                            organization_id=session.organization_id,
                            actor_id=session.user_id,
                            resource_id=cid,
                        )
                    if ai_res.ok:
                        st.session_state[draft_key] = ai_res.content
                        ConversationRepository(get_database()[col.CONVERSATIONS]).update_by_id(
                            coerce_object_id(session.organization_id, "organization_id"),
                            coerce_object_id(cid, "conversation_id"),
                            {"ai_suggestion": ai_res.content},
                        )
                        st.rerun()
                    else:
                        st.warning(ai_res.error or "AI not configured.")
            else:
                st.caption("AI reply drafting disabled because Human Takeover is active.")

            edited_reply = st.text_area(
                "Edit Reply Before Sending",
                key=draft_key,
                height=110,
                max_chars=10000,
            )
            if st.button("Send Human Reply", type="primary", key=f"inbox_send_{cid}"):
                send_res = send_conversation_message(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    actor_name=session.full_name,
                    organization_id=session.organization_id,
                    conversation_id=cid,
                    sender_type=MessageSender.HUMAN,
                    content=edited_reply,
                    channel="inbox",
                )
                if send_res.ok:
                    st.session_state[draft_key] = ""
                    st.success("Reply delivered and saved.")
                    st.rerun()
                else:
                    st.error(send_res.message)

    render_footer()
