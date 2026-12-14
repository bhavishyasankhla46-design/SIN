"""Reusable AgentFlow UI components: metric cards, badges, headers, empty states, dialogs."""

from __future__ import annotations

import html
from contextlib import contextmanager
from typing import Iterator

import streamlit as st

from config.settings import load_settings
from utils.helpers import (
    feature_card,
    kpi_card,
    load_css,
    navigate_to,
    render_footer,
    section_header,
    status_badge,
)


def demo_mode_badge(label: str = "DEMO DATA") -> str:
    """Return the standardized DEMO DATA status badge when demo records or mode are active."""
    return status_badge(label, variant="demo", show_dot=False)


def metric_card(
    label: str,
    value: str,
    delta: str | None = None,
    delta_tone: str = "neutral",
    badge_html: str = "",
    *,
    render: bool = True,
) -> str:
    """Render an accessible metric card with dark charcoal surface and crisp tabular numbers."""
    return kpi_card(
        label=label,
        value=value,
        delta=delta,
        delta_tone=delta_tone,
        badge_html=badge_html,
        render=render,
    )


def page_header(
    title: str,
    subtitle: str = "",
    eyebrow: str = "",
    badge_html: str = "",
    *,
    include_demo_badge: bool = True,
    render: bool = True,
) -> str:
    """Render a consistent page header, auto-appending a 'DEMO DATA' badge when DEMO_MODE is on."""
    combined_badge = badge_html
    if include_demo_badge:
        cfg = load_settings(require_secrets=False)
        if cfg.demo_mode and "DEMO DATA" not in combined_badge:
            demo_html = demo_mode_badge("DEMO DATA")
            combined_badge = f"{combined_badge} {demo_html}".strip() if combined_badge else demo_html
    return section_header(
        title=title,
        subtitle=subtitle,
        eyebrow=eyebrow,
        badge_html=combined_badge,
        render=render,
    )


def empty_state(
    title: str,
    description: str,
    *,
    icon: str = "◇",
    action_label: str | None = None,
    target_page: str | None = None,
    key: str | None = None,
    render: bool = True,
) -> str:
    """Render an intentional empty state with optional working navigation action."""
    markup = (
        '<div class="af-empty-state" role="status" aria-live="polite">'
        f'<div class="af-empty-state-icon" aria-hidden="true">{html.escape(icon)}</div>'
        f'<h4 style="margin:0 0 0.35rem 0;">{html.escape(title)}</h4>'
        f'<p class="af-muted" style="max-width:560px;margin:0 auto;font-size:0.92rem;">'
        f"{html.escape(description)}</p>"
        "</div>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
        if action_label and target_page:
            _, col_btn, _ = st.columns([1.4, 1.2, 1.4])
            with col_btn:
                if st.button(
                    action_label,
                    key=key or f"empty_action_{title[:24]}",
                    use_container_width=True,
                ):
                    navigate_to(target_page)
    return markup


def confirm_dialog(
    title: str,
    message: str,
    *,
    key: str,
    confirm_label: str = "Confirm",
    cancel_label: str = "Cancel",
    danger: bool = False,
) -> bool:
    """Render an inline two-step confirmation control and return True only when confirmed."""
    arm_key = f"_af_confirm_armed_{key}"
    box_cls = "af-confirm-box af-confirm-box--danger" if danger else "af-confirm-box"

    if not st.session_state.get(arm_key, False):
        if st.button(title, key=f"{key}_trigger", use_container_width=True):
            st.session_state[arm_key] = True
            st.rerun()
        return False

    st.markdown(
        f'<div class="{box_cls}" role="alertdialog" aria-label="{html.escape(title)}">'
        f'<strong>{html.escape(title)}</strong>'
        f'<p class="af-muted" style="margin:0.35rem 0 0 0;font-size:0.88rem;">{html.escape(message)}</p>'
        "</div>",
        unsafe_allow_html=True,
    )
    col_ok, col_cancel = st.columns(2)
    confirmed = False
    with col_ok:
        if st.button(
            confirm_label,
            type="primary" if not danger else "secondary",
            key=f"{key}_yes",
            use_container_width=True,
        ):
            st.session_state[arm_key] = False
            confirmed = True
    with col_cancel:
        if st.button(cancel_label, key=f"{key}_no", use_container_width=True):
            st.session_state[arm_key] = False
            st.rerun()
    return confirmed


@contextmanager
def loading_state(label: str = "Loading workspace data...") -> Iterator[None]:
    """Consistent loading spinner context for database and AI operations."""
    with st.spinner(label):
        yield


def error_state(message: str, detail: str | None = None) -> None:
    """Render a consistent error banner with optional technical diagnostic context."""
    st.error(message)
    if detail:
        st.caption(f"Details: {detail}")


__all__ = [
    "confirm_dialog",
    "demo_mode_badge",
    "empty_state",
    "error_state",
    "feature_card",
    "kpi_card",
    "load_css",
    "loading_state",
    "metric_card",
    "navigate_to",
    "page_header",
    "render_footer",
    "section_header",
    "status_badge",
]
