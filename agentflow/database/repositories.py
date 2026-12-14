"""Organization-scoped MongoDB repository base class and typed collection repositories."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Generic, Mapping, Sequence, TypeVar

from bson import ObjectId
from pydantic import ValidationError
from pymongo import DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError, PyMongoError

from config.logging_config import get_logger
from models.agent import AgentExecution, AIAgent, AssistantTask
from models.base import BaseMongoModel, TenantScopedModel, utc_now
from models.conversation import Conversation, Message
from models.customer import Customer
from models.operations import (
    AnalyticsRecord,
    AuditLog,
    Enquiry,
    KnowledgeDocument,
    Notification,
    Subscription,
    UsageRecord,
)
from models.organization import Invitation, Membership, Organization
from models.user import User
from models.workflow import Workflow, WorkflowExecution

logger = get_logger(__name__)

ModelT = TypeVar("ModelT", bound=BaseMongoModel)
TenantModelT = TypeVar("TenantModelT", bound=TenantScopedModel)


class TenantScopeError(ValueError):
    """Raised when an operation lacks a valid `organization_id` or attempts cross-tenant access."""


class DuplicateRecordError(RuntimeError):
    """Raised when a MongoDB unique index constraint is violated."""


class DatabaseOperationError(RuntimeError):
    """Raised when a repository MongoDB operation fails."""


@dataclass(frozen=True, slots=True)
class PaginatedResult(Generic[ModelT]):
    """Typed pagination container returned by `BaseRepository.paginate`."""

    items: list[ModelT]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


def coerce_object_id(value: str | ObjectId, field_name: str = "id") -> ObjectId:
    """Convert a 24-hex string or ObjectId into a validated `bson.ObjectId`."""
    if isinstance(value, ObjectId):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if ObjectId.is_valid(cleaned):
            return ObjectId(cleaned)
    raise TenantScopeError(f"Invalid ObjectId for '{field_name}': {value!r}")


class BaseRepository(Generic[TenantModelT]):
    """Generic tenant-scoped repository enforcing `organization_id` on every query and mutation."""

    def __init__(self, collection: Collection[dict[str, Any]], model_cls: type[TenantModelT]) -> None:
        self._collection = collection
        self._model_cls = model_cls

    @property
    def collection_name(self) -> str:
        """Return the underlying MongoDB collection name."""
        return self._collection.name

    @staticmethod
    def _validate_org_id(organization_id: str | ObjectId | None) -> ObjectId:
        """Ensure `organization_id` is present and valid before any query runs."""
        if organization_id is None or (isinstance(organization_id, str) and not organization_id.strip()):
            raise TenantScopeError(
                "organization_id is mandatory for every database query and mutation."
            )
        return coerce_object_id(organization_id, field_name="organization_id")

    def _scoped_filter(
        self,
        organization_id: str | ObjectId,
        filters: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Inject `organization_id` into a query filter and reject conflicting tenant scopes."""
        org_oid = self._validate_org_id(organization_id)
        query: dict[str, Any] = dict(filters) if filters else {}
        if "org_id" in query:
            supplied_alias = coerce_object_id(query.pop("org_id"), field_name="org_id")
            if supplied_alias != org_oid:
                raise TenantScopeError(
                    "Cross-organization filter rejected: filter org_id does not match caller scope."
                )
        if "organization_id" in query:
            supplied_oid = coerce_object_id(query["organization_id"], field_name="organization_id")
            if supplied_oid != org_oid:
                raise TenantScopeError(
                    "Cross-organization filter rejected: filter organization_id does not match caller scope."
                )
        query["organization_id"] = org_oid
        return query

    def create(
        self,
        organization_id: str | ObjectId,
        payload: TenantModelT | Mapping[str, Any],
    ) -> TenantModelT:
        """Validate and insert a new tenant-scoped document."""
        org_oid = self._validate_org_id(organization_id)
        try:
            if isinstance(payload, self._model_cls):
                if payload.organization_id != org_oid:
                    raise TenantScopeError(
                        "Cross-organization insert rejected: payload organization_id mismatches scope."
                    )
                model = payload
            else:
                raw = dict(payload)
                if "organization_id" in raw:
                    supplied_oid = coerce_object_id(raw["organization_id"], field_name="organization_id")
                    if supplied_oid != org_oid:
                        raise TenantScopeError(
                            "Cross-organization insert rejected: payload organization_id mismatches scope."
                        )
                raw["organization_id"] = org_oid
                model = self._model_cls.model_validate(raw)

            doc = model.to_mongo(exclude_none=True)
            doc["organization_id"] = org_oid
            result = self._collection.insert_one(doc)
            doc["_id"] = result.inserted_id
            return self._model_cls.from_mongo(doc)
        except TenantScopeError:
            raise
        except DuplicateKeyError as exc:
            logger.warning("Duplicate key on %s.create", self.collection_name)
            raise DuplicateRecordError(
                f"A record with a conflicting unique key already exists in '{self.collection_name}'."
            ) from exc
        except (ValidationError, PyMongoError) as exc:
            logger.error("Failed to create record in %s: %s", self.collection_name, exc)
            raise DatabaseOperationError(
                f"Failed to create record in '{self.collection_name}': {exc}"
            ) from exc

    def find_by_id(
        self,
        organization_id: str | ObjectId,
        record_id: str | ObjectId,
    ) -> TenantModelT | None:
        """Fetch a single document by `_id` strictly within `organization_id`."""
        oid = coerce_object_id(record_id, field_name="_id")
        return self.find_one(organization_id, {"_id": oid})

    def find_one(
        self,
        organization_id: str | ObjectId,
        filters: Mapping[str, Any] | None = None,
    ) -> TenantModelT | None:
        """Fetch the first matching document strictly within `organization_id`."""
        query = self._scoped_filter(organization_id, filters)
        try:
            doc = self._collection.find_one(query)
            return self._model_cls.from_mongo(doc) if doc is not None else None
        except PyMongoError as exc:
            logger.error("find_one failed on %s: %s", self.collection_name, exc)
            raise DatabaseOperationError(
                f"Database read failed on '{self.collection_name}': {exc}"
            ) from exc

    def find_many(
        self,
        organization_id: str | ObjectId,
        filters: Mapping[str, Any] | None = None,
        sort: Sequence[tuple[str, int]] | None = None,
        limit: int = 50,
        skip: int = 0,
    ) -> list[TenantModelT]:
        """List matching documents strictly scoped to `organization_id`."""
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500.")
        if skip < 0:
            raise ValueError("skip must be >= 0.")

        query = self._scoped_filter(organization_id, filters)
        sort_spec = list(sort) if sort else [("created_at", DESCENDING)]
        try:
            cursor = self._collection.find(query).sort(sort_spec).skip(skip).limit(limit)
            return [self._model_cls.from_mongo(doc) for doc in cursor]
        except PyMongoError as exc:
            logger.error("find_many failed on %s: %s", self.collection_name, exc)
            raise DatabaseOperationError(
                f"Database query failed on '{self.collection_name}': {exc}"
            ) from exc

    def count(
        self,
        organization_id: str | ObjectId,
        filters: Mapping[str, Any] | None = None,
    ) -> int:
        """Count documents matching `filters` strictly within `organization_id`."""
        query = self._scoped_filter(organization_id, filters)
        try:
            return int(self._collection.count_documents(query))
        except PyMongoError as exc:
            logger.error("count failed on %s: %s", self.collection_name, exc)
            raise DatabaseOperationError(
                f"Database count failed on '{self.collection_name}': {exc}"
            ) from exc

    def paginate(
        self,
        organization_id: str | ObjectId,
        filters: Mapping[str, Any] | None = None,
        page: int = 1,
        page_size: int = 20,
        sort: Sequence[tuple[str, int]] | None = None,
    ) -> PaginatedResult[TenantModelT]:
        """Return a paginated slice of tenant-scoped documents with totals."""
        if page < 1:
            raise ValueError("page must be >= 1.")
        if page_size < 1 or page_size > 100:
            raise ValueError("page_size must be between 1 and 100.")

        total = self.count(organization_id, filters)
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
        skip = (page - 1) * page_size
        items = self.find_many(
            organization_id=organization_id,
            filters=filters,
            sort=sort,
            limit=page_size,
            skip=skip,
        )
        return PaginatedResult(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1 and total_pages > 0,
        )

    def update_by_id(
        self,
        organization_id: str | ObjectId,
        record_id: str | ObjectId,
        updates: Mapping[str, Any],
    ) -> TenantModelT | None:
        """Update allowed fields on a document scoped to `organization_id`."""
        oid = coerce_object_id(record_id, field_name="_id")
        query = self._scoped_filter(organization_id, {"_id": oid})

        sanitized = dict(updates)
        sanitized.pop("_id", None)
        sanitized.pop("id", None)
        sanitized.pop("organization_id", None)
        sanitized["updated_at"] = utc_now()

        try:
            result = self._collection.update_one(query, {"$set": sanitized})
            if result.matched_count == 0:
                return None
            return self.find_by_id(organization_id, oid)
        except DuplicateKeyError as exc:
            logger.warning("Duplicate key on %s.update_by_id", self.collection_name)
            raise DuplicateRecordError(
                f"Update violates a unique constraint in '{self.collection_name}'."
            ) from exc
        except PyMongoError as exc:
            logger.error("update_by_id failed on %s: %s", self.collection_name, exc)
            raise DatabaseOperationError(
                f"Database update failed on '{self.collection_name}': {exc}"
            ) from exc

    def delete_by_id(
        self,
        organization_id: str | ObjectId,
        record_id: str | ObjectId,
    ) -> bool:
        """Delete a single document strictly within `organization_id`."""
        oid = coerce_object_id(record_id, field_name="_id")
        query = self._scoped_filter(organization_id, {"_id": oid})
        try:
            result = self._collection.delete_one(query)
            return result.deleted_count > 0
        except PyMongoError as exc:
            logger.error("delete_by_id failed on %s: %s", self.collection_name, exc)
            raise DatabaseOperationError(
                f"Database delete failed on '{self.collection_name}': {exc}"
            ) from exc


