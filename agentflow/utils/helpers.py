"""Reusable UI and styling helpers for AgentFlow Streamlit pages."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from config.logging_config import get_logger

logger = get_logger(__name__)

ASSETS_DIR: Path = Path(__file__).resolve().parent.parent / "assets"
DEFAULT_CSS_PATH: Path = ASSETS_DIR / "styles.css"

_STATUS_VARIANTS: frozenset[str] = frozenset(
    {
        "active",
        "configured",
        "resolved",
        "pending",
        "paused",
        "planned",
        "error",
        "missing",
        "failed",
        "idle",
        "neutral",
        "low",
        "medium",
        "high",
        "critical",
        "demo",
        "info",
        "owner",
        "admin",
        "manager",
        "agent",
        "viewer",
    }
)


def load_css(css_path: Path | str | None = None, inject: bool = True) -> str:
    """Load the AgentFlow design system CSS and optionally inject it into Streamlit.

    Args:
        css_path: Optional path to a CSS file. Defaults to `assets/styles.css`.
        inject: When True, injects `<style>...</style>` via `st.markdown`.

    Returns:
        The raw CSS text loaded from disk.

    Raises:
        FileNotFoundError: If the target CSS file does not exist.
    """
    target = Path(css_path) if css_path is not None else DEFAULT_CSS_PATH
    if not target.is_file():
        raise FileNotFoundError(f"AgentFlow stylesheet not found at: {target}")

    css_text = target.read_text(encoding="utf-8")
    if inject:
        st.markdown(f"<style>{css_text}</style>", unsafe_allow_html=True)
        logger.debug("Injected design system CSS from %s", target)
    return css_text


def status_badge(
    label: str,
    variant: str = "neutral",
    show_dot: bool = True,
) -> str:
    """Build an HTML pill badge for status, priority, or DEMO indicators.

    Args:
        label: Visible badge text (automatically HTML-escaped).
        variant: Visual variant such as 'active', 'pending', 'error', 'high', 'demo'.
        show_dot: Whether to prepend a small indicator dot.

    Returns:
        HTML string for the styled badge `<span>`.
    """
    normalized = variant.strip().lower()
    css_variant = normalized if normalized in _STATUS_VARIANTS else "neutral"
    safe_label = html.escape(label)
    dot_html = '<span class="af-badge-dot" aria-hidden="true"></span>' if show_dot else ""
    return f'<span class="af-badge af-badge--{css_variant}">{dot_html}{safe_label}</span>'


def section_header(
    title: str,
    subtitle: str = "",
    eyebrow: str = "",
    badge_html: str = "",
    render: bool = True,
) -> str:
    """Render (and return) a consistent styled section header.

    Args:
        title: Main section heading.
        subtitle: Optional supporting description.
        eyebrow: Optional uppercase kicker above the heading.
        badge_html: Optional HTML badge (e.g. from `status_badge`) aligned right.
        render: When True, renders via `st.markdown`.

    Returns:
        Generated HTML markup string.
    """
    eyebrow_html = (
        f'<span class="af-section-eyebrow">{html.escape(eyebrow)}</span>'
        if eyebrow
        else ""
    )
    subtitle_html = (
        f'<p class="af-section-subtitle">{html.escape(subtitle)}</p>'
        if subtitle
        else ""
    )
    right_html = f"<div>{badge_html}</div>" if badge_html else ""

    markup = (
        '<div class="af-section-header">'
        f"<div>{eyebrow_html}<h2 class=\"af-section-title\">{html.escape(title)}</h2>{subtitle_html}</div>"
        f"{right_html}"
        "</div>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
    return markup


def kpi_card(
    label: str,
    value: str,
    delta: str = "",
    delta_tone: str = "neutral",
    badge_html: str = "",
    render: bool = True,
) -> str:
    """Render (and return) a black-and-neon KPI summary card.

    Args:
        label: Short uppercase metric label.
        value: Primary display value (caller should pass formatted string).
        delta: Optional secondary context line below the value.
        delta_tone: One of 'neutral', 'positive', or 'negative'.
        badge_html: Optional badge HTML placed in the card header.
        render: When True, renders via `st.markdown`.

    Returns:
        Generated HTML markup string.
    """
    tone = delta_tone.strip().lower()
    tone_class = f" af-kpi-delta--{tone}" if tone in {"positive", "negative"} else ""
    delta_html = (
        f'<div class="af-kpi-delta{tone_class}">{html.escape(delta)}</div>'
        if delta
        else ""
    )

    markup = (
        '<div class="af-kpi-card">'
        '<div class="af-kpi-top">'
        f'<span class="af-kpi-label">{html.escape(label)}</span>'
        f"{badge_html}"
        "</div>"
        f'<div class="af-kpi-value">{html.escape(value)}</div>'
        f"{delta_html}"
        "</div>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
    return markup


def feature_card(
    title: str,
    description: str,
    eyebrow: str = "",
    badge_html: str = "",
    bullets: tuple[str, ...] | list[str] = (),
    render: bool = True,
) -> str:
    """Render (and return) a themed capability or solution card."""
    eyebrow_html = (
        f'<div class="af-section-eyebrow" style="margin-bottom:0.35rem;">{html.escape(eyebrow)}</div>'
        if eyebrow
        else ""
    )
    bullet_items = "".join(f"<li>{html.escape(item)}</li>" for item in bullets)
    bullets_html = f'<ul class="af-check-list">{bullet_items}</ul>' if bullets else ""

    markup = (
        '<div class="af-card" style="height:100%;">'
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;">'
        f"{eyebrow_html}{badge_html}"
        "</div>"
        f'<h3 class="af-card-title" style="font-size:1.05rem;margin-top:0.2rem;">{html.escape(title)}</h3>'
        f'<p class="af-card-body">{html.escape(description)}</p>'
        f"{bullets_html}"
        "</div>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
    return markup


def navigate_to(page_key: str, prefill_subject: str | None = None) -> None:
    """Navigate cleanly to a registered `st.Page` in `st.session_state['_af_pages']`."""
    if prefill_subject is not None:
        st.session_state["contact_prefill_subject"] = prefill_subject
    pages = st.session_state.get("_af_pages", {})
    target = pages.get(page_key)
    if target is not None:
        st.switch_page(target)
    else:
        logger.warning("Requested navigation to unregistered page key '%s'.", page_key)


def render_footer(render: bool = True) -> str:
    """Render the consistent AgentFlow footer across public pages."""
    markup = (
        '<footer class="af-footer">'
        '<div>'
        '<strong style="color:#F8FAFC;">AgentFlow</strong> '
        '<span class="af-muted">&mdash; Intelligent Agents. Seamless Workflows.</span>'
        "</div>"
        '<div class="af-muted" style="font-size:0.8rem;">'
        "Multi-tenant architecture &bull; Organization-scoped data isolation &bull; Sample pricing &amp; architecture illustrations labeled clearly."
        "</div>"
        "</footer>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
    return markup
