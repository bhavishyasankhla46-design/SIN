"""Tests for Contact & Support Center, Enquiry tracking privacy, Admin triage, FAQ, and Email service."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from bson import ObjectId
from streamlit.testing.v1 import AppTest

from backend.auth_service import AuthSession, _SESSION_STATE_KEY
from config.help_center import list_help_categories, search_help_center
from config.permissions import PermissionDeniedError
from config.settings import Settings
from database import collections as col
from database.repositories import PaginatedResult
from models.base import utc_now
from models.operations import Enquiry, EnquiryPriority, EnquiryStatus, EnquiryType
from models.user import UserRole
from services.contact_service import (
    export_enquiries_csv,
    generate_enquiry_id,
    get_enquiry_detail_admin,
    list_enquiries_admin,
    sanitize_text,
    submit_enquiry,
    track_enquiry,
    update_enquiry_admin,
)
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _contact_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.ENQUIRIES] = _InMemoryCollection(
        col.ENQUIRIES,
        unique_fields=(("enquiry_id",),),
    )
    return db


def test_sanitization_validation_and_unique_enquiry_ids() -> None:
    """Inputs are sanitized against XSS/HTML, validated by type, and assigned AF-YYYYMMDD-XXXXXX IDs."""
    assert sanitize_text("<script>alert(1)</script><b>Hello</b>\x00 World") == "Hello World"

    db = _contact_fake_db()
    seen: set[str] = set()
    for _ in range(25):
        eid = generate_enquiry_id(db)  # type: ignore[arg-type]
        assert re.fullmatch(r"AF-\d{8}-[0-9A-F]{6}", eid)
        assert eid not in seen
        seen.add(eid)

    # Missing privacy consent rejected
    no_consent = submit_enquiry(
        name="Alex Buyer",
        email="alex@acme.test",
        enquiry_type=EnquiryType.GENERAL,
        subject="Pricing question",
        message="Can you share enterprise onboarding timelines?",
        privacy_consent=False,
        require_consent=True,
        db=db,  # type: ignore[arg-type]
    )
    assert no_consent.ok is False and no_consent.error == "consent_required"

    # Sales requires business_requirements when strict_type_fields=True
    missing_sales = submit_enquiry(
        name="Alex Buyer",
        email="alex@acme.test",
        enquiry_type=EnquiryType.SALES,
        subject="Sales request",
        message="Interested in AgentFlow for our team.",
        extra_details={"team_size": "25"},
        strict_type_fields=True,
        elapsed_seconds=5.0,
        db=db,  # type: ignore[arg-type]
    )
    assert missing_sales.ok is False

    # Valid Sales submission strips script injection cleanly and records email not_configured
    ok_sales = submit_enquiry(
        name="<b>Alex Buyer</b>",
        email="Alex@Acme.test",
        company="<script>x()</script>Acme Corp",
        job_title="VP CX",
        company_size="51-200",
        enquiry_type=EnquiryType.SALES,
        subject="Enterprise rollout",
        message="<script>bad()</script>We want to automate multi-agent support triage.",
        preferred_contact_method="Video Call",
        privacy_consent=True,
        extra_details={
            "business_requirements": "Automate tier-1 triage across 3 queues.",
            "team_size": "40",
            "timeline": "Q1",
        },
        strict_type_fields=True,
        elapsed_seconds=4.2,
        settings=Settings(app_env="development"),
        db=db,  # type: ignore[arg-type]
    )
    assert ok_sales.ok is True
    assert ok_sales.enquiry_id is not None
    assert re.fullmatch(r"AF-\d{8}-[0-9A-F]{6}", ok_sales.enquiry_id)
    assert ok_sales.email_send_status == "not_configured"

    stored = db[col.ENQUIRIES].docs[0]
    assert stored["name"] == "Alex Buyer"
    assert stored["company"] == "Acme Corp"
    assert "<script>" not in stored["message"]
    assert stored["extra_details"]["team_size"] == "40"


def test_spam_duplicate_rate_limit_and_smtp_truthful_delivery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Honeypot, fast submit, duplicate hash, email/session rate limits, and SMTP send work accurately."""
    db = _contact_fake_db()
    no_smtp = Settings(app_env="development")

    # 1. Honeypot triggered
    hp = submit_enquiry(
        name="Bot User",
        email="bot@spam.test",
        subject="Buy now",
        message="Automated spam body text.",
        honeypot="filled-by-bot",
        elapsed_seconds=5.0,
        settings=no_smtp,
        db=db,  # type: ignore[arg-type]
    )
    assert hp.ok is False

    # 2. Too fast (< 1.5s)
    too_fast = submit_enquiry(
        name="Fast Submitter",
        email="fast@acme.test",
        subject="Quick inquiry",
        message="This arrived in under one second.",
        elapsed_seconds=0.3,
        settings=no_smtp,
        db=db,  # type: ignore[arg-type]
    )
    assert too_fast.ok is False

    # 3. Valid submission followed by duplicate content -> duplicate rejected cleanly
    first = submit_enquiry(
        name="Sam Taylor",
        email="sam@company.test",
        enquiry_type=EnquiryType.PARTNERSHIP,
        subject="Integration inquiry",
        message="Let us explore a CRM integration partnership.",
        extra_details={"collaboration_details": "Two-way CRM sync"},
        strict_type_fields=True,
        elapsed_seconds=4.0,
        session_id="sess-1",
        settings=no_smtp,
        db=db,  # type: ignore[arg-type]
    )
    assert first.ok is True

    dup = submit_enquiry(
        name="Sam Taylor",
        email="sam@company.test",
        enquiry_type=EnquiryType.PARTNERSHIP,
        subject="Integration inquiry",
        message="Let us explore a CRM integration partnership.",
        extra_details={"collaboration_details": "Two-way CRM sync"},
        strict_type_fields=True,
        elapsed_seconds=4.0,
        session_id="sess-1",
        settings=no_smtp,
        db=db,  # type: ignore[arg-type]
    )
    assert dup.ok is False
    assert "Duplicate enquiry" in (dup.error or "")

    # 4. Session rate limit (max 5 in session) with unique emails & subjects
    for idx in range(3):
        r = submit_enquiry(
            name="Session Tester",
            email=f"unique{idx}@session.test",
            subject=f"Topic {idx}",
            message=f"Legitimate unique question number {idx} for support.",
            elapsed_seconds=3.0,
            session_id="sess-limit",
            settings=no_smtp,
            db=db,  # type: ignore[arg-type]
        )
        assert r.ok is True
    for idx in range(3, 5):
        r = submit_enquiry(
            name="Session Tester",
            email=f"unique{idx}@session.test",
            subject=f"Topic {idx}",
            message=f"Legitimate unique question number {idx} for support.",
            elapsed_seconds=3.0,
            session_id="sess-limit",
            settings=no_smtp,
            db=db,  # type: ignore[arg-type]
        )
        assert r.ok is True
    blocked_sess = submit_enquiry(
        name="Session Tester",
        email="unique6@session.test",
        subject="Topic 6",
        message="Sixth message in same session should be blocked.",
        elapsed_seconds=3.0,
        session_id="sess-limit",
        settings=no_smtp,
        db=db,  # type: ignore[arg-type]
    )
    assert blocked_sess.ok is False
    assert "session" in (blocked_sess.error or "").lower()

    # 5. SMTP configured -> sends confirmation and records email_send_status == "sent"
    sent_messages: list[object] = []

    class _FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int = 10) -> None:
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self) -> None:
            pass

        def login(self, _u: str, _p: str) -> None:
            pass

        def send_message(self, msg: object) -> None:
            sent_messages.append(msg)

    import services.email_service as email_mod

    monkeypatch.setattr(email_mod.smtplib, "SMTP", _FakeSMTP)
    smtp_cfg = Settings(
        app_env="production",
        smtp_host="smtp.example.test",
        smtp_port=587,
        smtp_from_email="support@agentflow.test",
    )
    with_email = submit_enquiry(
        name="Demo Booker",
        email="demo.booker@acme.test",
        enquiry_type=EnquiryType.BOOK_A_DEMO,
        subject="Walkthrough request",
        message="Would like a live walkthrough for 10 agents.",
        extra_details={"preferred_date": "2026-12-20", "preferred_time_window": "Morning (09:00-12:00)"},
        strict_type_fields=True,
        elapsed_seconds=3.0,
        settings=smtp_cfg,
        db=db,  # type: ignore[arg-type]
    )
    assert with_email.ok is True
    assert with_email.email_send_status == "sent"
    assert len(sent_messages) == 1