class OrganizationRepository:
    """Repository for `organizations`, scoped to the specific organization `_id`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        self._collection = collection

    def create(self, payload: Organization | Mapping[str, Any]) -> Organization:
        """Insert a new Organization workspace."""
        try:
            model = (
                payload
                if isinstance(payload, Organization)
                else Organization.model_validate(dict(payload))
            )
            doc = model.to_mongo(exclude_none=True)
            result = self._collection.insert_one(doc)
            doc["_id"] = result.inserted_id
            return Organization.from_mongo(doc)
        except DuplicateKeyError as exc:
            raise DuplicateRecordError("An organization with this slug already exists.") from exc
        except (ValidationError, PyMongoError) as exc:
            raise DatabaseOperationError(f"Failed to create organization: {exc}") from exc

    def find_by_id(self, organization_id: str | ObjectId) -> Organization | None:
        """Fetch an organization strictly by its own `_id`."""
        oid = coerce_object_id(organization_id, field_name="organization_id")
        try:
            doc = self._collection.find_one({"_id": oid})
            return Organization.from_mongo(doc) if doc is not None else None
        except PyMongoError as exc:
            raise DatabaseOperationError(f"Failed to read organization: {exc}") from exc

    def find_by_slug(self, slug: str) -> Organization | None:
        """Fetch an organization by unique slug."""
        try:
            doc = self._collection.find_one({"slug": slug.strip().lower()})
            return Organization.from_mongo(doc) if doc is not None else None
        except PyMongoError as exc:
            raise DatabaseOperationError(f"Failed to read organization by slug: {exc}") from exc


class UserRepository(BaseRepository[User]):
    """Organization-scoped repository for `users`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, User)


