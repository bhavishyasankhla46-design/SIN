"""Environment and secrets configuration loader for AgentFlow.

Reads configuration from local `.env` (via python-dotenv) and process environment
variables, falling back to Streamlit's `st.secrets` when deployed. Never embeds
default credentials in code and raises `ConfigurationError` with clear remediation
instructions when required values are missing or left as placeholders.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from config.logging_config import get_logger

logger = get_logger(__name__)

BASE_DIR: Path = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH: Path = BASE_DIR / ".env"

_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "<username>",
    "<password>",
    "<cluster>",
    "sk-your-openai-api-key-here",
    "replace-with-a-32-byte-random-hex-secret",
)

REQUIRED_PRODUCTION_KEYS: tuple[str, ...] = (
    "MONGODB_URI",
    "OPENAI_API_KEY",
    "APP_SECRET_KEY",
)


class ConfigurationError(RuntimeError):
    """Raised when required environment variables or secrets are missing or invalid."""


class Settings(BaseModel):
    """Typed, immutable application settings loaded from `.env` or `st.secrets`."""

    model_config = ConfigDict(frozen=True)

    app_env: str = Field(default="development")
    app_name: str = Field(default="AgentFlow")
    log_level: str = Field(default="INFO")
    demo_mode: bool = Field(default=False)

    mongodb_uri: SecretStr | None = Field(default=None)
    mongodb_db_name: str = Field(default="agentflow")
    mongodb_test_db_name: str = Field(default="agentflow_test")

    openai_api_key: SecretStr | None = Field(default=None)
    openai_model: str = Field(default="gpt-4o-mini")
    openai_base_url: str | None = Field(default=None)
    webhook_secret: SecretStr | None = Field(default=None)

    app_secret_key: SecretStr | None = Field(default=None)
    session_ttl_minutes: int = Field(default=480, ge=5, le=10080)
    app_base_url: str = Field(default="http://localhost:8501")

    smtp_host: str | None = Field(default=None)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = Field(default=None)
    smtp_password: SecretStr | None = Field(default=None)
    smtp_from_email: str | None = Field(default=None)
    smtp_use_tls: bool = Field(default=True)

    super_admin_email: str | None = Field(default=None)
    super_admin_password: SecretStr | None = Field(default=None)
    super_admin_name: str = Field(default="AgentFlow Super Admin")

    def missing_required_keys(
        self, keys: tuple[str, ...] = REQUIRED_PRODUCTION_KEYS
    ) -> list[str]:
        """Return a list of requested configuration keys that are unset."""
        key_map: dict[str, SecretStr | str | None] = {
            "MONGODB_URI": self.mongodb_uri,
            "MONGODB_DB_NAME": self.mongodb_db_name,
            "MONGODB_TEST_DB_NAME": self.mongodb_test_db_name,
            "OPENAI_API_KEY": self.openai_api_key,
            "OPENAI_MODEL": self.openai_model,
            "APP_SECRET_KEY": self.app_secret_key,
            "APP_ENV": self.app_env,
        }
        missing: list[str] = []
        for key in keys:
            val = key_map.get(key)
            if val is None:
                missing.append(key)
            elif isinstance(val, SecretStr) and not val.get_secret_value().strip():
                missing.append(key)
            elif isinstance(val, str) and not val.strip():
                missing.append(key)
        return missing

    def require(self, *keys: str) -> None:
        """Raise ConfigurationError if any of the given keys are missing."""
        target_keys = keys if keys else REQUIRED_PRODUCTION_KEYS
        missing = self.missing_required_keys(target_keys)
        if missing:
            raise ConfigurationError(_format_missing_error(missing))

    def is_smtp_configured(self) -> bool:
        """Return True when minimum SMTP settings are present to send emails."""
        return bool(self.smtp_host and self.smtp_from_email)

    def is_development_mode(self) -> bool:
        """Return True when running in a local/development/test environment."""
        return self.app_env.strip().lower() in {"development", "dev", "local", "test"}

    def readiness_summary(self) -> dict[str, bool]:
        """Return safe boolean readiness flags for UI status displays (no secrets exposed)."""
        return {
            "mongodb": self.mongodb_uri is not None,
            "openai": self.openai_api_key is not None,
            "session_secret": self.app_secret_key is not None,
            "smtp": self.is_smtp_configured(),
        }


def _is_placeholder(value: str) -> bool:
    """Return True if a value still contains template placeholders from `.env.example`."""
    lowered = value.strip().lower()
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def _format_missing_error(missing_keys: list[str]) -> str:
    """Build an actionable error message explaining how to supply missing keys."""
    joined = ", ".join(missing_keys)
    return (
        f"Missing required AgentFlow configuration key(s): {joined}. "
        "For local development, copy agentflow/.env.example to agentflow/.env and "
        "set real values. For Streamlit deployment, add these keys under your app's "
        "Secrets configuration (st.secrets / .streamlit/secrets.toml)."
    )


def _read_streamlit_secrets() -> Mapping[str, Any]:
    """Safely read `st.secrets` if Streamlit is available and a secrets file exists."""
    try:
        import streamlit as st

        secrets_obj = getattr(st, "secrets", None)
        if secrets_obj is None:
            return {}
        return dict(secrets_obj)
    except Exception as exc:  # noqa: BLE001 - Streamlit raises varied file/secret errors locally
        logger.debug("st.secrets unavailable or empty (%s); falling back to env/.env.", type(exc).__name__)
        return {}


def _resolve_value(
    key: str,
    secrets_map: Mapping[str, Any],
    default: str | None = None,
) -> str | None:
    """Resolve a setting from os.environ first, then st.secrets, ignoring placeholders."""
    raw = os.environ.get(key)
    if raw is None and key in secrets_map:
        secret_val = secrets_map.get(key)
        raw = str(secret_val) if secret_val is not None else None

    if raw is None:
        return default

    cleaned = raw.strip()
    if not cleaned or _is_placeholder(cleaned):
        return default
    return cleaned


def load_settings(
    env_path: Path | None = DEFAULT_ENV_PATH,
    require_secrets: bool = False,
    required_keys: tuple[str, ...] = REQUIRED_PRODUCTION_KEYS,
) -> Settings:
    """Load and validate AgentFlow Settings from `.env`, environment variables, and `st.secrets`.

    Args:
        env_path: Optional path to a `.env` file. Pass `None` to skip `.env` loading.
        require_secrets: When True, raises `ConfigurationError` if any `required_keys` are absent.
        required_keys: Keys enforced when `require_secrets` is True.

    Returns:
        Validated immutable `Settings` instance.

    Raises:
        ConfigurationError: If `require_secrets` is True and required keys are missing.
    """
    if env_path is not None and env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)
        logger.debug("Loaded environment file from %s", env_path)

    secrets_map = _read_streamlit_secrets()

    mongodb_uri_raw = _resolve_value("MONGODB_URI", secrets_map)
    openai_key_raw = _resolve_value("OPENAI_API_KEY", secrets_map)
    openai_base_url_raw = _resolve_value("OPENAI_BASE_URL", secrets_map)
    webhook_secret_raw = _resolve_value("AGENTFLOW_WEBHOOK_SECRET", secrets_map)
    app_secret_raw = _resolve_value("APP_SECRET_KEY", secrets_map)
    smtp_pass_raw = _resolve_value("SMTP_PASSWORD", secrets_map)
    super_admin_pass_raw = _resolve_value("SUPER_ADMIN_PASSWORD", secrets_map)

    ttl_raw = _resolve_value("SESSION_TTL_MINUTES", secrets_map, default="480") or "480"
    demo_mode_raw = (_resolve_value("DEMO_MODE", secrets_map, default="false") or "false").lower()
    smtp_port_raw = _resolve_value("SMTP_PORT", secrets_map, default="587") or "587"
    smtp_tls_raw = (_resolve_value("SMTP_USE_TLS", secrets_map, default="true") or "true").lower()

    settings = Settings(
        app_env=_resolve_value("APP_ENV", secrets_map, default="development") or "development",
        app_name=_resolve_value("APP_NAME", secrets_map, default="AgentFlow") or "AgentFlow",
        log_level=_resolve_value("LOG_LEVEL", secrets_map, default="INFO") or "INFO",
        demo_mode=demo_mode_raw in {"1", "true", "yes", "on"},
        mongodb_uri=SecretStr(mongodb_uri_raw) if mongodb_uri_raw else None,
        mongodb_db_name=_resolve_value("MONGODB_DB_NAME", secrets_map, default="agentflow") or "agentflow",
        mongodb_test_db_name=_resolve_value("MONGODB_TEST_DB_NAME", secrets_map, default="agentflow_test") or "agentflow_test",
        openai_api_key=SecretStr(openai_key_raw) if openai_key_raw else None,
        openai_model=_resolve_value("OPENAI_MODEL", secrets_map, default="gpt-4o-mini") or "gpt-4o-mini",
        openai_base_url=openai_base_url_raw,
        webhook_secret=SecretStr(webhook_secret_raw) if webhook_secret_raw else None,
        app_secret_key=SecretStr(app_secret_raw) if app_secret_raw else None,
        session_ttl_minutes=int(ttl_raw),
        app_base_url=_resolve_value("APP_BASE_URL", secrets_map, default="http://localhost:8501") or "http://localhost:8501",
        smtp_host=_resolve_value("SMTP_HOST", secrets_map),
        smtp_port=int(smtp_port_raw),
        smtp_username=_resolve_value("SMTP_USERNAME", secrets_map),
        smtp_password=SecretStr(smtp_pass_raw) if smtp_pass_raw else None,
        smtp_from_email=_resolve_value("SMTP_FROM_EMAIL", secrets_map),
        smtp_use_tls=smtp_tls_raw in {"1", "true", "yes", "on"},
        super_admin_email=_resolve_value("SUPER_ADMIN_EMAIL", secrets_map),
        super_admin_password=SecretStr(super_admin_pass_raw) if super_admin_pass_raw else None,
        super_admin_name=_resolve_value("SUPER_ADMIN_NAME", secrets_map, default="AgentFlow Super Admin") or "AgentFlow Super Admin",
    )

    if require_secrets:
        settings.require(*required_keys)

    return settings
