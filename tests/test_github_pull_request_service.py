"""Tests for GitHub Pull Request retrieval service."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from app.core.exceptions import (
    ExternalServiceError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.integrations.github.client import GitHubAPIError
from app.schemas.github_webhook import GitHubPullRequestEvent
from app.services.github_pull_request_service import PullRequestService


@pytest.fixture
def valid_event():
    return GitHubPullRequestEvent(
        delivery_id="delivery-123",
        action="opened",
        repository_id=98765,
        pr_number=15,
        sender="developer",
    )


@pytest.fixture
def registered_repository():
    return SimpleNamespace(
        github_repository_id=98765,
        owner="premortem-ai",
        name="inventory-service",
    )


@pytest.fixture
def mock_github_client():
    client = MagicMock()

    client.get_pull_request = AsyncMock(
        return_value={
            "id": 987654,
            "number": 15,
            "title": "Update inventory reservation",
            "body": "Improve inventory validation.",
            "state": "open",
            "draft": False,
            "html_url": "https://github.com/premortem-ai/inventory-service/pull/15",
            "user": {"login": "developer", "id": 123},
            "base": {"ref": "main", "sha": "base123"},
            "head": {
                "ref": "feature/inventory-validation",
                "sha": "head456",
            },
            "created_at": "2026-12-15T10:00:00Z",
            "updated_at": "2026-12-15T11:00:00Z",
            "merged_at": None,
            "additions": 10,
            "deletions": 3,
            "changed_files": 1,
            "commits": 1,
        }
    )

    client.get_pull_request_files = AsyncMock(
        return_value=[
            {
                "filename": "app/services/inventory.py",
                "status": "modified",
                "additions": 10,
                "deletions": 3,
                "changes": 13,
                "patch": "@@ -10,3 +10,10 @@\n-old_code\n+new_code",
            }
        ]
    )

    client.get_pull_request_commits = AsyncMock(
        return_value=[
            {
                "sha": "commit123",
                "commit": {
                    "message": "Update inventory validation",
                    "author": {
                        "name": "Developer",
                        "email": "developer@example.com",
                        "date": "2026-12-15T10:30:00Z",
                    },
                    "committer": {
                        "name": "Developer",
                        "email": "developer@example.com",
                        "date": "2026-12-15T10:30:00Z",
                    },
                },
                "author": {"login": "developer", "id": 123},
                "committer": {"login": "developer", "id": 123},
                "html_url": ("https://github.com/premortem-ai/inventory-service/commit/commit123"),
            }
        ]
    )

    return client


@pytest.fixture
def mock_db(registered_repository):
    db = MagicMock()
    db.scalar.return_value = registered_repository
    return db


def _metadata_with_shas(mock_github_client, head_sha, base_sha):
    """Create PR metadata with specified head and base SHAs."""

    metadata = deepcopy(mock_github_client.get_pull_request.return_value)
    metadata["head"]["sha"] = head_sha
    metadata["base"]["sha"] = base_sha

    return metadata


@pytest.mark.anyio
async def test_retrieve_pull_request_success(
    valid_event,
    mock_db,
    mock_github_client,
):
    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    result = await service.retrieve_pull_request(valid_event)

    assert result.repository_owner == "premortem-ai"
    assert result.repository_name == "inventory-service"
    assert result.repository_id == 98765

    assert result.pull_request.number == 15
    assert result.pull_request.base.sha == "base123"
    assert result.pull_request.head.sha == "head456"

    assert len(result.changed_files) == 1
    assert result.changed_files[0].filename == "app/services/inventory.py"
    assert "+new_code" in result.changed_files[0].patch

    assert len(result.commits) == 1
    assert result.commits[0].commit.message == "Update inventory validation"

    expected_pr_call = call(
        owner="premortem-ai",
        repo="inventory-service",
        pull_number=15,
    )

    assert mock_github_client.get_pull_request.await_args_list == [
        expected_pr_call,
        expected_pr_call,
    ]

    mock_github_client.get_pull_request_files.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inventory-service",
        pull_number=15,
    )

    mock_github_client.get_pull_request_commits.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inventory-service",
        pull_number=15,
    )


@pytest.mark.anyio
async def test_retrieve_pull_request_uses_latest_metadata(
    valid_event,
    mock_db,
    mock_github_client,
):
    initial_metadata = _metadata_with_shas(
        mock_github_client,
        head_sha="head456",
        base_sha="base123",
    )

    latest_metadata = deepcopy(initial_metadata)
    latest_metadata["title"] = "Updated inventory reservation"

    mock_github_client.get_pull_request.side_effect = [
        initial_metadata,
        latest_metadata,
    ]

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    result = await service.retrieve_pull_request(valid_event)

    assert result.pull_request.title == "Updated inventory reservation"
    assert mock_github_client.get_pull_request.await_count == 2
    mock_github_client.get_pull_request_files.assert_awaited_once()
    mock_github_client.get_pull_request_commits.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("initial_head", "initial_base", "latest_head", "latest_base"),
    [
        ("head456", "base123", "head789", "base123"),
        ("head456", "base123", "head456", "base789"),
    ],
    ids=["head-sha-changed", "base-sha-changed"],
)
async def test_retrieve_pull_request_retries_when_snapshot_changes(
    valid_event,
    mock_db,
    mock_github_client,
    initial_head,
    initial_base,
    latest_head,
    latest_base,
):
    first_initial = _metadata_with_shas(
        mock_github_client,
        head_sha=initial_head,
        base_sha=initial_base,
    )

    first_latest = _metadata_with_shas(
        mock_github_client,
        head_sha=latest_head,
        base_sha=latest_base,
    )

    second_initial = deepcopy(first_latest)
    second_latest = deepcopy(first_latest)

    mock_github_client.get_pull_request.side_effect = [
        first_initial,
        first_latest,
        second_initial,
        second_latest,
    ]

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    result = await service.retrieve_pull_request(valid_event)

    assert result.pull_request.head.sha == latest_head
    assert result.pull_request.base.sha == latest_base

    assert mock_github_client.get_pull_request.await_count == 4
    assert mock_github_client.get_pull_request_files.await_count == 2
    assert mock_github_client.get_pull_request_commits.await_count == 2


@pytest.mark.anyio
async def test_retrieve_pull_request_fails_after_maximum_snapshot_retries(
    valid_event,
    mock_db,
    mock_github_client,
):
    metadata_responses = []

    for attempt in range(3):
        metadata_responses.extend(
            [
                _metadata_with_shas(
                    mock_github_client,
                    head_sha=f"head-initial-{attempt}",
                    base_sha="base123",
                ),
                _metadata_with_shas(
                    mock_github_client,
                    head_sha=f"head-latest-{attempt}",
                    base_sha="base123",
                ),
            ]
        )

    mock_github_client.get_pull_request.side_effect = metadata_responses

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    with pytest.raises(ServiceUnavailableError):
        await service.retrieve_pull_request(valid_event)

    assert mock_github_client.get_pull_request.await_count == 6
    assert mock_github_client.get_pull_request_files.await_count == 3
    assert mock_github_client.get_pull_request_commits.await_count == 3


@pytest.mark.anyio
async def test_failed_snapshot_does_not_persist_pull_request(
    valid_event,
    mock_db,
    mock_github_client,
):
    metadata_responses = []

    for attempt in range(3):
        metadata_responses.extend(
            [
                _metadata_with_shas(
                    mock_github_client,
                    head_sha=f"head-initial-{attempt}",
                    base_sha="base123",
                ),
                _metadata_with_shas(
                    mock_github_client,
                    head_sha=f"head-latest-{attempt}",
                    base_sha="base123",
                ),
            ]
        )

    mock_github_client.get_pull_request.side_effect = metadata_responses

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    service.pull_request_repository.save_pull_request = MagicMock()

    with pytest.raises(ServiceUnavailableError):
        await service.retrieve_and_persist_pull_request(valid_event)

    service.pull_request_repository.save_pull_request.assert_not_called()


@pytest.mark.anyio
async def test_retrieve_pull_request_repository_not_registered(
    valid_event,
    mock_github_client,
):
    db = MagicMock()
    db.scalar.return_value = None

    service = PullRequestService(
        db=db,
        github_client=mock_github_client,
    )

    with pytest.raises(ResourceNotFoundError):
        await service.retrieve_pull_request(valid_event)

    mock_github_client.get_pull_request.assert_not_awaited()
    mock_github_client.get_pull_request_files.assert_not_awaited()
    mock_github_client.get_pull_request_commits.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status_code", "expected_exception"),
    [
        (404, ResourceNotFoundError),
        (401, ExternalServiceError),
        (403, ExternalServiceError),
        (500, ServiceUnavailableError),
        (502, ServiceUnavailableError),
        (None, ServiceUnavailableError),
    ],
)
async def test_retrieve_pull_request_translates_github_errors(
    valid_event,
    mock_db,
    mock_github_client,
    status_code,
    expected_exception,
):
    mock_github_client.get_pull_request.side_effect = GitHubAPIError(
        "GitHub request failed.",
        status_code=status_code,
    )

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    with pytest.raises(expected_exception):
        await service.retrieve_pull_request(valid_event)


@pytest.mark.anyio
async def test_retrieve_pull_request_handles_authentication_configuration_error(
    valid_event,
    mock_db,
    mock_github_client,
):
    mock_github_client.get_pull_request.side_effect = RuntimeError(
        "Authentication configuration error."
    )

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    with pytest.raises(ExternalServiceError):
        await service.retrieve_pull_request(valid_event)


@pytest.mark.anyio
async def test_retrieve_pull_request_handles_invalid_github_response(
    valid_event,
    mock_db,
    mock_github_client,
):
    mock_github_client.get_pull_request.return_value = {
        "id": 987654,
        "number": 15,
        "title": "Incomplete response",
    }

    service = PullRequestService(
        db=mock_db,
        github_client=mock_github_client,
    )

    with pytest.raises(ExternalServiceError):
        await service.retrieve_pull_request(valid_event)
