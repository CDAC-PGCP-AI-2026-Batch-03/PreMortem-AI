"""Tests for database health checks and API responses."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from app.api.routes import health as health_routes
from app.db import health as database_health
from app.main import create_app

pytestmark = pytest.mark.unit


@pytest.fixture
def configured_database(monkeypatch):
    """Provide test database configuration without real credentials."""

    settings = SimpleNamespace(
        database_url=SecretStr("postgresql+psycopg://test:test@localhost/test_db")
    )

    monkeypatch.setattr(
        database_health,
        "get_settings",
        lambda: settings,
    )


def test_successful_health_check(monkeypatch, configured_database):
    """Verify a successful database query."""

    engine = MagicMock()

    connection = engine.connect.return_value.__enter__.return_value

    connection.execute.return_value.scalar_one.return_value = 1

    monkeypatch.setattr(
        database_health,
        "get_engine",
        lambda: engine,
    )

    assert database_health.check_database_connection() is True

    connection.execute.assert_called_once()
    engine.connect.return_value.__exit__.assert_called_once()


def test_missing_database_configuration(monkeypatch, caplog):
    """Verify missing database configuration is handled."""

    settings = SimpleNamespace(database_url=None)
    get_engine = Mock()

    monkeypatch.setattr(
        database_health,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(database_health, "get_engine", get_engine)

    assert database_health.check_database_connection() is False

    get_engine.assert_not_called()

    assert "DATABASE_URL is not configured" in caplog.text


def test_database_connection_failure(monkeypatch, configured_database, caplog):
    """Verify database connectivity failures are logged."""

    engine = MagicMock()

    engine.connect.side_effect = OperationalError(
        "SELECT 1",
        {},
        RuntimeError("Simulated connection failure"),
    )

    monkeypatch.setattr(
        database_health,
        "get_engine",
        lambda: engine,
    )

    assert database_health.check_database_connection() is False

    assert "Database connectivity check failed" in caplog.text
    assert "OperationalError" in caplog.text
    assert "Simulated connection failure" not in caplog.text


def test_query_failure_releases_connection(monkeypatch, configured_database):
    """Verify connections are released when a query fails."""

    engine = MagicMock()

    connection = engine.connect.return_value.__enter__.return_value

    connection.execute.side_effect = OperationalError(
        "SELECT 1",
        {},
        RuntimeError("Query failed"),
    )

    monkeypatch.setattr(
        database_health,
        "get_engine",
        lambda: engine,
    )

    assert database_health.check_database_connection() is False

    engine.connect.return_value.__exit__.assert_called_once()


def test_database_health_endpoint_success(monkeypatch):
    """Verify the database endpoint returns HTTP 200."""

    monkeypatch.setattr(
        health_routes,
        "check_database_connection",
        lambda: True,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/db")

    assert response.status_code == 200

    assert response.json() == {
        "status": "healthy",
        "database": "connected",
    }


def test_database_health_endpoint_failure(monkeypatch):
    """Verify the database endpoint returns HTTP 503."""

    monkeypatch.setattr(
        health_routes,
        "check_database_connection",
        lambda: False,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/db")

    assert response.status_code == 503

    assert response.json() == {
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "Database is temporarily unavailable.",
        }
    }


def test_application_liveness_during_database_failure(
    monkeypatch,
):
    """Verify the application remains alive without PostgreSQL."""

    monkeypatch.setattr(
        health_routes,
        "check_database_connection",
        lambda: False,
    )

    with TestClient(create_app()) as client:
        database_response = client.get("/health/db")
        application_response = client.get("/health")

    assert database_response.status_code == 503
    assert application_response.status_code == 200

    assert application_response.json()["status"] == "healthy"


def test_database_health_recovery(monkeypatch):
    """Verify the endpoint recovers after temporary failure."""

    check_connection = Mock(side_effect=[False, True])

    monkeypatch.setattr(
        health_routes,
        "check_database_connection",
        check_connection,
    )

    with TestClient(create_app()) as client:
        first_response = client.get("/health/db")
        second_response = client.get("/health/db")

    assert first_response.status_code == 503
    assert second_response.status_code == 200


def test_database_health_openapi_schema():
    """Verify database health responses appear in OpenAPI."""

    with TestClient(create_app()) as client:
        response = client.get("/openapi.json")

    endpoint = response.json()["paths"]["/health/db"]["get"]

    assert "200" in endpoint["responses"]
    assert "503" in endpoint["responses"]
    assert "500" in endpoint["responses"]
