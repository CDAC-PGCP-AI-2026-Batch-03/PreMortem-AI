"""Tests for application configuration management."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def isolate_configuration(monkeypatch):
    """Prevent local environment variables from affecting tests."""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name, raising=False)
        monkeypatch.delenv(field_name.upper(), raising=False)

    get_settings.cache_clear()

    yield

    get_settings.cache_clear()


def test_default_settings():
    """Verify default application configuration."""
    settings = Settings(_env_file=None)

    assert settings.app_name == "PreMortem AI"
    assert settings.app_version == "0.1.0"
    assert settings.environment == "development"
    assert settings.debug is False
    assert settings.port == 8000
    assert settings.log_level == "INFO"


def test_environment_variable_loading(monkeypatch):
    """Verify configuration loading from environment variables."""
    monkeypatch.setenv("APP_NAME", "PreMortem AI Test")
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("ENVIRONMENT", "testing")

    settings = Settings(_env_file=None)

    assert settings.app_name == "PreMortem AI Test"
    assert settings.port == 9000
    assert settings.debug is True
    assert settings.environment == "testing"


def test_env_file_loading(tmp_path):
    """Verify configuration loading from a dotenv file."""
    env_file = tmp_path / ".env"

    env_file.write_text(
        "APP_NAME=Test Backend\nPORT=8080\nLOG_LEVEL=WARNING\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "Test Backend"
    assert settings.port == 8080
    assert settings.log_level == "WARNING"


def test_environment_overrides_env_file(monkeypatch, tmp_path):
    """Verify environment variables override dotenv values."""
    env_file = tmp_path / ".env"
    env_file.write_text("PORT=8000\n", encoding="utf-8")

    monkeypatch.setenv("PORT", "9000")

    settings = Settings(_env_file=env_file)

    assert settings.port == 9000


@pytest.mark.parametrize("invalid_port", [0, -1, 65536, "abc"])
def test_invalid_port(invalid_port):
    """Verify invalid ports are rejected."""
    with pytest.raises(ValidationError, match="port"):
        Settings(port=invalid_port, _env_file=None)


def test_invalid_environment():
    """Verify unsupported environments are rejected."""
    with pytest.raises(ValidationError, match="environment"):
        Settings(environment="invalid", _env_file=None)


def test_invalid_log_level():
    """Verify unsupported logging levels are rejected."""
    with pytest.raises(ValidationError, match="log_level"):
        Settings(log_level="INVALID", _env_file=None)


def test_secret_masking(monkeypatch):
    """Verify secret values are masked in representations."""
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-secret")

    settings = Settings(_env_file=None)

    assert settings.github_webhook_secret is not None
    assert str(settings.github_webhook_secret) == "**********"
    assert settings.github_webhook_secret.get_secret_value() == "test-secret"
    assert "test-secret" not in repr(settings)


def test_settings_caching():
    """Verify repeated calls return the same settings instance."""
    first = get_settings()
    second = get_settings()

    assert first is second