def test_tracking_privacy_admin_workflow_csv_audit_and_unauthorized_blocks() -> None:
    """Tracking enforces ID+email privacy; admin workflow updates resolution time, CSV, and audits."""
    db = _contact_fake_db()
    org_id = ObjectId()
    admin_id = ObjectId()

    created = submit_enquiry(
        name="Clara Support",
        email="clara@client.test",
        company="ClientCo",
        enquiry_type=EnquiryType.TECHNICAL_SUPPORT,
        subject="Webhook timeout",
        message="Receiving 504 gateway timeout on inbound test event.",
        extra_details={"issue_details": "504 error", "urgency": "High"},
        strict_type_fields=True,
        elapsed_seconds=3.0,
        db=db,  # type: ignore[arg-type]
    )
    assert created.ok and created.enquiry_id is not None
    eid = created.enquiry_id

    # Admin adds private internal note and sets status to In Progress -> Resolved
    res1 = update_enquiry_admin(
        actor_role=UserRole.OWNER,
        actor_user_id=admin_id,
        actor_name="Owner One",
        organization_id=org_id,
        enquiry_id=eid,
        status=EnquiryStatus.IN_PROGRESS.value,
        priority=EnquiryPriority.CRITICAL.value,
        assigned_to=admin_id,
        assigned_to_name="Owner One",
        new_internal_note="CONFIDENTIAL: Customer tier-2 Escalation pending SRE review.",
        db=db,  # type: ignore[arg-type]
    )
    assert res1.ok and res1.enquiry is not None
    assert res1.enquiry.priority == EnquiryPriority.CRITICAL.value

    res2 = update_enquiry_admin(
        actor_role=UserRole.ADMIN,
        actor_user_id=admin_id,
        actor_name="Admin One",
        organization_id=org_id,
        enquiry_id=eid,
        status=EnquiryStatus.RESOLVED.value,
        db=db,  # type: ignore[arg-type]
    )
    assert res2.ok and res2.enquiry is not None
    assert res2.enquiry.resolved_at is not None
    assert res2.enquiry.resolution_time_minutes is not None

    # Tracking with WRONG email reveals NOTHING
    assert track_enquiry(enquiry_id=eid, email="attacker@other.test", db=db) is None  # type: ignore[arg-type]
    assert track_enquiry(enquiry_id="AF-20261214-000000", email="clara@client.test", db=db) is None  # type: ignore[arg-type]

    # Tracking with exact ID + email succeeds and NEVER includes internal notes
    view = track_enquiry(enquiry_id=eid, email="CLARA@CLIENT.TEST", db=db)  # type: ignore[arg-type]
    assert view is not None
    assert view.status == EnquiryStatus.RESOLVED.value
    assert not hasattr(view, "internal_notes")
    assert "CONFIDENTIAL" not in repr(view)

    # Admin list, search, filter, CSV export, and audit log checks
    listed = list_enquiries_admin(
        actor_role=UserRole.MANAGER,
        search="Webhook",
        enquiry_type=EnquiryType.TECHNICAL_SUPPORT.value,
        status=EnquiryStatus.RESOLVED.value,
        priority=EnquiryPriority.CRITICAL.value,
        db=db,  # type: ignore[arg-type]
    )
    assert listed.total == 1
    csv_bytes = export_enquiries_csv(actor_role=UserRole.OWNER, db=db)  # type: ignore[arg-type]
    assert eid.encode() in csv_bytes
    assert b"Resolved" in csv_bytes
    assert b"CONFIDENTIAL" not in csv_bytes

    audit_docs = db[col.AUDIT_LOGS].docs
    assert len(audit_docs) == 2
    assert all(doc["action"] == "enquiry.updated" for doc in audit_docs)

    # Unauthorized roles (Viewer, Agent, None) cannot read/update/export enquiries
    for bad_role in (UserRole.VIEWER, UserRole.AGENT, UserRole.SUPPORT_AGENT, None):
        with pytest.raises(PermissionDeniedError):
            list_enquiries_admin(actor_role=bad_role, db=db)  # type: ignore[arg-type]
        with pytest.raises(PermissionDeniedError):
            get_enquiry_detail_admin(actor_role=bad_role, enquiry_id=eid, db=db)  # type: ignore[arg-type]
        with pytest.raises(PermissionDeniedError):
            export_enquiries_csv(actor_role=bad_role, db=db)  # type: ignore[arg-type]
        denied_upd = update_enquiry_admin(
            actor_role=bad_role,
            actor_user_id=admin_id,
            actor_name="No Access",
            organization_id=org_id,
            enquiry_id=eid,
            status=EnquiryStatus.CLOSED.value,
            db=db,  # type: ignore[arg-type]
        )
        assert denied_upd.ok is False and denied_upd.error == "permission_denied"


