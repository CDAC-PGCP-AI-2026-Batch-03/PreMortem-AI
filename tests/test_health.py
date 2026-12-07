"""Tests for the application health-check endpoint."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.health import HealthResponse


@pytest.fixture
def client(monkeypatch):
    """Create an isolated application for health-check tests."""

    settings = Settings(
        app_name="PreMortem AI",
        app_version="0.1.0",
        environment="testing",
        debug=False,
        _env_file=None,
    )

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        "app.main.configure_logging",
        lambda: None,
    )

    with TestClient(create_app()) as test_client:
        yield test_client


def test_health_endpoint_returns_200(client):
    """Verify the health endpoint is available."""

    response = client.get("/health")

    assert response.status_code == 200


def test_health_response_structure(client):
    """Verify the complete health response contract."""

    response = client.get("/health")

    assert response.json() == {
        "status": "healthy",
        "service": "PreMortem AI",
        "version": "0.1.0",
    }


def test_health_response_content_type(client):
    """Verify the health response is JSON."""

    response = client.get("/health")

    assert response.headers["content-type"].startswith("application/json")


def test_health_response_schema(client):
    """Verify the response matches the Pydantic schema."""

    response = client.get("/health")

    health = HealthResponse.model_validate(response.json())

    assert health.status == "healthy"
    assert health.service == "PreMortem AI"
    assert health.version == "0.1.0"


def test_health_uses_application_settings(monkeypatch):
    """Verify health metadata is loaded from settings."""

    settings = Settings(
        app_name="Custom Test Backend",
        app_version="2.0.0",
        environment="testing",
        debug=False,
        _env_file=None,
    )

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        "app.main.configure_logging",
        lambda: None,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "healthy",
        "service": "Custom Test Backend",
        "version": "2.0.0",
    }


def test_health_does_not_expose_sensitive_settings(monkeypatch):
    """Verify health responses do not expose credentials."""

    settings = Settings(
        database_url="example-private-database-url",
        github_webhook_secret="example-private-webhook-secret",
        environment="testing",
        debug=False,
        _env_file=None,
    )

    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        "app.main.configure_logging",
        lambda: None,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200

    assert set(response.json()) == {
        "status",
        "service",
        "version",
    }

    assert "example-private-database-url" not in response.text
    assert "example-private-webhook-secret" not in response.text


def test_health_rejects_post_requests(client):
    """Verify unsupported HTTP methods are rejected."""

    response = client.post("/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "HTTP_405"
    assert "GET" in response.headers["Allow"]


def test_health_repeated_requests(client):
    """Verify repeated health checks return consistent results."""

    first = client.get("/health")
    second = client.get("/health")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()


def test_health_documented_in_openapi(client):
    """Verify the health endpoint appears in OpenAPI."""

    response = client.get("/openapi.json")

    assert response.status_code == 200

    specification = response.json()

    assert "/health" in specification["paths"]
    assert "get" in specification["paths"]["/health"]


def test_health_openapi_response_models(client):
    """Verify success and error schemas are documented."""

    specification = client.get("/openapi.json").json()

    operation = specification["paths"]["/health"]["get"]

    responses = operation["responses"]

    assert "200" in responses
    assert "500" in responses

    success_schema = responses["200"]["content"]["application/json"]["schema"]

    error_schema = responses["500"]["content"]["application/json"]["schema"]

    assert success_schema["$ref"].endswith("/HealthResponse")
    assert error_schema["$ref"].endswith("/ErrorResponse")


def test_health_openapi_metadata(client):
    """Verify health documentation metadata."""

    specification = client.get("/openapi.json").json()

    operation = specification["paths"]["/health"]["get"]

    assert "System" in operation["tags"]
    assert operation["summary"] == "Check application health"
    assert operation["description"]
