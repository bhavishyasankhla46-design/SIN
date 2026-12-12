"""Seven specialized read-only AgentFlow agents and organization registry helpers."""

from __future__ import annotations

from typing import Any, Literal

from bson import ObjectId
from pydantic import BaseModel, Field
from pymongo.database import Database

from ai.base_agent import BaseAgent, ReadOnlyOrgToolbox
from config.permissions import require_permission
from database import collections as col
from database.connection import get_database
from database.repositories import AIAgentRepository, AuditLogRepository, coerce_object_id
from models.agent import AgentStatus, AIAgent
from models.user import UserRole

# ---------------------------------------------------------------------------
# 1. Customer Support Agent
# ---------------------------------------------------------------------------


class CustomerSupportInput(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    customer_id: str | None = None
    conversation_id: str | None = None
    tone: str = "helpful and concise"


class CustomerSupportOutput(BaseModel):
    suggested_reply: str
    recommended_action: str
    needs_human_escalation: bool = False
    confidence_note: str = ""


class CustomerSupportAgent(BaseAgent[CustomerSupportInput, CustomerSupportOutput]):
    agent_key = "customer_support"
    default_name = "Customer Support Agent"
    default_description = "Drafts empathetic, policy-grounded replies and recommends next support actions."
    role_type = "support"
    default_system_prompt = (
        "You are AgentFlow's Customer Support Agent. Draft clear, accurate, empathetic replies "
        "grounded strictly in the provided conversation and knowledge context. Never invent policies."
    )
    allowed_tools = ("get_customer_summary", "get_conversation_summary", "search_knowledge")
    input_model = CustomerSupportInput
    output_model = CustomerSupportOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: CustomerSupportInput,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {}
        if parsed_input.customer_id and "get_customer_summary" in allowed_tools:
            ctx["customer"] = toolbox.call_tool(
                "get_customer_summary", allowed_tools, customer_id=parsed_input.customer_id
            )
        if parsed_input.conversation_id and "get_conversation_summary" in allowed_tools:
            ctx["conversation"] = toolbox.call_tool(
                "get_conversation_summary", allowed_tools, conversation_id=parsed_input.conversation_id
            )
        if "search_knowledge" in allowed_tools:
            ctx["knowledge"] = toolbox.call_tool(
                "search_knowledge", allowed_tools, query=parsed_input.query[:120], limit=3
            )
        return ctx


# ---------------------------------------------------------------------------
# 2. Sentiment Analysis Agent
# ---------------------------------------------------------------------------


class SentimentInput(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    conversation_id: str | None = None


class SentimentOutput(BaseModel):
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    urgency: Literal["low", "medium", "high", "critical"]
    escalation_recommended: bool = False
    key_signals: list[str] = Field(default_factory=list)


class SentimentAnalysisAgent(BaseAgent[SentimentInput, SentimentOutput]):
    agent_key = "sentiment_analysis"
    default_name = "Sentiment Analysis Agent"
    default_description = "Classifies customer tone, urgency level, and whether human escalation is warranted."
    role_type = "sentiment"
    default_system_prompt = (
        "You are AgentFlow's Sentiment Analysis Agent. Classify customer sentiment "
        "(positive, neutral, negative, or frustrated), urgency (low, medium, high, critical), "
        "and whether escalation is recommended based strictly on the provided message text."
    )
    allowed_tools = ("get_conversation_summary",)
    input_model = SentimentInput
    output_model = SentimentOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: SentimentInput,
    ) -> dict[str, Any]:
        if parsed_input.conversation_id and "get_conversation_summary" in allowed_tools:
            return {
                "conversation": toolbox.call_tool(
                    "get_conversation_summary",
                    allowed_tools,
                    conversation_id=parsed_input.conversation_id,
                )
            }
        return {}


# ---------------------------------------------------------------------------
# 3. Sales Agent
# ---------------------------------------------------------------------------


class SalesInput(BaseModel):
    inquiry: str = Field(min_length=1, max_length=4000)
    customer_id: str | None = None
    company: str | None = None


class SalesOutput(BaseModel):
    qualification_tier: Literal["early", "qualified", "enterprise_prospect"]
    recommended_plan: Literal["Starter", "Professional", "Enterprise"]
    next_steps: list[str] = Field(default_factory=list)
    draft_response: str


class SalesAgent(BaseAgent[SalesInput, SalesOutput]):
    agent_key = "sales"
    default_name = "Sales Agent"
    default_description = "Qualifies inbound product inquiries and recommends appropriate workspace tiers."
    role_type = "sales"
    default_system_prompt = (
        "You are AgentFlow's Sales Agent. Qualify inbound commercial inquiries honestly, "
        "recommend Starter, Professional, or Enterprise based on stated requirements, and propose clear next steps."
    )
    allowed_tools = ("get_customer_summary", "search_knowledge")
    input_model = SalesInput
    output_model = SalesOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: SalesInput,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {}
        if parsed_input.customer_id and "get_customer_summary" in allowed_tools:
            ctx["customer"] = toolbox.call_tool(
                "get_customer_summary", allowed_tools, customer_id=parsed_input.customer_id
            )
        return ctx


# ---------------------------------------------------------------------------
# 4. Analytics Agent
# ---------------------------------------------------------------------------


class AnalyticsInput(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    include_demo: bool = False


class AnalyticsOutput(BaseModel):
    summary: str
    key_observations: list[str] = Field(default_factory=list)
    metrics_referenced: dict[str, Any] = Field(default_factory=dict)
    caveats: str = ""


class AnalyticsAgent(BaseAgent[AnalyticsInput, AnalyticsOutput]):
    agent_key = "analytics"
    default_name = "Analytics Agent"
    default_description = "Interprets real organization-scoped KPIs and recent conversation metrics."
    role_type = "analytics"
    default_system_prompt = (
        "You are AgentFlow's Analytics Agent. Summarize only the real metrics provided in the "
        "scoped workspace context. Never invent numbers or extrapolate unmeasured statistics."
    )
    allowed_tools = ("get_overview_metrics", "list_recent_conversations")
    input_model = AnalyticsInput
    output_model = AnalyticsOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: AnalyticsInput,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {}
        if "get_overview_metrics" in allowed_tools:
            ctx["overview_metrics"] = toolbox.call_tool(
                "get_overview_metrics", allowed_tools, include_demo=parsed_input.include_demo
            )
        if "list_recent_conversations" in allowed_tools:
            ctx["recent_conversations"] = toolbox.call_tool(
                "list_recent_conversations", allowed_tools, limit=5
            )
        return ctx


# ---------------------------------------------------------------------------
# 5. Email Agent
# ---------------------------------------------------------------------------


class EmailInput(BaseModel):
    objective: str = Field(min_length=1, max_length=2000)
    recipient_name: str = "Customer"
    customer_id: str | None = None
    context: str = ""


class EmailOutput(BaseModel):
    email_subject: str
    email_body: str
    requires_send_approval: bool = True


class EmailAgent(BaseAgent[EmailInput, EmailOutput]):
    agent_key = "email"
    default_name = "Email Agent"
    default_description = "Drafts structured outbound customer emails for human approval before sending."
    role_type = "email"
    default_system_prompt = (
        "You are AgentFlow's Email Agent. Draft clear, polite customer emails. Always mark "
        "outbound email delivery as requiring explicit human approval."
    )
    allowed_tools = ("get_customer_summary", "search_knowledge")
    input_model = EmailInput
    output_model = EmailOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: EmailInput,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {}
        if parsed_input.customer_id and "get_customer_summary" in allowed_tools:
            ctx["customer"] = toolbox.call_tool(
                "get_customer_summary", allowed_tools, customer_id=parsed_input.customer_id
            )
        return ctx


# ---------------------------------------------------------------------------
# 6. Knowledge Base Agent
# ---------------------------------------------------------------------------


class KnowledgeInput(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=3, ge=1, le=5)


class KnowledgeOutput(BaseModel):
    answer: str
    cited_titles: list[str] = Field(default_factory=list)
    knowledge_gaps: str = ""


class KnowledgeBaseAgent(BaseAgent[KnowledgeInput, KnowledgeOutput]):
    agent_key = "knowledge_base"
    default_name = "Knowledge Base Agent"
    default_description = "Searches organization knowledge documents and answers with explicit document citations."
    role_type = "knowledge"
    default_system_prompt = (
        "You are AgentFlow's Knowledge Base Agent. Answer using only the retrieved organization "
        "documents and explicitly list cited document titles or note when knowledge is missing."
    )
    allowed_tools = ("search_knowledge",)
    input_model = KnowledgeInput
    output_model = KnowledgeOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: KnowledgeInput,
    ) -> dict[str, Any]:
        if "search_knowledge" in allowed_tools:
            return {
                "knowledge": toolbox.call_tool(
                    "search_knowledge",
                    allowed_tools,
                    query=parsed_input.question[:120],
                    limit=parsed_input.limit,
                )
            }
        return {}


# ---------------------------------------------------------------------------
# 7. Workflow Automation Agent
# ---------------------------------------------------------------------------


class WorkflowAutomationInput(BaseModel):
    goal: str = Field(min_length=1, max_length=2000)
    trigger_context: str = ""


class WorkflowAutomationOutput(BaseModel):
    recommended_workflow_name: str
    trigger_type: str
    proposed_steps: list[str] = Field(default_factory=list)
    requires_approval: bool = True


class WorkflowAutomationAgent(BaseAgent[WorkflowAutomationInput, WorkflowAutomationOutput]):
    agent_key = "workflow_automation"
    default_name = "Workflow Automation Agent"
    default_description = "Designs multi-step automation blueprints and flags changes for human approval."
    role_type = "workflow"
    default_system_prompt = (
        "You are AgentFlow's Workflow Automation Agent. Propose structured, safe multi-step "
        "workflows for customer experience operations and mark workflow activation for approval."
    )
    allowed_tools = ("list_recent_conversations", "get_overview_metrics")
    input_model = WorkflowAutomationInput
    output_model = WorkflowAutomationOutput

    def gather_read_only_context(
        self,
        *,
        toolbox: ReadOnlyOrgToolbox,
        allowed_tools: frozenset[str],
        parsed_input: WorkflowAutomationInput,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {}
        if "list_recent_conversations" in allowed_tools:
            ctx["recent_conversations"] = toolbox.call_tool(
                "list_recent_conversations", allowed_tools, limit=3
            )
        return ctx


SEVEN_AGENTS: tuple[BaseAgent[Any, Any], ...] = (
    CustomerSupportAgent(),
    SentimentAnalysisAgent(),
    SalesAgent(),
    AnalyticsAgent(),
    EmailAgent(),
    KnowledgeBaseAgent(),
    WorkflowAutomationAgent(),
)

AGENT_REGISTRY: dict[str, BaseAgent[Any, Any]] = {
    agent.agent_key: agent for agent in SEVEN_AGENTS
}


def ensure_seven_agents_for_org(
    *,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[AIAgent]:
    """Ensure all 7 specialized agents exist in `ai_agents` for `organization_id`."""
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    return [agent.ensure_persisted(db=target_db, organization_id=org_oid) for agent in SEVEN_AGENTS]


def list_org_agents(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[AIAgent]:
    """Ensure and list all specialized AI agents scoped to `organization_id`."""
    require_permission(actor_role, "agents:read")
    target_db = db if db is not None else get_database()
    ensure_seven_agents_for_org(organization_id=organization_id, db=target_db)
    return AIAgentRepository(target_db[col.AI_AGENTS]).find_many(
        organization_id,
        limit=100,
    )


def update_org_agent_settings(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    agent_id: str | ObjectId,
    status: AgentStatus | str,
    model_name: str,
    temperature: float,
    system_prompt: str,
    db: Database | None = None,
) -> AIAgent | None:
    """Update an organization agent's status, model, temperature, and prompt with audit log."""
    require_permission(actor_role, "agents:manage")
    target_db = db if db is not None else get_database()
    org_oid = coerce_object_id(organization_id, "organization_id")
    agent_oid = coerce_object_id(agent_id, "agent_id")
    actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
    status_enum = AgentStatus(status) if not isinstance(status, AgentStatus) else status

    updated = AIAgentRepository(target_db[col.AI_AGENTS]).update_by_id(
        org_oid,
        agent_oid,
        {
            "status": status_enum.value,
            "model_name": model_name.strip() or "gpt-4o-mini",
            "temperature": max(0.0, min(2.0, float(temperature))),
            "system_prompt": system_prompt.strip(),
        },
    )
    if updated is not None:
        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "ai_agent.updated",
                "resource_type": "ai_agent",
                "resource_id": str(agent_oid),
                "details": {"status": status_enum.value, "model_name": updated.model_name},
            },
        )
    return updated
