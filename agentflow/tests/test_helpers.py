"""Unit tests for utils/helpers.py and AgentFlow design system assets."""

from __future__ import annotations

from pathlib import Path

import pytest

from utils import helpers

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


def test_load_css_contains_theme_palette() -> None:
    """styles.css exists and includes the exact black + neon palette tokens."""
    css = helpers.load_css(inject=False)
    for token in (
        "#080B13",
        "#111827",
        "#24E6D0",
        "#9B5CFF",
        "#F8FAFC",
        "#A5AFC0",
        "#263247",
    ):
        assert token in css


def test_load_css_injects_style_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    """load_css(inject=True) calls st.markdown with a <style> wrapper."""
    captured: list[tuple[str, bool]] = []

    def fake_markdown(body: str, unsafe_allow_html: bool = False) -> None:
        captured.append((body, unsafe_allow_html))

    monkeypatch.setattr(helpers.st, "markdown", fake_markdown)
    helpers.load_css(inject=True)

    assert len(captured) == 1
    body, unsafe = captured[0]
    assert unsafe is True
    assert body.startswith("<style>") and body.endswith("</style>")


def test_load_css_missing_file_raises(tmp_path: Path) -> None:
    """load_css raises FileNotFoundError when passed a non-existent path."""
    with pytest.raises(FileNotFoundError):
        helpers.load_css(css_path=tmp_path / "missing.css", inject=False)


def test_status_badge_variants_and_escaping() -> None:
    """status_badge escapes HTML and maps known vs unknown variants safely."""
    active = helpers.status_badge("Active", variant="active")
    assert "af-badge--active" in active
    assert "Active" in active

    demo = helpers.status_badge("DEMO", variant="demo", show_dot=False)
    assert "af-badge--demo" in demo
    assert "af-badge-dot" not in demo

    escaped = helpers.status_badge("<script>alert(1)</script>", variant="nonexistent")
    assert "af-badge--neutral" in escaped
    assert "<script>" not in escaped
    assert "&lt;script&gt;" in escaped


def test_kpi_card_and_section_header_markup() -> None:
    """kpi_card and section_header produce valid escaped HTML without rendering."""
    card = helpers.kpi_card(
        label="Active Agents",
        value="4",
        delta="+1 today",
        delta_tone="positive",
        badge_html=helpers.status_badge("DEMO", variant="demo", show_dot=False),
        render=False,
    )
    assert "af-kpi-card" in card
    assert "af-kpi-delta--positive" in card
    assert "af-badge--demo" in card

    header = helpers.section_header(
        title="Workflows & Routing",
        subtitle="Tenant isolated",
        eyebrow="Engine",
        render=False,
    )
    assert "af-section-header" in header
    assert "Workflows &amp; Routing" in header
    assert "Engine" in header


def test_brand_assets_exist() -> None:
    """Verify SVG and PNG brand assets are present and non-empty."""
    for filename in ("logo.svg", "logo.png", "favicon.svg", "favicon.png", "styles.css"):
        path = ASSETS_DIR / filename
        assert path.is_file(), f"Missing asset: {path}"
        assert path.stat().st_size > 0, f"Empty asset: {path}"
