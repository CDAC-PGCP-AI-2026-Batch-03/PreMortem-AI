"""Retrieve complete source files for an exact persisted PR revision."""

import asyncio
from pathlib import PurePosixPath

from app.core.exceptions import (
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.integrations.github.client import GitHubAPIError, GitHubClient
from app.repositories.pull_request_repository import PullRequestRepository
from app.schemas.code_analysis.enums import (
    ChangeType,
    SourceRetrievalStatus,
    SupportedLanguage,
)
from app.schemas.code_analysis.retrieval import SourceRetrievalResult
from app.schemas.code_analysis.source import FileMetadata, SourceFile

# Avoid passing excessively large files into downstream analysis.
MAX_SOURCE_FILE_BYTES = 1024 * 1024


class SourceRetrievalService:
    """Fetch source-file versions from GitHub at exact commit SHAs."""

    def __init__(
        self,
        db,
        github_client: GitHubClient | None = None,
    ) -> None:
        self.github_client = github_client or GitHubClient()
        self.pull_request_repository = PullRequestRepository(db)

    async def retrieve_sources(
        self,
        repository_id: int,
        pull_request_number: int,
        base_sha: str,
        head_sha: str,
    ) -> list[SourceRetrievalResult]:
        """Retrieve source versions for every file in a persisted PR revision."""

        revision = self.pull_request_repository.get_pull_request_revision(
            repository_id=repository_id,
            pull_request_number=pull_request_number,
            base_sha=base_sha,
            head_sha=head_sha,
        )

        if revision is None:
            raise ResourceNotFoundError("The requested pull request revision was not found.")

        if not revision.files_complete:
            raise ServiceUnavailableError(
                "The changed-file snapshot is incomplete. Source retrieval cannot safely continue."
            )

        pull_request = revision.pull_request
        repository = pull_request.repository

        results = []

        for changed_file in revision.files:
            results.append(
                await self._retrieve_file(
                    repository_id=repository_id,
                    pull_request_id=pull_request.id,
                    owner=repository.owner,
                    repo=repository.name,
                    changed_file=changed_file,
                    base_sha=revision.base_sha,
                    head_sha=revision.head_sha,
                )
            )

        return results

    @staticmethod
    def _resolve_file_paths(changed_file):
        """Determine the change type and source paths for a changed file."""

        github_status = changed_file.status.lower()
        filename = changed_file.filename
        previous_filename = changed_file.previous_filename
        warnings = []

        if github_status == "added":
            return ChangeType.ADDED, None, filename, warnings

        if github_status == "removed":
            return ChangeType.DELETED, filename, None, warnings

        if github_status == "renamed":
            if not previous_filename:
                warnings.append(
                    "GitHub marked this file as renamed but did not provide its previous filename."
                )

            return ChangeType.MODIFIED, previous_filename, filename, warnings

        if github_status not in ("modified",):
            warnings.append(
                f"Unrecognized GitHub file status '{github_status}'. Treated as a modified file."
            )

        return ChangeType.MODIFIED, filename, filename, warnings

    async def _retrieve_file_versions(
        self,
        repository_id: int,
        pull_request_id: int,
        owner: str,
        repo: str,
        base_path: str | None,
        head_path: str | None,
        base_sha: str,
        head_sha: str,
        is_rename_without_previous_path: bool,
    ):
        """Retrieve base and head versions of a changed file."""

        if is_rename_without_previous_path:
            head_source, head_error, head_skipped = await self._fetch_source(
                owner=owner,
                repo=repo,
                repository_id=repository_id,
                pull_request_id=pull_request_id,
                file_path=head_path,
                commit_sha=head_sha,
            )

            return (
                None,
                "The previous filename is unavailable for this rename.",
                False,
                head_source,
                head_error,
                head_skipped,
            )

        base_result, head_result = await asyncio.gather(
            self._fetch_source(
                owner=owner,
                repo=repo,
                repository_id=repository_id,
                pull_request_id=pull_request_id,
                file_path=base_path,
                commit_sha=base_sha,
            )
            if base_path
            else self._empty_source_result(),
            self._fetch_source(
                owner=owner,
                repo=repo,
                repository_id=repository_id,
                pull_request_id=pull_request_id,
                file_path=head_path,
                commit_sha=head_sha,
            )
            if head_path
            else self._empty_source_result(),
        )

        return (*base_result, *head_result)

    @staticmethod
    def _determine_retrieval_status(
        base_path,
        head_path,
        base_source,
        head_source,
        base_skipped,
        head_skipped,
        is_rename_without_previous_path,
    ):
        """Determine the retrieval status based on retrieved source versions."""

        expected_versions = int(base_path is not None) + int(head_path is not None)

        if is_rename_without_previous_path:
            expected_versions += 1

        retrieved_versions = int(base_source is not None) + int(head_source is not None)
        skipped_versions = int(base_skipped) + int(head_skipped)

        if retrieved_versions == expected_versions:
            return SourceRetrievalStatus.COMPLETE

        if retrieved_versions > 0:
            return SourceRetrievalStatus.PARTIAL

        if skipped_versions == expected_versions:
            return SourceRetrievalStatus.SKIPPED

        return SourceRetrievalStatus.FAILED

    async def _retrieve_file(
        self,
        repository_id: int,
        pull_request_id: int,
        owner: str,
        repo: str,
        changed_file,
        base_sha: str,
        head_sha: str,
    ) -> SourceRetrievalResult:
        """Retrieve the required base and head versions of one changed file."""

        github_status = changed_file.status.lower()

        change_type, base_path, head_path, warnings = self._resolve_file_paths(changed_file)

        filename = changed_file.filename
        previous_filename = changed_file.previous_filename
        errors = []

        (
            base_source,
            base_error,
            base_skipped,
            head_source,
            head_error,
            head_skipped,
        ) = await self._retrieve_file_versions(
            repository_id=repository_id,
            pull_request_id=pull_request_id,
            owner=owner,
            repo=repo,
            base_path=base_path,
            head_path=head_path,
            base_sha=base_sha,
            head_sha=head_sha,
            is_rename_without_previous_path=(github_status == "renamed" and not base_path),
        )

        if base_error:
            errors.append(f"Base version: {base_error}")

        if head_error:
            errors.append(f"Head version: {head_error}")

        if base_skipped:
            warnings.append("Base version was skipped.")

        if head_skipped:
            warnings.append("Head version was skipped.")

        status = self._determine_retrieval_status(
            base_path=base_path,
            head_path=head_path,
            base_source=base_source,
            head_source=head_source,
            base_skipped=base_skipped,
            head_skipped=head_skipped,
            is_rename_without_previous_path=(github_status == "renamed" and not base_path),
        )

        language_path = head_path or base_path or filename

        return SourceRetrievalResult(
            file_path=filename,
            previous_file_path=previous_filename,
            change_type=change_type,
            language=self._detect_language(language_path),
            base_commit_sha=base_sha,
            head_commit_sha=head_sha,
            base_source=base_source,
            head_source=head_source,
            status=status,
            warnings=warnings,
            errors=errors,
        )

    async def _empty_source_result(self):
        """Represent a file version that does not exist for this change type."""
        return None, None, False

    @staticmethod
    def _get_github_error_message(exc: GitHubAPIError, file_path: str, commit_sha: str) -> str:
        """Convert a GitHub API exception into a readable error message."""

        if exc.status_code == 404:
            return f"File '{file_path}' was not found or is inaccessible at commit {commit_sha}."

        if exc.status_code in (401, 403, 429):
            return (
                f"GitHub access was denied or rate-limited while retrieving "
                f"'{file_path}' at commit {commit_sha}."
            )

        if exc.status_code is None or exc.status_code >= 500:
            return f"GitHub was unavailable while retrieving '{file_path}' at commit {commit_sha}."

        return (
            f"GitHub returned HTTP {exc.status_code} while retrieving "
            f"'{file_path}' at commit {commit_sha}."
        )

    async def _fetch_source(
        self,
        owner: str,
        repo: str,
        repository_id: int,
        pull_request_id: int,
        file_path: str | None,
        commit_sha: str,
    ) -> tuple[SourceFile | None, str | None, bool]:
        """Fetch and validate one source-file version.

        Returns (source, error_message, was_skipped).
        """

        if file_path is None:
            return None, None, False

        try:
            raw_content = await self.github_client.get_file_contents(
                owner=owner,
                repo=repo,
                file_path=file_path,
                commit_sha=commit_sha,
            )

        except GitHubAPIError as exc:
            message = self._get_github_error_message(
                exc=exc,
                file_path=file_path,
                commit_sha=commit_sha,
            )
            return None, message, False

        except RuntimeError:
            return (
                None,
                "GitHub authentication or configuration failed.",
                False,
            )

        if len(raw_content) > MAX_SOURCE_FILE_BYTES:
            return (
                None,
                f"File exceeds the {MAX_SOURCE_FILE_BYTES}-byte retrieval limit.",
                True,
            )

        if b"\x00" in raw_content:
            return None, "Binary files are not supported for source analysis.", True

        try:
            content = raw_content.decode("utf-8")
        except UnicodeDecodeError:
            return None, "File is not valid UTF-8 text.", True

        language = self._detect_language(file_path)

        source = SourceFile(
            repository_id=str(repository_id),
            pull_request_id=str(pull_request_id),
            commit_sha=commit_sha,
            file_path=file_path,
            language=language,
            content=content,
            metadata=FileMetadata(
                line_count=len(content.splitlines()),
                byte_size=len(raw_content),
                encoding="utf-8",
            ),
        )

        return source, None, False

    @staticmethod
    def _detect_language(file_path: str) -> SupportedLanguage:
        """Identify languages currently supported by the shared contract."""

        suffix = PurePosixPath(file_path).suffix.lower()

        if suffix == ".py":
            return SupportedLanguage.PYTHON

        return SupportedLanguage.UNKNOWN
