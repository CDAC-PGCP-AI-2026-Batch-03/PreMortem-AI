from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import SupportedLanguage


class SourceLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_path: str
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    start_column: int | None = Field(default=None, ge=0)
    end_column: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "SourceLocation":
        if self.end_line < self.start_line:
            raise ValueError("end_line must be >= start_line")
        return self


class FileMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_count: int | None = Field(default=None, ge=0)
    byte_size: int | None = Field(default=None, ge=0)
    encoding: str = "utf-8"
    is_test_file: bool | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class SourceFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository_id: str
    pull_request_id: str
    commit_sha: str = Field(..., min_length=7)
    file_path: str
    language: SupportedLanguage = SupportedLanguage.UNKNOWN
    content: str | None = None
    content_ref: str | None = None
    metadata: FileMetadata = Field(default_factory=FileMetadata)

    @model_validator(mode="after")
    def validate_content_or_ref(self) -> "SourceFile":
        if self.content is None and self.content_ref is None:
            raise ValueError("Either 'content' or 'content_ref' must be provided.")
        return self
