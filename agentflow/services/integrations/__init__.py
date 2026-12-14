"""Modular integration interface package for AgentFlow."""

from services.integrations.base import IntegrationAdapter, IntegrationState, IntegrationStatusResult
from services.integrations.providers import (
    CRMIntegration,
    EmailSMTPIntegration,
    ExternalAppsIntegration,
    OpenAICompatibleIntegration,
    WebhookIntegration,
    WhatsAppIntegration,
    get_all_integrations,
)

__all__ = [
    "IntegrationAdapter",
    "IntegrationState",
    "IntegrationStatusResult",
    "EmailSMTPIntegration",
    "WhatsAppIntegration",
    "OpenAICompatibleIntegration",
    "CRMIntegration",
    "WebhookIntegration",
    "ExternalAppsIntegration",
    "get_all_integrations",
]
