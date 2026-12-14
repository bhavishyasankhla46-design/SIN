"""LLM provider abstraction with OpenAI implementation (timeouts, retries, JSON) and MockLLMProvider."""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, TypeVar

from openai import APIConnectionError, APITimeoutError, OpenAI, OpenAIError, RateLimitError
from pydantic import BaseModel, ValidationError

from config.logging_config import get_logger
from config.settings import Settings, load_settings

logger = get_logger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Token accounting returned by an LLM completion."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Standardized response for plain text or raw JSON completions."""

    ok: bool
    content: str = ""
    model: str = ""
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: int = 0
    status: str = "ok"  # "ok" | "not_configured" | "error"
    error: str | None = None


@dataclass(frozen=True, slots=True)
class StructuredLLMResponse(Generic[SchemaT]):
    """Standardized response validated against a Pydantic v2 schema."""

    ok: bool
    data: SchemaT | None = None
    raw_content: str = ""
    model: str = ""
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: int = 0
    status: str = "ok"
    error: str | None = None


@dataclass(frozen=True, slots=True)
class EmbeddingResponse:
    """Standardized vector embedding response."""

    ok: bool
    embeddings: list[list[float]] = field(default_factory=list)
    model: str = ""
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: int = 0
    status: str = "ok"  # "ok" | "not_configured" | "error"
    error: str | None = None


