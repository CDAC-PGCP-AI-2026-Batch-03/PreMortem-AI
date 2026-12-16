"""Tests for GitHub Pull Request response schemas."""

import pytest
from pydantic import ValidationError

from app.schemas.github_pull_request import (
    GitHubPRChangedFile,
    GitHubPRCommit,
    GitHubPRMetadata,
    GitHubPullRequestData,
)


@pytest.fixture
def valid_pr_metadata():
    """Provide a representative GitHub Pull Request API response."""
    return {
        "id": 987654,
        "number": 15,
        "title": "Update inventory reservation",
        "body": "Improve inventory validation.",
        "state": "open",
        "draft": False,
        "html_url": "https://github.com/premortem-ai/inventory-service/pull/15",
        "user": {
            "login": "developer",
            "id": 123,
        },
        "base": {
            "ref": "main",
            "sha": "base123",
            "label": "premortem-ai:main",
        },
        "head": {
            "ref": "feature/inventory-validation",
            "sha": "head456",
            "label": "premortem-ai:feature/inventory-validation",
        },
        "created_at": "2026-12-15T10:00:00Z",
        "updated_at": "2026-12-15T11:00:00Z",
        "merged_at": None,
        "additions": 25,
        "deletions": 8,
        "changed_files": 2,
        "commits": 1,
    }


@pytest.fixture
def valid_commit():
    """Provide a representative GitHub Pull Request commit response."""
    return {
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
        "author": {
            "login": "developer",
            "id": 123,
        },
        "committer": {
            "login": "developer",
            "id": 123,
        },
        "html_url": "https://github.com/premortem-ai/inventory-service/commit/commit123",
    }


def test_valid_pr_metadata_is_accepted(valid_pr_metadata):
    metadata = GitHubPRMetadata.model_validate(valid_pr_metadata)

    assert metadata.id == 987654
    assert metadata.number == 15
    assert metadata.title == "Update inventory reservation"
    assert metadata.base.sha == "base123"
    assert metadata.head.sha == "head456"
    assert metadata.user.login == "developer"
    assert metadata.additions == 25


def test_pr_metadata_allows_missing_optional_body(valid_pr_metadata):
    valid_pr_metadata["body"] = None

    metadata = GitHubPRMetadata.model_validate(valid_pr_metadata)

    assert metadata.body is None


def test_pr_metadata_rejects_invalid_pr_number(valid_pr_metadata):
    valid_pr_metadata["number"] = 0

    with pytest.raises(ValidationError):
        GitHubPRMetadata.model_validate(valid_pr_metadata)


def test_valid_changed_file_is_accepted():
    file_data = {
        "filename": "app/services/inventory.py",
        "status": "modified",
        "additions": 10,
        "deletions": 3,
        "changes": 13,
        "patch": "@@ -10,3 +10,10 @@\n-old_code\n+new_code",
    }

    changed_file = GitHubPRChangedFile.model_validate(file_data)

    assert changed_file.filename == "app/services/inventory.py"
    assert changed_file.status == "modified"
    assert changed_file.patch is not None
    assert "+new_code" in changed_file.patch


def test_changed_file_allows_missing_patch():
    file_data = {
        "filename": "assets/image.png",
        "status": "added",
        "additions": 0,
        "deletions": 0,
        "changes": 0,
    }

    changed_file = GitHubPRChangedFile.model_validate(file_data)

    assert changed_file.filename == "assets/image.png"
    assert changed_file.patch is None


def test_valid_commit_is_accepted(valid_commit):
    commit = GitHubPRCommit.model_validate(valid_commit)

    assert commit.sha == "commit123"
    assert commit.commit.message == "Update inventory validation"
    assert commit.commit.author.name == "Developer"
    assert commit.author.login == "developer"


def test_commit_allows_missing_github_user():
    commit_data = {
        "sha": "commit456",
        "commit": {
            "message": "Update documentation",
            "author": None,
            "committer": None,
        },
        "author": None,
        "committer": None,
    }

    commit = GitHubPRCommit.model_validate(commit_data)

    assert commit.sha == "commit456"
    assert commit.author is None
    assert commit.commit.author is None


def test_aggregate_pr_data_is_accepted(valid_pr_metadata, valid_commit):
    aggregate = GitHubPullRequestData.model_validate(
        {
            "repository_owner": "premortem-ai",
            "repository_name": "inventory-service",
            "repository_id": 98765,
            "pull_request": valid_pr_metadata,
            "changed_files": [
                {
                    "filename": "app/services/inventory.py",
                    "status": "modified",
                    "additions": 10,
                    "deletions": 3,
                    "changes": 13,
                    "patch": "@@ -10,3 +10,10 @@\n-old_code\n+new_code",
                }
            ],
            "commits": [valid_commit],
        }
    )

    assert aggregate.repository_owner == "premortem-ai"
    assert aggregate.repository_name == "inventory-service"
    assert aggregate.repository_id == 98765
    assert aggregate.pull_request.number == 15
    assert len(aggregate.changed_files) == 1
    assert len(aggregate.commits) == 1
    assert aggregate.commits[0].commit.message == "Update inventory validation"


def test_aggregate_rejects_missing_pull_request(valid_pr_metadata):
    with pytest.raises(ValidationError):
        GitHubPullRequestData.model_validate(
            {
                "repository_owner": "premortem-ai",
                "repository_name": "inventory-service",
                "repository_id": 98765,
                "changed_files": [],
                "commits": [],
            }
        )
