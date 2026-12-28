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
        if self.change_type == ChangeType.ADDED:
            if self.before is not None or self.after is None:
                raise ValueError(
                    "Added changes require an after snapshot and must not have a before snapshot."
                )

        elif self.change_type == ChangeType.DELETED:
            if self.before is None or self.after is not None:
                raise ValueError(
                    "Deleted changes require a before snapshot and must not have an after snapshot."
                )

        elif self.change_type in (
            ChangeType.MODIFIED,
            ChangeType.UNCHANGED,
        ):
            if self.before is None or self.after is None:
                raise ValueError(
                    f"{self.change_type.value.capitalize()} changes "
                    "require both before and after snapshots."
                )

        return self
