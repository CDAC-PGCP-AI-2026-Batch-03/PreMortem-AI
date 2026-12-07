"""Tests for FastAPI application initialization and lifecycle."""

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException

from app.core.config import Settings
from app.core.exceptions import AppException
from app.main import create_app
from app.server import main as run_server


@pytest.fixture(autouse=True)
def isolate_application_configuration(monkeypatch):
    """Isolate application settings and global logging."""

    settings = Settings(_env_file=None)

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        "app.core.logging.get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        "app.main.configure_logging",
        lambda: None,
    )

    return settings


def test_create_app_returns_fastapi_instance():
    """Verify the application factory returns FastAPI."""

    application = create_app()

    assert isinstance(application, FastAPI)


def test_application_factory_creates_independent_instances():
    """Verify each factory call creates a new application."""

    first = create_app()
    second = create_app()

    assert first is not second


def test_application_metadata():
    """Verify application metadata comes from settings."""

    application = create_app()
    settings = application.state.settings

    assert application.title == settings.app_name
    assert application.version == settings.app_version


def test_application_initial_state():
    """Verify the application is not started initially."""

    application = create_app()

    assert application.state.is_started is False


def test_application_startup():
    """Verify startup lifecycle execution."""

    application = create_app()

    with TestClient(application):
        assert application.state.is_started is True


def test_application_shutdown():
    """Verify shutdown lifecycle execution."""

    application = create_app()

    with TestClient(application):
        assert application.state.is_started is True

    assert application.state.is_started is False


def test_logging_initialized_during_startup():
    """Verify logging is configured during startup."""

    application = create_app()

    with patch("app.main.configure_logging") as configure:
        with TestClient(application):
            configure.assert_called_once()


def test_exception_handlers_registered():
    """Verify centralized exception handlers are registered."""

    application = create_app()

    assert AppException in application.exception_handlers
    assert HTTPException in application.exception_handlers
    assert RequestValidationError in application.exception_handlers
    assert Exception in application.exception_handlers


def test_application_uses_standardized_errors():
    """Verify the actual application uses custom error responses."""

    application = create_app()

    with TestClient(application) as client:
        response = client.get("/nonexistent-route")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "HTTP_404",
            "message": "Not Found",
        }
    }


@pytest.mark.parametrize(
    ("environment", "debug", "expected"),
    [
        ("development", True, True),
        ("development", False, False),
        ("testing", True, False),
        ("testing", False, False),
        ("production", True, False),
        ("production", False, False),
    ],
)
def test_debug_mode_security(
    monkeypatch,
    environment,
    debug,
    expected,
):
    """Verify debug mode is restricted to development."""

    settings = Settings(
        environment=environment,
        debug=debug,
        _env_file=None,
    )

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: settings,
    )

    application = create_app()

    assert application.debug is expected


def test_swagger_ui_available():
    """Verify Swagger documentation is accessible."""

    with TestClient(create_app()) as client:
        response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger-ui" in response.text


def test_redoc_available():
    """Verify ReDoc documentation is accessible."""

    with TestClient(create_app()) as client:
        response = client.get("/redoc")

    assert response.status_code == 200
    assert "redoc" in response.text.lower()


def test_openapi_metadata():
    """Verify OpenAPI metadata matches application settings."""

    application = create_app()

    with TestClient(application) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200

    specification = response.json()

    assert specification["info"]["title"] == application.title
    assert specification["info"]["version"] == application.version


def test_server_launcher_uses_settings(monkeypatch):
    """Verify Uvicorn receives the configured server settings."""

    settings = Settings(
        host="127.0.0.1",
        port=9000,
        log_level="WARNING",
        environment="production",
        _env_file=None,
    )

    monkeypatch.setattr(
        "app.server.get_settings",
        lambda: settings,
    )

    with patch("app.server.uvicorn.run") as uvicorn_run:
        run_server()

    uvicorn_run.assert_called_once_with(
        "app.main:app",
        host="127.0.0.1",
        port=9000,
        log_level="warning",
        reload=False,
    )