class LLMProvider(ABC):
    """Abstract interface decoupling AgentFlow orchestration from LLM vendors."""

    provider_name: str
    default_model: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when credentials are available for live inference."""

    @abstractmethod
    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse:
        """Generate a text response without fabricating output on failure."""

    @abstractmethod
    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        model: str | None = None,
        temperature: float = 0.1,
        timeout_seconds: float = 30.0,
    ) -> StructuredLLMResponse[SchemaT]:
        """Generate a JSON response validated into `response_model`."""

    @abstractmethod
    def create_embeddings(
        self,
        *,
        texts: list[str],
        model: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> EmbeddingResponse:
        """Generate vector embeddings for a batch of text chunks."""


class OpenAIProvider(LLMProvider):
    """OpenAI API provider with structured JSON mode, timeouts, retries, and token logging."""

    provider_name = "openai"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.6,
    ) -> None:
        self._settings = settings or load_settings(require_secrets=False)
        self.default_model = self._settings.openai_model
        self._max_retries = max(0, max_retries)
        self._retry_backoff_seconds = max(0.0, retry_backoff_seconds)

    def is_configured(self) -> bool:
        return self._settings.openai_api_key is not None

    def _build_client(self, timeout_seconds: float) -> OpenAI:
        assert self._settings.openai_api_key is not None
        client_kwargs: dict[str, Any] = {
            "api_key": self._settings.openai_api_key.get_secret_value(),
            "timeout": timeout_seconds,
            "max_retries": 0,
        }
        if self._settings.openai_base_url:
            client_kwargs["base_url"] = self._settings.openai_base_url
        return OpenAI(**client_kwargs)

    def _execute_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None,
        temperature: float,
        timeout_seconds: float,
        json_mode: bool,
    ) -> LLMResponse:
        if not self.is_configured():
            return LLMResponse(
                ok=False,
                status="not_configured",
                model=model or self.default_model,
                error="OpenAI API key is not configured (set OPENAI_API_KEY in .env or st.secrets).",
            )

        target_model = model or self.default_model
        kwargs: dict[str, Any] = {
            "model": target_model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            start = time.perf_counter()
            try:
                client = self._build_client(timeout_seconds)
                resp = client.chat.completions.create(**kwargs)
                latency_ms = max(1, int((time.perf_counter() - start) * 1000))
                content = (resp.choices[0].message.content or "").strip()
                raw_usage = getattr(resp, "usage", None)
                usage = TokenUsage(
                    prompt_tokens=int(getattr(raw_usage, "prompt_tokens", 0) or 0),
                    completion_tokens=int(getattr(raw_usage, "completion_tokens", 0) or 0),
                    total_tokens=int(getattr(raw_usage, "total_tokens", 0) or 0),
                )
                logger.info(
                    "OpenAI completion ok (model=%s, prompt_tokens=%d, completion_tokens=%d, latency_ms=%d)",
                    target_model,
                    usage.prompt_tokens,
                    usage.completion_tokens,
                    latency_ms,
                )
                return LLMResponse(
                    ok=True,
                    content=content,
                    model=getattr(resp, "model", target_model) or target_model,
                    usage=usage,
                    latency_ms=latency_ms,
                    status="ok",
                )
            except (APITimeoutError, APIConnectionError, RateLimitError) as exc:
                last_exc = exc
                logger.warning(
                    "OpenAI transient error on attempt %d/%d (%s)",
                    attempt + 1,
                    self._max_retries + 1,
                    type(exc).__name__,
                )
                if attempt < self._max_retries and self._retry_backoff_seconds > 0:
                    time.sleep(self._retry_backoff_seconds * (2**attempt))
            except OpenAIError as exc:
                logger.error("OpenAI API error: %s", exc)
                return LLMResponse(
                    ok=False,
                    status="error",
                    model=target_model,
                    error=f"OpenAI request failed: {exc}",
                )

        return LLMResponse(
            ok=False,
            status="error",
            model=target_model,
            error=f"OpenAI request failed after {self._max_retries + 1} attempts: {last_exc}",
        )

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse:
        return self._execute_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            model=model,
            temperature=temperature,
            timeout_seconds=timeout_seconds,
            json_mode=False,
        )

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        model: str | None = None,
        temperature: float = 0.1,
        timeout_seconds: float = 30.0,
    ) -> StructuredLLMResponse[SchemaT]:
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        augmented_system = (
            f"{system_prompt}\n\n"
            "Respond strictly with a valid JSON object matching this JSON schema:\n"
            f"{schema_json}"
        )
        raw_res = self._execute_completion(
            system_prompt=augmented_system,
            user_prompt=user_prompt,
            model=model,
            temperature=temperature,
            timeout_seconds=timeout_seconds,
            json_mode=True,
        )
        if not raw_res.ok:
            return StructuredLLMResponse(
                ok=False,
                raw_content=raw_res.content,
                model=raw_res.model,
                usage=raw_res.usage,
                latency_ms=raw_res.latency_ms,
                status=raw_res.status,
                error=raw_res.error,
            )

        try:
            parsed = response_model.model_validate_json(raw_res.content)
            return StructuredLLMResponse(
                ok=True,
                data=parsed,
                raw_content=raw_res.content,
                model=raw_res.model,
                usage=raw_res.usage,
                latency_ms=raw_res.latency_ms,
                status="ok",
            )
        except ValidationError as exc:
            logger.error("Failed to validate OpenAI JSON against %s: %s", response_model.__name__, exc)
            return StructuredLLMResponse(
                ok=False,
                raw_content=raw_res.content,
                model=raw_res.model,
                usage=raw_res.usage,
                latency_ms=raw_res.latency_ms,
                status="error",
                error=f"Structured JSON validation failed for {response_model.__name__}: {exc}",
            )

    def create_embeddings(
        self,
        *,
        texts: list[str],
        model: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> EmbeddingResponse:
        target_model = model or "text-embedding-3-small"
        if not self.is_configured():
            return EmbeddingResponse(
                ok=False,
                model=target_model,
                status="not_configured",
                error="OpenAI API key is not configured (set OPENAI_API_KEY in .env or st.secrets).",
            )
        if not texts:
            return EmbeddingResponse(ok=True, embeddings=[], model=target_model)

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            start = time.perf_counter()
            try:
                client = self._build_client(timeout_seconds)
                resp = client.embeddings.create(model=target_model, input=texts)
                latency_ms = max(1, int((time.perf_counter() - start) * 1000))
                vectors = [list(item.embedding) for item in resp.data]
                raw_usage = getattr(resp, "usage", None)
                usage = TokenUsage(
                    prompt_tokens=int(getattr(raw_usage, "prompt_tokens", 0) or 0),
                    completion_tokens=0,
                    total_tokens=int(getattr(raw_usage, "total_tokens", 0) or 0),
                )
                logger.info(
                    "OpenAI embeddings ok (model=%s, count=%d, tokens=%d, latency_ms=%d)",
                    target_model,
                    len(vectors),
                    usage.total_tokens,
                    latency_ms,
                )
                return EmbeddingResponse(
                    ok=True,
                    embeddings=vectors,
                    model=target_model,
                    usage=usage,
                    latency_ms=latency_ms,
                    status="ok",
                )
            except (APITimeoutError, APIConnectionError, RateLimitError) as exc:
                last_exc = exc
                if attempt < self._max_retries and self._retry_backoff_seconds > 0:
                    time.sleep(self._retry_backoff_seconds * (2**attempt))
            except OpenAIError as exc:
                return EmbeddingResponse(
                    ok=False,
                    model=target_model,
                    status="error",
                    error=f"OpenAI embeddings failed: {exc}",
                )

        return EmbeddingResponse(
            ok=False,
            model=target_model,
            status="error",
            error=f"OpenAI embeddings failed after {self._max_retries + 1} attempts: {last_exc}",
        )


class MockLLMProvider(LLMProvider):
    """Deterministic test double implementing `LLMProvider` for automated tests."""

    provider_name = "mock"
    default_model = "mock-gpt-4o-mini"

    def __init__(
        self,
        *,
        configured: bool = True,
        responses: list[str | dict[str, Any]] | None = None,
        handler: Callable[[str, str, type[BaseModel] | None], str | dict[str, Any]] | None = None,
        embedding_fn: Callable[[str], list[float]] | None = None,
    ) -> None:
        self._configured = configured
        self._queue: deque[str | dict[str, Any]] = deque(responses or [])
        self._handler = handler
        self._embedding_fn = embedding_fn
        self.calls: list[dict[str, Any]] = []

    def is_configured(self) -> bool:
        return self._configured

    def _next_payload(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel] | None,
    ) -> str:
        if self._handler is not None:
            raw = self._handler(system_prompt, user_prompt, response_model)
        elif self._queue:
            raw = self._queue.popleft()
        else:
            raise RuntimeError("MockLLMProvider has no queued responses left.")
        return raw if isinstance(raw, str) else json.dumps(raw)

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_seconds: float = 30.0,
    ) -> LLMResponse:
        target_model = model or self.default_model
        self.calls.append(
            {
                "mode": "text",
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": target_model,
            }
        )
        if not self._configured:
            return LLMResponse(
                ok=False,
                status="not_configured",
                model=target_model,
                error="Mock provider configured as unconfigured.",
            )
        content = self._next_payload(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=None,
        )
        usage = TokenUsage(prompt_tokens=25, completion_tokens=15, total_tokens=40)
        return LLMResponse(
            ok=True,
            content=content,
            model=target_model,
            usage=usage,
            latency_ms=12,
            status="ok",
        )

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        model: str | None = None,
        temperature: float = 0.1,
        timeout_seconds: float = 30.0,
    ) -> StructuredLLMResponse[SchemaT]:
        target_model = model or self.default_model
        self.calls.append(
            {
                "mode": "json",
                "schema": response_model.__name__,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": target_model,
            }
        )
        if not self._configured:
            return StructuredLLMResponse(
                ok=False,
                status="not_configured",
                model=target_model,
                error="Mock provider configured as unconfigured.",
            )

        raw_content = self._next_payload(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=response_model,
        )
        usage = TokenUsage(prompt_tokens=40, completion_tokens=30, total_tokens=70)
        try:
            parsed = response_model.model_validate_json(raw_content)
            return StructuredLLMResponse(
                ok=True,
                data=parsed,
                raw_content=raw_content,
                model=target_model,
                usage=usage,
                latency_ms=15,
                status="ok",
            )
        except ValidationError as exc:
            return StructuredLLMResponse(
                ok=False,
                raw_content=raw_content,
                model=target_model,
                usage=usage,
                latency_ms=15,
                status="error",
                error=f"Mock JSON validation error: {exc}",
            )

    @staticmethod
    def _default_hash_embedding(text: str, dims: int = 256) -> list[float]:
        """Deterministic hashed bag-of-words embedding for offline cosine similarity tests."""
        import hashlib
        import math
        import re

        stop_words = {
            "a", "an", "and", "are", "as", "at", "be", "by", "do", "for",
            "from", "how", "i", "in", "is", "it", "of", "on", "or", "the",
            "to", "was", "what", "when", "where", "which", "who", "will", "with",
        }
        vec = [0.0] * dims
        tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in stop_words]
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % dims
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def create_embeddings(
        self,
        *,
        texts: list[str],
        model: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> EmbeddingResponse:
        target_model = model or "mock-text-embedding-3-small"
        self.calls.append({"mode": "embeddings", "count": len(texts), "model": target_model})
        if not self._configured:
            return EmbeddingResponse(
                ok=False,
                model=target_model,
                status="not_configured",
                error="Mock provider configured as unconfigured.",
            )
        vectors = [
            self._embedding_fn(t) if self._embedding_fn is not None else self._default_hash_embedding(t)
            for t in texts
        ]
        return EmbeddingResponse(
            ok=True,
            embeddings=vectors,
            model=target_model,
            usage=TokenUsage(prompt_tokens=len(texts) * 8, completion_tokens=0, total_tokens=len(texts) * 8),
            latency_ms=5,
            status="ok",
        )


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Return the active configured `LLMProvider` (OpenAIProvider)."""
    return OpenAIProvider(settings=settings)
