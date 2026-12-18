from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field
from .enums import ChangeType, SymbolKind
from .source import SourceLocation

class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    location: Optional[SourceLocation] = None
    snippet: Optional[str] = None

class CodeChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change_type: ChangeType
    symbol_kind: SymbolKind
    symbol_name: str
    file_path: str
    summary: Optional[str] = None
    before_location: Optional[SourceLocation] = None
    after_location: Optional[SourceLocation] = None
    details: dict[str, Any] = Field(default_factory=dict)
    evidence: list[Evidence] = Field(default_factory=list)
