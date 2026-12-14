"""Configurable AI Service: OpenAI-compatible provider, prompt versions, token metering & cost estimates."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeVar

from bson import ObjectId
from pydantic import BaseModel
from pymongo.database import Database

from ai.llm_provider import (
    LLMProvider,
    LLMResponse,
    OpenAIProvider,
    StructuredLLMResponse,
    TokenUsage,
)
from config.logging_config import get_logger
from config.settings import Settings, load_settings
from services.team_service import record_usage_metric

logger = get_logger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

# Configurable USD price per 1M tokens for non-billing cost estimation only.
MODEL_PRICE_PER_1M_TOKENS: dict[str, dict[str, float]] = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
    "gpt-4.1": {"input": 2.00, "output": 8.00},
    "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
    "default": {"input": 0.50, "output": 1.50},
}


@dataclass(frozen=True, slots=True)
class PromptVersionSpec:
    """Versioned system prompt definition managed centrally by AIService."""

    key: str
    version: str
    title: str
    system_prompt: str
    description: str = ""


PROMPT_REGISTRY: dict[str, tuple[PromptVersionSpec, ...]] = {
    "customer_support": (
        PromptVersionSpec(
            key="customer_support",
            version="v1.0",
            title="Customer Support Specialist",
            system_prompt=(
                "You are an empathetic, accurate AgentFlow Customer Support agent. "
                "Resolve customer issues clearly using only verified workspace context. "
                "Flag sensitive actions cleanly for human approval."
            ),
            description="Standard customer support triage and reply drafting.",
        ),
    ),
    "sales": (
        PromptVersionSpec(
            key="sales",
            version="v1.0",
            title="Sales & Expansion Advisor",
            system_prompt=(
                "You are an AgentFlow Sales Advisor. Answer product capability and plan questions "
                "honestly using documented facts, identify next steps, and avoid inventing customers or stats."
            ),
            description="Consultative sales qualification and next-step drafting.",
        ),
    ),
    "lead_qualification": (
        PromptVersionSpec(
            key="lead_qualification",
            version="v1.0",
            title="Lead Qualification Analyst",
            system_prompt=(
                "You evaluate inbound leads across company size, use case, timeline, and fit, "
                "producing concise qualification notes and recommended routing."
            ),
            description="Inbound lead scoring and routing recommendations.",
        ),
    ),
    "research": (
        PromptVersionSpec(
            key="research",
            version="v1.0",
            title="Knowledge & Research Analyst",
            system_prompt=(
                "You synthesize tenant documentation and conversation history accurately. "
                "When source evidence is missing, state explicitly that the information is unavailable."
            ),
            description="Grounded research and knowledge synthesis.",
        ),
    ),
    "workflow_automation": (
        PromptVersionSpec(
            key="workflow_automation",
            version="v1.0",
            title="Workflow Automation Coordinator",
            system_prompt=(
                "You recommend deterministic workflow triggers, priority escalations, and human approval "
                "gates cleanly without executing side effects without authorization."
            ),
            description="Workflow design and escalation automation assistant.",
        ),
    ),
    "inbox_reply_draft": (
        PromptVersionSpec(
            key="inbox_reply_draft",
            version="v1.0",
            title="CX Inbox Reply Drafter",
            system_prompt=(
                "Draft a helpful, concise customer reply based on the conversation history and customer profile. "
                "The human operator will review and edit the draft before sending."
            ),
            description="Draft replies inside the Customer Experience Inbox.",
        ),
    ),
}


def get_prompt_version(key: str, version: str | None = None) -> PromptVersionSpec | None:
    """Retrieve a versioned system prompt by key (latest if `version` is omitted)."""
    versions = PROMPT_REGISTRY.get(key)
    if not versions:
        return None
    if version is None:
        return versions[-1]
    for item in versions:
        if item.version == version:
            return item
    return None


@dataclass(frozen=True, slots=True)
class CostEstimate:
    """Estimated token cost (clearly marked as non-billing estimate)."""

    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_usd: float
    is_estimate: bool = True
    label: str = "estimate"


def estimate_token_cost(
    *,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    price_table: dict[str, dict[str, float]] | None = None,
) -> CostEstimate:
    """Estimate USD cost from configurable price-per-1M-token rates (labeled 'estimate')."""
    table = price_table or MODEL_PRICE_PER_1M_TOKENS
    rates = table.get(model) or table.get("default", {"input": 0.50, "output": 1.50})
    in_cost = (max(0, prompt_tokens) / 1_000_000.0) * float(rates.get("input", 0.50))
    out_cost = (max(0, completion_tokens) / 1_000_000.0) * float(rates.get("output", 1.50))
    total_usd = round(in_cost + out_cost, 6)
    return CostEstimate(
        model=model,
        prompt_tokens=max(0, prompt_tokens),
        completion_tokens=max(0, completion_tokens),
        total_tokens=max(0, prompt_tokens) + max(0, completion_tokens),
        estimated_usd=total_usd,
        is_estimate=True,
        label="estimate",
    )


@dataclass(frozen=True, slots=True)
class AIServiceResult:
    """Unified response returned by `AIService` operations."""

    ok: bool
    status: str  # "ok" | "not_configured" | "demo" | "timeout" | "error"
    content: str = ""
    model: str = ""
    prompt_version: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    cost_estimate: CostEstimate | None = None
    latency_ms: int = 0
    is_demo: bool = False
    error: str | None = None


class AIService:
    """High-level AI abstraction with retries, timeouts, prompt versions, and usage metering."""

    def __init__(
        self,
        *,
        provider: LLMProvider | None = None,
        settings: Settings | None = None,
        max_retries: int = 2,
        timeout_seconds: float = 25.0,
        price_table: dict[str, dict[str, float]] | None = None,
    ) -> None:
        self._settings = settings or load_settings(require_secrets=False)
        self._provider = provider or OpenAIProvider(
            settings=self._settings,
            max_retries=max_retries,
        )
        self._timeout_seconds = timeout_seconds
        self._price_table = price_table or MODEL_PRICE_PER_1M_TOKENS

    def is_configured(self) -> bool:
        """Return True when the underlying provider holds valid inference credentials."""
        return self._provider.is_configured()

    def status_label(self) -> str:
        """Return honest human-readable readiness status."""
        if self.is_configured():
            return "AI configured"
        if self._settings.demo_mode:
            return "AI not configured (DEMO_MODE sample responses enabled)"
        return "AI not configured"

    def _record_usage(
        self,
        *,
        organization_id: str | ObjectId | None,
        actor_id: str | ObjectId | None,
        resource_id: str | None,
        usage: TokenUsage,
        db: Database | None,
    ) -> None:
        if organization_id is None or usage.total_tokens <= 0:
            return
        try:
            record_usage_metric(
                organization_id=organization_id,
                metric_name="ai_tokens",
                quantity=float(usage.total_tokens),
                unit="tokens",
                actor_id=actor_id,
                resource_id=resource_id,
                db=db,
            )
        except Exception as exc:
            logger.warning("Failed to record AI token usage metric: %s", exc)

    def generate_response(
        self,
        *,
        user_prompt: str,
        system_prompt: str | None = None,
        prompt_key: str | None = None,
        prompt_version: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_seconds: float | None = None,
        organization_id: str | ObjectId | None = None,
        actor_id: str | ObjectId | None = None,
        resource_id: str | None = None,
        demo_mode: bool | None = None,
        db: Database | None = None,
    ) -> AIServiceResult:
        """Execute text completion with honest unconfigured handling, cost estimates, and usage metering."""
        eff_demo = self._settings.demo_mode if demo_mode is None else bool(demo_mode)
        resolved_prompt_spec = get_prompt_version(prompt_key, prompt_version) if prompt_key else None
        eff_system_prompt = (
            system_prompt
            or (resolved_prompt_spec.system_prompt if resolved_prompt_spec else "You are a helpful AI assistant.")
        )
        eff_version = (
            resolved_prompt_spec.version if resolved_prompt_spec else (prompt_version or "custom")
        )
        eff_model = model or self._settings.openai_model
        eff_timeout = timeout_seconds if timeout_seconds is not None else self._timeout_seconds

        if db is not None and organization_id is not None:
            from services.billing_service import PlanLimitExceededError, enforce_plan_limit

            try:
                enforce_plan_limit(db, organization_id=organization_id, limit_type="ai_calls")
            except PlanLimitExceededError as exc:
                return AIServiceResult(
                    ok=False,
                    status="plan_limit_exceeded",
                    model=eff_model,
                    prompt_version=eff_version,
                    error=str(exc),
                )

        if not self.is_configured():
            if eff_demo:
                sample = (
                    "[DEMO DATA — Sample AI Draft] Thank you for reaching out. "
                    "We have reviewed your request and are preparing next steps for your workspace."
                )
                return AIServiceResult(
                    ok=True,
                    status="demo",
                    content=sample,
                    model="demo-sample",
                    prompt_version=eff_version,
                    usage=TokenUsage(0, 0, 0),
                    cost_estimate=estimate_token_cost(
                        model=eff_model,
                        prompt_tokens=0,
                        completion_tokens=0,
                        price_table=self._price_table,
                    ),
                    latency_ms=1,
                    is_demo=True,
                )
            return AIServiceResult(
                ok=False,
                status="not_configured",
                model=eff_model,
                prompt_version=eff_version,
                error="AI not configured (set OPENAI_API_KEY in .env or st.secrets).",
            )

        raw: LLMResponse = self._provider.generate_text(
            system_prompt=eff_system_prompt,
            user_prompt=user_prompt,
            model=eff_model,
            temperature=temperature,
            timeout_seconds=eff_timeout,
        )
        cost = estimate_token_cost(
            model=raw.model or eff_model,
            prompt_tokens=raw.usage.prompt_tokens,
            completion_tokens=raw.usage.completion_tokens,
            price_table=self._price_table,
        )

        if not raw.ok:
            err_msg = raw.error or "AI request failed."
            is_timeout = "timeout" in err_msg.lower() or "timed out" in err_msg.lower()
            return AIServiceResult(
                ok=False,
                status="timeout" if is_timeout else raw.status,
                content="",
                model=raw.model or eff_model,
                prompt_version=eff_version,
                usage=raw.usage,
                cost_estimate=cost,
                latency_ms=raw.latency_ms,
                error=err_msg,
            )

        self._record_usage(
            organization_id=organization_id,
            actor_id=actor_id,
            resource_id=resource_id,
            usage=raw.usage,
            db=db,
        )
        return AIServiceResult(
            ok=True,
            status="ok",
            content=raw.content,
            model=raw.model or eff_model,
            prompt_version=eff_version,
            usage=raw.usage,
            cost_estimate=cost,
            latency_ms=raw.latency_ms,
            is_demo=False,
        )

    def generate_structured(
        self,
        *,
        user_prompt: str,
        response_model: type[SchemaT],
        system_prompt: str | None = None,
        prompt_key: str | None = None,
        prompt_version: str | None = None,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_seconds: float | None = None,
        organization_id: str | ObjectId | None = None,
        actor_id: str | ObjectId | None = None,
        resource_id: str | None = None,
        db: Database | None = None,
    ) -> StructuredLLMResponse[SchemaT]:
        """Run structured JSON generation with usage logging into `usage_records`."""
        resolved_spec = get_prompt_version(prompt_key, prompt_version) if prompt_key else None
        eff_system = (
            system_prompt
            or (resolved_spec.system_prompt if resolved_spec else "Return valid structured JSON.")
        )
        res = self._provider.generate_json(
            system_prompt=eff_system,
            user_prompt=user_prompt,
            response_model=response_model,
            model=model or self._settings.openai_model,
            temperature=temperature,
            timeout_seconds=timeout_seconds if timeout_seconds is not None else self._timeout_seconds,
        )
        if res.ok:
            self._record_usage(
                organization_id=organization_id,
                actor_id=actor_id,
                resource_id=resource_id,
                usage=res.usage,
                db=db,
            )
        return res
