"""Compatibility re-exports for database connection helpers."""

from database.connection import (
    DatabaseConnectionError,
    DatabaseHealth,
    check_database_health,
    get_database,
    get_mongo_client,
)

__all__ = [
    "DatabaseConnectionError",
    "DatabaseHealth",
    "check_database_health",
    "get_database",
    "get_mongo_client",
]
