"""Shared placeholder renderer for authenticated workspace pages built in later steps."""

from __future__ import annotations

import streamlit as st

from utils.helpers import navigate_to, render_footer, section_header, status_badge


def render_coming_soon_page(
    *,
    title: str,
    eyebrow: str,
    summary: str,
    planned_capabilities: tuple[str, ...],
) -> None:
    """Render a consistent black-and-neon 'built in a later step' workspace placeholder."""
    section_header(
        title=title,
        subtitle=summary,
        eyebrow=eyebrow,
        badge_html=status_badge("Built in a Later Step", variant="planned"),
    )

    bullets = "".join(f"<li>{item}</li>" for item in planned_capabilities)
    st.markdown(
        f"""
        <div class="af-card">
          <p class="af-card-title">{title} &mdash; Built in a Later Step</p>
          <p class="af-card-body">
            This workspace module is scaffolded in the 12-item navigation shell and will be activated
            in a subsequent milestone with full <code>organization_id</code> isolation.
          </p>
          <ul class="af-check-list">{bullets}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)
    col1, col2, _ = st.columns([1.2, 1.2, 3])
    with col1:
        if st.button("Back to Overview", type="primary", use_container_width=True, key=f"cs_ov_{title}"):
            navigate_to("overview")
    with col2:
        if st.button("Open Customers", use_container_width=True, key=f"cs_cust_{title}"):
            navigate_to("customers")

    render_footer()
