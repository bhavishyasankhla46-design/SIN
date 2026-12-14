"""Subscription Plan, Quota Usage Metering & Honest Upgrade page (`app_pages/billing.py`)."""

from __future__ import annotations

import streamlit as st

from backend.auth_service import get_active_session
from components.ui import (
    empty_state,
    error_state,
    loading_state,
    metric_card,
    page_header,
    render_footer,
    status_badge,
)
from config.permissions import PermissionDeniedError, ROLE_DISPLAY_NAMES, has_permission
from config.plans import PLAN_CATALOG
from database.connection import DatabaseConnectionError
from services.billing_service import get_org_subscription_and_usage
from utils.helpers import navigate_to


def render_billing_page() -> None:
    """Render current subscription tier, quota utilization bars, usage records, and upgrade options."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Billing & Usage.")
        return

    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    page_header(
        title="Subscription & Usage Metering",
        subtitle=f"Plan quotas, live consumption, and upgrade options for {session.organization_name}.",
        eyebrow="Billing & Usage",
        badge_html=status_badge(role_label, variant="active"),
    )

    if not has_permission(session.role, "billing:read"):
        st.warning("Your current role does not grant access to workspace billing and usage.")
        render_footer()
        return

    try:
        with loading_state("Loading subscription and usage records..."):
            snap = get_org_subscription_and_usage(
                actor_role=session.role,
                organization_id=session.organization_id,
            )
    except (PermissionDeniedError, DatabaseConnectionError) as exc:
        error_state("Unable to load billing and usage telemetry.", str(exc))
        render_footer()
        return

    if not snap.payment_connected:
        st.warning(
            f"**{snap.payment_status_message}** Payments are handled via an abstract `PaymentProvider` "
            "and are currently not active."
        )

    p = snap.plan
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        metric_card(
            "Current Plan",
            p.display_name,
            delta=f"Sample rate: ${p.sample_monthly_price_usd}/mo",
        )
    with k2:
        metric_card("AI Agents", f"{snap.agents_used} / {p.max_agents}")
    with k3:
        metric_card("Workflows", f"{snap.workflows_used} / {p.max_workflows}")
    with k4:
        metric_card(
            "Monthly AI Calls",
            f"{snap.monthly_ai_calls_used} / {p.monthly_ai_calls}",
            delta=f"{snap.monthly_tokens_used:,} / {p.monthly_token_quota:,} tokens",
        )

    st.subheader("Quota Utilization")
    q1, q2 = st.columns(2)
    with q1:
        st.caption(f"AI Agents ({snap.agents_used}/{p.max_agents})")
        st.progress(min(1.0, snap.agents_used / max(1, p.max_agents)))
        st.caption(f"Team Seats ({snap.team_seats_used}/{p.max_team_seats})")
        st.progress(min(1.0, snap.team_seats_used / max(1, p.max_team_seats)))
    with q2:
        st.caption(f"Workflows ({snap.workflows_used}/{p.max_workflows})")
        st.progress(min(1.0, snap.workflows_used / max(1, p.max_workflows)))
        st.caption(f"Monthly AI Calls ({snap.monthly_ai_calls_used}/{p.monthly_ai_calls})")
        st.progress(min(1.0, snap.monthly_ai_calls_used / max(1, p.monthly_ai_calls)))

    st.subheader("Plans & Upgrade Options (Sample Rates)")
    cols = st.columns(len(PLAN_CATALOG))
    for idx, tier_cfg in enumerate(PLAN_CATALOG.values()):
        with cols[idx]:
            is_cur = tier_cfg.tier == p.tier
            badge = status_badge("CURRENT PLAN", variant="active") if is_cur else status_badge("SAMPLE PLAN", variant="info", show_dot=False)
            st.markdown(
                f"""
                <div class="af-card" style="min-height:220px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>{tier_cfg.display_name}</strong>
                    {badge}
                  </div>
                  <p class="af-price-amount">${tier_cfg.sample_monthly_price_usd}<span class="af-muted" style="font-size:0.82rem;">/mo (sample)</span></p>
                  <p class="af-muted" style="font-size:0.84rem;">
                    &bull; {tier_cfg.max_agents} AI Agents<br/>
                    &bull; {tier_cfg.monthly_ai_calls:,} AI calls / month<br/>
                    &bull; {tier_cfg.max_workflows} Workflows<br/>
                    &bull; {tier_cfg.max_team_seats} Team seats
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if not is_cur:
                if st.button(f"Request {tier_cfg.display_name} Upgrade", key=f"upgrade_req_{tier_cfg.tier.value}", use_container_width=True):
                    st.session_state["contact_prefill_subject"] = f"Plan Upgrade Request: {tier_cfg.display_name}"
                    navigate_to("contact")

    st.subheader("Recent Metered Usage Records")
    if not snap.recent_usage_records:
        empty_state(
            title="No metered usage recorded yet",
            description=(
                "Usage events for AI completions, workflow runs, and enquiries appear here automatically "
                "once operations run inside your organization."
            ),
            action_label="Go to Overview",
            target_page="app_pages/overview.py",
            key="billing_empty_overview",
        )
    else:
        rows = [
            {
                "Timestamp (UTC)": rec.created_at.strftime("%Y-%m-%d %H:%M"),
                "Metric": rec.metric_name,
                "Quantity": rec.quantity,
                "Unit": rec.unit,
                "Resource": rec.resource_id or "-",
            }
            for rec in snap.recent_usage_records
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

    render_footer()
