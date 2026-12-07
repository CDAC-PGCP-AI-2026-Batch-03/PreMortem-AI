"""Tests for centralized API exception handling."""

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.exceptions import (
    AppException,
    ConflictError,
    ResourceNotFoundError,
    ServiceUnavailableError,
    register_exception_handlers,
)


class AnalysisRequest(BaseModel):
    """Example request schema for validation tests."""

    pr_number: int


@pytest.fixture
def client():
    """Create an isolated FastAPI application for testing."""

    app = FastAPI(debug=False)

    register_exception_handlers(app)

    @app.get("/test/application-error")
    async def application_error():
        raise AppException("Invalid application operation.")

    @app.get("/test/not-found")
    async def not_found():
        raise ResourceNotFoundError("Pull request not found.")

    @app.get("/test/conflict")
    async def conflict():
        raise ConflictError("Analysis already exists.")

    @app.get("/test/unavailable")
    async def unavailable():
        raise ServiceUnavailableError()

    @app.get("/test/http-error")
    async def http_error():
        raise HTTPException(
            status_code=403,
            detail="Private implementation details",
        )

    @app.get("/test/unauthorized")
    async def unauthorized():
        raise HTTPException(
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.post("/test/validation")
    async def validate_request(payload: AnalysisRequest):
        return payload

    @app.get("/test/unexpected")
    async def unexpected_error():
        raise RuntimeError("private-internal-information")

    @app.get("/test/http-server-error")
    async def http_server_error():
        raise HTTPException(
            status_code=500,
            detail="private-server-information",
        )

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


@pytest.mark.parametrize(
    ("path", "status_code", "error_code"),
    [
        (
            "/test/application-error",
            400,
            "APPLICATION_ERROR",
        ),
        (
            "/test/not-found",
            404,
            "RESOURCE_NOT_FOUND",
        ),
        (
            "/test/conflict",
            409,
            "RESOURCE_CONFLICT",
        ),
        (
            "/test/unavailable",
            503,
            "SERVICE_UNAVAILABLE",
        ),
    ],
)
def test_application_exceptions(
    client,
    path,
    status_code,
    error_code,
):
    """Verify custom application exception responses."""

    response = client.get(path)

    assert response.status_code == status_code
    assert response.json()["error"]["code"] == error_code
    assert "message" in response.json()["error"]


def test_custom_exception_message(client):
    """Verify public application messages are preserved."""

    response = client.get("/test/not-found")

    assert response.json() == {
        "error": {
            "code": "RESOURCE_NOT_FOUND",
            "message": "Pull request not found.",
        }
    }


def test_http_exception(client):
    """Verify HTTP exceptions use the standardized schema."""

    response = client.get("/test/http-error")

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "HTTP_403",
            "message": "Forbidden",
        }
    }

    assert "Private implementation details" not in response.text


def test_nonexistent_route(client):
    """Verify framework-generated 404 errors are handled."""

    response = client.get("/nonexistent-route")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_404"


def test_http_exception_headers(client):
    """Verify important HTTP headers are preserved."""

    response = client.get("/test/unauthorized")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_method_not_allowed(client):
    """Verify framework-generated 405 errors are handled."""

    response = client.post("/test/not-found")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "HTTP_405"
    assert "GET" in response.headers["Allow"]


def test_request_validation_error(client):
    """Verify invalid request data produces a 422 response."""

    response = client.post(
        "/test/validation",
        json={"pr_number": "invalid-number"},
    )

    assert response.status_code == 422

    error = response.json()["error"]

    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "Request validation failed."
    assert error["details"][0]["location"] == [
        "body",
        "pr_number",
    ]


def test_validation_does_not_expose_input(client):
    """Verify raw validation inputs are not returned."""

    response = client.post(
        "/test/validation",
        json={"pr_number": "private-input-value"},
    )

    assert response.status_code == 422
    assert "private-input-value" not in response.text


def test_unexpected_exception(client):
    """Verify unexpected exceptions return a safe 500 response."""

    response = client.get("/test/unexpected")

    assert response.status_code == 500

    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
        }
    }


def test_unexpected_exception_hides_internal_details(client):
    """Verify internal exception information is not exposed."""

    response = client.get("/test/unexpected")

    assert "private-internal-information" not in response.text
    assert "RuntimeError" not in response.text
    assert "Traceback" not in response.text


def test_http_server_error_hides_details(client):
    """Verify HTTP server errors hide private details."""

    response = client.get("/test/http-server-error")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "HTTP_500"
    assert "private-server-information" not in response.text


def test_valid_request_is_unaffected(client):
    """Verify exception handling does not affect valid requests."""

    response = client.post(
        "/test/validation",
        json={"pr_number": 42},
    )

    assert response.status_code == 200
    assert response.json() == {"pr_number": 42}
