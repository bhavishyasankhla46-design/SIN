"""Unit tests for config/settings.py (.env loading, st.secrets fallback, and validation)."""

from __future__ import annotations

from pathlib import Path

import pytest

from config import settings as settings_module
from config.settings import ConfigurationError, load_settings


def _clear_agentflow_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove all AgentFlow configuration environment variables for isolated tests."""
    for key in (
        "APP_ENV",
        "APP_NAME",
        "LOG_LEVEL",
        "MONGODB_URI",
        "MONGODB_DB_NAME",
        "MONGODB_TEST_DB_NAME",
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "APP_SECRET_KEY",
        "SMTP_HOST",
        "SMTP_FROM_EMAIL",
        "SUPER_ADMIN_EMAIL",
        "SUPER_ADMIN_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)


def test_load_settings_defaults_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """load_settings(require_secrets=False) returns safe defaults when nothing is configured."""
    _clear_agentflow_env(monkeypatch)
    monkeypatch.setattr(settings_module, "_read_streamlit_secrets", lambda: {})

    cfg = load_settings(env_path=None, require_secrets=False)
    assert cfg.app_name == "AgentFlow"
    assert cfg.app_env == "development"
    assert cfg.mongodb_db_name == "agentflow"
    assert cfg.mongodb_test_db_name == "agentflow_test"
    assert cfg.mongodb_uri is None
    assert cfg.openai_api_key is None
    assert cfg.readiness_summary() == {
        "mongodb": False,
        "openai": False,
        "session_secret": False,
        "smtp": False,
    }


def test_load_settings_raises_clear_error_when_required_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """load_settings(require_secrets=True) names missing keys and setup paths."""
    _clear_agentflow_env(monkeypatch)
    monkeypatch.setattr(settings_module, "_read_streamlit_secrets", lambda: {})

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(env_path=None, require_secrets=True)

    message = str(exc_info.value)
    assert "MONGODB_URI" in message
    assert "OPENAI_API_KEY" in message
    assert "APP_SECRET_KEY" in message
    assert ".env" in message
    assert "st.secrets" in message


def test_load_settings_reads_dotenv_and_masks_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Values in .env populate Settings and SecretStr hides raw secret text in repr."""
    _clear_agentflow_env(monkeypatch)
    monkeypatch.setattr(settings_module, "_read_streamlit_secrets", lambda: {})

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "APP_ENV=staging",
                "MONGODB_URI=mongodb+srv://realuser:realpass@cluster.example.mongodb.net/",
                "OPENAI_API_KEY=sk-test-real-looking-key-123456",
                "APP_SECRET_KEY=super-secret-hex-value-1234567890",
            ]
        ),
        encoding="utf-8",
    )

    cfg = load_settings(env_path=env_file, require_secrets=True)
    assert cfg.app_env == "staging"
    assert cfg.readiness_summary() == {
        "mongodb": True,
        "openai": True,
        "session_secret": True,
        "smtp": False,
    }
    assert "realpass" not in repr(cfg)
    assert "sk-test-real-looking-key-123456" not in repr(cfg)


def test_placeholder_values_treated_as_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Template placeholders from .env.example must not pass required validation."""
    _clear_agentflow_env(monkeypatch)
    monkeypatch.setattr(settings_module, "_read_streamlit_secrets", lambda: {})

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "MONGODB_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/",
                "OPENAI_API_KEY=sk-your-openai-api-key-here",
                "APP_SECRET_KEY=replace-with-a-32-byte-random-hex-secret",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError):
        load_settings(env_path=env_file, require_secrets=True)


def test_streamlit_secrets_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """st.secrets values are used when environment variables are absent."""
    _clear_agentflow_env(monkeypatch)
    monkeypatch.setattr(
        settings_module,
        "_read_streamlit_secrets",
        lambda: {
            "MONGODB_URI": "mongodb+srv://clouduser:cloudpass@cluster.mongodb.net/",
            "OPENAI_API_KEY": "sk-cloud-secret-98765",
            "APP_SECRET_KEY": "cloud-session-secret-abcdef",
        },
    )

    cfg = load_settings(env_path=None, require_secrets=True)
    assert cfg.mongodb_uri is not None
    assert cfg.openai_api_key is not None
    assert cfg.app_secret_key is not None
