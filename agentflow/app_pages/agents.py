"""AI Agent Management page: CRUD, 5 templates, tool approvals, Test Run chat, & execution history."""

from __future__ import annotations

import html

import streamlit as st

from ai.agents import list_org_agents
from backend.auth_service import get_active_session
from components.ui import (
    confirm_dialog,
    empty_state,
    error_state,
    loading_state,
    metric_card,
    page_header,
    render_footer,
    status_badge,
)
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from config.settings import load_settings
from database.connection import DatabaseConnectionError
from models.agent import AgentStatus
from services.agent_service import (
    AGENT_TEMPLATES,
    AGENT_TOOL_REGISTRY,
    create_agent,
    create_agent_from_template,
    delete_agent,
    list_agent_executions,
    run_agent_test,
    set_agent_active,
    update_agent,
)
from services.ai_service import AIService


def _format_tool_label(tool_key: str) -> str:
    spec = AGENT_TOOL_REGISTRY.get(tool_key)
    if spec is None:
        return tool_key
    suffix = " [REQUIRES APPROVAL]" if spec.requires_approval else ""
    return f"{spec.display_name}{suffix}"


def render_agents_page() -> None:
    """Render AI Agent Management: CRUD, templates, tool whitelist, Test Run, and execution logs."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to view AI Agents.")
        return

    cfg = load_settings(require_secrets=False)
    ai_svc = AIService(settings=cfg)
    ai_ready = ai_svc.is_configured()
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_manage = has_permission(session.role, "agents:manage")

    page_header(
        title="AI Agent Management",
        subtitle="Build, configure, test-run, and audit specialized AI agents with tool-level approval controls.",
        eyebrow="AI Agent Registry",
        badge_html=status_badge(
            "AI Configured" if ai_ready else "AI not configured",
            variant="configured" if ai_ready else "missing",
        ),
    )

    if not ai_ready:
        if cfg.demo_mode:
            st.info(
                "AI provider key is not configured, and `DEMO_MODE` is enabled — Test Runs return "
                "clearly labeled `[DEMO DATA]` sample outputs instead of live LLM completions."
            )
        else:
            st.warning(
                "**AI not configured:** Set `OPENAI_API_KEY` (and optional `OPENAI_BASE_URL`) in `.env` "
                "or `st.secrets` to enable live agent inference. Agent CRUD remains active."
            )

    try:
        with loading_state("Loading AI agents..."):
            agents = list_org_agents(
                actor_role=session.role,
                organization_id=session.organization_id,
            )
    except DatabaseConnectionError as exc:
        error_state("Could not load AI agents.", str(exc))
        render_footer()
        return

    active_count = sum(1 for a in agents if a.status == AgentStatus.ACTIVE)
    total_runs = sum(int(a.metrics.get("total_runs", 0)) for a in agents)
    total_tokens = sum(int(a.metrics.get("total_tokens", 0)) for a in agents)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        metric_card("Total Agents", str(len(agents)), delta=f"Role: {role_label}")
    with k2:
        metric_card(
            "Active Agents",
            str(active_count),
            delta_tone="positive" if active_count > 0 else "neutral",
        )
    with k3:
        metric_card("Total Executions", f"{total_runs:,}")
    with k4:
        metric_card("Tokens Consumed", f"{total_tokens:,}")

    # Create Agent / From Template Panel
    if can_manage:
        with st.expander("Create New AI Agent (Custom or From Template)", expanded=False):
            tab_tmpl, tab_custom = st.tabs(["From Template", "Custom Agent"])
            with tab_tmpl:
                t_c1, t_c2, t_c3 = st.columns([1.4, 1.4, 1.0])
                with t_c1:
                    chosen_tmpl = st.selectbox(
                        "Agent Template",
                        options=list(AGENT_TEMPLATES.keys()),
                        key="new_agent_template",
                    )
                with t_c2:
                    custom_tmpl_name = st.text_input(
                        "Custom Display Name (Optional)",
                        placeholder=AGENT_TEMPLATES[chosen_tmpl].name,
                        key="new_agent_tmpl_name",
                        max_chars=100,
                    )
                with t_c3:
                    tmpl_model = st.text_input(
                        "Model",
                        value=cfg.openai_model,
                        key="new_agent_tmpl_model",
                        max_chars=80,
                    )
                tmpl_spec = AGENT_TEMPLATES[chosen_tmpl]
                st.caption(
                    f"**Role:** {tmpl_spec.role_type} | **Default Tools:** "
                    + ", ".join(_format_tool_label(t) for t in tmpl_spec.default_tools)
                )
                if st.button("Create from Template", type="primary", key="btn_create_from_template"):
                    res = create_agent_from_template(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        template_name=chosen_tmpl,
                        custom_name=custom_tmpl_name or None,
                        model_name=tmpl_model,
                    )
                    if res.ok:
                        st.success(res.message)
                        st.rerun()
                    else:
                        st.error(res.message)

            with tab_custom:
                with st.form("create_custom_agent_form"):
                    cc1, cc2, cc3 = st.columns([1.4, 1.1, 0.9])
                    with cc1:
                        c_name = st.text_input("Agent Name *", max_chars=100, placeholder="Tier-1 Billing Concierge")
                    with cc2:
                        c_role = st.selectbox("Role *", options=list(AGENT_TEMPLATES.keys()))
                    with cc3:
                        c_model = st.text_input("Model", value=cfg.openai_model, max_chars=80)
                    c_desc = st.text_input("Description", max_chars=300, placeholder="Concise purpose summary")
                    c_tools = st.multiselect(
                        "Allowed Tools (sensitive tools require human approval)",
                        options=list(AGENT_TOOL_REGISTRY.keys()),
                        default=["read_customer_profile", "search_knowledge_base"],
                        format_func=_format_tool_label,
                    )
                    c_prompt = st.text_area("System Instructions *", height=110, max_chars=8000)
                    c_active = st.checkbox("Activate immediately", value=True)
                    create_btn = st.form_submit_button("Create Agent", type="primary", use_container_width=True)

                if create_btn:
                    res = create_agent(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        name=c_name,
                        role_type=c_role,
                        description=c_desc,
                        system_prompt=c_prompt,
                        model_name=c_model,
                        allowed_tools=c_tools,
                        status=AgentStatus.ACTIVE if c_active else AgentStatus.PAUSED,
                    )
                    if res.ok:
                        st.success(res.message)
                        st.rerun()
                    else:
                        st.error(res.message)

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    if not agents:
        empty_state("No AI agents registered", "Create an agent from a template above to get started.")
        render_footer()
        return

    for agent in agents:
        aid = str(agent.id)
        s_variant = "active" if agent.status == AgentStatus.ACTIVE else "paused"
        raw_tools = agent.allowed_tools or agent.tools
        tools_badges = " ".join(
            status_badge(
                _format_tool_label(t),
                variant="pending" if (t in AGENT_TOOL_REGISTRY and AGENT_TOOL_REGISTRY[t].requires_approval) else "info",
                show_dot=False,
            )
            for t in raw_tools
        ) or status_badge("No tools assigned", variant="idle", show_dot=False)
        metrics = agent.metrics or {}

        with st.expander(f"{agent.name} — {agent.role_type} ({agent.status.value.upper()})", expanded=False):
            st.markdown(
                f"""
                <div class="af-card" style="margin-bottom:0.75rem;">
                  <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;">
                    <strong>{html.escape(agent.name)}</strong>
                    <div style="display:flex;gap:0.4rem;">
                      {status_badge(agent.status.value, variant=s_variant)}
                      {status_badge(agent.model_name, variant="info", show_dot=False)}
                    </div>
                  </div>
                  <p class="af-card-body" style="margin-top:0.35rem;">{html.escape(agent.description)}</p>
                  <div style="display:flex;flex-wrap:wrap;gap:0.35rem;margin-top:0.45rem;">{tools_badges}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if can_manage:
                act_c1, act_c2, _ = st.columns([1.2, 1.2, 2.0])
                with act_c1:
                    is_active_now = agent.status == AgentStatus.ACTIVE
                    toggle_label = "Deactivate Agent" if is_active_now else "Activate Agent"
                    if st.button(toggle_label, key=f"toggle_agent_{aid}", use_container_width=True):
                        t_res = set_agent_active(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            agent_id=aid,
                            active=not is_active_now,
                        )
                        if t_res.ok:
                            st.success(t_res.message)
                            st.rerun()
                        else:
                            st.error(t_res.message)
                with act_c2:
                    if confirm_dialog(
                        "Delete Agent",
                        f"Permanently delete '{agent.name}' from this workspace?",
                        key=f"del_agent_{aid}",
                        confirm_label="Yes, Delete",
                        danger=True,
                    ):
                        d_res = delete_agent(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            agent_id=aid,
                        )
                        if d_res.ok:
                            st.success(d_res.message)
                            st.rerun()
                        else:
                            st.error(d_res.message)

            tab_run, tab_cfg, tab_hist, tab_err = st.tabs(
                ["Test Run", "Configuration", "Execution History", "Error Log"]
            )

            with tab_run:
                test_prompt = st.text_area(
                    "Test Prompt",
                    placeholder=f"Send a test message to {agent.name}...",
                    key=f"agent_test_input_{aid}",
                    height=90,
                    max_chars=2000,
                )
                req_tools = st.multiselect(
                    "Simulate Tools Used in This Run (optional)",
                    options=raw_tools,
                    format_func=_format_tool_label,
                    key=f"agent_test_tools_{aid}",
                )
                if st.button("Run Agent Test", type="primary", key=f"btn_test_run_{aid}"):
                    with loading_state(f"Running {agent.name}..."):
                        run_res = run_agent_test(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            agent_id=aid,
                            user_input=test_prompt,
                            requested_tools=req_tools,
                            ai_service=ai_svc,
                        )
                    if run_res.ok and run_res.ai_result is not None:
                        if run_res.approval_required_tools:
                            st.warning(
                                "Sensitive tools selected (**requires approval**): "
                                + ", ".join(run_res.approval_required_tools)
                            )
                        st.markdown("**Agent Output:**")
                        st.success(run_res.output)
                        ce = run_res.ai_result.cost_estimate
                        est_txt = f"${ce.estimated_usd:.6f} ({ce.label})" if ce else "N/A"
                        st.caption(
                            f"Status: `{run_res.status}` | Latency: `{run_res.ai_result.latency_ms} ms` | "
                            f"Tokens: `{run_res.ai_result.usage.total_tokens}` | Cost: `{est_txt}`"
                        )
                    else:
                        st.error(run_res.error or "Test run did not complete.")

            with tab_cfg:
                if not can_manage:
                    st.info("Your role has read-only access to agent configurations.")
                    st.code(agent.system_prompt, language="text")
                else:
                    with st.form(f"af_agent_cfg_{aid}", clear_on_submit=False):
                        u1, u2, u3 = st.columns(3)
                        with u1:
                            edit_name = st.text_input("Name", value=agent.name, max_chars=100)
                        with u2:
                            edit_role = st.text_input("Role", value=agent.role_type, max_chars=60)
                        with u3:
                            edit_model = st.text_input("Model", value=agent.model_name, max_chars=80)
                        edit_tools = st.multiselect(
                            "Whitelisted Tools",
                            options=sorted(set(AGENT_TOOL_REGISTRY.keys()) | set(raw_tools)),
                            default=list(raw_tools),
                            format_func=_format_tool_label,
                        )
                        edit_prompt = st.text_area("System Instructions", value=agent.system_prompt, height=120, max_chars=8000)
                        save_btn = st.form_submit_button("Save Agent Configuration", type="primary", use_container_width=True)

                    if save_btn:
                        upd = update_agent(
                            actor_role=session.role,
                            actor_user_id=session.user_id,
                            organization_id=session.organization_id,
                            agent_id=aid,
                            name=edit_name,
                            role_type=edit_role,
                            model_name=edit_model,
                            allowed_tools=edit_tools,
                            system_prompt=edit_prompt,
                        )
                        if upd.ok:
                            st.success(upd.message)
                            st.rerun()
                        else:
                            st.error(upd.message)

            with tab_hist:
                execs = list_agent_executions(
                    actor_role=session.role,
                    organization_id=session.organization_id,
                    agent_id=aid,
                    limit=15,
                )
                if not execs:
                    empty_state("No executions recorded yet", "Use the Test Run tab or trigger workflows to log runs here.")
                else:
                    rows = [
                        {
                            "Time (UTC)": ex.created_at.strftime("%Y-%m-%d %H:%M"),
                            "Status": ex.status.value,
                            "Input": ex.input_preview[:80],
                            "Output": (ex.output_preview or ex.error_message or "")[:80],
                            "Tokens": ex.prompt_tokens + ex.completion_tokens,
                            "Duration (ms)": ex.latency_ms,
                        }
                        for ex in execs
                    ]
                    st.dataframe(rows, use_container_width=True, hide_index=True)

            with tab_err:
                if not agent.error_log:
                    st.success("No errors logged.")
                else:
                    for err in agent.error_log[:10]:
                        st.error(f"`{err.get('timestamp', '')}` — {err.get('error', '')}")

    render_footer()
