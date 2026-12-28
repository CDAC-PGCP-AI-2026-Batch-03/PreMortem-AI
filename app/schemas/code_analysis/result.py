from datetime import UTC, datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from .changes import CodeChange, Evidence
from .enums import AnalysisStatus, DiagnosticSeverity
from .source import SourceFile, SourceLocation
from .structure import ModuleStructure


class AnalysisDiagnostic(BaseModel):
    """Represents a warning or error encountered during analysis."""

    model_config = ConfigDict(extra="forbid")

    severity: DiagnosticSeverity
    message: str = Field(..., min_length=1)
    stage: str = Field(..., min_length=1)

    file_path: str | None = Field(default=None, min_length=1)
    location: SourceLocation | None = None
    evidence: Evidence | None = None


class AnalysisResult(BaseModel):
    """Aggregates the results of analysing a pull request."""

    model_config = ConfigDict(extra="forbid")

    repository_id: str = Field(..., min_length=1)
    pull_request_id: str = Field(..., min_length=1)

    base_commit_sha: str = Field(..., min_length=7)
    head_commit_sha: str = Field(..., min_length=7)

    status: AnalysisStatus

    # Source files considered during the analysis.
    files_analyzed: list[SourceFile] = Field(default_factory=list)

    # Extracted module-level code structures.
    structures: list[ModuleStructure] = Field(default_factory=list)

    # Detected changes between the base and head revisions.
    changes: list[CodeChange] = Field(default_factory=list)

    # Parsing, retrieval and analysis warnings or errors.
    diagnostics: list[AnalysisDiagnostic] = Field(default_factory=list)

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("created_at")
    @classmethod
    def validate_created_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")

        return value
