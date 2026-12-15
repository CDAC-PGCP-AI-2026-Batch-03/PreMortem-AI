"""Business logic for registering GitHub repositories."""

from typing import NoReturn

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ExternalServiceError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.integrations.github.client import GitHubAPIError, GitHubClient
from app.models.github_repository import GitHubRepository


class GitHubRepositoryService:
    """Register GitHub repositories and persist their metadata."""

    def __init__(
        self,
        db: Session,
        github_client: GitHubClient | None = None,
    ) -> None:
        self.db = db
        self.github_client = github_client or GitHubClient()

    async def register_repository(
        self,
        owner: str,
        repo: str,
    ) -> GitHubRepository:
        """Register a GitHub repository in the PreMortem AI database."""

        repository_data = await self._fetch_repository_data(owner, repo)

        self._check_existing_repository(repository_data["id"])

        registered_repository = self._build_repository(repository_data)

        self._persist_repository(registered_repository)

        return registered_repository

    async def _fetch_repository_data(
        self,
        owner: str,
        repo: str,
    ) -> dict:
        """Fetch repository metadata and translate GitHub errors."""

        try:
            return await self.github_client.get_repository(
                owner=owner,
                repo=repo,
            )
        except GitHubAPIError as exc:
            self._raise_github_error(exc)
        except RuntimeError as exc:
            raise ExternalServiceError(
                message="GitHub App authentication or configuration failed."
            ) from exc

    @staticmethod
    def _raise_github_error(exc: GitHubAPIError) -> NoReturn:
        """Translate GitHub API errors into application exceptions."""

        if exc.status_code == 404:
            raise ResourceNotFoundError(
                message="The GitHub repository was not found or is inaccessible "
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

    def _check_existing_repository(self, github_repository_id: int) -> None:
        """Reject repositories that have already been registered."""

        existing_repository = self.db.scalar(
            select(GitHubRepository).where(
                GitHubRepository.github_repository_id == github_repository_id
            )
        )

        if existing_repository is not None:
            raise ConflictError(message="Repository is already registered.")

    @staticmethod
    def _build_repository(repository_data: dict) -> GitHubRepository:
        """Build a repository model from GitHub metadata."""

        settings = get_settings()

        if settings.github_installation_id is None:
            raise ExternalServiceError(message="GitHub App installation is not configured.")

        return GitHubRepository(
            github_repository_id=repository_data["id"],
            owner=repository_data["owner"]["login"],
            name=repository_data["name"],
            full_name=repository_data["full_name"],
            html_url=repository_data["html_url"],
            is_private=repository_data["private"],
            default_branch=repository_data["default_branch"],
            installation_id=settings.github_installation_id,
        )

    def _persist_repository(
        self,
        registered_repository: GitHubRepository,
    ) -> None:
        """Persist the repository and handle database errors."""

        try:
            self.db.add(registered_repository)
            self.db.commit()
            self.db.refresh(registered_repository)

        except IntegrityError as exc:
            self.db.rollback()
            self._handle_integrity_error(exc, registered_repository)

        except Exception:
            self.db.rollback()
            raise

    @staticmethod
    def _handle_integrity_error(
        exc: IntegrityError,
        registered_repository: GitHubRepository,
    ) -> NoReturn:
        """Translate duplicate repository constraint violations."""

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        if constraint_name == "uq_github_repositories_github_repository_id":
            raise ConflictError(
                message=(f"Repository '{registered_repository.full_name}' is already registered.")
            ) from exc

        raise exc