class InvitationRepository(BaseRepository[Invitation]):
    """Organization-scoped repository for `invitations`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Invitation)


class CustomerRepository(BaseRepository[Customer]):
    """Organization-scoped repository for `customers`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Customer)


class ConversationRepository(BaseRepository[Conversation]):
    """Organization-scoped repository for `conversations`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Conversation)


class MessageRepository(BaseRepository[Message]):
    """Organization-scoped repository for `messages`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Message)


class AIAgentRepository(BaseRepository[AIAgent]):
    """Organization-scoped repository for `ai_agents`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, AIAgent)


class AssistantTaskRepository(BaseRepository[AssistantTask]):
    """Organization-scoped repository for `assistant_tasks`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, AssistantTask)


class AgentExecutionRepository(BaseRepository[AgentExecution]):
    """Organization-scoped repository for `agent_executions`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, AgentExecution)


class WorkflowRepository(BaseRepository[Workflow]):
    """Organization-scoped repository for `workflows`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Workflow)


class WorkflowExecutionRepository(BaseRepository[WorkflowExecution]):
    """Organization-scoped repository for `workflow_executions`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, WorkflowExecution)


class KnowledgeDocumentRepository(BaseRepository[KnowledgeDocument]):
    """Organization-scoped repository for `knowledge_documents`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, KnowledgeDocument)


