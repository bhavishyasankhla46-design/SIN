"""Concrete integration adapters for Email, WhatsApp, OpenAI, CRM, Webhooks, and External Apps."""

from __future__ import annotations

import os
import smtplib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from config.logging_config import get_logger
from config.settings import Settings, load_settings
from services.integrations.base import IntegrationAdapter, IntegrationStatusResult, utc_now
from services.workflow_service import SSRFProtectionError, validate_outbound_webhook_url

logger = get_logger(__name__)

HttpProbeFn = Callable[[str, dict[str, str], float], tuple[bool, str]]


def _get_runtime_secret(key: str, default: str | None = None) -> str | None:
    """Read an integration config key from os.environ or st.secrets without logging secrets."""
    val = os.environ.get(key)
    if val is not None and val.strip():
        return val.strip()

    try:
        import streamlit as st

        secrets_dir_home = Path.home() / ".streamlit" / "secrets.toml"
        secrets_dir_local = Path.cwd() / ".streamlit" / "secrets.toml"
        if not (secrets_dir_home.exists() or secrets_dir_local.exists()):
            return default
        sec_val = st.secrets.get(key)
        if sec_val is not None and str(sec_val).strip():
            return str(sec_val).strip()
    except Exception:
        return default
    return default


def _default_http_probe(url: str, headers: dict[str, str], timeout: float = 5.0) -> tuple[bool, str]:
    """Run an SSRF-validated HTTPS GET probe without following unsafe redirects."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Missing HTTPS hostname."
    try:
        safe_url = validate_outbound_webhook_url(url, allowed_domains=[host])
    except SSRFProtectionError as exc:
        return False, f"Blocked by SSRF protection: {exc}"

    req = urllib.request.Request(safe_url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            code = getattr(resp, "status", 200)
            if 200 <= code < 300:
                return True, f"HTTPS check succeeded (HTTP {code})."
            return False, f"Unexpected HTTP status {code}."
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}: {exc.reason}"
    except Exception as exc:
        return False, f"Network check failed: {exc}"


class EmailSMTPIntegration(IntegrationAdapter):
    """Email transport adapter supporting SMTP servers."""

    integration_key = "email"
    display_name = "Email (SMTP)"
    category = "Messaging"
    description = "Transactional notifications, password resets, and enquiry confirmations."

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        smtp_factory: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__()
        self._settings = settings or load_settings(require_secrets=False)
        self._smtp_factory = smtp_factory or smtplib.SMTP
        self._overrides: dict[str, Any] = {}

    def _effective(self) -> tuple[str | None, int, str | None, str | None, str | None, bool]:
        host = (self._overrides.get("smtp_host") or self._settings.smtp_host or "").strip() or None
        port = int(self._overrides.get("smtp_port") or self._settings.smtp_port or 587)
        username = (self._overrides.get("smtp_username") or self._settings.smtp_username or "").strip() or None
        raw_pw = self._overrides.get("smtp_password") or (
            self._settings.smtp_password.get_secret_value() if self._settings.smtp_password else None
        )
        password = str(raw_pw).strip() if raw_pw and str(raw_pw).strip() else None
        from_email = (self._overrides.get("smtp_from_email") or self._settings.smtp_from_email or "").strip() or None
        use_tls = bool(self._overrides.get("smtp_use_tls", self._settings.smtp_use_tls))
        return host, port, username, password, from_email, use_tls

    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        if config:
            self._overrides.update(config)
        return self.test_connection()

    def test_connection(self) -> IntegrationStatusResult:
        host, port, username, password, from_email, use_tls = self._effective()
        meta = {"host": host or "-", "port": str(port), "from_email": from_email or "-"}
        if not host or not from_email:
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Not configured",
                configured=False,
                detail="Set SMTP_HOST and SMTP_FROM_EMAIL in .env or st.secrets.",
                metadata=meta,
            )
            self._last_verified = res
            return res

        try:
            with self._smtp_factory(host, port, timeout=5.0) as server:
                if use_tls:
                    server.starttls()
                if username and password:
                    server.login(username, password)
                code, _ = server.noop()
                if code != 250:
                    raise smtplib.SMTPException(f"SMTP NOOP returned code {code}")
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Connected",
                configured=True,
                detail=f"SMTP handshake and NOOP succeeded against {host}:{port}.",
                metadata=meta,
            )
        except Exception as exc:
            logger.warning("Email SMTP check failed for host=%s: %s", host, exc)
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Failed",
                configured=True,
                detail=f"SMTP connection failed: {exc}",
                metadata=meta,
            )
        self._last_verified = res
        return res

    def status(self) -> IntegrationStatusResult:
        if self._last_verified is not None:
            return self._last_verified
        host, port, _, _, from_email, _ = self._effective()
        configured = bool(host and from_email)
        return IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Not configured",
            configured=configured,
            detail=(
                "Credentials present; click Test Connection to verify live SMTP connectivity."
                if configured
                else "Not configured. Set SMTP_HOST and SMTP_FROM_EMAIL in .env or st.secrets."
            ),
            metadata={"host": host or "-", "port": str(port), "from_email": from_email or "-"},
        )


class WhatsAppIntegration(IntegrationAdapter):
    """WhatsApp Business Cloud API adapter."""

    integration_key = "whatsapp"
    display_name = "WhatsApp Business API"
    category = "Messaging"
    description = "Two-way WhatsApp Business Cloud messaging and webhook verification."

    def __init__(self, *, http_probe: HttpProbeFn | None = None) -> None:
        super().__init__()
        self._http_probe = http_probe or _default_http_probe
        self._overrides: dict[str, str] = {}

    def _effective(self) -> tuple[str | None, str | None]:
        token = self._overrides.get("api_token") or _get_runtime_secret("WHATSAPP_API_TOKEN")
        phone_id = self._overrides.get("phone_number_id") or _get_runtime_secret("WHATSAPP_PHONE_NUMBER_ID")
        return token, phone_id

    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        if config:
            for k in ("api_token", "phone_number_id"):
                if config.get(k):
                    self._overrides[k] = str(config[k]).strip()
        return self.test_connection()

    def test_connection(self) -> IntegrationStatusResult:
        token, phone_id = self._effective()
        meta = {"phone_number_id": phone_id or "-"}
        if not token or not phone_id:
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Not configured",
                configured=False,
                detail="Set WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID in .env or st.secrets.",
                metadata=meta,
            )
            self._last_verified = res
            return res

        url = f"https://graph.facebook.com/v19.0/{phone_id}"
        ok, detail = self._http_probe(url, {"Authorization": f"Bearer {token}"}, 5.0)
        res = IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Connected" if ok else "Failed",
            configured=True,
            detail=detail,
            metadata=meta,
        )
        self._last_verified = res
        return res

    def status(self) -> IntegrationStatusResult:
        if self._last_verified is not None:
            return self._last_verified
        token, phone_id = self._effective()
        configured = bool(token and phone_id)
        return IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Not configured",
            configured=configured,
            detail=(
                "Credentials present; click Test Connection to verify Graph API access."
                if configured
                else "Not configured. Set WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID."
            ),
            metadata={"phone_number_id": phone_id or "-"},
        )


class OpenAICompatibleIntegration(IntegrationAdapter):
    """OpenAI-compatible LLM endpoint adapter."""

    integration_key = "openai"
    display_name = "OpenAI-Compatible API"
    category = "AI Provider"
    description = "Chat completions, agent orchestration, embeddings, and reply drafting."

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__()
        self._settings = settings or load_settings(require_secrets=False)
        self._client_factory = client_factory
        self._overrides: dict[str, str] = {}

    def _effective(self) -> tuple[str | None, str, str | None]:
        key = self._overrides.get("api_key") or (
            self._settings.openai_api_key.get_secret_value()
            if self._settings.openai_api_key
            else None
        )
        model = self._overrides.get("model") or self._settings.openai_model
        base_url = self._overrides.get("base_url") or self._settings.openai_base_url
        return (key.strip() if key and key.strip() else None), model, base_url

    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        if config:
            for k in ("api_key", "model", "base_url"):
                if config.get(k):
                    self._overrides[k] = str(config[k]).strip()
        return self.test_connection()

    def test_connection(self) -> IntegrationStatusResult:
        key, model, base_url = self._effective()
        meta = {"model": model, "base_url": base_url or "https://api.openai.com/v1"}
        if not key:
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Not configured",
                configured=False,
                detail="Set OPENAI_API_KEY in .env or st.secrets to enable live AI generation.",
                metadata=meta,
            )
            self._last_verified = res
            return res

        try:
            if self._client_factory is not None:
                client = self._client_factory(api_key=key, base_url=base_url, timeout=5.0)
            else:
                from openai import OpenAI

                kwargs: dict[str, Any] = {"api_key": key, "timeout": 5.0}
                if base_url:
                    kwargs["base_url"] = base_url
                client = OpenAI(**kwargs)
            models_page = client.models.list()
            count = len(getattr(models_page, "data", []) or [])
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Connected",
                configured=True,
                detail=f"Authenticated successfully; provider returned {count} accessible models.",
                metadata=meta,
            )
        except Exception as exc:
            logger.warning("OpenAI connectivity test failed: %s", exc)
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Failed",
                configured=True,
                detail=f"API verification failed: {exc}",
                metadata=meta,
            )
        self._last_verified = res
        return res

    def status(self) -> IntegrationStatusResult:
        if self._last_verified is not None:
            return self._last_verified
        key, model, base_url = self._effective()
        configured = bool(key)
        return IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Not configured",
            configured=configured,
            detail=(
                "API key loaded securely; click Test Connection to verify model access."
                if configured
                else "Not configured. Set OPENAI_API_KEY in .env or st.secrets."
            ),
            metadata={"model": model, "base_url": base_url or "https://api.openai.com/v1"},
        )


class CRMIntegration(IntegrationAdapter):
    """Generic REST CRM connector (HubSpot / Salesforce / custom CRM endpoint)."""

    integration_key = "crm"
    display_name = "CRM Sync"
    category = "Business Apps"
    description = "Sync customer records, deal stages, and support escalations with your CRM."

    def __init__(self, *, http_probe: HttpProbeFn | None = None) -> None:
        super().__init__()
        self._http_probe = http_probe or _default_http_probe
        self._overrides: dict[str, str] = {}

    def _effective(self) -> tuple[str | None, str | None, str]:
        url = self._overrides.get("api_url") or _get_runtime_secret("CRM_API_URL")
        key = self._overrides.get("api_key") or _get_runtime_secret("CRM_API_KEY")
        provider = self._overrides.get("provider") or _get_runtime_secret("CRM_PROVIDER") or "Custom CRM"
        return url, key, provider

    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        if config:
            for k in ("api_url", "api_key", "provider"):
                if config.get(k):
                    self._overrides[k] = str(config[k]).strip()
        return self.test_connection()

    def test_connection(self) -> IntegrationStatusResult:
        url, key, provider = self._effective()
        parsed_host = urlparse(url).hostname if url else None
        meta = {"provider": provider, "host": parsed_host or "-"}
        if not url or not key:
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Not configured",
                configured=False,
                detail="Set CRM_API_URL (HTTPS) and CRM_API_KEY in .env or st.secrets.",
                metadata=meta,
            )
            self._last_verified = res
            return res

        ok, detail = self._http_probe(url, {"Authorization": f"Bearer {key}"}, 5.0)
        res = IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Connected" if ok else "Failed",
            configured=True,
            detail=detail,
            metadata=meta,
        )
        self._last_verified = res
        return res

    def status(self) -> IntegrationStatusResult:
        if self._last_verified is not None:
            return self._last_verified
        url, key, provider = self._effective()
        configured = bool(url and key)
        parsed_host = urlparse(url).hostname if url else None
        return IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Not configured",
            configured=configured,
            detail=(
                "CRM endpoint and key present; click Test Connection to verify reachability."
                if configured
                else "Not configured. Set CRM_API_URL and CRM_API_KEY in .env or st.secrets."
            ),
            metadata={"provider": provider, "host": parsed_host or "-"},
        )


class WebhookIntegration(IntegrationAdapter):
    """Inbound & outbound HTTPS webhook integration adapter."""

    integration_key = "webhooks"
    display_name = "Webhooks (Inbound & Outbound)"
    category = "Automation"
    description = "Verify signed FastAPI ingestion secret and outbound HTTPS callback target."

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_probe: HttpProbeFn | None = None,
    ) -> None:
        super().__init__()
        self._settings = settings or load_settings(require_secrets=False)
        self._http_probe = http_probe or _default_http_probe
        self._overrides: dict[str, str] = {}

    def _effective(self) -> tuple[str | None, str | None]:
        secret = self._overrides.get("webhook_secret") or (
            self._settings.webhook_secret.get_secret_value()
            if self._settings.webhook_secret
            else None
        )
        health_url = self._overrides.get("healthcheck_url") or _get_runtime_secret("WEBHOOK_HEALTHCHECK_URL")
        return (secret.strip() if secret and secret.strip() else None), health_url

    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        if config:
            for k in ("webhook_secret", "healthcheck_url"):
                if config.get(k):
                    self._overrides[k] = str(config[k]).strip()
        return self.test_connection()

    def test_connection(self) -> IntegrationStatusResult:
        secret, health_url = self._effective()
        parsed_host = urlparse(health_url).hostname if health_url else None
        meta = {"inbound_secret": "configured" if secret else "missing", "target_host": parsed_host or "-"}
        if not secret or not health_url:
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Not configured",
                configured=bool(secret),
                detail=(
                    "Set both AGENTFLOW_WEBHOOK_SECRET and WEBHOOK_HEALTHCHECK_URL (HTTPS) to verify live webhook delivery."
                ),
                metadata=meta,
            )
            self._last_verified = res
            return res

        ok, detail = self._http_probe(health_url, {"X-AgentFlow-Healthcheck": "1"}, 5.0)
        res = IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Connected" if ok else "Failed",
            configured=True,
            detail=detail,
            metadata=meta,
        )
        self._last_verified = res
        return res

    def status(self) -> IntegrationStatusResult:
        if self._last_verified is not None:
            return self._last_verified
        secret, health_url = self._effective()
        parsed_host = urlparse(health_url).hostname if health_url else None
        configured = bool(secret and health_url)
        return IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Not configured",
            configured=configured,
            detail=(
                "Webhook secret and HTTPS target configured; click Test Connection to verify."
                if configured
                else "Not configured. Set AGENTFLOW_WEBHOOK_SECRET and WEBHOOK_HEALTHCHECK_URL."
            ),
            metadata={"inbound_secret": "configured" if secret else "missing", "target_host": parsed_host or "-"},
        )


class ExternalAppsIntegration(IntegrationAdapter):
    """External app / Zapier / n8n / Slack webhook connector."""

    integration_key = "external_apps"
    display_name = "External Apps & Automation Bridges"
    category = "Automation"
    description = "Connect external tools (Slack, Zapier, n8n, helpdesks) via SSRF-checked HTTPS."

    def __init__(self, *, http_probe: HttpProbeFn | None = None) -> None:
        super().__init__()
        self._http_probe = http_probe or _default_http_probe
        self._overrides: dict[str, str] = {}

    def _effective(self) -> tuple[str | None, str | None]:
        url = self._overrides.get("endpoint_url") or _get_runtime_secret("EXTERNAL_APP_WEBHOOK_URL")
        token = self._overrides.get("api_token") or _get_runtime_secret("EXTERNAL_APP_API_KEY")
        return url, token

    def connect(self, config: dict[str, Any] | None = None) -> IntegrationStatusResult:
        if config:
            for k in ("endpoint_url", "api_token"):
                if config.get(k):
                    self._overrides[k] = str(config[k]).strip()
        return self.test_connection()

    def test_connection(self) -> IntegrationStatusResult:
        url, token = self._effective()
        parsed_host = urlparse(url).hostname if url else None
        meta = {"target_host": parsed_host or "-"}
        if not url:
            res = IntegrationStatusResult(
                key=self.integration_key,
                display_name=self.display_name,
                category=self.category,
                state="Not configured",
                configured=False,
                detail="Set EXTERNAL_APP_WEBHOOK_URL (HTTPS) in .env or st.secrets.",
                metadata=meta,
            )
            self._last_verified = res
            return res

        headers = {"Authorization": f"Bearer {token}"} if token else {}
        ok, detail = self._http_probe(url, headers, 5.0)
        res = IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Connected" if ok else "Failed",
            configured=True,
            detail=detail,
            metadata=meta,
        )
        self._last_verified = res
        return res

    def status(self) -> IntegrationStatusResult:
        if self._last_verified is not None:
            return self._last_verified
        url, _ = self._effective()
        parsed_host = urlparse(url).hostname if url else None
        configured = bool(url)
        return IntegrationStatusResult(
            key=self.integration_key,
            display_name=self.display_name,
            category=self.category,
            state="Not configured",
            configured=configured,
            detail=(
                "External HTTPS endpoint configured; click Test Connection to verify."
                if configured
                else "Not configured. Set EXTERNAL_APP_WEBHOOK_URL in .env or st.secrets."
            ),
            metadata={"target_host": parsed_host or "-", "checked_hint": utc_now().strftime("%Y-%m-%d")},
        )


def get_all_integrations(settings: Settings | None = None) -> list[IntegrationAdapter]:
    """Return instances of all supported modular integration adapters."""
    resolved = settings or load_settings(require_secrets=False)
    return [
        EmailSMTPIntegration(settings=resolved),
        WhatsAppIntegration(),
        OpenAICompatibleIntegration(settings=resolved),
        CRMIntegration(),
        WebhookIntegration(settings=resolved),
        ExternalAppsIntegration(),
    ]
