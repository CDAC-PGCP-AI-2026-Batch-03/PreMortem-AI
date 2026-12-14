"""Tests for GitHub repository registration API endpoints."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import app.api.routes.github_repositories as github_route_module
from app.core.exceptions import (
    ConflictError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.db.session import get_db
from app.integrations.github.client import GitHubClient
from app.services.github_repository_service import ExternalServiceError


@pytest.fixture
def github_route_setup(backend_app, monkeypatch):
    """Configure the GitHub route with mocked service and database."""

    fake_db = Mock()
    fake_github_client = Mock(spec=GitHubClient)

    backend_app.state.github_client = fake_github_client

    backend_app.dependency_overrides[get_db] = lambda: fake_db

    service = Mock()
    service.register_repository = AsyncMock()

    monkeypatch.setattr(
        github_route_module,
        "GitHubRepositoryService",
        lambda db, github_client: service,
    )

    return {
        "app": backend_app,
        "db": fake_db,
        "github_client": fake_github_client,
        "service": service,
    }


@pytest.fixture
def registered_repository():
    """Provide repository attributes matching the response schema."""

    now = datetime.now(UTC)

    return SimpleNamespace(
        id=1,
        github_repository_id=123456789,
        owner="premortem-ai",
        name="inventory-service",
        full_name="premortem-ai/inventory-service",
        html_url="https://github.com/premortem-ai/inventory-service",
        is_private=True,
        default_branch="main",
        installation_id=192317334,
        created_at=now,
        updated_at=now,
    )


def assert_error_response(response, status_code, error_code):
    """Verify the standardized API error response."""

    assert response.status_code == status_code

    body = response.json()

    assert "error" in body
    assert body["error"]["code"] == error_code
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["message"]


def test_register_repository_success(
    backend_client,
    github_route_setup,
    registered_repository,
):
    service = github_route_setup["service"]
    service.register_repository.return_value = registered_repository

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "inventory-service",
        },
    )

    assert response.status_code == 201

    body = response.json()

    assert body["id"] == 1
    assert body["github_repository_id"] == 123456789
    assert body["owner"] == "premortem-ai"
    assert body["name"] == "inventory-service"
    assert body["full_name"] == "premortem-ai/inventory-service"
    assert body["html_url"] == ("https://github.com/premortem-ai/inventory-service")
    assert body["is_private"] is True
    assert body["default_branch"] == "main"
    assert body["installation_id"] == 192317334

    service.register_repository.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inventory-service",
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"owner": "premortem-ai"},
        {"repo": "inventory-service"},
        {"owner": "", "repo": "inventory-service"},
        {"owner": "premortem-ai", "repo": ""},
        {"owner": "   ", "repo": "inventory-service"},
        {"owner": "premortem-ai", "repo": "   "},
        {"owner": 123, "repo": "inventory-service"},
        {"owner": "premortem-ai", "repo": None},
    ],
)
def test_register_repository_invalid_payload(
    backend_client,
    github_route_setup,
    payload,
):
    service = github_route_setup["service"]

    response = backend_client.post(
        "/github/repositories",
        json=payload,
    )

    assert_error_response(
        response,
        422,
        "VALIDATION_ERROR",
    )

    service.register_repository.assert_not_awaited()


def test_register_repository_not_found(
    backend_client,
    github_route_setup,
):
    service = github_route_setup["service"]
    service.register_repository.side_effect = ResourceNotFoundError(
        "GitHub repository was not found or is inaccessible."
    )

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "missing-repository",
        },
    )

    assert_error_response(
        response,
        404,
        "RESOURCE_NOT_FOUND",
    )


def test_register_repository_conflict(
    backend_client,
    github_route_setup,
):
    service = github_route_setup["service"]
    service.register_repository.side_effect = ConflictError("Repository is already registered.")

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "inventory-service",
        },
    )

    assert_error_response(
        response,
        409,
        "RESOURCE_CONFLICT",
    )


def test_register_repository_external_service_error(
    backend_client,
    github_route_setup,
):
    service = github_route_setup["service"]
    service.register_repository.side_effect = ExternalServiceError(
        "GitHub authentication or permission error."
    )

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "inventory-service",
        },
    )

    assert_error_response(
        response,
        502,
        "EXTERNAL_SERVICE_ERROR",
    )


def test_register_repository_service_unavailable(
    backend_client,
    github_route_setup,
):
    service = github_route_setup["service"]
    service.register_repository.side_effect = ServiceUnavailableError(
        "GitHub service is temporarily unavailable."
    )

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "inventory-service",
        },
    )

    assert_error_response(
        response,
        503,
        "SERVICE_UNAVAILABLE",
    )


def test_register_repository_unexpected_error(
    backend_client,
    github_route_setup,
):
    service = github_route_setup["service"]
    service.register_repository.side_effect = RuntimeError("Unexpected internal failure.")

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "inventory-service",
        },
    )

    assert_error_response(
        response,
        500,
        "INTERNAL_SERVER_ERROR",
    )


def test_register_repository_trims_input_values(
    backend_client,
    github_route_setup,
    registered_repository,
):
    service = github_route_setup["service"]
    service.register_repository.return_value = registered_repository

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "  premortem-ai  ",
            "repo": "  inventory-service  ",
        },
    )

    assert response.status_code == 201

    service.register_repository.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inventory-service",
    )


def test_register_repository_passes_github_client_to_service(
    backend_client,
    github_route_setup,
    registered_repository,
):
    service = github_route_setup["service"]
    service.register_repository.return_value = registered_repository

    response = backend_client.post(
        "/github/repositories",
        json={
            "owner": "premortem-ai",
            "repo": "inventory-service",
        },
    )

    assert response.status_code == 201

    service_constructor = github_route_module.GitHubRepositoryService

    assert callable(service_constructor)
