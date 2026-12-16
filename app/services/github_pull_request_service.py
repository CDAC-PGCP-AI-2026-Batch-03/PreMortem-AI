"""Business logic for retrieving and persisting GitHub Pull Request data."""

import asyncio
from typing import NoReturn

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ExternalServiceError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.integrations.github.client import GitHubAPIError, GitHubClient
from app.models.github_repository import GitHubRepository
from app.repositories.pull_request_repository import PullRequestRepository
from app.schemas.github_pull_request import (
    GitHubPRMetadata,
    GitHubPullRequestData,
)
from app.schemas.github_webhook import GitHubPullRequestEvent

MAX_SNAPSHOT_RETRIES = 3


class PullRequestService:
    """Retrieve, validate, and persist GitHub Pull Request information."""

    def __init__(
        self,
        db: Session,
        github_client: GitHubClient | None = None,
    ) -> None:
        self.db = db
        self.github_client = github_client or GitHubClient()
        self.pull_request_repository = PullRequestRepository(db)

    async def retrieve_pull_request(
        self,
        event: GitHubPullRequestEvent,
    ) -> GitHubPullRequestData:
        """Retrieve and validate all required data for a Pull Request event."""

        _, data = await self._retrieve_pull_request_data(event)
        return data

    async def retrieve_and_persist_pull_request(
        self,
        event: GitHubPullRequestEvent,
    ) -> GitHubPullRequestData:
        """Retrieve Pull Request data and persist it before returning."""

        repository, data = await self._retrieve_pull_request_data(event)

        self.pull_request_repository.save_pull_request(
            repository=repository,
            data=data,
        )

        return data

    async def _retrieve_pull_request_data(
        self,
        event: GitHubPullRequestEvent,
    ) -> tuple[GitHubRepository, GitHubPullRequestData]:
        """Retrieve a consistent Pull Request snapshot and its registered repository."""

        repository = self.db.scalar(
            select(GitHubRepository).where(
                GitHubRepository.github_repository_id == event.repository_id
            )
        )

        if repository is None:
            raise ResourceNotFoundError(
                message="The repository associated with this Pull Request is not registered."
            )

        try:
            for attempt in range(MAX_SNAPSHOT_RETRIES):
                # Capture the initial state of the Pull Request.
                initial_metadata = await self.github_client.get_pull_request(
                    owner=repository.owner,
                    repo=repository.name,
                    pull_number=event.pr_number,
                )

                initial_pr = GitHubPRMetadata.model_validate(initial_metadata)

                # Retrieve files and commits concurrently.
                changed_files, commits = await asyncio.gather(
                    self.github_client.get_pull_request_files(
                        owner=repository.owner,
                        repo=repository.name,
                        pull_number=event.pr_number,
                    ),
                    self.github_client.get_pull_request_commits(
                        owner=repository.owner,
                        repo=repository.name,
                        pull_number=event.pr_number,
                    ),
                )

                # Capture the state again after retrieving the collections.
                latest_metadata = await self.github_client.get_pull_request(
                    owner=repository.owner,
                    repo=repository.name,
                    pull_number=event.pr_number,
                )

                latest_pr = GitHubPRMetadata.model_validate(latest_metadata)

                # Ensure the base and head commits did not change during retrieval.
                snapshot_is_stable = (
                    initial_pr.head.sha == latest_pr.head.sha
                    and initial_pr.base.sha == latest_pr.base.sha
                )

                if not snapshot_is_stable:
                    if attempt < MAX_SNAPSHOT_RETRIES - 1:
                        continue

                    raise ServiceUnavailableError(
                        message=(
                            "The Pull Request changed repeatedly during data retrieval. "
                            "Please try again later."
                        )
                    )

                # Validate the complete snapshot using the latest metadata.
                data = GitHubPullRequestData.model_validate(
                    {
                        "repository_owner": repository.owner,
                        "repository_name": repository.name,
                        "repository_id": repository.github_repository_id,
                        "pull_request": latest_pr,
                        "changed_files": changed_files,
                        "commits": commits,
                    }
                )

                return repository, data

        except GitHubAPIError as exc:
            self._raise_github_error(exc)

        except RuntimeError as exc:
            raise ExternalServiceError(
                message="GitHub App authentication or configuration failed."
            ) from exc

        except ValidationError as exc:
            raise ExternalServiceError(
                message="GitHub returned Pull Request data in an unexpected format."
            ) from exc

        raise ServiceUnavailableError(
            message="Unable to retrieve a consistent Pull Request snapshot."
        )

    @staticmethod
    def _raise_github_error(exc: GitHubAPIError) -> NoReturn:
        """Translate GitHub API errors into application exceptions."""

        if exc.status_code == 404:
            raise ResourceNotFoundError(
                message="The Pull Request was not found or is inaccessible "
                "to the configured GitHub App installation."
            ) from exc

        if exc.status_code in (401, 403):
            raise ExternalServiceError(
                message=(
                    "GitHub rejected the request. Check the GitHub App "
                    "authentication, installation, and repository permissions."
                )
            ) from exc

        if exc.status_code is None or exc.status_code >= 500:
            raise ServiceUnavailableError(
                message="GitHub is temporarily unavailable. Please try again later."
            ) from exc

        raise ExternalServiceError(message="GitHub returned an unexpected response.") from exc
