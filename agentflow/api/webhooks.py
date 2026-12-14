"""FastAPI webhook endpoint and org-scoped ingestion handler for external conversations."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pymongo.database import Database
from pymongo.errors import PyMongoError

from config.logging_config import get_logger
from config.settings import Settings, load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import (
    AuditLogRepository,
    ConversationRepository,
    CustomerRepository,
    MessageRepository,
    OrganizationRepository,
    coerce_object_id,
)
from models.base import utc_now
from models.conversation import Conversation, ConversationStatus, Message, MessageSender, PriorityLevel
from models.customer import Customer, CustomerStatus
from services.workflow_service import fire_workflows_for_event, run_workflow_v2

logger = get_logger(__name__)

WEBHOOK_ROUTE_TEMPLATE = "/webhooks/conversations/{organization_id}"
WORKFLOW_WEBHOOK_ROUTE_TEMPLATE = "/webhooks/workflows/{organization_id}/{workflow_id}"


class WebhookConversationPayload(BaseModel):
    """Validated payload accepted by POST `/webhooks/conversations/{organization_id}`."""

    model_config = ConfigDict(str_strip_whitespace=True)

    customer_name: str = Field(min_length=1, max_length=120)
    customer_email: str = Field(min_length=5, max_length=254)
    subject: str = Field(min_length=2, max_length=240)
    message: str = Field(min_length=1, max_length=10000)
    team: str = Field(default="Support", max_length=60)
    priority: PriorityLevel = Field(default=PriorityLevel.MEDIUM)
    source: str = Field(default="webhook", max_length=40)
    external_reference: str | None = Field(default=None, max_length=120)

    @field_validator("customer_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid customer_email format.")
        return cleaned


@dataclass(frozen=True, slots=True)
class WebhookIngestionResult:
    """Result returned by `ingest_webhook_conversation`."""

    ok: bool
    conversation_id: str | None = None
    customer_id: str | None = None
    message: str = ""
    error: str | None = None


def verify_webhook_secret(provided_secret: str | None, settings: Settings) -> bool:
    """Verify `X-AgentFlow-Webhook-Secret` header strictly against configured secret."""
    if settings.webhook_secret is None:
        return False
    expected = settings.webhook_secret.get_secret_value().strip()
    if not expected or not provided_secret:
        return False
    return hmac.compare_digest(provided_secret.strip(), expected)


def ingest_webhook_conversation(
    *,
    organization_id: str | ObjectId,
    payload: WebhookConversationPayload | dict[str, Any],
    db: Database | None = None,
) -> WebhookIngestionResult:
    """Persist an inbound webhook conversation strictly within `organization_id`."""
    try:
        org_oid = coerce_object_id(organization_id, "organization_id")
        parsed = (
            payload
            if isinstance(payload, WebhookConversationPayload)
            else WebhookConversationPayload.model_validate(payload)
        )
        target_db = db if db is not None else get_database()

        org = OrganizationRepository(target_db[col.ORGANIZATIONS]).find_by_id(org_oid)
        if org is None:
            return WebhookIngestionResult(ok=False, message="Organization not found.", error="org_not_found")

        cust_repo = CustomerRepository(target_db[col.CUSTOMERS])
        customer = cust_repo.find_one(org_oid, {"email": parsed.customer_email})
        if customer is None:
            customer = cust_repo.create(
                org_oid,
                Customer(
                    organization_id=org_oid,
                    full_name=parsed.customer_name,
                    email=parsed.customer_email,
                    status=CustomerStatus.ACTIVE,
                    tags=["webhook"],
                ),
            )
        assert customer.id is not None

        now = utc_now()
        conv = ConversationRepository(target_db[col.CONVERSATIONS]).create(
            org_oid,
            Conversation(
                organization_id=org_oid,
                customer_id=customer.id,
                subject=parsed.subject,
                summary=parsed.message[:240],
                channel=f"webhook:{parsed.source}",
                team=parsed.team or "Support",
                status=ConversationStatus.OPEN,
                priority=parsed.priority,
                last_message_at=now,
                created_at=now,
                updated_at=now,
            ),
        )
        assert conv.id is not None

        MessageRepository(target_db[col.MESSAGES]).create(
            org_oid,
            Message(
                organization_id=org_oid,
                conversation_id=conv.id,
                sender_type=MessageSender.CUSTOMER,
                sender_id=customer.id,
                sender_name=customer.full_name,
                channel=f"webhook:{parsed.source}",
                content=parsed.message,
                created_at=now,
                updated_at=now,
            ),
        )

        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "action": "webhook.conversation_ingested",
                "resource_type": "conversation",
                "resource_id": str(conv.id),
                "details": {
                    "source": parsed.source,
                    "team": parsed.team,
                    "external_reference": parsed.external_reference,
                },
            },
        )
        try:
            fire_workflows_for_event(
                trigger_type="new_conversation",
                organization_id=org_oid,
                event_context={
                    "conversation_id": str(conv.id),
                    "customer_id": str(customer.id),
                    "email": parsed.customer_email,
                    "subject": parsed.subject,
                    "message": parsed.message,
                    "priority": parsed.priority.value,
                    "team": parsed.team,
                },
                db=target_db,
            )
        except Exception as exc:
            logger.warning("Failed firing new_conversation workflows after webhook ingest: %s", exc)
        return WebhookIngestionResult(
            ok=True,
            conversation_id=str(conv.id),
            customer_id=str(customer.id),
            message="Conversation ingested via webhook.",
        )
    except (ValueError, DatabaseConnectionError, PyMongoError) as exc:
        logger.error("Webhook ingestion failed: %s", exc)
        return WebhookIngestionResult(ok=False, message=str(exc), error=str(exc))


def build_webhook_router(
    *,
    settings: Settings | None = None,
    db: Database | None = None,
) -> APIRouter:
    """Create a FastAPI APIRouter exposing health and org-scoped conversation webhook ingestion."""
    router = APIRouter(prefix="/api", tags=["webhooks"])

    @router.get("/health")
    def webhook_health() -> dict[str, Any]:
        cfg = settings or load_settings(require_secrets=False)
        return {
            "status": "ok",
            "webhook_secret_configured": cfg.webhook_secret is not None,
        }

    @router.post(WEBHOOK_ROUTE_TEMPLATE, status_code=status.HTTP_201_CREATED)
    def post_conversation_webhook(
        organization_id: str,
        payload: WebhookConversationPayload,
        x_agentflow_webhook_secret: str | None = Header(default=None),
    ) -> dict[str, Any]:
        cfg = settings or load_settings(require_secrets=False)
        if not verify_webhook_secret(x_agentflow_webhook_secret, cfg):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or unconfigured X-AgentFlow-Webhook-Secret.",
            )
        result = ingest_webhook_conversation(
            organization_id=organization_id,
            payload=payload,
            db=db,
        )
        if not result.ok:
            code = status.HTTP_404_NOT_FOUND if result.error == "org_not_found" else status.HTTP_400_BAD_REQUEST
            raise HTTPException(status_code=code, detail=result.message)
        return {
            "ok": True,
            "conversation_id": result.conversation_id,
            "customer_id": result.customer_id,
            "message": result.message,
        }

    @router.post(WORKFLOW_WEBHOOK_ROUTE_TEMPLATE, status_code=status.HTTP_200_OK)
    def post_workflow_webhook(
        organization_id: str,
        workflow_id: str,
        event_context: dict[str, Any] | None = None,
        x_agentflow_webhook_secret: str | None = Header(default=None),
    ) -> dict[str, Any]:
        cfg = settings or load_settings(require_secrets=False)
        if not verify_webhook_secret(x_agentflow_webhook_secret, cfg):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or unconfigured X-AgentFlow-Webhook-Secret.",
            )
        res = run_workflow_v2(
            actor_role="admin",
            actor_user_id=None,
            organization_id=organization_id,
            workflow_id=workflow_id,
            event_context=event_context or {},
            dry_run=False,
            db=db,
        )
        if not res.ok:
            code = status.HTTP_404_NOT_FOUND if res.error == "not_found" else status.HTTP_400_BAD_REQUEST
            raise HTTPException(status_code=code, detail=res.message)
        return {
            "ok": True,
            "message": res.message,
            "run_id": str(res.run.id) if res.run and res.run.id else None,
            "status": res.run.status.value if res.run else "unknown",
        }

    return router


def create_webhook_app(
    *,
    settings: Settings | None = None,
    db: Database | None = None,
) -> FastAPI:
    """Build the FastAPI ASGI application for AgentFlow external ingestion webhooks."""
    app = FastAPI(title="AgentFlow Ingestion Webhooks", version="1.0.0")
    app.include_router(build_webhook_router(settings=settings, db=db))
    return app
