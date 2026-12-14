"""Idempotent MongoDB index definitions and creation helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pymongo import ASCENDING, DESCENDING, TEXT
from pymongo.database import Database
from pymongo.errors import PyMongoError

from config.logging_config import get_logger
from database import collections as col
from database.connection import DatabaseConnectionError

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class IndexSpec:
    """Declarative specification for a single MongoDB index."""

    keys: tuple[tuple[str, int | str], ...]
    name: str
    unique: bool = False
    sparse: bool = False
    expire_after_seconds: int | None = None

    def to_kwargs(self) -> dict[str, Any]:
        """Convert options to PyMongo `create_index` keyword arguments."""
        kwargs: dict[str, Any] = {
            "name": self.name,
            "background": True,
        }
        if self.unique:
            kwargs["unique"] = True
        if self.sparse:
            kwargs["sparse"] = True
        if self.expire_after_seconds is not None:
            kwargs["expireAfterSeconds"] = self.expire_after_seconds
        return kwargs


COLLECTION_INDEXES: dict[str, tuple[IndexSpec, ...]] = {
    col.USERS: (
        IndexSpec(keys=(("email", ASCENDING),), name="uq_users_email", unique=True),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("role", ASCENDING)),
            name="ix_users_org_role",
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("is_active", ASCENDING)),
            name="ix_users_org_active",
        ),
    ),
    col.ORGANIZATIONS: (
        IndexSpec(keys=(("slug", ASCENDING),), name="uq_organizations_slug", unique=True),
        IndexSpec(keys=(("owner_id", ASCENDING),), name="ix_organizations_owner"),
    ),
    col.INVITATIONS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("email", ASCENDING)),
            name="uq_invitations_org_email",
            unique=True,
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("status", ASCENDING)),
            name="ix_invitations_org_status",
        ),
        IndexSpec(
            keys=(("token_hash", ASCENDING),),
            name="uq_invitations_token_hash",
            unique=True,
            sparse=True,
        ),
        IndexSpec(
            keys=(("expires_at", ASCENDING),),
            name="ttl_invitations_expires_at",
            expire_after_seconds=0,
        ),
    ),
    col.CUSTOMERS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("email", ASCENDING)),
            name="uq_customers_org_email",
            unique=True,
            sparse=True,
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("created_at", DESCENDING)),
            name="ix_customers_org_created",
        ),
        IndexSpec(
            keys=(("full_name", TEXT), ("email", TEXT), ("company", TEXT)),
            name="txt_customers_search",
        ),
    ),
    col.CONVERSATIONS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("status", ASCENDING),
                ("updated_at", DESCENDING),
            ),
            name="ix_conversations_org_status_updated",
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("customer_id", ASCENDING)),
            name="ix_conversations_org_customer",
        ),
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("priority", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_conversations_org_priority",
        ),
        IndexSpec(
            keys=(("subject", TEXT), ("summary", TEXT)),
            name="txt_conversations_search",
        ),
    ),
    col.MESSAGES: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("conversation_id", ASCENDING),
                ("created_at", ASCENDING),
            ),
            name="ix_messages_org_conv_created",
        ),
    ),
    col.AI_AGENTS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("name", ASCENDING)),
            name="uq_ai_agents_org_name",
            unique=True,
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("status", ASCENDING)),
            name="ix_ai_agents_org_status",
        ),
        IndexSpec(
            keys=(("name", TEXT), ("description", TEXT)),
            name="txt_ai_agents_search",
        ),
    ),
    col.ASSISTANT_TASKS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("status", ASCENDING),
                ("priority", ASCENDING),
            ),
            name="ix_assistant_tasks_org_status_priority",
        ),
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("agent_id", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_assistant_tasks_org_agent",
        ),
    ),
    col.AGENT_EXECUTIONS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("agent_id", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_agent_executions_org_agent_created",
        ),
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("status", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_agent_executions_org_status",
        ),
    ),
    col.WORKFLOWS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("name", ASCENDING)),
            name="uq_workflows_org_name",
            unique=True,
        ),
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("is_active", ASCENDING),
                ("status", ASCENDING),
            ),
            name="ix_workflows_org_active",
        ),
    ),
    col.WORKFLOW_EXECUTIONS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("workflow_id", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_workflow_executions_org_wf_created",
        ),
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("status", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_workflow_executions_org_status",
        ),
    ),
    col.KNOWLEDGE_DOCUMENTS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("status", ASCENDING),
                ("updated_at", DESCENDING),
            ),
            name="ix_knowledge_docs_org_status",
        ),
        IndexSpec(
            keys=(("title", TEXT), ("content", TEXT), ("tags", TEXT)),
            name="txt_knowledge_docs_search",
        ),
    ),
    col.NOTIFICATIONS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("user_id", ASCENDING),
                ("is_read", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_notifications_org_user_read",
        ),
    ),
    col.ANALYTICS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("metric_name", ASCENDING),
                ("period_start", DESCENDING),
            ),
            name="ix_analytics_org_metric_period",
        ),
    ),
    col.AUDIT_LOGS: (
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("action", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_audit_logs_org_action",
        ),
        IndexSpec(
            keys=(
                ("organization_id", ASCENDING),
                ("actor_id", ASCENDING),
                ("created_at", DESCENDING),
            ),
            name="ix_audit_logs_org_actor",
        ),
    ),
    col.CONTACT_SUBMISSIONS: (
        IndexSpec(
            keys=(("status", ASCENDING), ("created_at", DESCENDING)),
            name="ix_contact_submissions_status",
        ),
    ),
    col.PASSWORD_RESET_TOKENS: (
        IndexSpec(
            keys=(("expires_at", ASCENDING),),
            name="ttl_password_reset_tokens_expires",
            expire_after_seconds=0,
        ),
        IndexSpec(
            keys=(("token_hash", ASCENDING),),
            name="uq_password_reset_token_hash",
            unique=True,
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("user_id", ASCENDING)),
            name="ix_password_reset_org_user",
        ),
    ),
    col.RATE_LIMITS: (
        IndexSpec(
            keys=(("expires_at", ASCENDING),),
            name="ttl_rate_limits_expires",
            expire_after_seconds=0,
        ),
        IndexSpec(
            keys=(("key", ASCENDING), ("window_start", ASCENDING)),
            name="uq_rate_limits_key_window",
            unique=True,
        ),
    ),
    col.MEMBERSHIPS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("user_id", ASCENDING)),
            name="uq_memberships_org_user",
            unique=True,
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("role", ASCENDING)),
            name="ix_memberships_org_role",
        ),
        IndexSpec(
            keys=(("user_id", ASCENDING), ("status", ASCENDING)),
            name="ix_memberships_user_status",
        ),
    ),
    col.AGENTS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("status", ASCENDING)),
            name="ix_agents_org_status",
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("name", ASCENDING)),
            name="ix_agents_org_name",
        ),
    ),
    col.ENQUIRIES: (
        IndexSpec(
            keys=(("enquiry_id", ASCENDING),),
            name="uq_enquiries_enquiry_id",
            unique=True,
            sparse=True,
        ),
        IndexSpec(
            keys=(("status", ASCENDING), ("created_at", DESCENDING)),
            name="ix_enquiries_status_created",
        ),
        IndexSpec(
            keys=(("enquiry_type", ASCENDING), ("created_at", DESCENDING)),
            name="ix_enquiries_type_created",
        ),
        IndexSpec(
            keys=(("priority", ASCENDING), ("created_at", DESCENDING)),
            name="ix_enquiries_priority_created",
        ),
        IndexSpec(
            keys=(("email", ASCENDING), ("created_at", DESCENDING)),
            name="ix_enquiries_email_created",
        ),
        IndexSpec(
            keys=(("content_hash", ASCENDING), ("created_at", DESCENDING)),
            name="ix_enquiries_content_hash",
        ),
    ),
    col.SUBSCRIPTIONS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING),),
            name="uq_subscriptions_org",
            unique=True,
        ),
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("status", ASCENDING)),
            name="ix_subscriptions_org_status",
        ),
    ),
    col.USAGE_RECORDS: (
        IndexSpec(
            keys=(("organization_id", ASCENDING), ("metric_name", ASCENDING), ("created_at", DESCENDING)),
            name="ix_usage_records_org_metric_created",
        ),
        IndexSpec(
            keys=(("expires_at", ASCENDING),),
            name="ttl_usage_records_expires",
            expire_after_seconds=0,
        ),
    ),
}


def ensure_indexes(db: Database) -> dict[str, list[str]]:
    """Create all AgentFlow indexes idempotently across collections.

    Args:
        db: Connected PyMongo Database instance.

    Returns:
        Mapping of collection name to ensured index names.

    Raises:
        DatabaseConnectionError: If MongoDB rejects an index operation.
    """
    ensured: dict[str, list[str]] = {}
    for collection_name, specs in COLLECTION_INDEXES.items():
        collection = db[collection_name]
        ensured_names: list[str] = []
        for spec in specs:
            try:
                created_name = collection.create_index(list(spec.keys), **spec.to_kwargs())
                ensured_names.append(created_name)
            except PyMongoError as exc:
                logger.error(
                    "Index creation failed on %s.%s (%s)",
                    collection_name,
                    spec.name,
                    type(exc).__name__,
                )
                raise DatabaseConnectionError(
                    f"Failed to create index '{spec.name}' on collection '{collection_name}': {exc}"
                ) from exc
        ensured[collection_name] = ensured_names
        logger.debug("Ensured %d index(es) on %s", len(ensured_names), collection_name)
    return ensured


ATLAS_VECTOR_SEARCH_INDEX_DEFINITION: dict[str, Any] = {
    "name": "vector_knowledge_chunks",
    "type": "vectorSearch",
    "definition": {
        "fields": [
            {
                "type": "vector",
                "path": "chunks.embedding",
                "numDimensions": 1536,
                "similarity": "cosine",
            },
            {
                "type": "filter",
                "path": "organization_id",
            },
            {
                "type": "filter",
                "path": "category",
            },
            {
                "type": "filter",
                "path": "status",
            },
        ]
    },
}


def ensure_atlas_vector_index(db: Database) -> bool:
    """Best-effort creation of the Atlas Vector Search index on `knowledge_documents`.

    Returns True if created/present, False when running against non-Atlas or unsupported tiers.
    """
    try:
        from pymongo.operations import SearchIndexModel

        collection = db[col.KNOWLEDGE_DOCUMENTS]
        existing = list(collection.list_search_indexes())
        if any(idx.get("name") == ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["name"] for idx in existing):
            return True
        model = SearchIndexModel(
            definition=ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["definition"],
            name=ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["name"],
            type=ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["type"],
        )
        collection.create_search_index(model=model)
        logger.info("Created Atlas Vector Search index '%s'.", ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["name"])
        return True
    except Exception as exc:  # noqa: BLE001 - Vector search index creation requires Atlas Search tier
        logger.debug("Atlas Vector Search index unavailable (%s); NumPy cosine fallback remains active.", exc)
        return False
