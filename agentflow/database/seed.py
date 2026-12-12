"""Optional idempotent seed script for illustrative demo data (`is_demo=True`).

Every inserted document is explicitly flagged with `is_demo=True` so UI layers
and analytics can separate demo fixtures from real customer data.
"""

from __future__ import annotations

import argparse
import secrets
import sys
from typing import Any

import bcrypt
from bson import ObjectId
from pymongo.database import Database

from config.logging_config import configure_logging, get_logger
from config.settings import load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from models.agent import AgentStatus, AIAgent
from models.conversation import Conversation, ConversationStatus, Message, MessageSender, PriorityLevel
from models.customer import Customer
from models.operations import KnowledgeDocument, Notification
from models.organization import Organization, PlanTier
from models.user import User, UserRole
from models.workflow import Workflow, WorkflowStatus, WorkflowStep

logger = get_logger(__name__)

DEMO_ORG_SLUG = "agentflow-demo-workspace"
DEMO_ADMIN_EMAIL = "demo.admin@agentflow.example"


def build_demo_dataset(
    org_id: ObjectId | None = None,
    demo_password: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Construct validated, `is_demo=True` MongoDB documents across core collections.

    No real customer names, statistics, or production credentials are embedded.
    """
    workspace_id = org_id or ObjectId()
    user_id = ObjectId()
    customer_id = ObjectId()
    agent_id = ObjectId()
    conversation_id = ObjectId()
    workflow_id = ObjectId()

    raw_pw = demo_password or secrets.token_urlsafe(16)
    pw_hash = bcrypt.hashpw(raw_pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    org = Organization(
        id=workspace_id,
        name="AgentFlow Demo Workspace",
        slug=DEMO_ORG_SLUG,
        plan=PlanTier.PRO,
        owner_id=user_id,
        is_demo=True,
    )
    user = User(
        id=user_id,
        organization_id=workspace_id,
        email=DEMO_ADMIN_EMAIL,
        full_name="Demo Workspace Admin",
        password_hash=pw_hash,
        role=UserRole.ORG_ADMIN,
        is_demo=True,
    )
    customer = Customer(
        id=customer_id,
        organization_id=workspace_id,
        full_name="Sample Customer",
        email="sample.customer@example.invalid",
        company="Example Co (DEMO)",
        tags=["demo", "onboarding"],
        is_demo=True,
    )
    agent = AIAgent(
        id=agent_id,
        organization_id=workspace_id,
        name="Demo Triage Assistant",
        description="Illustrative triage agent seeded for UI and workflow testing.",
        role_type="triage",
        system_prompt="You are an illustrative demo support assistant.",
        status=AgentStatus.ACTIVE,
        is_demo=True,
    )
    workflow = Workflow(
        id=workflow_id,
        organization_id=workspace_id,
        name="Demo Intake Routing",
        description="Illustrative two-step routing workflow.",
        trigger_type="conversation_created",
        status=WorkflowStatus.ACTIVE,
        is_active=True,
        steps=[
            WorkflowStep(
                step_id="step_1",
                name="Classify Intent",
                step_type="agent_call",
                agent_id=agent_id,
                next_step_id="step_2",
            ),
            WorkflowStep(
                step_id="step_2",
                name="Draft Reply",
                step_type="agent_call",
                agent_id=agent_id,
                next_step_id=None,
            ),
        ],
        is_demo=True,
    )
    conversation = Conversation(
        id=conversation_id,
        organization_id=workspace_id,
        customer_id=customer_id,
        assigned_agent_id=agent_id,
        subject="[DEMO] Onboarding workspace checklist",
        summary="Illustrative seeded thread demonstrating schema layout.",
        status=ConversationStatus.OPEN,
        priority=PriorityLevel.MEDIUM,
        is_demo=True,
    )
    message = Message(
        organization_id=workspace_id,
        conversation_id=conversation_id,
        sender_type=MessageSender.CUSTOMER,
        sender_id=customer_id,
        content="[DEMO] Hello, where can I configure workspace roles?",
        is_demo=True,
    )
    kb_doc = KnowledgeDocument(
        organization_id=workspace_id,
        title="[DEMO] Workspace Role Reference",
        content="Illustrative demo knowledge article describing owner, admin, and member roles.",
        tags=["demo", "roles"],
        is_demo=True,
    )
    notification = Notification(
        organization_id=workspace_id,
        user_id=user_id,
        title="[DEMO] Demo Workspace Initialized",
        body="Illustrative demo records were seeded with is_demo=True.",
        level="info",
        is_demo=True,
    )

    dataset: dict[str, list[dict[str, Any]]] = {
        col.ORGANIZATIONS: [org.to_mongo()],
        col.USERS: [user.to_mongo()],
        col.CUSTOMERS: [customer.to_mongo()],
        col.AI_AGENTS: [agent.to_mongo()],
        col.WORKFLOWS: [workflow.to_mongo()],
        col.CONVERSATIONS: [conversation.to_mongo()],
        col.MESSAGES: [message.to_mongo()],
        col.KNOWLEDGE_DOCUMENTS: [kb_doc.to_mongo()],
        col.NOTIFICATIONS: [notification.to_mongo()],
    }

    # Defensive invariant check: every single record must have is_demo=True
    for coll_name, docs in dataset.items():
        for doc in docs:
            if doc.get("is_demo") is not True:
                raise AssertionError(f"Seed document in {coll_name} missing is_demo=True")

    return dataset


def seed_demo_data(
    db: Database | None = None,
    db_name: str | None = None,
    use_test_db: bool = False,
) -> dict[str, int]:
    """Idempotently insert illustrative `is_demo=True` fixtures into MongoDB."""
    target_db = db if db is not None else get_database(db_name=db_name, use_test_db=use_test_db)

    existing_org = target_db[col.ORGANIZATIONS].find_one({"slug": DEMO_ORG_SLUG, "is_demo": True})
    if existing_org is not None:
        logger.info("Demo workspace '%s' already seeded in '%s'; skipping.", DEMO_ORG_SLUG, target_db.name)
        return {"skipped_existing": 1}

    dataset = build_demo_dataset()
    inserted_counts: dict[str, int] = {}
    for collection_name, docs in dataset.items():
        if not docs:
            continue
        result = target_db[collection_name].insert_many(docs)
        inserted_counts[collection_name] = len(result.inserted_ids)

    logger.info("Seeded demo dataset into '%s': %s", target_db.name, inserted_counts)
    return inserted_counts


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m database.seed`."""
    parser = argparse.ArgumentParser(description="Seed optional DEMO records (is_demo=True).")
    parser.add_argument("--db-name", default=None, help="Optional database name override.")
    parser.add_argument("--test-db", action="store_true", help="Seed into MONGODB_TEST_DB_NAME.")
    args = parser.parse_args(argv)

    settings = load_settings(require_secrets=False)
    configure_logging(settings.log_level)

    try:
        counts = seed_demo_data(db_name=args.db_name, use_test_db=args.test_db)
        print(f"[OK] Demo seed result: {counts}")
        return 0
    except DatabaseConnectionError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
