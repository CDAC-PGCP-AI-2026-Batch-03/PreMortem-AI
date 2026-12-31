"""Tests for GitHub Pull Request persistence."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models import GitHubRepository
from app.models.pull_request import (
    PullRequest,
    PullRequestCommit,
    PullRequestFile,
    PullRequestRevision,
)
from app.repositories.pull_request_repository import PullRequestRepository
from app.schemas.github_pull_request import GitHubPullRequestData


@pytest.fixture
def db_session() -> Session:
    """Provide an isolated in-memory SQLite database."""

    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        """Enable foreign-key enforcement for SQLite."""

        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)

    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    with session_factory() as session:
        yield session

    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def github_repository(db_session: Session) -> GitHubRepository:
    """Create a repository record for persistence tests."""

    repository = GitHubRepository(
        github_repository_id=123456789,
        owner="test-owner",
        name="test-repository",
        full_name="test-owner/test-repository",
        html_url="https://github.com/test-owner/test-repository",
        is_private=True,
        default_branch="main",
        installation_id=987654321,
    )

    db_session.add(repository)
    db_session.commit()
    db_session.refresh(repository)

    return repository


@pytest.fixture
def pull_request_data() -> GitHubPullRequestData:
    """Provide representative GitHub Pull Request data."""

    return GitHubPullRequestData(
        repository_owner="test-owner",
        repository_name="test-repository",
        repository_id=123456789,
        pull_request={
            "id": 987654321,
            "number": 42,
            "title": "Add inventory validation",
            "body": "Validate inventory before processing orders.",
            "state": "open",
            "draft": False,
            "html_url": "https://github.com/test-owner/test-repository/pull/42",
            "user": {
                "login": "developer",
                "id": 111222,
            },
            "base": {
                "ref": "main",
                "sha": "a" * 40,
                "label": "test-owner:main",
            },
            "head": {
                "ref": "feature/inventory-validation",
                "sha": "b" * 40,
                "label": "test-owner:feature/inventory-validation",
            },
            "created_at": datetime(2026, 12, 10, tzinfo=UTC),
            "updated_at": datetime(2026, 12, 12, tzinfo=UTC),
            "merged_at": None,
            "additions": 15,
            "deletions": 3,
            "changed_files": 1,
            "commits": 1,
        },
        changed_files=[
            {
                "filename": "app/services/inventory.py",
                "previous_filename": None,
                "status": "modified",
                "additions": 15,
                "deletions": 3,
                "changes": 18,
                "patch": "@@ -10,3 +10,15 @@",
                "blob_url": "https://github.com/test-owner/test-repository/blob/main/app/services/inventory.py",
                "raw_url": "https://github.com/test-owner/test-repository/raw/main/app/services/inventory.py",
                "contents_url": "https://api.github.com/repos/test-owner/test-repository/contents/app/services/inventory.py",
            }
        ],
        commits=[
            {
                "sha": "c" * 40,
                "commit": {
                    "message": "Add inventory validation",
                    "author": {
                        "name": "Developer",
                        "email": "developer@example.com",
                        "date": datetime(2026, 12, 12, tzinfo=UTC),
                    },
                    "committer": {
                        "name": "Developer",
                        "email": "developer@example.com",
                        "date": datetime(2026, 12, 12, tzinfo=UTC),
                    },
                },
                "author": {
                    "login": "developer",
                    "id": 111222,
                },
                "committer": {
                    "login": "developer",
                    "id": 111222,
                },
                "html_url": "https://github.com/test-owner/test-repository/commit/" + "c" * 40,
            }
        ],
    )


def test_save_pull_request_persists_metadata(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify Pull Request metadata is persisted correctly."""

    repository = PullRequestRepository(db_session)

    saved_pull_request = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    persisted_pull_request = db_session.scalar(
        select(PullRequest).where(PullRequest.id == saved_pull_request.id)
    )

    assert persisted_pull_request is not None
    assert persisted_pull_request.repository_id == github_repository.id
    assert persisted_pull_request.github_pull_request_id == 987654321
    assert persisted_pull_request.number == 42
    assert persisted_pull_request.title == "Add inventory validation"
    assert persisted_pull_request.state == "open"
    assert persisted_pull_request.author_login == "developer"
    assert persisted_pull_request.base_sha == "a" * 40
    assert persisted_pull_request.head_sha == "b" * 40
    assert persisted_pull_request.additions == 15
    assert persisted_pull_request.deletions == 3


