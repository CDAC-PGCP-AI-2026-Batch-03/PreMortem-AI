from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .enums import ChangeType, SymbolKind
from .source import SourceLocation


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    location: SourceLocation | None = None
    snippet: str | None = None


class CodeChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change_type: ChangeType
    symbol_kind: SymbolKind
    symbol_name: str
    file_path: str
    summary: str | None = None
    before_location: SourceLocation | None = None
    after_location: SourceLocation | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    evidence: list[Evidence] = Field(default_factory=list)
