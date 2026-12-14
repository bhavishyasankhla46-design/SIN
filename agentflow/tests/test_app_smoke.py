"""Smoke tests verifying `streamlit_app.py` and all public pages render without errors."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parent.parent / "streamlit_app.py"


def test_streamlit_app_renders_home_without_exceptions() -> None:
    """Running streamlit_app.py via AppTest succeeds with the brand hero and zero exceptions."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=15)
    at.run()

    assert not at.exception
    rendered_markdown = "\n".join(block.value for block in at.markdown)
    assert "Transform Customer Experiences with" in rendered_markdown
    assert "Your intelligent AI team. Coordinated to deliver exceptional customer experiences." in rendered_markdown
    assert "Sample Pricing" in rendered_markdown

    button_labels = [btn.label for btn in at.button]
    assert "Get Started" in button_labels
    assert "Book a Demo" in button_labels


def test_navigation_buttons_switch_pages_without_exceptions() -> None:
    """Clicking Home CTAs switches cleanly to Register and Contact pages."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=15)
    at.run()
    assert not at.exception

    book_demo = next(btn for btn in at.button if btn.label == "Book a Demo")
    book_demo.click().run()
    assert not at.exception
    rendered_contact = "\n".join(block.value for block in at.markdown)
    assert "build better customer experiences." in rendered_contact

    at2 = AppTest.from_file(str(APP_PATH), default_timeout=15)
    at2.run()
    get_started = next(btn for btn in at2.button if btn.label == "Get Started")
    get_started.click().run()
    assert not at2.exception
    rendered_register = "\n".join(block.value for block in at2.markdown)
    assert "Create Your AgentFlow Workspace" in rendered_register
