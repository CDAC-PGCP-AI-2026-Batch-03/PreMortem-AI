from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import SupportedLanguage


class SourceLocation(BaseModel):
    """Represents a location within a source file."""

    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(..., min_length=1)
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)

    # Column positions are zero-based.
    start_column: int | None = Field(default=None, ge=0)
    end_column: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "SourceLocation":
        if self.end_line < self.start_line:
            raise ValueError("end_line must be >= start_line")

        if (
            self.start_line == self.end_line
            and self.start_column is not None
            and self.end_column is not None
            and self.end_column < self.start_column
        ):
            raise ValueError("end_column must be >= start_column on the same line")

        return self


class FileMetadata(BaseModel):
    """Stores metadata associated with a source file."""

    model_config = ConfigDict(extra="forbid")

    line_count: int | None = Field(default=None, ge=0)
    byte_size: int | None = Field(default=None, ge=0)
    encoding: str = Field(default="utf-8", min_length=1)
    is_test_file: bool | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class SourceFile(BaseModel):
    """Represents source code belonging to a repository and commit."""

    model_config = ConfigDict(extra="forbid")

    repository_id: str = Field(..., min_length=1)
    pull_request_id: str = Field(..., min_length=1)
    commit_sha: str = Field(..., min_length=7)
    file_path: str = Field(..., min_length=1)

    language: SupportedLanguage = SupportedLanguage.UNKNOWN

    content: str | None = None
    content_ref: str | None = Field(default=None, min_length=1)

    metadata: FileMetadata = Field(default_factory=FileMetadata)

    @model_validator(mode="after")
    def validate_content_or_ref(self) -> "SourceFile":
        if self.content is None and self.content_ref is None:
            raise ValueError("Either 'content' or 'content_ref' must be provided.")

        return self
