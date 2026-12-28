from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .enums import ParameterKind, SupportedLanguage
from .source import SourceLocation


class ImportedName(BaseModel):
    """Represents an imported module or symbol and its optional alias."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    alias: str | None = Field(default=None, min_length=1)


class ImportStatement(BaseModel):
    """Represents a module import or a symbol imported from a module."""

    model_config = ConfigDict(extra="forbid")

    module: str = ""
    names: list[ImportedName] = Field(default_factory=list)
    is_from_import: bool = False
    relative_level: int = Field(default=0, ge=0)
    location: SourceLocation


class FunctionCall(BaseModel):
    """Represents a function or method invocation."""

    model_config = ConfigDict(extra="forbid")

    callee_name: str = Field(..., min_length=1)
    call_expression: str = Field(..., min_length=1)
    resolved_target: str | None = None
    argument_count: int | None = Field(default=None, ge=0)
    enclosing_function: str | None = None
    location: SourceLocation


class Parameter(BaseModel):
    """Represents a function parameter."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    kind: ParameterKind = ParameterKind.POSITIONAL_OR_KEYWORD
    type_annotation: str | None = None
    default_value: str | None = None


class FunctionSignature(BaseModel):
    """Represents a function's parameters and return annotation."""

    model_config = ConfigDict(extra="forbid")

    parameters: list[Parameter] = Field(default_factory=list)
    return_type: str | None = None
    is_async: bool = False


class FunctionStructure(BaseModel):
    """Represents a function or method and its structural information."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    qualified_name: str = Field(..., min_length=1)

    signature: FunctionSignature = Field(default_factory=FunctionSignature)

    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None

    calls: list[FunctionCall] = Field(default_factory=list)

    nested_functions: list["FunctionStructure"] = Field(default_factory=list)

    nested_classes: list["ClassStructure"] = Field(default_factory=list)

    is_method: bool = False
    location: SourceLocation

    extra: dict[str, Any] = Field(default_factory=dict)


class ClassStructure(BaseModel):
    """Represents a class, its inheritance and its contained structures."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    qualified_name: str = Field(..., min_length=1)

    base_classes: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)

    methods: list[FunctionStructure] = Field(default_factory=list)
    nested_classes: list["ClassStructure"] = Field(default_factory=list)

    docstring: str | None = None
    location: SourceLocation

    extra: dict[str, Any] = Field(default_factory=dict)


class ModuleStructure(BaseModel):
    """Represents the structural contents of a source module."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    file_path: str = Field(..., min_length=1)
    commit_sha: str = Field(..., min_length=7)

    language: SupportedLanguage

    docstring: str | None = None

    imports: list[ImportStatement] = Field(default_factory=list)
    classes: list[ClassStructure] = Field(default_factory=list)
    functions: list[FunctionStructure] = Field(default_factory=list)
    calls: list[FunctionCall] = Field(default_factory=list)

    location: SourceLocation | None = None
