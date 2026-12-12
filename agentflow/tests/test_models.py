"""Unit tests for Pydantic v2 domain models, PyObjectId, UTC timestamps, and tenant scoping."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from bson import ObjectId
from pydantic import ValidationError

from models import (
    AIAgent,
    AgentExecution,
    AnalyticsRecord,
    AssistantTask,
    AuditLog,
    Conversation,
    Customer,
    Invitation,
    KnowledgeDocument,
    Message,
    MessageSender,
    Notification,
    Organization,
    PyObjectId,
    User,
    Workflow,
    WorkflowExecution,
    utc_now,
)


def test_pyobjectid_validation_and_serialization() -> None:
    """PyObjectId accepts ObjectId or 24-hex strings and serializes cleanly."""
    oid = ObjectId()
    org = Organization(name="Acme AI", slug="acme-ai", owner_id=str(oid))
    assert isinstance(org.owner_id, ObjectId)
    assert org.owner_id == oid

    mongo_doc = org.to_mongo()
    assert "_id" not in mongo_doc
    assert isinstance(mongo_doc["owner_id"], ObjectId)

    json_doc = org.model_dump(mode="json")
    assert json_doc["owner_id"] == str(oid)

    with pytest.raises(ValidationError):
        Organization(name="Bad Org", slug="bad-org", owner_id="not-an-objectid")


def test_utc_timestamps_are_timezone_aware() -> None:
    """Naive datetimes are normalized to UTC and defaults are UTC-aware."""
    now = utc_now()
    assert now.tzinfo == timezone.utc

    naive = datetime(2026, 12, 12, 10, 30, 0)
    org = Organization(name="Time Co", slug="time-co", created_at=naive)
    assert org.created_at.tzinfo == timezone.utc
    assert org.updated_at.tzinfo == timezone.utc
    assert org.is_demo is False


def test_tenant_scoped_models_require_organization_id() -> None:
    """Every tenant-owned model rejects instantiation without `organization_id`."""
    oid = ObjectId()
    cases = [
        (User, {"email": "a@b.com", "full_name": "A", "password_hash": "x" * 24}),
        (Invitation, {"email": "invite@b.com"}),
        (Customer, {"full_name": "Cust"}),
        (Conversation, {"customer_id": oid, "subject": "Help"}),
        (Message, {"conversation_id": oid, "sender_type": MessageSender.CUSTOMER, "content": "Hi"}),
        (AIAgent, {"name": "Bot", "system_prompt": "Help users."}),
        (AssistantTask, {"title": "Triage"}),
        (AgentExecution, {"agent_id": oid}),
        (Workflow, {"name": "Flow"}),
        (WorkflowExecution, {"workflow_id": oid}),
        (KnowledgeDocument, {"title": "Doc", "content": "Body"}),
        (Notification, {"user_id": oid, "title": "Ping", "body": "Text"}),
        (AnalyticsRecord, {"metric_name": "latency_ms", "metric_value": 12.5}),
        (AuditLog, {"action": "agent.created", "resource_type": "ai_agent"}),
    ]
    for model_cls, kwargs in cases:
        with pytest.raises(ValidationError):
            model_cls(**kwargs)  # type: ignore[arg-type]

        instance = model_cls(organization_id=oid, **kwargs)  # type: ignore[arg-type]
        assert instance.organization_id == oid
        assert instance.is_demo is False


def test_user_and_customer_email_normalization() -> None:
    """User and Customer normalize emails to lowercase and validate User email format."""
    org_id = ObjectId()
    user = User(
        organization_id=org_id,
        email="  Alice.Smith@Example.COM ",
        full_name="Alice Smith",
        password_hash="$2b$12$" + "a" * 53,
    )
    assert user.email == "alice.smith@example.com"

    with pytest.raises(ValidationError):
        User(
            organization_id=org_id,
            email="invalid-email",
            full_name="Bad",
            password_hash="$2b$12$" + "a" * 53,
        )

    cust = Customer(organization_id=org_id, full_name="Bob", email=" BOB@Example.COM ")
    assert cust.email == "bob@example.com"
