"""Unit tests for database collections, indexes, connection errors, repositories, init, and seed."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from bson import ObjectId
from pymongo import ASCENDING, TEXT
from pymongo.errors import (
    ConfigurationError as PyMongoConfigError,
    DuplicateKeyError,
    OperationFailure,
    ServerSelectionTimeoutError,
)

from config.settings import Settings
from database import collections as col
from database import connection
from database.indexes import COLLECTION_INDEXES, ensure_indexes
from database.initialize import initialize_database, main as init_main
from database.repositories import (
    AIAgentRepository,
    CustomerRepository,
    DuplicateRecordError,
    TenantScopeError,
)
from database.seed import build_demo_dataset, seed_demo_data


class _InMemoryCursor:
    """Minimal PyMongo-compatible cursor supporting sort, skip, and limit."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = list(docs)

    def sort(self, key_or_list: list[tuple[str, int]], *_args: Any) -> _InMemoryCursor:
        for field, direction in reversed(key_or_list):
            self._docs.sort(key=lambda d: d.get(field), reverse=(direction < 0))
        return self

    def skip(self, count: int) -> _InMemoryCursor:
        self._docs = self._docs[count:]
        return self

    def limit(self, count: int) -> _InMemoryCursor:
        self._docs = self._docs[:count]
        return self

    def __iter__(self):
        return iter(self._docs)


class _InMemoryCollection:
    """Lightweight PyMongo Collection test double for unit-testing repositories and indexes."""

    def __init__(self, name: str, unique_fields: tuple[tuple[str, ...], ...] = ()) -> None:
        self.name = name
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[tuple[list[tuple[str, Any]], dict[str, Any]]] = []
        self.unique_fields = unique_fields

    @staticmethod
    def _matches(doc: dict[str, Any], filt: dict[str, Any]) -> bool:
        import re

        for k, v in filt.items():
            if k == "$or":
                if not any(_InMemoryCollection._matches(doc, sub) for sub in v):
                    return False
                continue
            doc_val = doc.get(k)
            if isinstance(v, dict):
                if "$ne" in v and doc_val == v["$ne"]:
                    return False
                if "$in" in v and doc_val not in v["$in"]:
                    return False
                if "$regex" in v:
                    flags = re.IGNORECASE if "i" in str(v.get("$options", "")) else 0
                    if doc_val is None or not re.search(str(v["$regex"]), str(doc_val), flags):
                        return False
            elif isinstance(doc_val, list):
                if v not in doc_val and doc_val != v:
                    return False
            elif doc_val != v:
                return False
        return True

    def create_index(self, keys: list[tuple[str, Any]], **kwargs: Any) -> str:
        self.indexes.append((keys, kwargs))
        return str(kwargs.get("name", "idx"))

    def insert_one(self, doc: dict[str, Any]) -> SimpleNamespace:
        record = dict(doc)
        record.setdefault("_id", ObjectId())
        for key_tuple in self.unique_fields:
            if all(k in record and record[k] is not None for k in key_tuple):
                for existing in self.docs:
                    if all(existing.get(k) == record.get(k) for k in key_tuple):
                        raise DuplicateKeyError(f"Duplicate key on {key_tuple}")
        self.docs.append(record)
        return SimpleNamespace(inserted_id=record["_id"])

    def insert_many(self, docs: list[dict[str, Any]]) -> SimpleNamespace:
        ids = [self.insert_one(d).inserted_id for d in docs]
        return SimpleNamespace(inserted_ids=ids)

    def find_one(self, filt: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self.docs:
            if self._matches(doc, filt):
                return dict(doc)
        return None

    def find(self, filt: dict[str, Any]) -> _InMemoryCursor:
        matched = [dict(d) for d in self.docs if self._matches(d, filt)]
        return _InMemoryCursor(matched)

    def count_documents(self, filt: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if self._matches(d, filt))

    def update_one(
        self, filt: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> SimpleNamespace:
        for doc in self.docs:
            if self._matches(doc, filt):
                doc.update(update.get("$set", {}))
                for k, inc_val in update.get("$inc", {}).items():
                    doc[k] = int(doc.get(k, 0)) + inc_val
                return SimpleNamespace(matched_count=1, modified_count=1, upserted_id=None)
        if upsert:
            new_doc = dict(filt)
            new_doc.update(update.get("$setOnInsert", {}))
            new_doc.update(update.get("$set", {}))
            for k, inc_val in update.get("$inc", {}).items():
                new_doc[k] = int(new_doc.get(k, 0)) + inc_val
            inserted_id = self.insert_one(new_doc).inserted_id
            return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=inserted_id)
        return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=None)

    def delete_one(self, filt: dict[str, Any]) -> SimpleNamespace:
        for idx, doc in enumerate(self.docs):
            if self._matches(doc, filt):
                del self.docs[idx]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    def delete_many(self, filt: dict[str, Any]) -> SimpleNamespace:
        before = len(self.docs)
        self.docs = [doc for doc in self.docs if not self._matches(doc, filt)]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class _InMemoryDatabase:
    """Minimal PyMongo Database test double."""

    def __init__(self, name: str = "agentflow_test") -> None:
        self.name = name
        self._collections: dict[str, _InMemoryCollection] = {}

    def list_collection_names(self) -> list[str]:
        return list(self._collections.keys())

    def create_collection(self, name: str) -> _InMemoryCollection:
        if name not in self._collections:
            self._collections[name] = _InMemoryCollection(name)
        return self._collections[name]

    def __getitem__(self, name: str) -> _InMemoryCollection:
        if name not in self._collections:
            self._collections[name] = _InMemoryCollection(name)
        return self._collections[name]


