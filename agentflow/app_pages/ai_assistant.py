"""AI Assistant chat page powered by `AgentFlowCoordinator` and logged in `assistant_tasks`."""

from __future__ import annotations

import html

import streamlit as st

from ai.coordinator import AgentFlowCoordinator, decide_task_approval, list_assistant_tasks
from ai.llm_provider import get_llm_provider
from backend.auth_service import get_active_session
from config.permissions import ROLE_DISPLAY_NAMES
from utils.helpers import render_footer, section_header, status_badge


def render_ai_assistant_page() -> None:
    """Render the Central AgentFlow Assistant chat, TaskPlan trace, and approval queue."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to use the AI Assistant.")
        return

    provider = get_llm_provider()
    configured = provider.is_configured()
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)

    section_header(
        title="AgentFlow Central Assistant",
        subtitle="Coordinates the seven specialized read-only agents, produces structured TaskPlans, and enforces approval before consequential actions.",
        eyebrow="Central Coordinator",
        badge_html=status_badge(
            "OpenAI Ready" if configured else "Not Configured",
            variant="active" if configured else "missing",
        ),
    )

    if not configured:
        st.warning(
            "AI Assistant is currently **not configured** (`OPENAI_API_KEY` is missing in `.env` / `st.secrets`). "
            "No fake AI replies will be generated. Add a valid `OPENAI_API_KEY` to enable live orchestration."
        )

    history_key = f"af_assistant_chat_{session.organization_id}_{session.user_id}"
    if history_key not in st.session_state:
        st.session_state[history_key] = []

    col_chat, col_tasks = st.columns([1.5, 1.1], gap="large")

    with col_chat:
        st.subheader("Assistant Conversation")
        chat_history: list[dict[str, object]] = st.session_state[history_key]
        if not chat_history:
            st.markdown(
                """
                <div class="af-card">
                  <p class="af-card-title">Ready for Multi-Agent Requests</p>
                  <p class="af-card-body">
                    Ask a question spanning analytics, customer support, sentiment, knowledge base,
                    sales qualification, email drafting, or workflow automation. Consequential actions
                    automatically pause for your explicit approval.
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            for turn in chat_history:
                role = str(turn.get("role", "user"))
                with st.chat_message(role):
                    st.write(turn.get("content", ""))
                    meta = turn.get("meta")
                    if isinstance(meta, dict) and meta.get("agents"):
                        st.caption(
                            f"Agents: {', '.join(meta['agents'])} • "
                            f"Tokens: {meta.get('tokens', 0)} • "
                            f"Latency: {meta.get('latency_ms', 0)} ms"
                        )
                        if meta.get("outputs"):
                            with st.expander("View Agent Outputs & TaskPlan"):
                                st.json(meta["outputs"])

        with st.form("af_assistant_prompt_form", clear_on_submit=True):
            prompt = st.text_area(
                "Ask AgentFlow Assistant",
                placeholder="e.g., Summarize our workspace metrics and draft a follow-up workflow or support response...",
                height=95,
                max_chars=4000,
            )
            c_send, c_clear = st.columns([3, 1])
            with c_send:
                send_req = st.form_submit_button(
                    "Run Assistant",
                    type="primary",
                    use_container_width=True,
                    disabled=not configured,
                )
            with c_clear:
                clear_chat = st.form_submit_button("Clear Chat", use_container_width=True)

        if clear_chat:
            st.session_state[history_key] = []
            st.rerun()

        if send_req and prompt.strip():
            simple_history = [
                {"role": str(t["role"]), "content": str(t["content"])}
                for t in chat_history
            ]
            coordinator = AgentFlowCoordinator(llm_provider=provider)
            with st.spinner("Planning task and coordinating specialized agents..."):
                res = coordinator.handle_request(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    user_request=prompt,
                    conversation_history=simple_history,
                )

            if res.ok:
                chat_history.append({"role": "user", "content": prompt.strip()})
                chat_history.append(
                    {
                        "role": "assistant",
                        "content": res.combined_response,
                        "meta": {
                            "agents": res.task_plan.selected_agents if res.task_plan else [],
                            "tokens": res.total_tokens,
                            "latency_ms": res.latency_ms,
                            "outputs": res.agent_outputs,
                        },
                    }
                )
                st.rerun()
            else:
                st.error(res.error or "Assistant request could not be completed.")

    with col_tasks:
        st.subheader("Logged Assistant Tasks & Approvals")
        tasks = list_assistant_tasks(
            actor_role=session.role,
            organization_id=session.organization_id,
            limit=15,
        )
        if not tasks:
            st.info("No assistant tasks logged for this workspace yet.")
        else:
            for task in tasks:
                tid = str(task.id)
                app_badge_variant = {
                    "pending_approval": "pending",
                    "approved": "active",
                    "rejected": "error",
                    "not_required": "idle",
                }.get(task.approval_status, "neutral")
                st.markdown(
                    f"""
                    <div class="af-card" style="padding:0.85rem;margin-bottom:0.45rem;">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;">
                        <strong>{html.escape(task.title)}</strong>
                        {status_badge(task.approval_status.replace('_', ' '), variant=app_badge_variant, show_dot=False)}
                      </div>
                      <div class="af-muted af-mono" style="font-size:0.76rem;margin-top:0.25rem;">
                        Agents: {html.escape(', '.join(task.selected_agents) or 'none')} &bull;
                        {task.total_tokens} tok &bull; {task.latency_ms} ms
                      </div>
                      {f'<div style="font-size:0.82rem;margin-top:0.35rem;color:#F59E0B;">Proposed Action: {html.escape(task.proposed_action)}</div>' if task.proposed_action else ''}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if task.requires_approval and task.approval_status == "pending_approval":
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Approve Action", key=f"approve_task_{tid}", type="primary", use_container_width=True):
                            decide_task_approval(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                organization_id=session.organization_id,
                                task_id=tid,
                                approve=True,
                            )
                            st.success("Action approved.")
                            st.rerun()
                    with b2:
                        if st.button("Reject Action", key=f"reject_task_{tid}", use_container_width=True):
                            decide_task_approval(
                                actor_role=session.role,
                                actor_user_id=session.user_id,
                                organization_id=session.organization_id,
                                task_id=tid,
                                approve=False,
                            )
                            st.info("Action rejected.")
                            st.rerun()

    st.caption(f"Signed in as {session.full_name} ({role_label}) • Read-only tool safety enforced.")
    render_footer()
