"""Compatibility wrapper delegating dashboard rendering to `app_pages.overview`."""

from __future__ import annotations

from app_pages.overview import render_overview_page


def render_dashboard_page() -> None:
    """Render the workspace Overview page."""
    render_overview_page()
