"""Tests for the GitHub REST API client."""

from unittest.mock import AsyncMock

import httpx
import pytest

import app.integrations.github.client as github_client_module
from app.integrations.github.client import (
    GitHubAPIError,
    GitHubClient,
)


@pytest.fixture
def mock_github_client(monkeypatch):
    """Provide a GitHub client with mocked HTTP transport and token manager."""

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
            github_client_module.httpx,
            "AsyncClient",
            client_factory,
        )

    token_manager = AsyncMock()
    token_manager.get_access_token.return_value = "test-access-token"
    token_manager.refresh_access_token.return_value = "refreshed-access-token"

    def response_handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "id": 123456,
                "name": "inventory-service",
                "full_name": "premortem-ai/inventory-service",
            },
        )

    install_handler(response_handler)

    client = GitHubClient(token_manager=token_manager)

    return client, token_manager, requests, install_handler


@pytest.mark.anyio
async def test_get_repository_success(mock_github_client):
    client, token_manager, requests, _ = mock_github_client

    result = await client.get_repository(
        "premortem-ai",
        "inventory-service",
    )

    assert result["id"] == 123456
    assert result["name"] == "inventory-service"
    assert result["full_name"] == "premortem-ai/inventory-service"

    assert len(requests) == 1

    request = requests[0]

    assert request.method == "GET"
    assert request.url == ("https://api.github.com/repos/premortem-ai/inventory-service")

    assert request.headers["Authorization"] == "Bearer test-access-token"
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == "2026-03-10"
    assert request.headers["User-Agent"] == "PreMortem-AI"

    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_not_awaited()


@pytest.mark.anyio
async def test_repository_url_components_are_encoded(mock_github_client):
    client, _, requests, _ = mock_github_client

    await client.get_repository(
        "organization name",
        "repository/name",
    )

    assert requests[0].url.raw_path == (b"/repos/organization%20name/repository%2Fname")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("", "inventory-service"),
        ("premortem-ai", ""),
        ("   ", "inventory-service"),
        ("premortem-ai", "   "),
    ],
)
async def test_empty_repository_fields_raise_value_error(
    mock_github_client,
    owner,
    repo,
):
    client, token_manager, requests, _ = mock_github_client

    with pytest.raises(
        ValueError,
        match="Repository owner and name are required",
    ):
        await client.get_repository(owner, repo)

    assert requests == []
    token_manager.get_access_token.assert_not_awaited()


@pytest.mark.anyio
async def test_unauthorized_request_refreshes_token_and_retries(
    mock_github_client,
):
    client, token_manager, requests, install_handler = mock_github_client

    responses = [
        httpx.Response(401, json={"message": "Bad credentials"}),
        httpx.Response(
            200,
            json={
                "id": 123456,
                "name": "inventory-service",
            },
        ),
    ]

    def handler(request):
        requests.append(request)
        return responses.pop(0)

    install_handler(handler)

    result = await client.get_repository(
        "premortem-ai",
        "inventory-service",
    )

    assert result["id"] == 123456
    assert len(requests) == 2

    assert requests[0].headers["Authorization"] == "Bearer test-access-token"
    assert requests[1].headers["Authorization"] == "Bearer refreshed-access-token"

    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_awaited_once()


@pytest.mark.anyio
async def test_second_unauthorized_response_raises_github_api_error(
    mock_github_client,
):
    client, token_manager, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)
        return httpx.Response(
            401,
            json={"message": "Bad credentials"},
        )

    install_handler(handler)

    with pytest.raises(GitHubAPIError) as exc_info:
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert exc_info.value.status_code == 401
    assert str(exc_info.value) == "GitHub authentication failed."

    assert len(requests) == 2
    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status_code", "expected_message"),
    [
        (
            403,
            "GitHub denied the request. Check app permissions and API rate limits.",
        ),
        (
            404,
            "GitHub resource was not found or is inaccessible to this installation.",
        ),
        (
            500,
            "GitHub API request failed with status 500.",
        ),
        (
            502,
            "GitHub API request failed with status 502.",
        ),
        (
            503,
            "GitHub API request failed with status 503.",
        ),
    ],
)
async def test_github_http_errors(
    mock_github_client,
    status_code,
    expected_message,
):
    client, token_manager, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)
        return httpx.Response(
            status_code,
            json={"message": "GitHub API error"},
        )

    install_handler(handler)

    with pytest.raises(GitHubAPIError) as exc_info:
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert exc_info.value.status_code == status_code
    assert str(exc_info.value) == expected_message

    assert len(requests) == 1
    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_not_awaited()


