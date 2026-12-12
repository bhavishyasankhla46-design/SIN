"""Pricing page powered by `config/pricing.py` with monthly/yearly toggle and comparison table."""

from __future__ import annotations

import html

import streamlit as st

from config.pricing import (
    PRICING_COMPARISON_ROWS,
    PRICING_PLANS,
    SAMPLE_PRICING_NOTICE,
    YEARLY_DISCOUNT_NOTE,
)
from utils.helpers import navigate_to, render_footer, section_header, status_badge


def render_pricing_cards(*, annual: bool, key_prefix: str = "pricing") -> None:
    """Render Starter, Professional, and Enterprise sample pricing cards."""
    cols = st.columns(3, gap="medium")
    billing_label = "Annual" if annual else "Monthly"

    for col_widget, tier_key in zip(cols, ("starter", "professional", "enterprise")):
        plan = PRICING_PLANS[tier_key]
        price = plan["yearly_price_usd"] if annual else plan["monthly_price_usd"]
        card_cls = (
            "af-price-card af-price-card--highlight"
            if plan["highlighted"]
            else "af-price-card"
        )
        badge_variant = "active" if plan["highlighted"] else "demo"
        bullets_html = "".join(
            f"<li>{html.escape(item)}</li>" for item in plan["highlights"]
        )

        with col_widget:
            st.markdown(
                f"""
                <div class="{card_cls}">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;">
                    <h3 style="margin:0;font-size:1.15rem;">{html.escape(plan['name'])}</h3>
                    {status_badge(plan['badge'], variant=badge_variant, show_dot=False)}
                  </div>
                  <p class="af-card-body" style="margin-top:0.5rem;min-height:2.7rem;">
                    {html.escape(plan['tagline'])}
                  </p>
                  <div class="af-price-amount">${price}<span style="font-size:0.95rem;font-weight:500;color:#A5AFC0;">/mo</span></div>
                  <div class="af-muted" style="font-size:0.78rem;margin-bottom:0.85rem;">
                    {html.escape(plan['billing_note'])} &bull; {billing_label} sample rate
                  </div>
                  <ul class="af-check-list">{bullets_html}</ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
            btn_type = "primary" if plan["highlighted"] else "secondary"
            if st.button(
                plan["cta_label"],
                type=btn_type,
                use_container_width=True,
                key=f"{key_prefix}_cta_{tier_key}",
            ):
                if tier_key in {"starter", "professional"} and "register" in st.session_state.get("_af_pages", {}):
                    navigate_to("register")
                else:
                    navigate_to(
                        "contact",
                        prefill_subject=f"Plan Inquiry: {plan['name']} ({billing_label} Sample)",
                    )


def render_pricing_page() -> None:
    """Render the AgentFlow Pricing page with sample billing toggle and comparison table."""
    section_header(
        title="Transparent Workspace Plans",
        subtitle=SAMPLE_PRICING_NOTICE,
        eyebrow="Pricing",
        badge_html=status_badge("Sample Pricing", variant="demo", show_dot=False),
    )

    annual = st.toggle(
        f"Annual billing — {YEARLY_DISCOUNT_NOTE}",
        value=True,
        key="pricing_annual_toggle",
    )

    render_pricing_cards(annual=annual, key_prefix="pricing_page")

    section_header(
        title="Plan Feature Comparison",
        subtitle="Illustrative capability matrix across Starter, Professional, and Enterprise tiers (Sample Pricing).",
        eyebrow="Compare Tiers",
        badge_html=status_badge("Sample Matrix", variant="demo", show_dot=False),
    )

    rows_html = "".join(
        f"""
        <tr>
          <td><strong>{html.escape(row['feature'])}</strong></td>
          <td class="af-muted">{html.escape(row['starter'])}</td>
          <td>{html.escape(row['professional'])}</td>
          <td class="af-muted">{html.escape(row['enterprise'])}</td>
        </tr>
        """
        for row in PRICING_COMPARISON_ROWS
    )

    st.markdown(
        f"""
        <div class="af-table-wrap">
          <table class="af-table">
            <thead>
              <tr>
                <th>Capability</th>
                <th>Starter (Sample)</th>
                <th>Professional (Sample)</th>
                <th>Enterprise (Sample)</th>
              </tr>
            </thead>
            <tbody>{rows_html}</tbody>
          </table>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_footer()
