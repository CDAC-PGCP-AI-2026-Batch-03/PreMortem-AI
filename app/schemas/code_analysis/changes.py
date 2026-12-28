from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import ChangeType, SymbolKind
from .source import SourceFile, SourceLocation
from .structure import (
    ClassStructure,
    FunctionCall,
    FunctionSignature,
    FunctionStructure,
    ImportStatement,
    ModuleStructure,
    Parameter,
)

CodeElement = Annotated[
    SourceFile
    | ModuleStructure
    | ClassStructure
    | FunctionStructure
    | FunctionSignature
    | Parameter
    | ImportStatement
    | FunctionCall,
    Field(union_mode="left_to_right"),
]


def _validate_change_snapshots(
    change_type: ChangeType,
    before: CodeElement | None,
    after: CodeElement | None,
) -> None:
    expected_snapshots = {
        ChangeType.ADDED: (False, True),
        ChangeType.MODIFIED: (True, True),
        ChangeType.DELETED: (True, False),
        ChangeType.UNCHANGED: (True, True),
    }

    error_messages = {
        ChangeType.ADDED: (
            "Added changes require an after snapshot and must not have a before snapshot."
        ),
        ChangeType.MODIFIED: ("Modified changes require both before and after snapshots."),
        ChangeType.DELETED: (
            "Deleted changes require a before snapshot and must not have an after snapshot."
        ),
        ChangeType.UNCHANGED: ("Unchanged changes require both before and after snapshots."),
    }

    actual_snapshots = (before is not None, after is not None)

    if actual_snapshots != expected_snapshots[change_type]:
        raise ValueError(error_messages[change_type])


class Evidence(BaseModel):
    """Represents evidence supporting a detected code change."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(..., min_length=1)
    location: SourceLocation | None = None
    snippet: str | None = None


class CodeChange(BaseModel):
    """Represents a change to a source file or structural code element."""

    model_config = ConfigDict(extra="forbid")

    change_type: ChangeType
    symbol_kind: SymbolKind
    symbol_name: str = Field(..., min_length=1)
    qualified_name: str | None = None
    file_path: str = Field(..., min_length=1)

    before: CodeElement | None = None
    after: CodeElement | None = None

    summary: str | None = None

    before_location: SourceLocation | None = None
    after_location: SourceLocation | None = None

    evidence: list[Evidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_change_snapshots(self) -> "CodeChange":
        _validate_change_snapshots(
            self.change_type,
            self.before,
            self.after,
        )
        return self
