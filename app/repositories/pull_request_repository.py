"""Database operations for GitHub Pull Request persistence."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.github_repository import GitHubRepository
from app.models.pull_request import (
    PullRequest,
    PullRequestCommit,
    PullRequestFile,
    PullRequestRevision,
)
from app.schemas.github_pull_request import (
    GitHubPRMetadata,
    GitHubPullRequestData,
)


class PullRequestRepository:
    """Persist GitHub Pull Requests and their historical revisions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def save_pull_request(
        self,
        repository: GitHubRepository,
        data: GitHubPullRequestData,
    ) -> PullRequest:
        """Save PR metadata and its code snapshot atomically.

        All PR metadata, revision, file, and commit changes are committed
        together. Any persistence failure rolls back the transaction.

        Existing complete file and commit snapshots are preserved when
        subsequent retrievals return incomplete collections.
        """

        metadata = data.pull_request

        try:
            pull_request = self.db.scalar(
                select(PullRequest).where(
                    PullRequest.repository_id == repository.id,
                    PullRequest.number == metadata.number,
                )
            )

            if pull_request is None:
                pull_request = PullRequest(
                    repository_id=repository.id,
                    github_pull_request_id=metadata.id,
                    number=metadata.number,
                )
                self.db.add(pull_request)

            self._update_pull_request_metadata(pull_request, metadata)

            self.db.flush()

            revision = self.db.scalar(
                select(PullRequestRevision).where(
                    PullRequestRevision.pull_request_id == pull_request.id,
                    PullRequestRevision.base_sha == metadata.base.sha,
                    PullRequestRevision.head_sha == metadata.head.sha,
                )
            )

            if revision is None:
                revision = PullRequestRevision(
                    pull_request_id=pull_request.id,
                    base_sha=metadata.base.sha,
                    head_sha=metadata.head.sha,
                )
                self.db.add(revision)
                self.db.flush()

            # Determine whether each collection was retrieved completely.
            files_complete = (
                len(data.changed_files) == metadata.changed_files and metadata.changed_files <= 3000
            )

            commits_complete = len(data.commits) == metadata.commits

            revision.expected_files_count = metadata.changed_files
            revision.expected_commits_count = metadata.commits

            # These flags indicate whether a complete snapshot has ever been
            # persisted for this revision. Incomplete retrievals must not
            # invalidate previously persisted complete snapshots.
            if files_complete:
                self.db.execute(
                    delete(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
                )
                self._save_changed_files(revision, data)
                revision.files_complete = True

            # Replace commits only when the incoming commit collection is complete.
            if commits_complete:
                self.db.execute(
                    delete(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
                )
                self._save_commits(revision, data)
                revision.commits_complete = True

            self.db.commit()
            self.db.refresh(pull_request)

            return pull_request

        except Exception:
            self.db.rollback()
            raise

    def get_pull_request_revision(
        self,
        repository_id: int,
        pull_request_number: int,
        base_sha: str,
        head_sha: str,
    ) -> PullRequestRevision | None:
        """Retrieve a PR revision with its repository and changed files."""

        statement = (
            select(PullRequestRevision)
            .join(PullRequest)
            .where(
                PullRequest.repository_id == repository_id,
                PullRequest.number == pull_request_number,
                PullRequestRevision.base_sha == base_sha,
                PullRequestRevision.head_sha == head_sha,
            )
        )

        revision = self.db.scalar(statement)

        if revision is None:
            return None

        # Load the related data while the database session is available.
        _ = revision.pull_request.repository
        _ = revision.files

        return revision

    @staticmethod
    def _update_pull_request_metadata(
        pull_request: PullRequest,
        metadata: GitHubPRMetadata,
    ) -> None:
        """Update the latest metadata for a Pull Request."""

        pull_request.github_pull_request_id = metadata.id
        pull_request.title = metadata.title
        pull_request.body = metadata.body
        pull_request.state = metadata.state
        pull_request.draft = metadata.draft
        pull_request.html_url = metadata.html_url

        pull_request.author_login = metadata.user.login
        pull_request.author_github_id = metadata.user.id

        pull_request.base_ref = metadata.base.ref
        pull_request.base_sha = metadata.base.sha
        pull_request.base_label = metadata.base.label

        pull_request.head_ref = metadata.head.ref
        pull_request.head_sha = metadata.head.sha
        pull_request.head_label = metadata.head.label

        pull_request.github_created_at = metadata.created_at
        pull_request.github_updated_at = metadata.updated_at
        pull_request.merged_at = metadata.merged_at

        pull_request.additions = metadata.additions
        pull_request.deletions = metadata.deletions
        pull_request.changed_files = metadata.changed_files
        pull_request.commits_count = metadata.commits

    @staticmethod
    def _save_changed_files(
        revision: PullRequestRevision,
        data: GitHubPullRequestData,
    ) -> None:
        """Save changed files associated with a revision."""

        for changed_file in data.changed_files:
            revision.files.append(
                PullRequestFile(
                    filename=changed_file.filename,
                    previous_filename=changed_file.previous_filename,
                    status=changed_file.status,
                    additions=changed_file.additions,
                    deletions=changed_file.deletions,
                    changes=changed_file.changes,
                    patch=changed_file.patch,
                    blob_url=changed_file.blob_url,
                    raw_url=changed_file.raw_url,
                    contents_url=changed_file.contents_url,
                )
            )

    @staticmethod
    def _build_commit_model(commit) -> PullRequestCommit:
        """Build a database model from a GitHub commit."""

        details = commit.commit
        author = details.author
        committer = details.committer

        github_author = PullRequestRepository._get_github_user_details(commit.author)
        github_committer = PullRequestRepository._get_github_user_details(commit.committer)

        return PullRequestCommit(
            sha=commit.sha,
            message=details.message,
            html_url=commit.html_url,
            author_name=author.name if author else None,
            author_email=author.email if author else None,
            author_date=author.date if author else None,
            committer_name=committer.name if committer else None,
            committer_email=committer.email if committer else None,
            committer_date=committer.date if committer else None,
            github_author_login=github_author["login"],
            github_author_id=github_author["id"],
            github_committer_login=github_committer["login"],
            github_committer_id=github_committer["id"],
        )

    @staticmethod
    def _save_commits(
        revision: PullRequestRevision,
        data: GitHubPullRequestData,
    ) -> None:
        """Save commits associated with a revision."""

        for commit in data.commits:
            revision.commits.append(PullRequestRepository._build_commit_model(commit))

    @staticmethod
    def _get_github_user_details(user) -> dict:
        """Extract GitHub user details."""

        if user is None:
            return {
                "login": None,
                "id": None,
            }

        return {
            "login": user.login,
            "id": user.id,
        }
