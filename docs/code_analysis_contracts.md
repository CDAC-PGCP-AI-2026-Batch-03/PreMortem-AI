# Code Analysis Data Contracts

## 1. Overview

The Code Analysis Data Contracts define shared, language-independent Pydantic v2 models used across the PreMortem AI code analysis pipeline.

These contracts establish a consistent data format for:

- Representing source files and source locations.
- Representing imports, parameters, functions, classes, and modules.
- Describing detected code changes.
- Recording evidence associated with changes.
- Aggregating analysis results and diagnostics.

The contracts are designed to be shared by source retrieval, AST parsing, change detection, and downstream risk analysis components.

**Scope:** This module defines data structures and validation rules only. It does not implement source retrieval, AST parsing, change detection algorithms, or risk assessment logic.

## 2. Package Structure

The contracts are maintained under:

`app/schemas/code_analysis/`

| File | Responsibility |
|---|---|
| `enums.py` | Shared enumerations |
| `source.py` | Source file and source location models |
| `structure.py` | Imports, parameters, functions, classes, and module models |
| `changes.py` | Code changes and supporting evidence |
| `result.py` | Analysis diagnostics and aggregated analysis results |
| `__init__.py` | Public package exports |

## 3. Enumerations

Defined in `enums.py`.

### SupportedLanguage

Identifies the programming language associated with a source file.

Current values:

- `PYTHON`
- `UNKNOWN`

Python is the initial supported language. Additional languages can be introduced as the analysis pipeline expands.

### SymbolKind

Identifies the type of code element associated with a change.

Values:

- `MODULE`
- `FILE`
- `CLASS`
- `FUNCTION`
- `METHOD`
- `PARAMETER`
- `IMPORT`
- `CALL`
- `SIGNATURE`

### ParameterKind

Classifies function parameters according to Python parameter semantics.

Values:

- `POSITIONAL_ONLY`
- `POSITIONAL_OR_KEYWORD`
- `KEYWORD_ONLY`
- `VAR_POSITIONAL`
- `VAR_KEYWORD`

### ChangeType

Describes how a code element changed between revisions.

- `ADDED`
- `MODIFIED`
- `DELETED`
- `UNCHANGED`

### AnalysisStatus

Represents the overall execution status of an analysis.

- `PENDING`
- `COMPLETED`
- `PARTIAL`
- `FAILED`

### DiagnosticSeverity

Represents the severity of an analysis diagnostic.

- `WARNING`
- `ERROR`

## 4. Source Models

Defined in `source.py`.

### SourceLocation

Represents a location within a source file.

Fields:

| Field | Description |
|---|---|
| `file_path` | Relative or repository-qualified source file path |
| `start_line` | Starting line number |
| `end_line` | Ending line number |
| `start_column` | Optional starting column |
| `end_column` | Optional ending column |

Validation:

- Line numbers start at 1.
- Column positions are zero-based.
- The ending line cannot precede the starting line.
- On the same line, the ending column cannot precede the starting column when both columns are supplied.

### FileMetadata

Stores metadata associated with a source file.

Fields:

- `line_count`
- `byte_size`
- `encoding`
- `is_test_file`
- `extra`

The `extra` dictionary allows additional metadata without changing the common contract.

### SourceFile

Represents source code belonging to a repository and a pull request revision.

Fields:

- `repository_id`
- `pull_request_id`
- `commit_sha`
- `file_path`
- `language`
- `content`
- `content_ref`
- `metadata`

Validation:

- Repository and pull request identifiers cannot be empty.
- Commit SHA must contain at least seven characters.
- File path cannot be empty.
- At least one of `content` or `content_ref` must be provided.

`content` stores source code directly. `content_ref` can identify an externally stored source artifact.

## 5. Structural Models

Defined in `structure.py`.

These models represent the structural information extracted from source code. They describe the data expected from an AST parsing component without implementing parsing themselves.

### ImportedName

Represents an imported module or symbol and its optional alias.

Fields:

- `name`
- `alias`

### ImportStatement

Represents a module import or an import from another module.

Fields:

- `module`
- `names`
- `is_from_import`
- `relative_level`
- `location`

The model supports multiple imported names and individual aliases.

### Parameter

Represents a function parameter.

Fields:

- `name`
- `kind`
- `type_annotation`
- `default_value`

### FunctionSignature

Represents a function's signature.

Fields:

- `parameters`
- `return_type`
- `is_async`

### FunctionCall

Represents a function or method invocation.

Fields:

- `callee_name`
- `call_expression`
- `resolved_target`
- `argument_count`
- `enclosing_function`
- `location`

`call_expression` preserves the source expression, while `resolved_target` can hold a resolved target when available.

### FunctionStructure

Represents a function or method.

Fields:

- `name`
- `qualified_name`
- `signature`
- `decorators`
- `docstring`
- `calls`
- `nested_functions`
- `nested_classes`
- `is_method`
- `location`
- `extra`

The nested structure fields support functions and classes declared inside other functions.

### ClassStructure

Represents a class and its structural information.

Fields:

- `name`
- `qualified_name`
- `base_classes`
- `decorators`
- `methods`
- `nested_classes`
- `docstring`
- `location`
- `extra`

### ModuleStructure

Represents the structural contents of a source module.

Fields:

- `name`
- `file_path`
- `commit_sha`
- `language`
- `docstring`
- `imports`
- `classes`
- `functions`
- `calls`
- `location`

It aggregates the top-level structural information associated with a module.

## 6. Change Models

Defined in `changes.py`.

### Evidence

Represents supporting evidence associated with a detected code change.

Fields:

- `description`
- `location`
- `snippet`

