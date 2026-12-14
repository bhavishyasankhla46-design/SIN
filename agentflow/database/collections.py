"""Canonical MongoDB collection name constants for AgentFlow."""

from __future__ import annotations

# Core 16 application collections
USERS: str = "users"
ORGANIZATIONS: str = "organizations"
INVITATIONS: str = "invitations"
CUSTOMERS: str = "customers"
CONVERSATIONS: str = "conversations"
MESSAGES: str = "messages"
AI_AGENTS: str = "ai_agents"
ASSISTANT_TASKS: str = "assistant_tasks"
AGENT_EXECUTIONS: str = "agent_executions"
WORKFLOWS: str = "workflows"
WORKFLOW_EXECUTIONS: str = "workflow_executions"
KNOWLEDGE_DOCUMENTS: str = "knowledge_documents"
NOTIFICATIONS: str = "notifications"
ANALYTICS: str = "analytics"
AUDIT_LOGS: str = "audit_logs"
CONTACT_SUBMISSIONS: str = "contact_submissions"

ALL_COLLECTIONS: tuple[str, ...] = (
    USERS,
    ORGANIZATIONS,
    INVITATIONS,
    CUSTOMERS,
    CONVERSATIONS,
    MESSAGES,
    AI_AGENTS,
    ASSISTANT_TASKS,
    AGENT_EXECUTIONS,
    WORKFLOWS,
    WORKFLOW_EXECUTIONS,
    KNOWLEDGE_DOCUMENTS,
    NOTIFICATIONS,
    ANALYTICS,
    AUDIT_LOGS,
    CONTACT_SUBMISSIONS,
)

# Tenant-owned collections where every query must include `organization_id`
TENANT_SCOPED_COLLECTIONS: tuple[str, ...] = (
    USERS,
    INVITATIONS,
    CUSTOMERS,
    CONVERSATIONS,
    MESSAGES,
    AI_AGENTS,
    ASSISTANT_TASKS,
    AGENT_EXECUTIONS,
    WORKFLOWS,
    WORKFLOW_EXECUTIONS,
    KNOWLEDGE_DOCUMENTS,
    NOTIFICATIONS,
    ANALYTICS,
    AUDIT_LOGS,
)

# Dedicated TTL collections for ephemeral security records (prevents accidental deletion of user records)
PASSWORD_RESET_TOKENS: str = "password_reset_tokens"
RATE_LIMITS: str = "rate_limits"

SECURITY_TTL_COLLECTIONS: tuple[str, ...] = (
    PASSWORD_RESET_TOKENS,
    RATE_LIMITS,
)

# Extended SaaS platform collections added for memberships, billing/usage, enquiries, and agent registry
MEMBERSHIPS: str = "memberships"
AGENTS: str = "agents"
ENQUIRIES: str = "enquiries"
SUBSCRIPTIONS: str = "subscriptions"
USAGE_RECORDS: str = "usage_records"

PLATFORM_EXTENSION_COLLECTIONS: tuple[str, ...] = (
    MEMBERSHIPS,
    AGENTS,
    ENQUIRIES,
    SUBSCRIPTIONS,
    USAGE_RECORDS,
)

TENANT_SCOPED_EXTENSION_COLLECTIONS: tuple[str, ...] = (
    MEMBERSHIPS,
    AGENTS,
    SUBSCRIPTIONS,
    USAGE_RECORDS,
)

ALL_MANAGED_COLLECTIONS: tuple[str, ...] = (
    ALL_COLLECTIONS + PLATFORM_EXTENSION_COLLECTIONS + SECURITY_TTL_COLLECTIONS
)