def test_help_center_search_and_ui_smoke() -> None:
    """Help Center searches accurately and Contact + Admin Enquiries pages render cleanly."""
    assert "All" in list_help_categories()
    rag_hits = search_help_center(query="hallucination")
    assert len(rag_hits) >= 1
    assert search_help_center(query="nonexistent-xyz-token-99999") == []

    # Public Contact page renders hero & subtitle cleanly with Enquiry Type switched to Book a Demo
    contact_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from app_pages.contact import render_contact_page\n"
        "render_contact_page()\n"
    )
    at_pub = AppTest.from_string(contact_script, default_timeout=10)
    at_pub.run()
    assert not at_pub.exception
    pub_md = "\n".join(b.value for b in at_pub.markdown)
    assert "build better customer experiences." in pub_md
    assert "Have questions about AgentFlow?" in pub_md

    # Switch Enquiry Type to Book a Demo -> reveals demo preference fields without exception
    at_pub.selectbox(key="contact_enquiry_type").select(EnquiryType.BOOK_A_DEMO.value).run()
    assert not at_pub.exception
    assert "Demo Scheduling Preference" in "\n".join(b.value for b in at_pub.markdown)

    # Admin Enquiries page blocks Viewer cleanly
    viewer_session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Test Org",
        email="viewer@test.io",
        full_name="Viewer",
        role=UserRole.VIEWER,
        expires_at=utc_now() + timedelta(hours=2),
    )
    admin_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from database.repositories import PaginatedResult\n"
        "from app_pages.enquiries_admin import render_enquiries_admin_page\n"
        "empty = PaginatedResult(items=[], total=0, page=1, page_size=12, total_pages=0, has_next=False, has_prev=False)\n"
        "with patch('app_pages.enquiries_admin.list_enquiries_admin', return_value=empty), \\\n"
        "     patch('app_pages.enquiries_admin.export_enquiries_csv', return_value=b'Enquiry ID\\n'), \\\n"
        "     patch('app_pages.enquiries_admin.list_team_members', return_value=[]):\n"
        "    render_enquiries_admin_page()\n"
    )
    at_denied = AppTest.from_string(admin_script, default_timeout=10)
    at_denied.session_state[_SESSION_STATE_KEY] = viewer_session.model_dump(mode="json")
    at_denied.run()
    assert not at_denied.exception
    assert any("Access denied" in err.value for err in at_denied.error)

    # Admin Enquiries page renders cleanly for Owner
    owner_session = viewer_session.model_copy(update={"role": UserRole.OWNER})
    at_ok = AppTest.from_string(admin_script, default_timeout=10)
    at_ok.session_state[_SESSION_STATE_KEY] = owner_session.model_dump(mode="json")
    at_ok.run()
    assert not at_ok.exception
    assert "Enquiries &amp; Support Triage" in "\n".join(b.value for b in at_ok.markdown)
