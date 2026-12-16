"""Pydantic schemas for retrieved GitHub Pull Request data."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GitHubPRUser(BaseModel):
    """Represent a GitHub user associated with a Pull Request."""

    model_config = ConfigDict(extra="ignore")

    login: str
    id: int | None = None


class GitHubPRBranch(BaseModel):
    """Represent a base or head branch of a Pull Request."""

    model_config = ConfigDict(extra="ignore")

    ref: str
    sha: str
    label: str | None = None


class GitHubPRMetadata(BaseModel):
    """Represent the metadata returned by the GitHub PR endpoint."""

    model_config = ConfigDict(extra="ignore")

    id: int
    number: int = Field(gt=0)
    title: str
    body: str | None = None
    state: str
    draft: bool = False
    html_url: str
    user: GitHubPRUser
    base: GitHubPRBranch
    head: GitHubPRBranch
    created_at: datetime
    updated_at: datetime
    merged_at: datetime | None = None
    additions: int = 0
    deletions: int = 0
    changed_files: int = 0
    commits: int = 0


class GitHubPRChangedFile(BaseModel):
    """Represent a file changed in a Pull Request."""

    model_config = ConfigDict(extra="ignore")

    filename: str
    previous_filename: str | None = None
    status: str
    additions: int = 0
    deletions: int = 0
    changes: int = 0
    patch: str | None = None
    blob_url: str | None = None
    raw_url: str | None = None
    contents_url: str | None = None


class GitHubPRCommitAuthor(BaseModel):
    """Represent Git commit author or committer information."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    email: str | None = None
    date: datetime | None = None


class GitHubPRCommitDetails(BaseModel):
    """Represent the nested Git commit details."""

    model_config = ConfigDict(extra="ignore")

    message: str
    author: GitHubPRCommitAuthor | None = None
    committer: GitHubPRCommitAuthor | None = None


class GitHubPRCommit(BaseModel):
    """Represent a commit associated with a Pull Request."""

    model_config = ConfigDict(extra="ignore")

    sha: str
    commit: GitHubPRCommitDetails
    author: GitHubPRUser | None = None
    committer: GitHubPRUser | None = None
    html_url: str | None = None


class GitHubPullRequestData(BaseModel):
    """Aggregate all retrieved information for a Pull Request."""

    repository_owner: str
    repository_name: str
    repository_id: int
    pull_request: GitHubPRMetadata
    changed_files: list[GitHubPRChangedFile]
    commits: list[GitHubPRCommit]
