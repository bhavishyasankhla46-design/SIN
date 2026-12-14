"""Base interfaces and models for AgentFlow modular integrations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

IntegrationState = Literal["Connected", "Not configured", "Failed"]


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class IntegrationStatusResult(BaseModel):
    """Non-secret runtime status returned by integration adapters."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(..., min_length=1, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(..., min_length=1, max_length=64)
    state: IntegrationState
    detail: str = Field(..., min_length=1, max_length=500)
    configured: bool = False
    checked_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, str] = Field(default_factory=dict)


class IntegrationAdapter(ABC):
    """Abstract interface for external integrations (connect, test_connection, status)."""

    integration_key: str
    display_name: str
    category: str
    description: str

    def __init__(self) -> None:
        self._last_verified: IntegrationStatusResult | None = None

    @abstractmethod
    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        """Apply runtime configuration (in-memory only) and run a real connectivity test."""

    @abstractmethod
    def test_connection(self) -> IntegrationStatusResult:
        """Run a real connectivity check against the external provider and record status."""

    @abstractmethod
    def status(self) -> IntegrationStatusResult:
        """Return honest current status without exposing credentials."""
