from pydantic import BaseModel, ConfigDict, Field

from .enums import ChangeType, SourceRetrievalStatus, SupportedLanguage
from .source import SourceFile


class SourceRetrievalResult(BaseModel):
    """Represents the retrieved source versions of a changed file."""

    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(..., min_length=1)
    previous_file_path: str | None = None

    change_type: ChangeType
    language: SupportedLanguage = SupportedLanguage.UNKNOWN

    base_commit_sha: str = Field(..., min_length=7)
    head_commit_sha: str = Field(..., min_length=7)

    base_source: SourceFile | None = None
    head_source: SourceFile | None = None

    status: SourceRetrievalStatus

    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
