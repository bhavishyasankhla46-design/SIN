"""Conversations & Unified Inbox page with built-in messaging simulator."""

from __future__ import annotations

import html

import streamlit as st

from ai.coordinator import analyze_conversation_with_ai
from ai.llm_provider import get_llm_provider
from ai.orchestrator import approve_or_reject_pipeline_run, run_standard_cx_pipeline
from backend.auth_service import get_active_session
from backend.workflow_service import evaluate_and_trigger_message_workflows
from backend.conversation_service import (
    assign_conversation,
    create_conversation,
    get_conversation_detail,
    list_assignable_agents,
    list_conversations,
    reopen_conversation,
    resolve_conversation,
    send_conversation_message,
    set_conversation_status,
    takeover_conversation,
    update_conversation_priority,
)
from backend.customer_service import list_customers
from config.permissions import ROLE_DISPLAY_NAMES
from models.conversation import ConversationStatus, MessageSender, PriorityLevel
from utils.helpers import navigate_to, render_footer, section_header, status_badge

_CONV_STATUS_BADGE: dict[ConversationStatus, str] = {
    ConversationStatus.OPEN: "active",
    ConversationStatus.PENDING: "pending",
    ConversationStatus.ESCALATED: "error",
    ConversationStatus.RESOLVED: "resolved",
    ConversationStatus.CLOSED: "idle",
}


def _format_ms(ms: float | int | None) -> str:
    if ms is None:
        return "No reply yet"
    if ms >= 1000:
        return f"{ms / 1000:.2f} s ({int(ms)} ms)"
    return f"{int(ms)} ms"


