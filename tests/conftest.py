"""Shared fixtures for backend integration tests."""

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

load_dotenv()


@pytest.fixture
def backend_settings():
    """Provide controlled settings for backend tests."""

    return Settings(
        app_name="PreMortem AI Test",
        app_version="0.1.0",
        environment="testing",
        debug=False,
        _env_file=None,
    )


@pytest.fixture
def backend_app(monkeypatch, backend_settings):
    """Create an isolated backend application."""

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: backend_settings,
    )

    monkeypatch.setattr(
        "app.main.configure_logging",
        lambda: None,
    )

    return create_app()


@pytest.fixture
def backend_client(backend_app):
    """Provide a client with application lifespan support."""

    with TestClient(
        backend_app,
        raise_server_exceptions=False,
    ) as client:
        yield client
