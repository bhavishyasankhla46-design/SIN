"""Idempotent MongoDB Atlas database initialization script.

Usage:
    python -m database.initialize
    python -m database.initialize --db-name agentflow_test --seed
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from pymongo.database import Database
from pymongo.errors import CollectionInvalid, PyMongoError

from config.logging_config import configure_logging, get_logger
from config.settings import load_settings
from database.collections import (
    ALL_COLLECTIONS,
    PLATFORM_EXTENSION_COLLECTIONS,
    SECURITY_TTL_COLLECTIONS,
)
from database.connection import DatabaseConnectionError, check_database_health, get_database
from database.indexes import ensure_indexes

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class InitializationReport:
    """Summary of collections and indexes ensured during initialization."""

    database: str
    created_collections: list[str]
    existing_collections: list[str]
    ensured_indexes: dict[str, list[str]]


def ensure_collections(db: Database) -> tuple[list[str], list[str]]:
    """Create all missing core and security TTL collections idempotently."""
    existing = set(db.list_collection_names())
    created: list[str] = []
    already_present: list[str] = []

    for name in (*ALL_COLLECTIONS, *PLATFORM_EXTENSION_COLLECTIONS, *SECURITY_TTL_COLLECTIONS):
        if name in existing:
            already_present.append(name)
            continue
        try:
            db.create_collection(name)
            created.append(name)
            logger.info("Created collection '%s'", name)
        except CollectionInvalid:
            already_present.append(name)
        except PyMongoError as exc:
            raise DatabaseConnectionError(
                f"Failed to create collection '{name}': {exc}"
            ) from exc

    return created, already_present


def initialize_database(
    db: Database | None = None,
    db_name: str | None = None,
    use_test_db: bool = False,
) -> InitializationReport:
    """Ensure all collections and indexes exist on the target MongoDB database."""
    target_db = db if db is not None else get_database(db_name=db_name, use_test_db=use_test_db)
    created, existing = ensure_collections(target_db)
    ensured_indexes = ensure_indexes(target_db)

    logger.info(
        "Database '%s' initialized (%d created, %d existing, %d indexed collections).",
        target_db.name,
        len(created),
        len(existing),
        len(ensured_indexes),
    )
    return InitializationReport(
        database=target_db.name,
        created_collections=created,
        existing_collections=existing,
        ensured_indexes=ensured_indexes,
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m database.initialize`."""
    parser = argparse.ArgumentParser(
        description="Idempotently create AgentFlow MongoDB collections and indexes."
    )
    parser.add_argument(
        "--db-name",
        default=None,
        help="Optional target database name override (defaults to MONGODB_DB_NAME).",
    )
    parser.add_argument(
        "--test-db",
        action="store_true",
        help="Target MONGODB_TEST_DB_NAME instead of MONGODB_DB_NAME.",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Optionally seed illustrative demo records (all flagged is_demo=True).",
    )
    parser.add_argument(
        "--super-admin-email",
        default=None,
        help="Optional Super Admin email (or set SUPER_ADMIN_EMAIL in .env).",
    )
    parser.add_argument(
        "--super-admin-password",
        default=None,
        help="Optional Super Admin password (or set SUPER_ADMIN_PASSWORD in .env).",
    )
    args = parser.parse_args(argv)

    settings = load_settings(require_secrets=False)
    configure_logging(settings.log_level)

    health = check_database_health(
        db_name=args.db_name,
        settings=settings,
        use_test_db=args.test_db,
    )
    if not health.ok:
        logger.error("Health check failed: %s", health.error or health.message)
        print(f"[ERROR] {health.message} {health.error or ''}".strip(), file=sys.stderr)
        return 1

    try:
        report = initialize_database(
            db_name=args.db_name,
            use_test_db=args.test_db,
        )
        print(
            f"[OK] Initialized database '{report.database}': "
            f"{len(report.created_collections)} created, "
            f"{len(report.existing_collections)} already present, "
            f"{sum(len(v) for v in report.ensured_indexes.values())} indexes ensured."
        )
        sa_email = args.super_admin_email or settings.super_admin_email
        sa_pass = args.super_admin_password or (
            settings.super_admin_password.get_secret_value()
            if settings.super_admin_password is not None
            else None
        )
        if sa_email and sa_pass:
            from backend.auth_service import ensure_super_admin

            target_db = get_database(db_name=report.database, settings=settings)
            sa_user = ensure_super_admin(
                db=target_db,
                email=sa_email,
                password=sa_pass,
                full_name=settings.super_admin_name,
            )
            print(f"[OK] Super Admin ensured: {sa_user.email} (role={sa_user.role.value})")
        if args.seed:
            from database.seed import seed_demo_data

            seed_summary = seed_demo_data(
                db_name=report.database,
            )
            print(f"[OK] Demo seed completed (is_demo=True): {seed_summary}")
        return 0
    except DatabaseConnectionError as exc:
        logger.error("Initialization error: %s", exc)
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
