"""Cached MongoDB Atlas connection management, pooling, timeouts, and health checks."""

from __future__ import annotations

import time
from dataclasses import dataclass

import streamlit as st
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import (
    ConfigurationError as PyMongoConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

from config.logging_config import get_logger
from config.settings import ConfigurationError, Settings, load_settings

logger = get_logger(__name__)

DEFAULT_MAX_POOL_SIZE = 50
DEFAULT_MIN_POOL_SIZE = 2
DEFAULT_MAX_IDLE_TIME_MS = 60_000
DEFAULT_SERVER_SELECTION_TIMEOUT_MS = 5_000
DEFAULT_CONNECT_TIMEOUT_MS = 5_000
DEFAULT_SOCKET_TIMEOUT_MS = 10_000


class DatabaseConnectionError(RuntimeError):
    """Raised with user-friendly guidance when MongoDB Atlas cannot be reached."""


@dataclass(frozen=True, slots=True)
class DatabaseHealth:
    """Result of a MongoDB Atlas ping health check."""

    ok: bool
    database: str
    latency_ms: float | None
    message: str
    error: str | None = None


@st.cache_resource(show_spinner=False)
def _create_cached_mongo_client(
    mongodb_uri: str,
    max_pool_size: int = DEFAULT_MAX_POOL_SIZE,
    min_pool_size: int = DEFAULT_MIN_POOL_SIZE,
    max_idle_time_ms: int = DEFAULT_MAX_IDLE_TIME_MS,
    server_selection_timeout_ms: int = DEFAULT_SERVER_SELECTION_TIMEOUT_MS,
    connect_timeout_ms: int = DEFAULT_CONNECT_TIMEOUT_MS,
    socket_timeout_ms: int = DEFAULT_SOCKET_TIMEOUT_MS,
) -> MongoClient:
    """Create and cache a pooled, timeout-configured PyMongo MongoClient."""
    logger.info(
        "Initializing cached MongoClient (maxPoolSize=%s, minPoolSize=%s, serverSelectionTimeoutMS=%s).",
        max_pool_size,
        min_pool_size,
        server_selection_timeout_ms,
    )
    return MongoClient(
        mongodb_uri,
        maxPoolSize=max_pool_size,
        minPoolSize=min_pool_size,
        maxIdleTimeMS=max_idle_time_ms,
        serverSelectionTimeoutMS=server_selection_timeout_ms,
        connectTimeoutMS=connect_timeout_ms,
        socketTimeoutMS=socket_timeout_ms,
        retryWrites=True,
        tz_aware=True,
        appname="AgentFlow",
    )


def _friendly_mongo_error(exc: Exception) -> str:
    """Translate PyMongo exceptions into actionable messages without leaking credentials."""
    if isinstance(exc, ServerSelectionTimeoutError):
        return (
            "Could not reach MongoDB Atlas before timeout. Verify your network "
            "connection, Atlas cluster status, and IP Access List allowlist."
        )
    if isinstance(exc, OperationFailure):
        return (
            "MongoDB Atlas authentication or permission failed. Verify your "
            "MONGODB_URI username, password, and database roles."
        )
    if isinstance(exc, PyMongoConfigurationError):
        return (
            "Invalid MongoDB connection configuration. Check that MONGODB_URI "
            "is a valid mongodb+srv:// or mongodb:// URI and DNS SRV lookup works."
        )
    return f"Unexpected MongoDB connection error ({type(exc).__name__})."


def get_mongo_client(settings: Settings | None = None) -> MongoClient:
    """Return the cached PyMongo MongoClient using validated environment settings.

    Raises:
        DatabaseConnectionError: If MONGODB_URI is missing or client construction fails.
    """
    cfg = settings or load_settings(require_secrets=False)
    try:
        cfg.require("MONGODB_URI")
    except ConfigurationError as exc:
        raise DatabaseConnectionError(str(exc)) from exc

    assert cfg.mongodb_uri is not None
    try:
        return _create_cached_mongo_client(cfg.mongodb_uri.get_secret_value())
    except PyMongoError as exc:
        friendly = _friendly_mongo_error(exc)
        logger.error("Failed to create MongoClient: %s", friendly)
        raise DatabaseConnectionError(friendly) from exc


def get_database(
    db_name: str | None = None,
    settings: Settings | None = None,
    use_test_db: bool = False,
) -> Database:
    """Return a PyMongo Database handle for the requested or configured database."""
    cfg = settings or load_settings(require_secrets=False)
    target_name = db_name or (cfg.mongodb_test_db_name if use_test_db else cfg.mongodb_db_name)
    client = get_mongo_client(cfg)
    return client[target_name]


def check_database_health(
    db_name: str | None = None,
    settings: Settings | None = None,
    use_test_db: bool = False,
) -> DatabaseHealth:
    """Ping MongoDB Atlas and return a safe `DatabaseHealth` status summary."""
    cfg = settings or load_settings(require_secrets=False)
    target_name = db_name or (cfg.mongodb_test_db_name if use_test_db else cfg.mongodb_db_name)
    start = time.perf_counter()
    try:
        client = get_mongo_client(cfg)
        client.admin.command("ping")
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return DatabaseHealth(
            ok=True,
            database=target_name,
            latency_ms=elapsed_ms,
            message=f"Connected to MongoDB database '{target_name}' ({elapsed_ms} ms).",
        )
    except DatabaseConnectionError as exc:
        return DatabaseHealth(
            ok=False,
            database=target_name,
            latency_ms=None,
            message="MongoDB connection check failed.",
            error=str(exc),
        )
    except PyMongoError as exc:
        friendly = _friendly_mongo_error(exc)
        logger.warning("Database health check failed: %s", friendly)
        return DatabaseHealth(
            ok=False,
            database=target_name,
            latency_ms=None,
            message="MongoDB health ping failed.",
            error=friendly,
        )