def test_save_pull_request_persists_revision_files_and_commits(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify revision, changed files, and commits are persisted."""

    repository = PullRequestRepository(db_session)

    saved_pull_request = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    assert revision is not None
    assert revision.base_sha == "a" * 40
    assert revision.head_sha == "b" * 40

    changed_file = db_session.scalar(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    )

    assert changed_file is not None
    assert changed_file.filename == "app/services/inventory.py"
    assert changed_file.status == "modified"
    assert changed_file.additions == 15
    assert changed_file.deletions == 3
    assert changed_file.patch == "@@ -10,3 +10,15 @@"

    commit = db_session.scalar(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    )

    assert commit is not None
    assert commit.sha == "c" * 40
    assert commit.message == "Add inventory validation"
    assert commit.author_name == "Developer"
    assert commit.github_author_login == "developer"


def test_save_pull_request_preserves_historical_revisions(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify new code snapshots create revisions without replacing old ones."""

    repository = PullRequestRepository(db_session)

    first_pull_request = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    original_revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == first_pull_request.id
        )
    )

    assert original_revision is not None

    updated_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(
                update={
                    "head": pull_request_data.pull_request.head.model_copy(
                        update={
                            "sha": "d" * 40,
                        }
                    ),
                    "title": "Update inventory validation",
                }
            )
        }
    )

    updated_pull_request = repository.save_pull_request(
        github_repository,
        updated_data,
    )

    revisions = db_session.scalars(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == updated_pull_request.id
        )
    ).all()

    assert len(revisions) == 2

    revision_shas = {(revision.base_sha, revision.head_sha) for revision in revisions}

    assert ("a" * 40, "b" * 40) in revision_shas
    assert ("a" * 40, "d" * 40) in revision_shas

    assert updated_pull_request.title == "Update inventory validation"


def test_save_same_revision_does_not_create_duplicates(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify saving the same revision twice does not duplicate its data."""

    repository = PullRequestRepository(db_session)

    first_save = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    second_save = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    assert first_save.id == second_save.id

    revisions = db_session.scalars(
        select(PullRequestRevision).where(PullRequestRevision.pull_request_id == first_save.id)
    ).all()

    assert len(revisions) == 1

    revision = revisions[0]

    files = db_session.scalars(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    ).all()

    commits = db_session.scalars(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    ).all()

    assert len(files) == 1
    assert len(commits) == 1


def test_save_same_revision_updates_latest_metadata(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify PR metadata is updated even when the revision is unchanged."""

    repository = PullRequestRepository(db_session)

    first_save = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    updated_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(
                update={
                    "title": "Updated inventory validation",
                    "body": "Updated description",
                    "state": "closed",
                }
            )
        }
    )

    second_save = repository.save_pull_request(
        github_repository,
        updated_data,
    )

    assert first_save.id == second_save.id
    assert second_save.title == "Updated inventory validation"
    assert second_save.body == "Updated description"
    assert second_save.state == "closed"

    revisions = db_session.scalars(
        select(PullRequestRevision).where(PullRequestRevision.pull_request_id == first_save.id)
    ).all()

    assert len(revisions) == 1


