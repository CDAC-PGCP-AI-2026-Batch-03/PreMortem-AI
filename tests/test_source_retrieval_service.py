"""Tests for source retrieval service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from app.core.exceptions import (
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.integrations.github.client import GitHubAPIError
from app.schemas.code_analysis.enums import (
    ChangeType,
    SourceRetrievalStatus,
    SupportedLanguage,
)
from app.services.source_retrieval_service import SourceRetrievalService


@pytest.fixture
def mock_github_client():
    client = MagicMock()
    client.get_file_contents = AsyncMock()
    return client


def make_service(mock_github_client, changed_files):
    """Create a service with a mocked persisted PR revision."""

    repository = SimpleNamespace(
        owner="premortem-ai",
        name="inventory-service",
    )

    pull_request = SimpleNamespace(
        id=10,
        repository=repository,
    )

    revision = SimpleNamespace(
        base_sha="base1234567",
        head_sha="head1234567",
        files_complete=True,
        pull_request=pull_request,
        files=changed_files,
    )

    db = MagicMock()

    service = SourceRetrievalService(
        db=db,
        github_client=mock_github_client,
    )

    service.pull_request_repository.get_pull_request_revision = MagicMock(
        return_value=revision,
    )

    return service


@pytest.mark.anyio
async def test_retrieve_modified_file_at_exact_commits(mock_github_client):
    changed_file = SimpleNamespace(
        filename="app/inventory.py",
        previous_filename=None,
        status="modified",
    )

    mock_github_client.get_file_contents.side_effect = [
        b"old inventory code\n",
        b"new inventory code\n",
    ]

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    assert len(results) == 1

    result = results[0]

    assert result.file_path == "app/inventory.py"
    assert result.change_type == ChangeType.MODIFIED
    assert result.status == SourceRetrievalStatus.COMPLETE

    assert result.base_source.content == "old inventory code\n"
    assert result.head_source.content == "new inventory code\n"

    assert result.base_source.commit_sha == "base1234567"
    assert result.head_source.commit_sha == "head1234567"

    assert result.language == SupportedLanguage.PYTHON

    assert mock_github_client.get_file_contents.await_args_list == [
        call(
            owner="premortem-ai",
            repo="inventory-service",
            file_path="app/inventory.py",
            commit_sha="base1234567",
        ),
        call(
            owner="premortem-ai",
            repo="inventory-service",
            file_path="app/inventory.py",
            commit_sha="head1234567",
        ),
    ]


@pytest.mark.anyio
async def test_retrieve_added_file_only_fetches_head(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="app/new_module.py",
        previous_filename=None,
        status="added",
    )

    mock_github_client.get_file_contents.return_value = b"new module\n"

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.change_type == ChangeType.ADDED
    assert result.base_source is None
    assert result.head_source.content == "new module\n"
    assert result.status == SourceRetrievalStatus.COMPLETE

    mock_github_client.get_file_contents.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inventory-service",
        file_path="app/new_module.py",
        commit_sha="head1234567",
    )


@pytest.mark.anyio
async def test_retrieve_deleted_file_only_fetches_base(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="app/old_module.py",
        previous_filename=None,
        status="removed",
    )

    mock_github_client.get_file_contents.return_value = b"old module\n"

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.change_type == ChangeType.DELETED
    assert result.base_source.content == "old module\n"
    assert result.head_source is None
    assert result.status == SourceRetrievalStatus.COMPLETE

    mock_github_client.get_file_contents.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inventory-service",
        file_path="app/old_module.py",
        commit_sha="base1234567",
    )


@pytest.mark.anyio
async def test_retrieve_renamed_file_uses_both_paths(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="app/new_name.py",
        previous_filename="app/old_name.py",
        status="renamed",
    )

    mock_github_client.get_file_contents.side_effect = [
        b"old name content\n",
        b"new name content\n",
    ]

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.change_type == ChangeType.MODIFIED
    assert result.file_path == "app/new_name.py"
    assert result.previous_file_path == "app/old_name.py"

    assert result.base_source.file_path == "app/old_name.py"
    assert result.head_source.file_path == "app/new_name.py"

    assert result.status == SourceRetrievalStatus.COMPLETE

    assert mock_github_client.get_file_contents.await_args_list == [
        call(
            owner="premortem-ai",
            repo="inventory-service",
            file_path="app/old_name.py",
            commit_sha="base1234567",
        ),
        call(
            owner="premortem-ai",
            repo="inventory-service",
            file_path="app/new_name.py",
            commit_sha="head1234567",
        ),
    ]


@pytest.mark.anyio
async def test_retrieve_sources_fails_when_revision_is_missing(
    mock_github_client,
):
    service = make_service(mock_github_client, [])

    service.pull_request_repository.get_pull_request_revision.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await service.retrieve_sources(
            repository_id=1,
            pull_request_number=15,
            base_sha="unknown-base",
            head_sha="unknown-head",
        )

    mock_github_client.get_file_contents.assert_not_awaited()


@pytest.mark.anyio
async def test_retrieve_sources_rejects_incomplete_file_snapshot(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="app/inventory.py",
        previous_filename=None,
        status="modified",
    )

    service = make_service(mock_github_client, [changed_file])

    revision = service.pull_request_repository.get_pull_request_revision.return_value
    revision.files_complete = False

    with pytest.raises(ServiceUnavailableError):
        await service.retrieve_sources(
            repository_id=1,
            pull_request_number=15,
            base_sha="base1234567",
            head_sha="head1234567",
        )

    mock_github_client.get_file_contents.assert_not_awaited()


@pytest.mark.anyio
async def test_binary_file_is_skipped(mock_github_client):
    changed_file = SimpleNamespace(
        filename="assets/image.png",
        previous_filename=None,
        status="modified",
    )

    mock_github_client.get_file_contents.return_value = b"\x89PNG\r\n\x1a\n\x00binary"

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.SKIPPED
    assert result.base_source is None
    assert result.head_source is None
    assert any("Binary files" in warning for warning in result.warnings) is False
    assert any("Binary files" in error for error in result.errors)


@pytest.mark.anyio
async def test_oversized_file_is_skipped(mock_github_client):
    from app.services.source_retrieval_service import MAX_SOURCE_FILE_BYTES

    changed_file = SimpleNamespace(
        filename="app/large_module.py",
        previous_filename=None,
        status="modified",
    )

    mock_github_client.get_file_contents.return_value = b"x" * (MAX_SOURCE_FILE_BYTES + 1)

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.SKIPPED
    assert result.base_source is None
    assert result.head_source is None
    assert any("exceeds" in warning for warning in result.warnings) is False
    assert any("exceeds" in error for error in result.errors)


@pytest.mark.anyio
async def test_partial_result_when_one_version_is_missing(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="app/inventory.py",
        previous_filename=None,
        status="modified",
    )

    mock_github_client.get_file_contents.side_effect = [
        GitHubAPIError("Not found", status_code=404),
        b"new inventory code\n",
    ]

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.PARTIAL
    assert result.base_source is None
    assert result.head_source.content == "new inventory code\n"
    assert any("not found" in error for error in result.errors)


@pytest.mark.anyio
async def test_failed_result_when_both_versions_cannot_be_retrieved(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="app/inventory.py",
        previous_filename=None,
        status="modified",
    )

    mock_github_client.get_file_contents.side_effect = GitHubAPIError(
        "GitHub unavailable",
        status_code=500,
    )

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.FAILED
    assert result.base_source is None
    assert result.head_source is None
    assert len(result.errors) == 2


@pytest.mark.anyio
async def test_unknown_extension_is_retrieved_with_unknown_language(
    mock_github_client,
):
    changed_file = SimpleNamespace(
        filename="config/custom.conf",
        previous_filename=None,
        status="added",
    )

    mock_github_client.get_file_contents.return_value = b"setting=value\n"

    service = make_service(mock_github_client, [changed_file])

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=15,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.COMPLETE
    assert result.language == SupportedLanguage.UNKNOWN
    assert result.head_source.content == "setting=value\n"


@pytest.mark.anyio
async def test_invalid_utf8_file_is_skipped(mock_github_client):
    mock_github_client.get_file_contents.return_value = b"\xff\xfe\x80"

    service = make_service(
        mock_github_client,
        [
            SimpleNamespace(
                filename="data.py",
                previous_filename=None,
                status="modified",
            )
        ],
    )

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=10,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.SKIPPED
    assert result.base_source is None
    assert result.head_source is None
    assert result.errors


@pytest.mark.anyio
async def test_renamed_file_without_previous_filename_is_partial(
    mock_github_client,
):
    mock_github_client.get_file_contents.return_value = b"print('hello')"

    service = make_service(
        mock_github_client,
        [
            SimpleNamespace(
                filename="new_name.py",
                previous_filename=None,
                status="renamed",
            )
        ],
    )

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=10,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.PARTIAL
    assert result.base_source is None
    assert result.head_source is not None
    assert result.errors


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status_code", "expected_message"),
    [
        (403, "access was denied or rate-limited"),
        (429, "access was denied or rate-limited"),
        (None, "GitHub was unavailable"),
    ],
)
async def test_github_api_failures_are_reported(
    mock_github_client,
    status_code,
    expected_message,
):
    mock_github_client.get_file_contents.side_effect = GitHubAPIError(
        "GitHub request failed",
        status_code=status_code,
    )

    service = make_service(
        mock_github_client,
        [
            SimpleNamespace(
                filename="example.py",
                previous_filename=None,
                status="modified",
            )
        ],
    )

    results = await service.retrieve_sources(
        repository_id=1,
        pull_request_number=10,
        base_sha="base1234567",
        head_sha="head1234567",
    )

    result = results[0]

    assert result.status == SourceRetrievalStatus.FAILED
    assert result.base_source is None
    assert result.head_source is None
    assert any(expected_message in error for error in result.errors)
