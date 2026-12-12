"""AI Agents management page: status, config, whitelisted tools, history, metrics, and errors."""

from __future__ import annotations

import html

import streamlit as st

from ai.agents import list_org_agents, update_org_agent_settings
from ai.llm_provider import get_llm_provider
from backend.auth_service import get_active_session
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from models.agent import AgentStatus
from utils.helpers import kpi_card, render_footer, section_header, status_badge


def render_agents_page() -> None:
    """Render the organization-scoped AI Agents registry and configuration page."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view AI Agents.")
        return

    provider = get_llm_provider()
    provider_configured = provider.is_configured()
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_manage = has_permission(session.role, "agents:manage")

    section_header(
        title="Specialized AI Agents",
        subtitle="Manage the seven read-only specialized agents, whitelisted tools, execution metrics, and error logs.",
        eyebrow="AI Agent Registry",
        badge_html=status_badge(
            "OpenAI Configured" if provider_configured else "OpenAI Not Configured",
            variant="configured" if provider_configured else "missing",
        ),
    )

    if not provider_configured:
        st.info(
            "OpenAI API key is not configured (`OPENAI_API_KEY` missing). Agents remain configurable "
            "and inspectable here, but live inference stays disabled until an API key is provided."
        )

    with st.spinner("Loading specialized AI agents..."):
        agents = list_org_agents(
            actor_role=session.role,
            organization_id=session.organization_id,
        )

    active_count = sum(1 for a in agents if a.status == AgentStatus.ACTIVE)
    total_runs = sum(int(a.metrics.get("total_runs", 0)) for a in agents)
    total_tokens = sum(int(a.metrics.get("total_tokens", 0)) for a in agents)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card(label="Registered Agents", value=str(len(agents)), delta="7 specialized roles")
    with k2:
        kpi_card(label="Active Agents", value=str(active_count), delta_tone="positive" if active_count > 0 else "neutral")
    with k3:
        kpi_card(label="Total Executions", value=str(total_runs), delta="Logged in ai_agents")
    with k4:
        kpi_card(label="Tokens Used", value=str(total_tokens), delta=f"Role: {role_label}")

    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)

    for agent in agents:
        aid = str(agent.id)
        s_variant = "active" if agent.status == AgentStatus.ACTIVE else "paused"
        tools_text = ", ".join(agent.allowed_tools or agent.tools) or "None"
        metrics = agent.metrics or {}

        with st.expander(f"{agent.name} ({agent.status.value.upper()}) — ID: {aid}", expanded=False):
            st.markdown(
                f"""
                <div class="af-card" style="margin-bottom:0.75rem;">
                  <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;">
                    <strong>{html.escape(agent.name)}</strong>
                    <div style="display:flex;gap:0.4rem;">
                      {status_badge(agent.status.value, variant=s_variant)}
                      {status_badge("Read-Only" if agent.read_only else "Restricted", variant="configured", show_dot=False)}
                    </div>
                  </div>
                  <p class="af-card-body" style="margin-top:0.35rem;">{html.escape(agent.description)}</p>
                  <p class="af-muted af-mono" style="font-size:0.8rem;margin-top:0.45rem;">
                    Key: {html.escape(agent.agent_key)} &bull; Model: {html.escape(agent.model_name)} &bull;
                    Whitelisted Tools: {html.escape(tools_text)}
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Runs", int(metrics.get("total_runs", 0)))
            m2.metric("Succeeded", int(metrics.get("successful_runs", 0)))
            m3.metric("Avg Latency (ms)", float(metrics.get("avg_latency_ms", 0.0)))
            m4.metric("Tokens", int(metrics.get("total_tokens", 0)))

            tab_cfg, tab_hist, tab_err = st.tabs(["Configuration", "Task History", "Error Log"])

            with tab_cfg:
                if not can_manage:
                    st.info("Your role has read-only access to agent configurations.")
                    st.code(agent.system_prompt, language="text")
                else:
                    with st.form(f"af_agent_cfg_{aid}", clear_on_submit=False):
                        c1, c2, c3 = st.columns(3)
                        with c1:
                            status_opts = [AgentStatus.ACTIVE, AgentStatus.PAUSED, AgentStatus.DRAFT]
                            s_idx = status_opts.index(agent.status) if agent.status in status_opts else 0
                            new_status = st.selectbox(
                                "Status",
                                options=status_opts,
                                index=s_idx,
                                format_func=lambda s: s.value.upper(),
                            )
                        with c2:
                            new_model = st.text_input("Model Name", value=agent.model_name, max_chars=80)
                        with c3:
                            new_temp = st.slider(
                                "Temperature",
                                min_value=0.0,
                                max_value=1.5,
                                value=float(agent.temperature),
                                step=0.05,
                            )
                        new_prompt = st.text_area("System Prompt", value=agent.system_prompt, height=120, max_chars=8000)
                        save_btn = st.form_submit_button("Save Agent Configuration", type="primary", use_container_width=True)

                    if save_btn:
                        updated = update_org_agent_settings(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            agent_id=aid,
                            status=new_status,
                            model_name=new_model,
                            temperature=new_temp,
                            system_prompt=new_prompt,
                        )
                        if updated is not None:
                            st.success(f"Updated '{updated.name}' configuration.")
                            st.rerun()
                        else:
                            st.error("Failed to update agent configuration.")

            with tab_hist:
                if not agent.task_history:
                    st.info("No executions recorded for this agent yet.")
                else:
                    for item in agent.task_history[:10]:
                        st.markdown(
                            f"- `{item.get('timestamp', '')}` • **{item.get('status', '')}** • "
                            f"{item.get('latency_ms', 0)} ms • {item.get('tokens', 0)} tokens — "
                            f"{html.escape(str(item.get('summary', '')))}"
                        )

            with tab_err:
                if not agent.error_log:
                    st.success("No errors logged.")
                else:
                    for err in agent.error_log[:10]:
                        st.error(f"`{err.get('timestamp', '')}` — {err.get('error', '')}")

    render_footer()
