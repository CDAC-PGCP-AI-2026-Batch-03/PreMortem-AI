"""Tests for GitHub App installation access-token management."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import httpx
import pytest

import app.integrations.github.token_manager as token_manager_module
from app.integrations.github.token_manager import (
    GitHubInstallationTokenManager,
)


@pytest.fixture
def token_manager_setup(monkeypatch):
    """Configure a mocked GitHub installation and HTTP API."""

    settings = Mock()
    settings.github_installation_id = 192317334

    monkeypatch.setattr(
        token_manager_module,
        "get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        token_manager_module,
        "generate_app_jwt",
        lambda: "test-app-jwt",
    )

    return settings


@pytest.fixture
def mock_github_api(monkeypatch):
    """Provide a mocked asynchronous GitHub API client."""

    real_async_client = httpx.AsyncClient
    requests = []

    def install_handler(handler):
        transport = httpx.MockTransport(handler)

        def client_factory(*args, **kwargs):
            return real_async_client(
                *args,
                transport=transport,
                **kwargs,
            )

        monkeypatch.setattr(
            token_manager_module.httpx,
            "AsyncClient",
            client_factory,
        )

    def successful_handler(request):
        requests.append(request)

        return httpx.Response(
            201,
            json={
                "token": "ghs_test_installation_token",
                "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            },
        )

    install_handler(successful_handler)

    return requests, install_handler


@pytest.mark.anyio
async def test_generate_installation_access_token_success(
    token_manager_setup,
    mock_github_api,
):
    """Verify successful installation-token generation."""

    requests, _ = mock_github_api

    manager = GitHubInstallationTokenManager()

    token = await manager.get_access_token()

    assert token == "ghs_test_installation_token"
    assert len(requests) == 1

    request = requests[0]

    assert request.method == "POST"
    assert request.url.path == ("/app/installations/192317334/access_tokens")
    assert request.headers["Authorization"] == "Bearer test-app-jwt"
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == "2026-03-10"


@pytest.mark.anyio
async def test_installation_access_token_is_cached(
    token_manager_setup,
    mock_github_api,
):
    """Verify a valid installation token is reused."""

    requests, _ = mock_github_api

    manager = GitHubInstallationTokenManager()

    first_token = await manager.get_access_token()
    second_token = await manager.get_access_token()

    assert first_token == second_token
    assert len(requests) == 1


@pytest.mark.anyio
async def test_expired_installation_token_is_regenerated(
    token_manager_setup,
    mock_github_api,
):
    """Verify tokens close to expiration are regenerated."""

    requests, _ = mock_github_api

    manager = GitHubInstallationTokenManager()

    first_token = await manager.get_access_token()

    manager._expires_at = datetime.now(UTC) + timedelta(minutes=2)

    second_token = await manager.get_access_token()

    assert first_token == second_token
    assert len(requests) == 2


@pytest.mark.anyio
async def test_refresh_access_token_generates_new_token(
    token_manager_setup,
    mock_github_api,
):
    """Verify explicit refresh generates a new installation token."""

    requests, _ = mock_github_api

    manager = GitHubInstallationTokenManager()

    first_token = await manager.get_access_token()
    refreshed_token = await manager.refresh_access_token()

    assert first_token == refreshed_token
    assert len(requests) == 2


@pytest.mark.anyio
async def test_missing_installation_id_raises_error(monkeypatch):
    """Verify missing installation ID is rejected."""

    settings = Mock()
    settings.github_installation_id = None

    monkeypatch.setattr(
        token_manager_module,
        "get_settings",
        lambda: settings,
    )

    manager = GitHubInstallationTokenManager()

    with pytest.raises(
        ValueError,
        match="GITHUB_INSTALLATION_ID is not configured",
    ):
        await manager.get_access_token()


@pytest.mark.anyio
async def test_github_rejected_token_request(
    token_manager_setup,
    mock_github_api,
):
    """Verify GitHub HTTP errors are handled."""

    _, install_handler = mock_github_api

    def handler(request):
        return httpx.Response(
            403,
            json={"message": "Resource not accessible by integration"},
        )

    install_handler(handler)

    manager = GitHubInstallationTokenManager()

    with pytest.raises(
        RuntimeError,
        match="GitHub rejected the installation token request",
    ):
        await manager.get_access_token()


@pytest.mark.anyio
async def test_github_network_failure(
    token_manager_setup,
    mock_github_api,
):
    """Verify GitHub network failures are handled."""

    _, install_handler = mock_github_api

    def handler(request):
        raise httpx.ConnectError("Connection failed")

    install_handler(handler)

    manager = GitHubInstallationTokenManager()

    with pytest.raises(
        RuntimeError,
        match="Could not communicate with the GitHub API",
    ):
        await manager.get_access_token()


@pytest.mark.anyio
async def test_invalid_github_json_response(
    token_manager_setup,
    mock_github_api,
):
    """Verify invalid JSON responses are rejected."""

    _, install_handler = mock_github_api

    def handler(request):
        return httpx.Response(
            201,
            content=b"invalid-json",
            headers={"Content-Type": "application/json"},
        )

    install_handler(handler)

    manager = GitHubInstallationTokenManager()

    with pytest.raises(
        RuntimeError,
        match="invalid installation token response",
    ):
        await manager.get_access_token()


@pytest.mark.anyio
async def test_missing_token_in_github_response(
    token_manager_setup,
    mock_github_api,
):
    """Verify a response without an access token is rejected."""

    _, install_handler = mock_github_api

    def handler(request):
        return httpx.Response(
            201,
            json={
                "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            },
        )

    install_handler(handler)

    manager = GitHubInstallationTokenManager()

    with pytest.raises(
        RuntimeError,
        match="invalid installation access token",
    ):
        await manager.get_access_token()


@pytest.mark.anyio
async def test_missing_expiration_in_github_response(
    token_manager_setup,
    mock_github_api,
):
    """Verify a response without expiration is rejected."""

    _, install_handler = mock_github_api

    def handler(request):
        return httpx.Response(
            201,
            json={"token": "ghs_test_installation_token"},
        )

    install_handler(handler)

    manager = GitHubInstallationTokenManager()

    with pytest.raises(
        RuntimeError,
        match="invalid token expiration timestamp",
    ):
        await manager.get_access_token()