def test_save_renamed_file_preserves_previous_filename(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify renamed files retain their original filename."""

    repository = PullRequestRepository(db_session)

    renamed_file = pull_request_data.changed_files[0].model_copy(
        update={
            "filename": "app/services/stock.py",
            "previous_filename": "app/services/inventory.py",
            "status": "renamed",
        }
    )

    updated_data = pull_request_data.model_copy(update={"changed_files": [renamed_file]})

    saved_pull_request = repository.save_pull_request(
        github_repository,
        updated_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    saved_file = db_session.scalar(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    )

    assert saved_file.filename == "app/services/stock.py"
    assert saved_file.previous_filename == "app/services/inventory.py"
    assert saved_file.status == "renamed"


def test_save_file_without_patch(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify files without GitHub patch content are persisted."""

    repository = PullRequestRepository(db_session)

    changed_file = pull_request_data.changed_files[0].model_copy(update={"patch": None})

    updated_data = pull_request_data.model_copy(update={"changed_files": [changed_file]})

    saved_pull_request = repository.save_pull_request(
        github_repository,
        updated_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    saved_file = db_session.scalar(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    )

    assert saved_file is not None
    assert saved_file.patch is None


def test_save_commit_with_missing_author_information(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify missing GitHub commit author information is stored as NULL."""

    repository = PullRequestRepository(db_session)

    commit = pull_request_data.commits[0].model_copy(
        update={
            "author": None,
            "committer": None,
            "commit": pull_request_data.commits[0].commit.model_copy(
                update={
                    "author": None,
                    "committer": None,
                }
            ),
        }
    )

    updated_data = pull_request_data.model_copy(update={"commits": [commit]})

    saved_pull_request = repository.save_pull_request(
        github_repository,
        updated_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    saved_commit = db_session.scalar(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    )

    assert saved_commit is not None
    assert saved_commit.author_name is None
    assert saved_commit.author_email is None
    assert saved_commit.author_date is None
    assert saved_commit.committer_name is None
    assert saved_commit.committer_email is None
    assert saved_commit.committer_date is None
    assert saved_commit.github_author_login is None
    assert saved_commit.github_author_id is None
    assert saved_commit.github_committer_login is None
    assert saved_commit.github_committer_id is None


def test_save_pull_request_rolls_back_on_commit_failure(
    db_session,
    github_repository,
    pull_request_data,
    monkeypatch,
):
    """Verify failed transactions are rolled back."""

    repository = PullRequestRepository(db_session)

    def fail_commit():
        raise RuntimeError("Simulated database failure")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(RuntimeError, match="Simulated database failure"):
        repository.save_pull_request(
            github_repository,
            pull_request_data,
        )

    persisted_pull_request = db_session.scalar(
        select(PullRequest).where(
            PullRequest.repository_id == github_repository.id,
            PullRequest.number == pull_request_data.pull_request.number,
        )
    )

    assert persisted_pull_request is None


def test_save_multiple_pull_requests_in_same_repository(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify different PR numbers create separate records."""

    repository = PullRequestRepository(db_session)

    first_save = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    second_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(
                update={
                    "id": 987654322,
                    "number": 43,
                    "title": "Add order validation",
                }
            )
        }
    )

    second_save = repository.save_pull_request(
        github_repository,
        second_data,
    )

    assert first_save.id != second_save.id
    assert first_save.number == 42
    assert second_save.number == 43
    assert first_save.repository_id == second_save.repository_id


def test_save_same_pull_request_number_in_different_repositories(
    db_session,
    github_repository,
    pull_request_data,
):
    """Verify the same PR number can exist in different repositories."""

    second_repository = GitHubRepository(
        github_repository_id=223456789,
        owner="another-owner",
        name="another-repository",
        full_name="another-owner/another-repository",
        html_url="https://github.com/another-owner/another-repository",
        is_private=True,
        default_branch="main",
        installation_id=987654322,
    )

    db_session.add(second_repository)
    db_session.commit()
    db_session.refresh(second_repository)

    repository = PullRequestRepository(db_session)

    first_save = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    second_data = pull_request_data.model_copy(
        update={
            "repository_owner": "another-owner",
            "repository_name": "another-repository",
            "repository_id": second_repository.github_repository_id,
            "pull_request": pull_request_data.pull_request.model_copy(update={"id": 887654321}),
        }
    )

    second_save = repository.save_pull_request(
        second_repository,
        second_data,
    )

    assert first_save.id != second_save.id
    assert first_save.number == second_save.number == 42
    assert first_save.repository_id != second_save.repository_id


def test_incomplete_file_snapshot_is_not_marked_complete(
    db_session,
    github_repository,
    pull_request_data,
):
    """An incomplete file response must not be treated as a complete snapshot."""

    repository = PullRequestRepository(db_session)

    incomplete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"changed_files": 2}),
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        incomplete_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    files = db_session.scalars(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    ).all()

    assert revision.expected_files_count == 2
    assert revision.files_complete is False
    assert files == []


