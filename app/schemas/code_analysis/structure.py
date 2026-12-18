from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field
from .enums import SupportedLanguage
from .source import SourceLocation

class ImportStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    module: str
    names: list[str] = Field(default_factory=list)
    alias: Optional[str] = None
    is_relative: bool = False
    location: SourceLocation

class FunctionCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    callee_name: str
    resolved_target: Optional[str] = None
    argument_count: Optional[int] = Field(default=None, ge=0)
    location: SourceLocation

class Parameter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    type_annotation: Optional[str] = None
    default_value: Optional[str] = None
    is_variadic: bool = False
    is_keyword_variadic: bool = False

class FunctionSignature(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parameters: list[Parameter] = Field(default_factory=list)
    return_type: Optional[str] = None
    is_async: bool = False

class FunctionStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    qualified_name: str
    signature: FunctionSignature = Field(default_factory=FunctionSignature)
    decorators: list[str] = Field(default_factory=list)
    docstring: Optional[str] = None
    calls: list[FunctionCall] = Field(default_factory=list)
    is_method: bool = False
    location: SourceLocation
    extra: dict[str, Any] = Field(default_factory=dict)

class ClassStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    qualified_name: str
    base_classes: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    methods: list[FunctionStructure] = Field(default_factory=list)
    docstring: Optional[str] = None
    location: SourceLocation
    extra: dict[str, Any] = Field(default_factory=dict)

class ModuleStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_path: str
    commit_sha: str
    language: SupportedLanguage
    imports: list[ImportStatement] = Field(default_factory=list)
    classes: list[ClassStructure] = Field(default_factory=list)
    functions: list[FunctionStructure] = Field(default_factory=list)
    calls: list[FunctionCall] = Field(default_factory=list)
    location: Optional[SourceLocation] = None