@pytest.mark.anyio
async def test_network_failure_raises_github_api_error(
    mock_github_client,
):
    client, token_manager, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    install_handler(handler)

    with pytest.raises(
        GitHubAPIError,
        match="Could not communicate with the GitHub API",
    ) as exc_info:
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert exc_info.value.status_code is None
    assert len(requests) == 1

    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_not_awaited()


@pytest.mark.anyio
async def test_invalid_json_response_raises_github_api_error(
    mock_github_client,
):
    client, _, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            content=b"invalid-json",
            headers={"Content-Type": "application/json"},
        )

    install_handler(handler)

    with pytest.raises(
        GitHubAPIError,
        match="GitHub returned an invalid JSON response",
    ) as exc_info:
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert exc_info.value.status_code is None
    assert len(requests) == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "response_body",
    [
        ["unexpected", "list"],
        "unexpected string",
        123,
        None,
    ],
)
async def test_unexpected_response_format_raises_github_api_error(
    mock_github_client,
    response_body,
):
    client, _, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)

        if response_body is None:
            return httpx.Response(
                200,
                content=b"null",
                headers={"Content-Type": "application/json"},
            )

        return httpx.Response(
            200,
            json=response_body,
        )

    install_handler(handler)

    with pytest.raises(
        GitHubAPIError,
        match="GitHub returned an unexpected response format",
    ) as exc_info:
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert exc_info.value.status_code is None
    assert len(requests) == 1


@pytest.mark.anyio
async def test_token_generation_failure_propagates(
    mock_github_client,
):
    client, token_manager, requests, _ = mock_github_client

    token_manager.get_access_token.side_effect = RuntimeError("Token generation failed")

    with pytest.raises(
        RuntimeError,
        match="Token generation failed",
    ):
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert requests == []
    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_not_awaited()


@pytest.mark.anyio
async def test_refresh_token_failure_propagates(
    mock_github_client,
):
    client, token_manager, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)
        return httpx.Response(
            401,
            json={"message": "Bad credentials"},
        )

    install_handler(handler)

    token_manager.refresh_access_token.side_effect = RuntimeError("Token refresh failed")

    with pytest.raises(
        RuntimeError,
        match="Token refresh failed",
    ):
        await client.get_repository(
            "premortem-ai",
            "inventory-service",
        )

    assert len(requests) == 1
    token_manager.get_access_token.assert_awaited_once()
    token_manager.refresh_access_token.assert_awaited_once()


@pytest.mark.anyio
async def test_get_pull_request_success(mock_github_client):
    client, _, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "id": 987654,
                "number": 15,
                "title": "Update inventory reservation",
                "state": "open",
            },
        )

    install_handler(handler)

    result = await client.get_pull_request(
        "premortem-ai",
        "inventory-service",
        15,
    )

    assert result["id"] == 987654
    assert result["number"] == 15
    assert result["title"] == "Update inventory reservation"

    assert requests[0].url.path == ("/repos/premortem-ai/inventory-service/pulls/15")


@pytest.mark.anyio
async def test_get_pull_request_files_success(mock_github_client):
    client, _, requests, install_handler = mock_github_client

    files = [
        {
            "filename": "app/services/inventory.py",
            "status": "modified",
            "additions": 5,
            "deletions": 2,
            "changes": 7,
            "patch": "@@ -1,2 +1,5 @@\n-old\n+new",
        },
        {
            "filename": "app/models/product.py",
            "status": "added",
            "additions": 10,
            "deletions": 0,
            "changes": 10,
            "patch": "@@ -0,0 +1,10 @@\n+new file",
        },
    ]

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=files)

    install_handler(handler)

    result = await client.get_pull_request_files(
        "premortem-ai",
        "inventory-service",
        15,
    )

    assert len(result) == 2
    assert result[0]["status"] == "modified"
    assert result[0]["additions"] == 5
    assert result[0]["deletions"] == 2
    assert result[0]["patch"] == files[0]["patch"]

    assert result[1]["status"] == "added"
    assert result[1]["patch"] == files[1]["patch"]