Evidence can include a textual explanation, source location, and relevant source snippet.

### CodeElement

A shared union type representing supported code snapshots.

It can contain:

- `SourceFile`
- `ModuleStructure`
- `ClassStructure`
- `FunctionStructure`
- `FunctionSignature`
- `Parameter`
- `ImportStatement`
- `FunctionCall`

### CodeChange

Represents a change to a source file or structural code element.

Fields:

| Field | Description |
|---|---|
| `change_type` | Type of change |
| `symbol_kind` | Kind of affected code element |
| `symbol_name` | Name of the affected element |
| `qualified_name` | Optional fully qualified name |
| `file_path` | Associated source file |
| `before` | Optional previous code snapshot |
| `after` | Optional updated code snapshot |
| `summary` | Optional change summary |
| `before_location` | Optional location in the previous revision |
| `after_location` | Optional location in the updated revision |
| `evidence` | Supporting evidence |

#### Snapshot validation rules

The `before` and `after` fields follow these rules:

| Change type | Before | After |
|---|---|---|
| ADDED | Required to be absent | Required |
| MODIFIED | Required | Required |
| DELETED | Required | Required to be absent |
| UNCHANGED | Required | Required |

These rules ensure that a change contains the appropriate snapshots for its declared change type.

## 7. Analysis Result Models

Defined in `result.py`.

### AnalysisDiagnostic

Represents a warning or error encountered during analysis.

Fields:

- `severity`
- `message`
- `stage`
- `file_path`
- `location`
- `evidence`

Diagnostics can record issues encountered during retrieval, parsing, or other analysis stages.

### AnalysisResult

Aggregates the output of code analysis for a pull request.

Fields:

| Field | Description |
|---|---|
| `repository_id` | Repository identifier |
| `pull_request_id` | Pull request identifier |
| `base_commit_sha` | Base revision commit SHA |
| `head_commit_sha` | Head revision commit SHA |
| `status` | Overall analysis status |
| `files_analyzed` | Source files considered |
| `structures` | Extracted module structures |
| `changes` | Detected code changes |
| `diagnostics` | Analysis warnings and errors |
| `created_at` | Time at which the result was created |

Validation:

- Repository and pull request identifiers cannot be empty.
- Both commit SHAs must contain at least seven characters.
- `created_at` must be timezone-aware.

## 8. Model Relationships

The contracts form the following conceptual data hierarchy:

```text
AnalysisResult
|
|-- files_analyzed
|   |-- SourceFile
|       |-- FileMetadata
|
|-- structures
|   |-- ModuleStructure
|       |-- ImportStatement
|       |   |-- ImportedName
|       |
|       |-- ClassStructure
|       |   |-- FunctionStructure
|       |   |   |-- FunctionSignature
|       |   |   |-- Parameter
|       |   |   |-- FunctionCall
|       |   |   |-- nested_functions
|       |   |   |-- nested_classes
|       |   |
|       |   |-- nested_classes
|       |
|       |-- FunctionStructure
|
|-- changes
|   |-- CodeChange
|       |-- before: CodeElement
|       |-- after: CodeElement
|       |-- Evidence
|
|-- diagnostics
    |-- AnalysisDiagnostic
```

## 9. Validation and Design Conventions

The contracts follow these conventions:

1. **Pydantic v2:** All models use Pydantic v2.
2. **Strict field definitions:** Models use `extra="forbid"` to reject unexpected fields.
3. **Typed fields:** Models use explicit types and enums wherever appropriate.
4. **Safe defaults:** Collection fields use `default_factory` to avoid shared mutable defaults.
5. **Validation:** Field constraints and model validators enforce data consistency.
6. **Extensibility:** Selected models expose an `extra` dictionary for additional metadata.
7. **Serialization:** Models support Pydantic serialization and JSON conversion.
8. **Separation of responsibilities:** Contracts define data formats, not pipeline execution logic.

## 10. Usage Example

```python
from app.schemas.code_analysis import (
    AnalysisResult,
    AnalysisStatus,
    FunctionStructure,
    SourceLocation,
    SupportedLanguage,
)

location = SourceLocation(
    file_path="src/example.py",
    start_line=1,
    end_line=5,
)

function = FunctionStructure(
    name="calculate_total",
    qualified_name="calculate_total",
    location=location,
)

result = AnalysisResult(
    repository_id="org/example",
    pull_request_id="42",
    base_commit_sha="abc1234",
    head_commit_sha="def5678",
    status=AnalysisStatus.COMPLETED,
)

result.structures.append(
    # In a real analysis, this function belongs to a ModuleStructure.
    # The example only illustrates individual model construction.
    function
)
```

For a complete analysis result, structural elements should be grouped into `ModuleStructure` instances and supplied through the `structures` field.

## 11. Integration Responsibilities

The contracts are intended to be consumed by separate pipeline components:

| Component | Contract usage |
|---|---|
| Source retrieval | Produces `SourceFile` instances |
| AST parsing | Produces `ModuleStructure` and nested structural models |
| Change detection | Produces `CodeChange` instances with before/after snapshots |
| Analysis orchestration | Aggregates results into `AnalysisResult` |
| Downstream risk analysis | Consumes changes, structures, evidence, and diagnostics |

Each component should use these shared models instead of introducing duplicate data structures for the same concepts.

## 12. Scope and Future Extensions

The current implementation establishes the common data contracts for the initial Python code analysis pipeline.

Potential future extensions include:

- Additional programming language support.
- More detailed symbol and dependency representations.
- Additional evidence metadata.
- Further structural information required by downstream analysis agents.

Any extension should preserve backward compatibility where practical and should be reflected in the corresponding contract tests and documentation.