def test_incomplete_file_snapshot_can_be_completed_later(
    db_session,
    github_repository,
    pull_request_data,
):
    """A later complete response must persist the full file snapshot."""

    repository = PullRequestRepository(db_session)

    incomplete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"changed_files": 2}),
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        incomplete_data,
    )

    second_file = pull_request_data.changed_files[0].model_copy(
        update={"filename": "app/services/orders.py"}
    )

    complete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"changed_files": 2}),
            "changed_files": [
                pull_request_data.changed_files[0],
                second_file,
            ],
        }
    )

    repository.save_pull_request(github_repository, complete_data)

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    files = db_session.scalars(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    ).all()

    assert revision.files_complete is True
    assert revision.expected_files_count == 2
    assert len(files) == 2
    assert {file.filename for file in files} == {
        "app/services/inventory.py",
        "app/services/orders.py",
    }


def test_incomplete_file_response_preserves_complete_snapshot(
    db_session,
    github_repository,
    pull_request_data,
):
    """An incomplete response must not replace an existing complete snapshot."""

    repository = PullRequestRepository(db_session)

    second_file = pull_request_data.changed_files[0].model_copy(
        update={"filename": "app/services/orders.py"}
    )

    complete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"changed_files": 2}),
            "changed_files": [
                pull_request_data.changed_files[0],
                second_file,
            ],
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        complete_data,
    )

    incomplete_data = complete_data.model_copy(
        update={
            "changed_files": [complete_data.changed_files[0]],
        }
    )

    repository.save_pull_request(github_repository, incomplete_data)

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    files = db_session.scalars(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    ).all()

    assert revision.files_complete is True
    assert len(files) == 2
    assert {file.filename for file in files} == {
        "app/services/inventory.py",
        "app/services/orders.py",
    }


def test_incomplete_commit_snapshot_is_not_marked_complete(
    db_session,
    github_repository,
    pull_request_data,
):
    """An incomplete commit response must not be treated as complete."""

    repository = PullRequestRepository(db_session)

    incomplete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"commits": 2}),
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        incomplete_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    commits = db_session.scalars(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    ).all()

    assert revision.expected_commits_count == 2
    assert revision.commits_complete is False
    assert commits == []


def test_incomplete_commit_snapshot_can_be_completed_later(
    db_session,
    github_repository,
    pull_request_data,
):
    """A later complete response must persist the full commit snapshot."""

    repository = PullRequestRepository(db_session)

    incomplete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"commits": 2}),
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        incomplete_data,
    )

    second_commit = pull_request_data.commits[0].model_copy(
        update={
            "sha": "d" * 40,
            "commit": pull_request_data.commits[0].commit.model_copy(
                update={"message": "Add order validation"}
            ),
        }
    )

    complete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"commits": 2}),
            "commits": [
                pull_request_data.commits[0],
                second_commit,
            ],
        }
    )

    repository.save_pull_request(github_repository, complete_data)

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    commits = db_session.scalars(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    ).all()

    assert revision.commits_complete is True
    assert revision.expected_commits_count == 2
    assert len(commits) == 2
    assert {commit.sha for commit in commits} == {
        "c" * 40,
        "d" * 40,
    }