@pytest.mark.anyio
async def test_get_pull_request_commits_success(mock_github_client):
    client, _, requests, install_handler = mock_github_client

    commits = [
        {
            "sha": "abc123",
            "commit": {
                "message": "Add inventory validation",
            },
        },
        {
            "sha": "def456",
            "commit": {
                "message": "Fix reservation logic",
            },
        },
    ]

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=commits)

    install_handler(handler)

    result = await client.get_pull_request_commits(
        "premortem-ai",
        "inventory-service",
        15,
    )

    assert len(result) == 2
    assert result[0]["sha"] == "abc123"
    assert result[1]["sha"] == "def456"


@pytest.mark.anyio
async def test_get_pull_request_files_handles_pagination(
    mock_github_client,
):
    client, _, requests, install_handler = mock_github_client

    def handler(request):
        requests.append(request)

        if request.url.params.get("page") == "2":
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "app/models/product.py",
                        "status": "added",
                        "additions": 10,
                        "deletions": 0,
                        "changes": 10,
                    }
                ],
            )

        return httpx.Response(
            200,
            json=[
                {
                    "filename": "app/services/inventory.py",
                    "status": "modified",
                    "additions": 5,
                    "deletions": 2,
                    "changes": 7,
                }
            ],
            headers={
                "Link": (
                    "<https://api.github.com/repos/premortem-ai/"
                    "inventory-service/pulls/15/files"
                    '?per_page=100&page=2>; rel="next"'
                )
            },
        )

    install_handler(handler)

    result = await client.get_pull_request_files(
        "premortem-ai",
        "inventory-service",
        15,
    )

    assert len(result) == 2

    assert result[0]["filename"] == "app/services/inventory.py"
    assert result[1]["filename"] == "app/models/product.py"

    assert len(requests) == 2
    assert requests[0].url.params["per_page"] == "100"
    assert requests[1].url.params["page"] == "2"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "pull_number",
    [0, -1, True, "15"],
)
async def test_invalid_pull_request_number_raises_value_error(
    mock_github_client,
    pull_number,
):
    client, token_manager, requests, _ = mock_github_client

    with pytest.raises(
        ValueError,
        match="Pull Request number must be a positive integer",
    ):
        await client.get_pull_request(
            "premortem-ai",
            "inventory-service",
            pull_number,
        )

    assert requests == []
    token_manager.get_access_token.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("", "inventory-service"),
        ("premortem-ai", ""),
        ("   ", "inventory-service"),
        ("premortem-ai", "   "),
    ],
)
async def test_invalid_pull_request_repository_fields(
    mock_github_client,
    owner,
    repo,
):
    client, token_manager, requests, _ = mock_github_client

    with pytest.raises(
        ValueError,
        match="Repository owner and name are required",
    ):
        await client.get_pull_request(
            owner,
            repo,
            15,
        )

    assert requests == []
    token_manager.get_access_token.assert_not_awaited()


@pytest.mark.anyio
async def test_get_file_contents_uses_exact_commit_sha(mock_github_client):
    client, token_manager, requests, install_handler = mock_github_client

    source = b"def calculate_price(price):\n    return price * 1.18\n"

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            content=source,
        )

    install_handler(handler)

    result = await client.get_file_contents(
        "premortem-ai",
        "inventory-service",
        "app/inventory.py",
        "abc1234567890",
    )

    assert result == source
    assert requests[0].url.params["ref"] == "abc1234567890"
    assert requests[0].headers["Accept"] == "application/vnd.github.raw+json"

    token_manager.get_access_token.assert_awaited_once()


@pytest.mark.anyio
async def test_get_file_contents_preserves_binary_bytes(mock_github_client):
    client, _, _, install_handler = mock_github_client

    binary_content = b"\x89PNG\r\n\x1a\n\x00\xff"

    install_handler(
        lambda request: httpx.Response(
            200,
            content=binary_content,
        )
    )

    result = await client.get_file_contents(
        "premortem-ai",
        "inventory-service",
        "assets/logo.png",
        "def1234567890",
    )

    assert result == binary_content
