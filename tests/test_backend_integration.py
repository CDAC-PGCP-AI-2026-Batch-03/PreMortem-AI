"""Integration tests for the complete FastAPI backend."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.exceptions import ResourceNotFoundError
from app.schemas.error import ErrorResponse
from app.schemas.health import HealthResponse

pytestmark = pytest.mark.integration


class AnalysisRequest(BaseModel):
    """Temporary request model for integration testing."""

    pr_number: int


@pytest.fixture
def error_client(backend_app):
    """Register temporary routes for error integration tests."""

    @backend_app.get("/test/custom-error")
    async def custom_error():
        raise ResourceNotFoundError("Pull request not found.")

    @backend_app.get("/test/unexpected-error")
    async def unexpected_error():
        raise RuntimeError("private-internal-information")

    @backend_app.get("/test/http-error")
    async def http_error():
        raise HTTPException(
            status_code=401,
            detail="private-authentication-information",
            headers={"WWW-Authenticate": "Bearer"},
        )

    @backend_app.post("/test/validation")
    async def validation(payload: AnalysisRequest):
        return payload

    with TestClient(
        backend_app,
        raise_server_exceptions=False,
    ) as client:
        yield client


def test_complete_health_request_flow(
    backend_client,
    backend_settings,
):
    """Verify settings, routing and response serialization."""

    response = backend_client.get("/health")

    assert response.status_code == 200

    health = HealthResponse.model_validate(response.json())

    assert health.status == "healthy"
    assert health.service == backend_settings.app_name
    assert health.version == backend_settings.app_version


def test_lifecycle_and_health_integration(backend_app):
    """Verify lifecycle state and health endpoint together."""

    assert backend_app.state.is_started is False

    with TestClient(backend_app) as client:
        assert backend_app.state.is_started is True

        response = client.get("/health")

        assert response.status_code == 200

    assert backend_app.state.is_started is False


def test_custom_exception_in_actual_backend(error_client):
    """Verify custom errors use registered application handlers."""

    response = error_client.get("/test/custom-error")

    assert response.status_code == 404

    error = ErrorResponse.model_validate(response.json())

    assert error.error.code == "RESOURCE_NOT_FOUND"
    assert error.error.message == "Pull request not found."


def test_unexpected_exception_in_actual_backend(error_client):
    """Verify unexpected failures return a safe error response."""

    response = error_client.get("/test/unexpected-error")

    assert response.status_code == 500

    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
        }
    }

    assert "private-internal-information" not in response.text
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text


def test_http_exception_in_actual_backend(error_client):
    """Verify HTTP errors preserve required headers."""

    response = error_client.get("/test/http-error")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"

    assert response.json() == {
        "error": {
            "code": "HTTP_401",
            "message": "Unauthorized",
        }
    }

    assert "private-authentication-information" not in response.text


def test_validation_error_in_actual_backend(error_client):
    """Verify validation errors use the centralized schema."""

    response = error_client.post(
        "/test/validation",
        json={"pr_number": "private-invalid-input"},
    )

    assert response.status_code == 422

    error = ErrorResponse.model_validate(response.json())

    assert error.error.code == "VALIDATION_ERROR"
    assert error.error.details is not None

    assert error.error.details[0].location == [
        "body",
        "pr_number",
    ]

    assert "private-invalid-input" not in response.text


def test_malformed_json_request(error_client):
    """Verify malformed JSON receives a safe validation error."""

    response = error_client.post(
        "/test/validation",
        content='{"pr_number":',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_valid_request_after_failure(error_client):
    """Verify the application continues responding after an error."""

    failed = error_client.get("/test/unexpected-error")
    healthy = error_client.get("/health")

    assert failed.status_code == 500
    assert healthy.status_code == 200
    assert healthy.json()["status"] == "healthy"


def test_multiple_application_lifecycles(backend_app):
    """Verify repeated startup and shutdown execution."""

    for _ in range(3):
        with TestClient(backend_app) as client:
            assert backend_app.state.is_started is True
            assert client.get("/health").status_code == 200

        assert backend_app.state.is_started is False


def test_temporary_routes_not_exposed(backend_client):
    """Verify test-only routes are absent from the normal backend."""

    response = backend_client.get("/test/unexpected-error")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_404"


def test_openapi_matches_runtime_metadata(
    backend_client,
    backend_settings,
):
    """Verify OpenAPI and runtime configuration are consistent."""

    health = backend_client.get("/health").json()
    specification = backend_client.get("/openapi.json").json()

    assert specification["info"]["title"] == health["service"]
    assert specification["info"]["version"] == health["version"]

    assert health["service"] == backend_settings.app_name
    assert "/health" in specification["paths"]


def test_unknown_route_returns_standard_error(backend_client):
    """Verify unknown routes use the application error contract."""

    response = backend_client.get("/unknown-endpoint")

    assert response.status_code == 404

    error = ErrorResponse.model_validate(response.json())

    assert error.error.code == "HTTP_404"
    assert error.error.details is None