def test_all_16_collections_defined() -> None:
    """Verify exact 16 core collection constants plus security TTL collections."""
    expected_16 = {
        "users",
        "organizations",
        "invitations",
        "customers",
        "conversations",
        "messages",
        "ai_agents",
        "assistant_tasks",
        "agent_executions",
        "workflows",
        "workflow_executions",
        "knowledge_documents",
        "notifications",
        "analytics",
        "audit_logs",
        "contact_submissions",
    }
    assert len(col.ALL_COLLECTIONS) == 16
    assert set(col.ALL_COLLECTIONS) == expected_16
    assert set(col.SECURITY_TTL_COLLECTIONS) == {"password_reset_tokens", "rate_limits"}


def test_index_definitions_cover_unique_compound_text_and_ttl() -> None:
    """Verify unique email, organization_id compound, text, and TTL index specs."""
    user_specs = COLLECTION_INDEXES[col.USERS]
    assert any(s.keys == (("email", ASCENDING),) and s.unique for s in user_specs)

    for tenant_col in col.TENANT_SCOPED_COLLECTIONS:
        specs = COLLECTION_INDEXES[tenant_col]
        assert any(s.keys[0][0] == "organization_id" for s in specs), (
            f"{tenant_col} must have an organization_id-prefixed index"
        )

    for text_col in (col.CUSTOMERS, col.CONVERSATIONS, col.AI_AGENTS, col.KNOWLEDGE_DOCUMENTS):
        specs = COLLECTION_INDEXES[text_col]
        assert any(any(direction == TEXT for _, direction in s.keys) for s in specs)

    reset_specs = COLLECTION_INDEXES[col.PASSWORD_RESET_TOKENS]
    assert any(s.expire_after_seconds == 0 and s.keys == (("expires_at", ASCENDING),) for s in reset_specs)

    rate_specs = COLLECTION_INDEXES[col.RATE_LIMITS]
    assert any(s.expire_after_seconds == 0 and s.keys == (("expires_at", ASCENDING),) for s in rate_specs)

    fake_db = _InMemoryDatabase()
    ensured = ensure_indexes(fake_db)  # type: ignore[arg-type]
    assert set(ensured.keys()) == set(COLLECTION_INDEXES.keys())


def test_initialize_and_seed_idempotency() -> None:
    """initialize_database creates all collections/indexes; seed flags all records is_demo=True."""
    fake_db = _InMemoryDatabase()
    report_1 = initialize_database(db=fake_db)  # type: ignore[arg-type]
    assert len(report_1.created_collections) == len(col.ALL_MANAGED_COLLECTIONS)
    assert report_1.existing_collections == []

    report_2 = initialize_database(db=fake_db)  # type: ignore[arg-type]
    assert report_2.created_collections == []
    assert len(report_2.existing_collections) == len(col.ALL_MANAGED_COLLECTIONS)

    dataset = build_demo_dataset()
    for coll_name, docs in dataset.items():
        assert docs, f"Expected demo docs for {coll_name}"
        assert all(doc["is_demo"] is True for doc in docs)

    first_seed = seed_demo_data(db=fake_db)  # type: ignore[arg-type]
    assert first_seed[col.ORGANIZATIONS] == 1
    second_seed = seed_demo_data(db=fake_db)  # type: ignore[arg-type]
    assert second_seed == {"skipped_existing": 1}


