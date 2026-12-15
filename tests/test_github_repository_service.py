"""Tests for GitHub repository registration service."""

import os
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ExternalServiceError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.integrations.github.client import GitHubAPIError
from app.models.github_repository import GitHubRepository
from app.services.github_repository_service import GitHubRepositoryService


@pytest.fixture
def db_session():
    """Provide an isolated PostgreSQL session for each test."""

    database_url = os.getenv("PREMORTEM_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("PREMORTEM_TEST_DATABASE_URL is not configured.")

    engine = create_engine(
        database_url,
        connect_args={"connect_timeout": 5},
    )

    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.mark.anyio
async def test_register_repository_success(db_session):
    """Verify successful GitHub repository registration."""

    repository_data = {
        "id": 987654321,
        "owner": {"login": "premortem-ai"},
        "name": "test-repository",
        "full_name": "premortem-ai/test-repository",
        "html_url": "https://github.com/premortem-ai/test-repository",
        "private": True,
        "default_branch": "main",
    }

    github_client = Mock()
    github_client.get_repository = AsyncMock(return_value=repository_data)

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    registered_repository = await service.register_repository(
        owner="premortem-ai",
        repo="test-repository",
    )

    assert registered_repository.github_repository_id == 987654321
    assert registered_repository.owner == "premortem-ai"
    assert registered_repository.name == "test-repository"
    assert registered_repository.full_name == "premortem-ai/test-repository"
    assert registered_repository.is_private is True
    assert registered_repository.default_branch == "main"

    persisted_repository = db_session.scalar(
        select(GitHubRepository).where(GitHubRepository.github_repository_id == 987654321)
    )

    assert persisted_repository is not None
    assert persisted_repository.full_name == "premortem-ai/test-repository"

    github_client.get_repository.assert_awaited_once_with(
        owner="premortem-ai",
        repo="test-repository",
    )


@pytest.mark.anyio
async def test_register_duplicate_repository_raises_conflict(db_session):
    """Verify duplicate GitHub repositories are rejected."""

    repository = GitHubRepository(
        github_repository_id=987654322,
        owner="premortem-ai",
        name="duplicate-repository",
        full_name="premortem-ai/duplicate-repository",
        html_url="https://github.com/premortem-ai/duplicate-repository",
        is_private=True,
        default_branch="main",
        installation_id=192317334,
    )

    db_session.add(repository)
    db_session.commit()

    repository_data = {
        "id": 987654322,
        "owner": {"login": "premortem-ai"},
        "name": "duplicate-repository",
        "full_name": "premortem-ai/duplicate-repository",
        "html_url": "https://github.com/premortem-ai/duplicate-repository",
        "private": True,
        "default_branch": "main",
    }

    github_client = Mock()
    github_client.get_repository = AsyncMock(return_value=repository_data)

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    with pytest.raises(ConflictError):
        await service.register_repository(
            owner="premortem-ai",
            repo="duplicate-repository",
        )

    github_client.get_repository.assert_awaited_once()


@pytest.mark.anyio
async def test_register_inaccessible_repository_raises_not_found(db_session):
    """Verify inaccessible GitHub repositories raise a not-found error."""

    github_client = Mock()
    github_client.get_repository = AsyncMock(
        side_effect=GitHubAPIError(
            "Repository not found.",
            status_code=404,
        ),
    )

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    with pytest.raises(ResourceNotFoundError):
        await service.register_repository(
            owner="premortem-ai",
            repo="inaccessible-repository",
        )

    github_client.get_repository.assert_awaited_once_with(
        owner="premortem-ai",
        repo="inaccessible-repository",
    )


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [401, 403])
async def test_register_repository_authentication_failure(
    db_session,
    status_code,
):
    """Verify GitHub authentication and permission failures are handled."""

    github_client = Mock()
    github_client.get_repository = AsyncMock(
        side_effect=GitHubAPIError(
            "GitHub rejected the request.",
            status_code=status_code,
        ),
    )

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    with pytest.raises(ExternalServiceError):
        await service.register_repository(
            owner="premortem-ai",
            repo="test-repository",
        )

    github_client.get_repository.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [500, 502, 503])
async def test_register_repository_github_server_error(
    db_session,
    status_code,
):
    """Verify GitHub server errors raise a service-unavailable error."""

    github_client = Mock()
    github_client.get_repository = AsyncMock(
        side_effect=GitHubAPIError(
            "GitHub server error.",
            status_code=status_code,
        ),
    )

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    with pytest.raises(ServiceUnavailableError):
        await service.register_repository(
            owner="premortem-ai",
            repo="test-repository",
        )

    github_client.get_repository.assert_awaited_once()


@pytest.mark.anyio
async def test_register_repository_network_failure(db_session):
    """Verify GitHub network failures raise a service-unavailable error."""

    github_client = Mock()
    github_client.get_repository = AsyncMock(
        side_effect=GitHubAPIError(
            "Could not communicate with the GitHub API.",
            status_code=None,
        ),
    )

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    with pytest.raises(ServiceUnavailableError):
        await service.register_repository(
            owner="premortem-ai",
            repo="test-repository",
        )

    github_client.get_repository.assert_awaited_once()


@pytest.mark.anyio
async def test_register_repository_authentication_configuration_failure(
    db_session,
):
    """Verify GitHub App configuration failures are handled."""

    github_client = Mock()
    github_client.get_repository = AsyncMock(
        side_effect=RuntimeError("GitHub App authentication failed."),
    )

    service = GitHubRepositoryService(
        db=db_session,
        github_client=github_client,
    )

    with pytest.raises(ExternalServiceError):
        await service.register_repository(
            owner="premortem-ai",
            repo="test-repository",
        )

    github_client.get_repository.assert_awaited_once()