def render_conversations_page() -> None:
    """Render the organization-scoped Unified Inbox & Messaging Simulator."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Conversations.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    section_header(
        title="Conversations & Unified Inbox",
        subtitle="Triage customer threads, assign agents, perform human takeover, and simulate messaging.",
        eyebrow="Unified Inbox",
        badge_html=status_badge(role_label, variant="active"),
    )

    with st.spinner("Loading customers and team agents..."):
        customers_page = list_customers(
            actor_role=session.role,
            organization_id=session.organization_id,
            include_demo=True,
            page=1,
            page_size=100,
        )
        assignable_users = list_assignable_agents(
            actor_role=session.role,
            organization_id=session.organization_id,
        )

    # New Conversation Simulator Starter
    with st.expander("+ Start New Conversation", expanded=False):
        if not customers_page.items:
            st.info("Create at least one customer profile first before starting a conversation.")
            if st.button("Go to Customers", key="conv_empty_to_cust"):
                navigate_to("customers")
        else:
            customer_options = {str(c.id): f"{c.full_name} ({c.email or c.company or 'No email'})" for c in customers_page.items}
            agent_options: dict[str, str] = {"": "Unassigned"}
            agent_options.update({str(u.id): f"{u.full_name} ({u.role.value})" for u in assignable_users})

            with st.form("af_new_conversation_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    selected_cust = st.selectbox(
                        "Customer *",
                        options=list(customer_options.keys()),
                        format_func=lambda cid: customer_options[cid],
                    )
                    subject = st.text_input("Subject *", placeholder="Order delivery update", max_chars=240)
                    channel = st.selectbox("Channel", options=["web", "email", "whatsapp", "simulator"])
                with c2:
                    priority = st.selectbox(
                        "Priority",
                        options=list(PriorityLevel),
                        index=1,
                        format_func=lambda p: p.value.upper(),
                    )
                    assignee = st.selectbox(
                        "Assign Support Agent",
                        options=list(agent_options.keys()),
                        format_func=lambda uid: agent_options[uid],
                    )
                initial_msg = st.text_area(
                    "Initial Customer Message *",
                    placeholder="Hi team, I need help checking my workspace setup...",
                    max_chars=5000,
                )
                create_btn = st.form_submit_button("Start Conversation", type="primary", use_container_width=True)

            if create_btn:
                res = create_conversation(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    customer_id=selected_cust,
                    subject=subject,
                    initial_message=initial_msg,
                    channel=channel,
                    priority=priority,
                    assigned_user_id=assignee or None,
                )
                if res.ok and res.conversation is not None:
                    st.session_state["selected_conversation_id"] = str(res.conversation.id)
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

    # Inbox filters
    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    with f1:
        search_query = st.text_input("Search conversations", placeholder="Subject, summary, channel...", key="conv_search")
    with f2:
        status_filter = st.selectbox(
            "Status",
            options=["all", ConversationStatus.OPEN.value, ConversationStatus.PENDING.value, ConversationStatus.RESOLVED.value],
            format_func=lambda s: "All Statuses" if s == "all" else s.upper(),
            key="conv_status_filter",
        )
    with f3:
        priority_filter = st.selectbox(
            "Priority",
            options=["all", *[p.value for p in PriorityLevel]],
            format_func=lambda p: "All Priorities" if p == "all" else p.upper(),
            key="conv_priority_filter",
        )
    with f4:
        include_demo = st.toggle("Include demo", value=True, key="conv_include_demo")

    if "conv_page" not in st.session_state:
        st.session_state["conv_page"] = 1

    with st.spinner("Loading inbox threads..."):
        inbox_page = list_conversations(
            actor_role=session.role,
            organization_id=session.organization_id,
            status=status_filter,
            priority=priority_filter,
            search=search_query,
            include_demo=include_demo,
            page=int(st.session_state["conv_page"]),
            page_size=10,
        )

    if inbox_page.total == 0:
        st.markdown(
            """
            <div class="af-card" style="text-align:center;padding:2rem;">
              <p class="af-card-title">Inbox Empty</p>
              <p class="af-card-body">
                No conversations match your filters yet. Use <strong>+ Start New Conversation</strong> above
                to simulate a customer thread.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_footer()
        return

    col_inbox, col_thread = st.columns([1.15, 1.75], gap="large")

    with col_inbox:
        st.caption(f"Inbox ({inbox_page.total} thread(s) • Page {inbox_page.page}/{inbox_page.total_pages})")
        for conv in inbox_page.items:
            cid = str(conv.id)
            s_badge = status_badge(conv.status.value, variant=_CONV_STATUS_BADGE.get(conv.status, "neutral"))
            p_badge = status_badge(conv.priority.value, variant=conv.priority.value, show_dot=False)
            takeover_pill = status_badge("Human Takeover", variant="pending", show_dot=False) if conv.human_takeover else ""
            demo_pill = status_badge("DEMO", variant="demo", show_dot=False) if conv.is_demo else ""

            st.markdown(
                f"""
                <div class="af-card" style="padding:0.85rem 1rem;margin-bottom:0.4rem;">
                  <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.35rem;">
                    <strong>{html.escape(conv.subject)}</strong>
                    <div style="display:flex;flex-wrap:wrap;gap:0.25rem;">{s_badge}{p_badge}{takeover_pill}{demo_pill}</div>
                  </div>
                  <div class="af-muted" style="font-size:0.8rem;margin-top:0.25rem;">
                    Channel: {html.escape(conv.channel)} &bull; Sentiment: {html.escape(conv.sentiment or 'not analyzed')}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Open Thread", key=f"open_conv_{cid}", use_container_width=True):
                st.session_state["selected_conversation_id"] = cid
                st.rerun()

        p_prev, p_next = st.columns(2)
        with p_prev:
            if st.button("Previous", disabled=not inbox_page.has_prev, use_container_width=True, key="conv_prev"):
                st.session_state["conv_page"] = max(1, int(st.session_state["conv_page"]) - 1)
                st.rerun()
        with p_next:
            if st.button("Next", disabled=not inbox_page.has_next, use_container_width=True, key="conv_next"):
                st.session_state["conv_page"] = int(st.session_state["conv_page"]) + 1
                st.rerun()

    with col_thread:
        selected_cid = st.session_state.get("selected_conversation_id")
        if not selected_cid and inbox_page.items:
            selected_cid = str(inbox_page.items[0].id)
            st.session_state["selected_conversation_id"] = selected_cid

        if not selected_cid:
            render_footer()
            return

        detail = get_conversation_detail(
            actor_role=session.role,
            organization_id=session.organization_id,
            conversation_id=selected_cid,
        )
        if detail is None:
            st.warning("Selected conversation was not found in your organization.")
            st.session_state.pop("selected_conversation_id", None)
            render_footer()
            return

        conv = detail.conversation
        cust = detail.customer
        s_badge = status_badge(conv.status.value, variant=_CONV_STATUS_BADGE.get(conv.status, "neutral"))
        p_badge = status_badge(conv.priority.value, variant=conv.priority.value, show_dot=False)
        sentiment_text = conv.sentiment or "not analyzed"
        ai_suggestion_text = conv.ai_suggestion or "not analyzed"

        # Thread header & Customer panel
        st.markdown(
            f"""
            <div class="af-card" style="margin-bottom:0.85rem;">
              <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;">
                <h3 style="margin:0;">{html.escape(conv.subject)}</h3>
                <div style="display:flex;flex-wrap:wrap;gap:0.35rem;">
                  {s_badge}{p_badge}
                  {status_badge("Human Takeover", variant="pending", show_dot=False) if conv.human_takeover else ""}
                </div>
              </div>
              <div class="af-muted" style="font-size:0.84rem;margin-top:0.4rem;">
                Assigned Agent: <strong>{html.escape(detail.assigned_user.full_name if detail.assigned_user else 'Unassigned')}</strong>
                &bull; Avg Response Time: <strong>{html.escape(_format_ms(detail.avg_response_time_ms))}</strong>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Customer Panel + Sentiment & AI Suggestion Slots
        panel_left, panel_right = st.columns(2, gap="medium")
        with panel_left:
            cust_name = cust.full_name if cust else "Unknown Customer"
            cust_email = cust.email if cust and cust.email else "—"
            cust_company = cust.company if cust and cust.company else "—"
            st.markdown(
                f"""
                <div class="af-card" style="height:100%;">
                  <p class="af-card-title">Customer Panel</p>
                  <p class="af-card-body">
                    <strong>{html.escape(cust_name)}</strong><br/>
                    Email: {html.escape(cust_email)}<br/>
                    Company: {html.escape(cust_company)}<br/>
                    Channel: {html.escape(conv.channel)}
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with panel_right:
            sentiment_variant = {
                "positive": "active",
                "neutral": "idle",
                "negative": "high",
                "frustrated": "critical",
            }.get((conv.sentiment or "").lower(), "idle")
            st.markdown(
                f"""
                <div class="af-card">
                  <p class="af-card-title">AI Insights</p>
                  <p class="af-card-body">
                    <strong>Sentiment:</strong> {status_badge(sentiment_text, variant=sentiment_variant, show_dot=False)}<br/><br/>
                    <strong>AI Suggestion:</strong> <span class="af-muted">{html.escape(ai_suggestion_text)}</span>
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            ai_ready = get_llm_provider().is_configured()
            if st.button(
                "Analyze Sentiment & Suggest Reply" if ai_ready else "Analyze Sentiment & Suggest Reply (OpenAI Not Configured)",
                key=f"ai_analyze_conv_{selected_cid}",
                use_container_width=True,
            ):
                with st.spinner("Running Sentiment & Customer Support agents..."):
                    ai_res = analyze_conversation_with_ai(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        conversation_id=selected_cid,
                    )
                if ai_res.ok:
                    st.success(f"Sentiment: {ai_res.sentiment} (Urgency: {ai_res.urgency})")
                    st.rerun()
                else:
                    st.warning(ai_res.error or "AI analysis unavailable.")

            if conv.ai_suggestion and conv.ai_suggestion != "not analyzed":
                if st.button("Send Suggested Reply as AI Agent", key=f"send_ai_reply_{selected_cid}", type="primary", use_container_width=True):
                    send_res = send_conversation_message(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        actor_name="Customer Support Agent",
                        organization_id=session.organization_id,
                        conversation_id=selected_cid,
                        sender_type=MessageSender.AGENT,
                        content=conv.ai_suggestion,
                        channel="simulator",
                    )
                    if send_res.ok:
                        st.success("Suggested reply sent.")
                        st.rerun()
                    else:
                        st.error(send_res.message)

            if st.button(
                "Run Orchestration Pipeline",
                key=f"run_orch_pipe_{selected_cid}",
                use_container_width=True,
            ):
                with st.spinner("Running standard multi-agent CX pipeline..."):
                    pipe_res = run_standard_cx_pipeline(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        actor_name=session.full_name,
                        organization_id=session.organization_id,
                        conversation_id=selected_cid,
                        require_approval=True,
                    )
                if pipe_res.run and pipe_res.run.id:
                    st.session_state["selected_orchestration_run_id"] = str(pipe_res.run.id)
                    st.session_state[f"inbox_last_run_{selected_cid}"] = str(pipe_res.run.id)
                if pipe_res.ok:
                    st.success(pipe_res.message)
                    st.rerun()
                else:
                    st.error(pipe_res.message)

            last_run_id = st.session_state.get(f"inbox_last_run_{selected_cid}")
            if last_run_id:
                c_orch1, c_orch2 = st.columns(2)
                with c_orch1:
                    if st.button("View in Orchestration", key=f"goto_orch_{selected_cid}", use_container_width=True):
                        st.session_state["selected_orchestration_run_id"] = last_run_id
                        navigate_to("agent_orchestration")
                with c_orch2:
                    if st.button("Approve & Deliver Run", key=f"inbox_approve_{selected_cid}", type="primary", use_container_width=True):
                        res = approve_or_reject_pipeline_run(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            actor_name=session.full_name,
                            organization_id=session.organization_id,
                            run_id=last_run_id,
                            approve=True,
                        )
                        if res.ok:
                            st.session_state.pop(f"inbox_last_run_{selected_cid}", None)
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.warning(res.message)

        # Assignment, Priority, Status & Human Takeover Controls
        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
        ctrl1, ctrl2, ctrl3 = st.columns([1.4, 1.1, 1.4])
        with ctrl1:
            agent_map = {"": "Unassigned", **{str(u.id): u.full_name for u in assignable_users}}
            agent_keys = list(agent_map.keys())
            current_assignee = str(conv.assigned_user_id) if conv.assigned_user_id else ""
            a_idx = agent_keys.index(current_assignee) if current_assignee in agent_keys else 0
            chosen_agent = st.selectbox(
                "Assign Support Agent",
                options=agent_keys,
                index=a_idx,
                format_func=lambda k: agent_map[k],
                key=f"assign_sel_{selected_cid}",
            )
            if st.button("Assign", key=f"assign_btn_{selected_cid}", use_container_width=True):
                res = assign_conversation(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    conversation_id=selected_cid,
                    assigned_user_id=chosen_agent or None,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

        with ctrl2:
            prio_opts = list(PriorityLevel)
            p_idx = prio_opts.index(conv.priority) if conv.priority in prio_opts else 1
            chosen_prio = st.selectbox(
                "Priority",
                options=prio_opts,
                index=p_idx,
                format_func=lambda p: p.value.upper(),
                key=f"prio_sel_{selected_cid}",
            )
            if st.button("Update Priority", key=f"prio_btn_{selected_cid}", use_container_width=True):
                res = update_conversation_priority(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    conversation_id=selected_cid,
                    priority=chosen_prio,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

        with ctrl3:
            st.write("Lifecycle & Takeover")
            b_row1, b_row2 = st.columns(2)
            with b_row1:
                if conv.status in {ConversationStatus.RESOLVED, ConversationStatus.CLOSED}:
                    if st.button("Reopen", key=f"reopen_{selected_cid}", use_container_width=True):
                        res = reopen_conversation(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            conversation_id=selected_cid,
                        )
                        if res.ok:
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.error(res.message)
                else:
                    if st.button("Resolve", type="primary", key=f"resolve_{selected_cid}", use_container_width=True):
                        res = resolve_conversation(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            conversation_id=selected_cid,
                        )
                        if res.ok:
                            st.success(res.message)
                            st.rerun()
                        else:
                            st.error(res.message)
            with b_row2:
                if st.button(
                    "Mark Pending",
                    disabled=(conv.status == ConversationStatus.PENDING),
                    key=f"pending_{selected_cid}",
                    use_container_width=True,
                ):
                    res = set_conversation_status(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        conversation_id=selected_cid,
                        new_status=ConversationStatus.PENDING,
                    )
                    if res.ok:
                        st.success(res.message)
                        st.rerun()
                    else:
                        st.error(res.message)

            if st.button(
                "Human Takeover" if not conv.human_takeover else "Human Takeover Active",
                disabled=conv.human_takeover,
                key=f"takeover_{selected_cid}",
                use_container_width=True,
            ):
                res = takeover_conversation(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    actor_name=session.full_name,
                    organization_id=session.organization_id,
                    conversation_id=selected_cid,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

        # Message History
        st.divider()
        st.subheader(f"Message History ({len(detail.messages)})")
        for msg in detail.messages:
            ts = msg.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
            rt_note = f" &bull; Response time: {msg.response_time_ms} ms" if msg.response_time_ms is not None else ""
            sender_label = msg.sender_name or msg.sender_type.value.title()
            notice_cls = {
                MessageSender.CUSTOMER: "af-notice--warning",
                MessageSender.HUMAN: "af-notice--info",
                MessageSender.AGENT: "af-notice--success",
                MessageSender.SYSTEM: "af-notice--info",
            }.get(msg.sender_type, "af-notice--info")
            role_pill = status_badge(
                msg.sender_type.value.upper(),
                variant="pending" if msg.sender_type == MessageSender.CUSTOMER else "active",
                show_dot=False,
            )
            st.markdown(
                f"""
                <div class="af-notice {notice_cls}">
                  <div class="af-notice-title" style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
                    <span>{html.escape(sender_label)} {role_pill}</span>
                    <span class="af-mono af-muted" style="font-size:0.76rem;">{ts}{rt_note}</span>
                  </div>
                  <div style="margin-top:0.35rem;color:#F8FAFC;">{html.escape(msg.content)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Built-in Messaging Simulator
        st.subheader("Internal Messaging Simulator")
        with st.form(f"af_simulator_form_{selected_cid}", clear_on_submit=True):
            sim_role = st.radio(
                "Send Message As",
                options=[MessageSender.CUSTOMER.value, MessageSender.HUMAN.value],
                format_func=lambda v: "Customer (Simulated Inbound)" if v == "customer" else "Support Agent (Reply)",
                horizontal=True,
            )
            sim_content = st.text_area(
                "Message Content *",
                placeholder="Type a simulated customer message or an agent reply...",
                height=100,
                max_chars=20000,
            )
            send_btn = st.form_submit_button("Send Message", type="primary", use_container_width=True)

        if send_btn:
            res = send_conversation_message(
                actor_role=session.role,
                actor_user_id=session.user_id,
                actor_name=session.full_name,
                organization_id=session.organization_id,
                conversation_id=selected_cid,
                sender_type=sim_role,
                content=sim_content,
                channel="simulator",
            )
            if res.ok:
                if sim_role == MessageSender.CUSTOMER.value:
                    wf_results = evaluate_and_trigger_message_workflows(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        actor_name=session.full_name,
                        organization_id=session.organization_id,
                        conversation_id=selected_cid,
                        message_content=sim_content,
                    )
                    for wfr in wf_results:
                        st.info(wfr.message)
                st.success(res.message)
                st.rerun()
            else:
                st.error(res.message)

    render_footer()
