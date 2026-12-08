"""Schemas for incoming GitHub webhook payloads."""

from pydantic import BaseModel, ConfigDict, Field


class GitHubRepository(BaseModel):
    """Represent the repository information in a GitHub event."""

    model_config = ConfigDict(extra="ignore")

    id: int = Field(gt=0)


class GitHubPullRequest(BaseModel):
    """Represent the relevant Pull Request information."""

    model_config = ConfigDict(extra="ignore")

    number: int = Field(gt=0)


class GitHubSender(BaseModel):
    """Represent the GitHub user who triggered the event."""

    model_config = ConfigDict(extra="ignore")

    login: str = Field(min_length=1)


class GitHubInstallation(BaseModel):
    """Represent the GitHub App installation."""

    model_config = ConfigDict(extra="ignore")

    id: int = Field(gt=0)


class GitHubPullRequestPayload(BaseModel):
    """Validate the relevant fields in a GitHub PR webhook payload."""

    model_config = ConfigDict(extra="ignore")

    action: str = Field(min_length=1)
    repository: GitHubRepository
    pull_request: GitHubPullRequest
    sender: GitHubSender
    installation: GitHubInstallation | None = None


class GitHubPullRequestEvent(BaseModel):
    """Represent a normalized PR event for internal processing."""

    delivery_id: str = Field(min_length=1)
    event_type: str = "pull_request"
    action: str
    repository_id: int = Field(gt=0)
    pr_number: int = Field(gt=0)
    sender: str = Field(min_length=1)
    installation_id: int | None = Field(default=None, gt=0)
