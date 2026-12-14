"""Unit tests for public website pages, visuals, pricing config, and contact service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from backend.contact_service import submit_contact_form
from config.pricing import PRICING_COMPARISON_ROWS, PRICING_PLANS, SAMPLE_PRICING_NOTICE
from database import collections as col
from tests.test_database import _InMemoryDatabase
from utils.visuals import build_orchestration_svg

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def test_orchestration_svg_contains_central_assistant_and_seven_agents() -> None:
    """The orchestration SVG is valid XML and includes the Central AI Assistant and 7 agents."""
    import xml.etree.ElementTree as ET

    svg = build_orchestration_svg()
    ET.fromstring(svg)  # Raises ParseError if any XML entity is unescaped
    assert "Central AI" in svg
    assert "Assistant" in svg
    for agent_name in (
        "Support Triage",
        "Knowledge Agent",
        "Workflow Engine",
        "Sentiment Guard",
        "Customer Context",
        "Sales Qualifier",
        "Analytics &amp; QA" if "&amp;" in svg else "Analytics & QA",
    ):
        assert agent_name in svg


def test_pricing_config_has_three_tiers_and_sample_notice() -> None:
    """Pricing config defines Starter, Professional, Enterprise with yearly discounts."""
    assert set(PRICING_PLANS.keys()) == {"starter", "professional", "enterprise"}
    for tier in PRICING_PLANS.values():
        assert tier["yearly_price_usd"] < tier["monthly_price_usd"]
        assert "sample" in tier["badge"].lower() or "sample" in tier["billing_note"].lower()
    assert "sample pricing" in SAMPLE_PRICING_NOTICE.lower()
    assert len(PRICING_COMPARISON_ROWS) >= 5


def test_contact_service_validation_spam_and_persistence() -> None:
    """submit_contact_form validates fields, blocks spam, enforces rate limits, and saves."""
    fake_db = _InMemoryDatabase()

    # Invalid email rejected
    bad_email = submit_contact_form(
        name="Jane Doe",
        email="not-an-email",
        company="Acme",
        subject="Demo request",
        message="Hello team, interested in a walkthrough.",
        db=fake_db,  # type: ignore[arg-type]
    )
    assert bad_email.ok is False

    # Honeypot spam rejected
    honeypot_hit = submit_contact_form(
        name="Bot",
        email="bot@example.com",
        company="",
        subject="Spam",
        message="This should be blocked by honeypot.",
        honeypot="http://spam.invalid",
        db=fake_db,  # type: ignore[arg-type]
    )
    assert honeypot_hit.ok is False

    # URL flood rejected
    url_flood = submit_contact_form(
        name="Link Spammer",
        email="links@example.com",
        company="",
        subject="Check links",
        message="Visit https://a.test https://b.test https://c.test https://d.test now",
        db=fake_db,  # type: ignore[arg-type]
    )
    assert url_flood.ok is False

    # Valid submission saved to contact_submissions
    valid = submit_contact_form(
        name="Jane Doe",
        email="Jane@Example.com",
        company="Example Org",
        subject="Book a Demo",
        message="We would like to review multi-agent workflows for our CX team.",
        db=fake_db,  # type: ignore[arg-type]
    )
    assert valid.ok is True
    assert valid.submission_id is not None

    saved_docs: list[dict[str, Any]] = fake_db[col.CONTACT_SUBMISSIONS].docs
    assert len(saved_docs) == 1
    assert saved_docs[0]["email"] == "jane@example.com"
    assert saved_docs[0]["subject"] == "Book a Demo"

    # Rate limit blocks 4th rapid submission from same email
    for idx in range(2):
        res = submit_contact_form(
            name="Jane Doe",
            email="jane@example.com",
            company="Example Org",
            subject=f"Follow up {idx}",
            message="Adding one more note about our onboarding schedule.",
            db=fake_db,  # type: ignore[arg-type]
        )
        assert res.ok is True

    rate_limited = submit_contact_form(
        name="Jane Doe",
        email="jane@example.com",
        company="Example Org",
        subject="Fourth rapid attempt",
        message="This fourth message within the window should be rate limited.",
        db=fake_db,  # type: ignore[arg-type]
    )
    assert rate_limited.ok is False
    assert "Rate limit" in (rate_limited.error or "")


@pytest.mark.parametrize(
    ("module_path", "fn_name", "expected_snippet"),
    [
        ("app_pages.features", "render_features_page", "Knowledge Management"),
        ("app_pages.solutions", "render_solutions_page", "Enterprise Operations"),
        ("app_pages.pricing", "render_pricing_page", "Plan Feature Comparison"),
        ("app_pages.about", "render_about_page", "Strict Tenant Isolation"),
        ("app_pages.contact", "render_contact_page", "build better customer experiences."),
    ],
)
def test_all_public_page_renderers_execute_cleanly(
    module_path: str, fn_name: str, expected_snippet: str
) -> None:
    """Every public page renders via AppTest without raising exceptions."""
    from streamlit.testing.v1 import AppTest

    script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        f"from {module_path} import {fn_name}\n"
        f"{fn_name}()\n"
    )
    at = AppTest.from_string(script, default_timeout=10)
    at.run()
    assert not at.exception
    rendered = "\n".join(b.value for b in at.markdown)
    assert expected_snippet in rendered
