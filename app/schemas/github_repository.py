"""Pydantic schemas for GitHub repository registration."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GitHubRepositoryCreate(BaseModel):
    """Request schema for registering a GitHub repository."""

    owner: str = Field(min_length=1, max_length=255)
    repo: str = Field(min_length=1, max_length=255)

    @field_validator("owner", "repo")
    @classmethod
    def validate_repository_fields(cls, value: str) -> str:
        """Strip whitespace and reject empty values."""
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty or contain only whitespace.")

        return value


class GitHubRepositoryResponse(BaseModel):
    """Response schema for a registered GitHub repository."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    github_repository_id: int
    owner: str
    name: str
    full_name: str
    html_url: str
    is_private: bool
    default_branch: str
    installation_id: int
    created_at: datetime
    updated_at: datetime