class NotificationRepository(BaseRepository[Notification]):
    """Organization-scoped repository for `notifications`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Notification)


class AnalyticsRepository(BaseRepository[AnalyticsRecord]):
    """Organization-scoped repository for `analytics`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, AnalyticsRecord)


class AuditLogRepository(BaseRepository[AuditLog]):
    """Organization-scoped repository for `audit_logs`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, AuditLog)


class MembershipRepository(BaseRepository[Membership]):
    """Organization-scoped repository for `memberships`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Membership)


class AgentRepository(BaseRepository[AIAgent]):
    """Organization-scoped repository for `agents` / `ai_agents`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, AIAgent)


class SubscriptionRepository(BaseRepository[Subscription]):
    """Organization-scoped repository for `subscriptions`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, Subscription)


class UsageRecordRepository(BaseRepository[UsageRecord]):
    """Organization-scoped repository for `usage_records`."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        super().__init__(collection, UsageRecord)


class EnquiryRepository:
    """Repository for `enquiries` supporting public contact submissions, tracking, and admin triage."""

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        self._collection = collection

    def create(self, payload: Enquiry | Mapping[str, Any]) -> Enquiry:
        model = payload if isinstance(payload, Enquiry) else Enquiry.model_validate(dict(payload))
        doc = model.to_mongo(exclude_none=True)
        res = self._collection.insert_one(doc)
        doc["_id"] = res.inserted_id
        return Enquiry.from_mongo(doc)

    def find_by_enquiry_id(self, enquiry_id: str) -> Enquiry | None:
        cleaned = (enquiry_id or "").strip().upper()
        if not cleaned:
            return None
        doc = self._collection.find_one({"enquiry_id": cleaned})
        return Enquiry.from_mongo(doc) if doc is not None else None

    def find_for_tracking(self, enquiry_id: str, email: str) -> Enquiry | None:
        """Strictly require matching `enquiry_id` AND `email` for public tracking."""
        cleaned_id = (enquiry_id or "").strip().upper()
        cleaned_email = (email or "").strip().lower()
        if not cleaned_id or not cleaned_email:
            return None
        doc = self._collection.find_one({"enquiry_id": cleaned_id, "email": cleaned_email})
        return Enquiry.from_mongo(doc) if doc is not None else None

    def find_many(
        self,
        *,
        organization_id: str | ObjectId | None = None,
        filters: Mapping[str, Any] | None = None,
        limit: int = 100,
        skip: int = 0,
    ) -> list[Enquiry]:
        query: dict[str, Any] = dict(filters) if filters else {}
        if organization_id is not None:
            query["organization_id"] = coerce_object_id(organization_id, "organization_id")
        cursor = (
            self._collection.find(query)
            .sort([("created_at", DESCENDING)])
            .skip(max(0, skip))
            .limit(max(1, min(limit, 500)))
        )
        return [Enquiry.from_mongo(doc) for doc in cursor]

    def count(self, filters: Mapping[str, Any] | None = None) -> int:
        query = dict(filters) if filters else {}
        return int(self._collection.count_documents(query))

    def paginate(
        self,
        *,
        filters: Mapping[str, Any] | None = None,
        page: int = 1,
        page_size: int = 15,
    ) -> PaginatedResult[Enquiry]:
        safe_page = max(1, page)
        safe_size = max(1, min(page_size, 100))
        total = self.count(filters)
        total_pages = max(1, math.ceil(total / safe_size)) if total > 0 else 0
        skip = (safe_page - 1) * safe_size
        items = self.find_many(filters=filters, limit=safe_size, skip=skip)
        return PaginatedResult(
            items=items,
            total=total,
            page=safe_page,
            page_size=safe_size,
            total_pages=total_pages,
            has_next=safe_page < total_pages,
            has_prev=safe_page > 1 and total_pages > 0,
        )

    def update_by_enquiry_id(
        self,
        enquiry_id: str,
        updates: Mapping[str, Any],
    ) -> Enquiry | None:
        cleaned = (enquiry_id or "").strip().upper()
        if not cleaned:
            return None
        patch = dict(updates)
        patch["updated_at"] = utc_now()
        result = self._collection.update_one({"enquiry_id": cleaned}, {"$set": patch})
        if int(getattr(result, "matched_count", 0)) == 0:
            return None
        return self.find_by_enquiry_id(cleaned)
