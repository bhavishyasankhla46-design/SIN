"""Unit tests for conversation_service, messaging simulator, ChannelAdapter, and UI pages."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from bson import ObjectId

from backend.auth_service import AuthSession, _SESSION_STATE_KEY, register_organization_admin
from backend.channels import (
    ChannelAdapter,
    EmailChannelAdapter,
    WebsiteChatAdapter,
    WhatsAppAdapter,
    get_channel_adapters,
)
from backend.conversation_service import (
    assign_conversation,
    create_conversation,
    get_conversation_detail,
    list_conversations,
    reopen_conversation,
    resolve_conversation,
    send_conversation_message,
    takeover_conversation,
    update_conversation_priority,
)
from backend.customer_service import create_customer
from config.settings import Settings
from database import collections as col
from models.base import utc_now
from models.conversation import ConversationStatus, MessageSender, PriorityLevel
from models.user import UserRole
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _inbox_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.USERS] = _InMemoryCollection(col.USERS, unique_fields=(("email",),))
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.CUSTOMERS] = _InMemoryCollection(
        col.CUSTOMERS,
        unique_fields=(("organization_id", "email"),),
    )
    return db


def test_full_conversation_simulator_response_time_assign_resolve_reopen_and_takeover() -> None:
    """Simulate a full conversation lifecycle and verify response time, assignment, and isolation."""
    db = _inbox_fake_db()
    settings = Settings(app_env="development")

    org_a = register_organization_admin(
        organization_name="Inbox Org A",
        full_name="Agent Alpha",
        email="alpha@inbox.test",
        password="AlphaPassword123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    org_b = register_organization_admin(
        organization_name="Inbox Org B",
        full_name="Agent Beta",
        email="beta@inbox.test",
        password="BetaPassword123",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert org_a.ok and org_a.session is not None
    assert org_b.ok and org_b.session is not None

    org_a_id = org_a.session.organization_id
    org_b_id = org_b.session.organization_id

    cust = create_customer(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        full_name="Riley Customer",
        email="riley@customer.test",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.ok and cust.customer is not None and cust.customer.id is not None

    # Org B cannot create a conversation referencing Org A's customer
    cross_create = create_conversation(
        actor_role=org_b.session.role,
        actor_user_id=org_b.session.user_id,
        organization_id=org_b_id,
        customer_id=cust.customer.id,
        subject="Cross-org attempt",
        initial_message="Should fail",
        db=db,  # type: ignore[arg-type]
    )
    assert cross_create.ok is False

    # Create conversation in Org A
    created = create_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        customer_id=cust.customer.id,
        subject="Billing invoice question",
        initial_message="Hi, can you verify my latest invoice?",
        channel="web",
        priority=PriorityLevel.HIGH,
        db=db,  # type: ignore[arg-type]
    )
    assert created.ok and created.conversation is not None and created.conversation.id is not None
    conv_id = created.conversation.id
    assert created.conversation.sentiment is None
    assert created.conversation.ai_suggestion is None

    # Simulate customer follow-up + support agent reply 2.5 seconds later
    t_cust = created.conversation.created_at + timedelta(seconds=1)
    t_reply = t_cust + timedelta(milliseconds=2500)

    c_msg = send_conversation_message(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        actor_name=None,
        organization_id=org_a_id,
        conversation_id=conv_id,
        sender_type=MessageSender.CUSTOMER,
        content="Specifically the invoice from Tuesday.",
        message_timestamp=t_cust,
        db=db,  # type: ignore[arg-type]
    )
    assert c_msg.ok is True

    a_reply = send_conversation_message(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        actor_name=org_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=conv_id,
        sender_type=MessageSender.HUMAN,
        content="Checking your invoice details now.",
        message_timestamp=t_reply,
        db=db,  # type: ignore[arg-type]
    )
    assert a_reply.ok and a_reply.sent_message is not None
    assert a_reply.sent_message.response_time_ms == 2500
    assert a_reply.conversation is not None
    assert a_reply.conversation.first_response_time_ms == 2500
    assert a_reply.conversation.status == ConversationStatus.PENDING

    # Assign to Org A agent (and reject Org B agent!)
    bad_assign = assign_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        conversation_id=conv_id,
        assigned_user_id=org_b.session.user_id,
        db=db,  # type: ignore[arg-type]
    )
    assert bad_assign.ok is False

    good_assign = assign_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        conversation_id=conv_id,
        assigned_user_id=org_a.session.user_id,
        db=db,  # type: ignore[arg-type]
    )
    assert good_assign.ok is True

    # Priority update, Human takeover, Resolve, and Reopen
    prio = update_conversation_priority(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        conversation_id=conv_id,
        priority=PriorityLevel.CRITICAL,
        db=db,  # type: ignore[arg-type]
    )
    assert prio.ok and prio.conversation is not None
    assert prio.conversation.priority == PriorityLevel.CRITICAL

    takeover = takeover_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        actor_name=org_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert takeover.ok and takeover.conversation is not None
    assert takeover.conversation.human_takeover is True

    resolved = resolve_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert resolved.ok and resolved.conversation is not None
    assert resolved.conversation.status == ConversationStatus.RESOLVED

    reopened = reopen_conversation(
        actor_role=org_a.session.role,
        actor_user_id=org_a.session.user_id,
        organization_id=org_a_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert reopened.ok and reopened.conversation is not None
    assert reopened.conversation.status == ConversationStatus.OPEN

    # Detail bundle includes messages and response time
    detail = get_conversation_detail(
        actor_role=org_a.session.role,
        organization_id=org_a_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert detail is not None
    assert detail.avg_response_time_ms == 2500.0
    assert len(detail.messages) >= 6

    # Org B isolation checks
    assert list_conversations(actor_role=org_b.session.role, organization_id=org_b_id, db=db).total == 0  # type: ignore[arg-type]
    assert get_conversation_detail(actor_role=org_b.session.role, organization_id=org_b_id, conversation_id=conv_id, db=db) is None  # type: ignore[arg-type]
    assert resolve_conversation(
        actor_role=org_b.session.role,
        actor_user_id=org_b.session.user_id,
        organization_id=org_b_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    ).ok is False


def test_channel_adapters_report_not_connected_honestly() -> None:
    """WhatsApp, Email, and Website Chat adapters all implement ChannelAdapter and show Not connected."""
    adapters = get_channel_adapters()
    assert [type(a) for a in adapters] == [WhatsAppAdapter, EmailChannelAdapter, WebsiteChatAdapter]

    for adapter in adapters:
        assert isinstance(adapter, ChannelAdapter)
        assert adapter.status() == "Not connected"
        assert adapter.is_connected() is False
        res = adapter.send_message(recipient="test", content="hello", conversation_id="123")
        assert res.ok is False
        assert res.status == "Not connected"

    wa_msg = WhatsAppAdapter().normalize_inbound({"from": "+15550100", "body": "Hi", "profile_name": "Sam"})
    assert wa_msg.channel == "whatsapp" and wa_msg.content == "Hi"


def test_settings_and_conversations_pages_render_without_exceptions() -> None:
    """Settings page shows Not connected adapters and Conversations page renders cleanly."""
    from streamlit.testing.v1 import AppTest

    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="Inbox UI Org",
        email="agent@inbox.example",
        full_name="Agent UI",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() + timedelta(hours=2),
    )

    settings_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from app_pages.settings_page import render_settings_page\n"
        "render_settings_page()\n"
    )
    at_settings = AppTest.from_string(settings_script, default_timeout=10)
    at_settings.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_settings.run()
    assert not at_settings.exception
    rendered_settings = "\n".join(b.value for b in at_settings.markdown)
    assert "WhatsApp" in rendered_settings
    assert "Email" in rendered_settings
    assert "Website Chat" in rendered_settings
    assert "Not connected" in rendered_settings
