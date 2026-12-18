from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from .changes import CodeChange, Evidence
from .enums import AnalysisStatus, DiagnosticSeverity
from .source import SourceFile, SourceLocation
from .structure import ModuleStructure

class AnalysisDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    severity: DiagnosticSeverity
    message: str
    stage: str
    file_path: Optional[str] = None
    location: Optional[SourceLocation] = None
    evidence: Optional[Evidence] = None

class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository_id: str
    pull_request_id: str
    base_commit_sha: str = Field(..., min_length=7)
    head_commit_sha: str = Field(..., min_length=7)
    status: AnalysisStatus = AnalysisStatus.COMPLETED
    files_analyzed: list[SourceFile] = Field(default_factory=list)
    structures: list[ModuleStructure] = Field(default_factory=list)
    changes: list[CodeChange] = Field(default_factory=list)
    diagnostics: list[AnalysisDiagnostic] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