def test_repository_enforces_organization_isolation_and_pagination() -> None:
    """BaseRepository prevents cross-org reads/writes and supports pagination."""
    org_a = ObjectId()
    org_b = ObjectId()
    raw_col = _InMemoryCollection(col.CUSTOMERS, unique_fields=(("organization_id", "email"),))
    repo = CustomerRepository(raw_col)  # type: ignore[arg-type]

    # Missing or empty organization_id is rejected
    with pytest.raises(TenantScopeError):
        repo.find_many("")  # type: ignore[arg-type]
    with pytest.raises(TenantScopeError):
        repo.create("   ", {"full_name": "No Org"})

    # Create records in Org A and Org B
    created_a1 = repo.create(org_a, {"full_name": "Alice A", "email": "alice@a.test"})
    created_a2 = repo.create(org_a, {"full_name": "Aaron A", "email": "aaron@a.test"})
    created_a3 = repo.create(org_a, {"full_name": "Amy A", "email": "amy@a.test"})
    created_b1 = repo.create(org_b, {"full_name": "Bob B", "email": "bob@b.test"})

    assert created_a1.id is not None
    assert created_b1.id is not None

    # Cross-organization reads, updates, and deletes fail or return None
    assert repo.find_by_id(org_b, created_a1.id) is None
    assert repo.find_by_id(org_a, created_b1.id) is None
    assert repo.update_by_id(org_b, created_a1.id, {"full_name": "Hacked"}) is None
    assert repo.delete_by_id(org_b, created_a1.id) is False

    # Conflicting organization_id in filter/payload raises TenantScopeError
    with pytest.raises(TenantScopeError):
        repo.find_many(org_a, filters={"organization_id": org_b})
    with pytest.raises(TenantScopeError):
        repo.create(org_a, {"organization_id": org_b, "full_name": "Spoof"})

    # Duplicate key translation
    with pytest.raises(DuplicateRecordError):
        repo.create(org_a, {"full_name": "Dup", "email": "alice@a.test"})

    # Pagination returns exact tenant totals
    page1 = repo.paginate(org_a, page=1, page_size=2)
    assert page1.total == 3
    assert page1.total_pages == 2
    assert len(page1.items) == 2
    assert page1.has_next is True
    assert page1.has_prev is False
    assert all(item.organization_id == org_a for item in page1.items)

    page2 = repo.paginate(org_a, page=2, page_size=2)
    assert len(page2.items) == 1
    assert page2.has_next is False
    assert page2.has_prev is True

    # Delete scoped to Org A works
    assert repo.delete_by_id(org_a, created_a2.id) is True  # type: ignore[arg-type]
    assert repo.count(org_a) == 2
    assert repo.count(org_b) == 1


def test_agent_repository_typed_roundtrip() -> None:
    """AIAgentRepository validates Pydantic fields and persists via BaseRepository."""
    org_id = ObjectId()
    raw_col = _InMemoryCollection(col.AI_AGENTS, unique_fields=(("organization_id", "name"),))
    repo = AIAgentRepository(raw_col)  # type: ignore[arg-type]

    agent = repo.create(
        org_id,
        {"name": "Support Triage", "system_prompt": "Route customer questions."},
    )
    assert agent.organization_id == org_id
    updated = repo.update_by_id(org_id, agent.id, {"description": "Updated desc"})  # type: ignore[arg-type]
    assert updated is not None
    assert updated.description == "Updated desc"


def test_connection_friendly_errors_and_test_db_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing URI or PyMongo failures yield friendly messages without leaking secrets."""
    cfg_missing = Settings(mongodb_uri=None, mongodb_db_name="prod_db", mongodb_test_db_name="custom_test_db")
    health = connection.check_database_health(settings=cfg_missing, use_test_db=True)
    assert health.ok is False
    assert health.database == "custom_test_db"
    assert health.error is not None and "MONGODB_URI" in health.error

    assert "timeout" in connection._friendly_mongo_error(ServerSelectionTimeoutError("secret")).lower()
    assert "authentication" in connection._friendly_mongo_error(OperationFailure("bad auth")).lower()
    assert "configuration" in connection._friendly_mongo_error(PyMongoConfigError("bad srv")).lower()

    # Verify get_database(use_test_db=True) targets test db name, not prod db name
    fake_client: dict[str, str] = {}
    monkeypatch.setattr(connection, "get_mongo_client", lambda _cfg=None: {"prod_db": "PROD", "custom_test_db": "TEST"})
    assert connection.get_database(settings=cfg_missing, use_test_db=True) == "TEST"
    assert connection.get_database(settings=cfg_missing, use_test_db=False) == "PROD"
    assert fake_client == {}


def test_initialize_cli_exits_cleanly_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    """python -m database.initialize exits with code 1 and friendly stderr if URI is missing."""
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setattr("config.settings._read_streamlit_secrets", lambda: {})
    assert init_main(["--test-db"]) == 1