def test_incomplete_commit_response_preserves_complete_snapshot(
    db_session,
    github_repository,
    pull_request_data,
):
    """An incomplete response must not replace an existing complete snapshot."""

    repository = PullRequestRepository(db_session)

    second_commit = pull_request_data.commits[0].model_copy(update={"sha": "d" * 40})

    complete_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(update={"commits": 2}),
            "commits": [
                pull_request_data.commits[0],
                second_commit,
            ],
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        complete_data,
    )

    incomplete_data = complete_data.model_copy(
        update={
            "commits": [complete_data.commits[0]],
        }
    )

    repository.save_pull_request(github_repository, incomplete_data)

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    commits = db_session.scalars(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    ).all()

    assert revision.commits_complete is True
    assert len(commits) == 2
    assert {commit.sha for commit in commits} == {
        "c" * 40,
        "d" * 40,
    }


def test_file_snapshot_over_github_api_limit_is_not_complete(
    db_session,
    github_repository,
    pull_request_data,
):
    """GitHub's 3,000-file API limit must prevent a complete classification."""

    repository = PullRequestRepository(db_session)

    oversized_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(
                update={"changed_files": 3001}
            ),
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        oversized_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    files = db_session.scalars(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    ).all()

    assert revision.expected_files_count == 3001
    assert revision.files_complete is False
    assert files == []


def test_empty_file_and_commit_snapshots_are_complete(
    db_session,
    github_repository,
    pull_request_data,
):
    """Zero expected files and commits represent complete empty snapshots."""

    repository = PullRequestRepository(db_session)

    empty_data = pull_request_data.model_copy(
        update={
            "pull_request": pull_request_data.pull_request.model_copy(
                update={
                    "changed_files": 0,
                    "commits": 0,
                }
            ),
            "changed_files": [],
            "commits": [],
        }
    )

    saved_pull_request = repository.save_pull_request(
        github_repository,
        empty_data,
    )

    revision = db_session.scalar(
        select(PullRequestRevision).where(
            PullRequestRevision.pull_request_id == saved_pull_request.id
        )
    )

    files = db_session.scalars(
        select(PullRequestFile).where(PullRequestFile.revision_id == revision.id)
    ).all()

    commits = db_session.scalars(
        select(PullRequestCommit).where(PullRequestCommit.revision_id == revision.id)
    ).all()

    assert revision.expected_files_count == 0
    assert revision.expected_commits_count == 0
    assert revision.files_complete is True
    assert revision.commits_complete is True
    assert files == []
    assert commits == []


def test_get_pull_request_revision_returns_revision_with_files(
    db_session,
    github_repository,
    pull_request_data,
):
    """Retrieve a revision with its repository and changed files."""

    repository = PullRequestRepository(db_session)

    saved_pr = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    revision = repository.get_pull_request_revision(
        repository_id=github_repository.id,
        pull_request_number=saved_pr.number,
        base_sha="a" * 40,
        head_sha="b" * 40,
    )

    assert revision is not None
    assert revision.base_sha == "a" * 40
    assert revision.head_sha == "b" * 40
    assert revision.pull_request.number == 42
    assert revision.pull_request.repository.owner == "test-owner"
    assert revision.pull_request.repository.name == "test-repository"
    assert len(revision.files) == 1
    assert revision.files[0].filename == "app/services/inventory.py"


def test_get_pull_request_revision_returns_none_for_unknown_revision(
    db_session,
    github_repository,
    pull_request_data,
):
    """Return None when the requested revision does not exist."""

    repository = PullRequestRepository(db_session)

    saved_pr = repository.save_pull_request(
        github_repository,
        pull_request_data,
    )

    revision = repository.get_pull_request_revision(
        repository_id=github_repository.id,
        pull_request_number=saved_pr.number,
        base_sha="x" * 40,
        head_sha="y" * 40,
    )

    assert revision is None
