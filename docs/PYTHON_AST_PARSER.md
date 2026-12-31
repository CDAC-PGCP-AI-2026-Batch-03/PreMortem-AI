# Python AST Parser

## 1. Overview

The Python AST Parser is the Python-specific source analysis component of PreMortem AI. It parses Python source files and converts their syntax into the project's shared code-analysis data structures.

The implementation uses Python's built-in `ast` module. It inspects source syntax without importing or executing the source file. The parser is intended to provide structured information that later analysis stages can use for code-change understanding, dependency analysis, impact analysis, and risk assessment.

**Implementation location:** `analysis_engine/python_ast_parser.py`

**Parser class:** `PythonASTParser`

**Diagnostic stage identifier:** `python_ast_parser`

## 2. Goals and design

The parser follows these design principles:

- **Static analysis only:** source is parsed into an AST; it is not executed.
- **Shared contracts:** parser output uses Pydantic models under `app.schemas.code_analysis`, rather than exposing raw AST nodes to downstream components.
- **Scope-aware traversal:** calls and definitions are collected within their owning module, function, or class scope. Nested definitions are represented recursively.
- **Source traceability:** extracted structures and calls include file and source-location information.
- **Per-file isolation:** `parse()` processes one `SourceFile` and returns a result and diagnostics for that file. A caller can process files independently and continue processing other files when one file cannot be parsed.
- **Explicit diagnostics:** unsupported language, missing content, empty input, and syntax errors are represented as diagnostics.

## 3. Input and output

### 3.1 Input: `SourceFile`

The parser accepts an `app.schemas.code_analysis.SourceFile` object. Relevant fields are:

| Field | Purpose |
|---|---|
| `repository_id` | Repository identifier associated with the source file. |
| `pull_request_id` | Pull request identifier associated with the source file. |
| `commit_sha` | Commit SHA associated with the source snapshot. |
| `file_path` | Repository-relative path of the source file. |
| `language` | Must be `SupportedLanguage.PYTHON`. |
| `content` | Source text to parse. |
| `content_ref` | Optional reference to externally stored content; the current parser requires `content` to be available. |
| `metadata` | Optional file metadata defined by the shared source contract. |

The shared `SourceFile` contract requires at least one of `content` or `content_ref`. However, the current parser implementation needs the actual `content` string. If only `content_ref` is populated, `parse()` reports that source content is unavailable.

### 3.2 Public method

```python
parse(
    source_file: SourceFile,
) -> tuple[ModuleStructure | None, list[AnalysisDiagnostic]]
```

Return values:

- A `ModuleStructure` and a diagnostics list when parsing succeeds. The diagnostics list may contain a warning for an empty or comment-only file.
- `None` and an error diagnostic when the language is unsupported, content is unavailable, or Python syntax is invalid.

The parser does not aggregate multiple files into an `AnalysisResult`; that orchestration belongs to a higher-level analysis component.

## 4. Parsing workflow

The current workflow is:

1. Initialize an empty diagnostics list.
2. Validate that the input language is Python.
3. Validate that source content is available.
4. Parse the source using `ast.parse()` with `mode="exec"` and `type_comments=True`.
5. If the AST module body is empty, add a warning. Parsing still returns a module structure.
6. If Python raises `SyntaxError`, create a source location where possible, add an error diagnostic, and return no module structure.
7. For valid syntax, construct a `ModuleStructure` containing imports, classes, functions, module-level calls, and module metadata.

The parser does not execute the file, resolve imports, or perform runtime type inference.

## 5. Extracted structures

### 5.1 Module information

The parser creates a `ModuleStructure` with:

- `name`: derived from the file path using `PurePosixPath`. The file stem is used; for `__init__.py`, the parent directory name is used when available.
- `file_path`: original source file path.
- `commit_sha`: source snapshot commit SHA.
- `language`: `SupportedLanguage.PYTHON`.
- `docstring`: module docstring obtained through `ast.get_docstring()`.
- `imports`: module-level import statements.
- `classes`: classes discovered in the module scope.
- `functions`: functions discovered in the module scope.
- `calls`: calls made directly in module-level statements.
- `location`: whole-file line range, beginning at line 1 and ending at the source line count (minimum end line 1).

### 5.2 Imports

The parser extracts module-level `ast.Import` and `ast.ImportFrom` statements.

Supported information:

- Imported module or symbol names.
- Aliases declared with `as`.
- Whether the statement is a `from ... import ...` statement.
- Relative import level for `ImportFrom` statements.
- Source location of the import statement.

Examples of supported syntax:

```python
import os
import numpy as np
from pathlib import Path
from ..services import user_service as users
```

The import extractor examines the module body's direct statements. Imports nested inside functions or classes are not included in the module-level `imports` collection.

### 5.3 Functions and methods

The parser extracts synchronous and asynchronous function definitions:

- `def` definitions become `FunctionStructure` objects.
- `async def` definitions become `FunctionStructure` objects with `signature.is_async=True`.
- Qualified names are built from the enclosing class/function name, for example `AccountService.load` or `outer.inner`.
- Function docstrings are extracted with `ast.get_docstring()`.
- Decorators are represented as source-like strings using `ast.unparse()`.
- Function calls in the function body are collected and associated with the function's qualified name.
- Nested functions and nested classes are represented recursively.
- Methods discovered in a class are marked with `is_method=True`.

The function signature includes parameters and the return annotation.

#### Parameter kinds

The parser supports all five parameter kinds represented by `ParameterKind`:

| Kind | Python syntax |
|---|---|
| `POSITIONAL_ONLY` | Parameters before `/`. |
| `POSITIONAL_OR_KEYWORD` | Standard parameters. |
| `VAR_POSITIONAL` | `*args`. |
| `KEYWORD_ONLY` | Parameters after a bare `*` or `*args`. |
| `VAR_KEYWORD` | `**kwargs`. |

For each parameter, the parser records its name, kind, annotation (if present), and default expression (if present). Default values and annotations are represented using `ast.unparse()`; they are not evaluated.

Example:

```python
def update_user(
    user_id: int,
    /,
    name: str = "unknown",
    *tags: str,
    active: bool = True,
    **metadata: object,
) -> bool:
    return True
```

### 5.4 Classes

For each class, the parser extracts:

- Class name and qualified name.
- Base-class expressions, represented using `ast.unparse()`.
- Decorators, represented using `ast.unparse()`.
- Class docstring.
- Methods, including asynchronous methods.
- Nested classes.
- Source location.
- Named class keywords in `extra["keywords"]`, such as `metaclass=...`.

Example:

```python
class Repository(BaseRepository, metaclass=RepositoryMeta):
    def get(self, key: str) -> object:
        return self.storage.fetch(key)
```

The current `extra["keywords"]` extraction stores named keywords. Unpacking keywords such as `**options` have `keyword.arg is None` and are not included in that dictionary.

### 5.5 Function and method calls

Calls are represented by `FunctionCall` objects with:

- `callee_name`: unparsed expression for the called target, such as `client.fetch`.
- `call_expression`: unparsed full call expression, such as `client.fetch(user_id)`.
- `argument_count`: number of positional AST argument entries plus keyword entries.
- `enclosing_function`: qualified name of the function/method containing the call, or `None` for module-level calls.
- `location`: source location of the call expression.
- `resolved_target`: currently left unset (`None`); semantic target resolution is not implemented by this parser.

Calls nested inside other calls are visited. Calls in comprehensions, generator expressions, conditional branches, loops, `try` blocks, `with` blocks, and `match` cases are traversed as part of their containing scope.

The visitor deliberately does not descend into nested function, asynchronous function, or class definitions while collecting calls for the current scope. Those nested definitions are parsed separately, which prevents their calls from being attributed to the outer scope.

`argument_count` is a syntactic count of AST argument entries. A starred argument such as `*items` and a double-starred keyword expansion such as `**options` each count as one AST entry; it is not a count of the runtime number of values passed.

## 6. Scope-aware definition traversal

`_collect_scope_definitions()` uses a dedicated `ast.NodeVisitor` to find function, asynchronous function, and class definitions within a scope.

It can discover definitions nested inside control-flow statements in that scope, such as an `if` or `try` block. When it encounters a function or class definition, it records that definition and does not visit its body. This preserves scope boundaries:

- Module-level definitions are collected for the module.
- Definitions inside a function are collected as nested definitions of that function.
- Methods and nested classes are collected for their containing class.
- Definitions inside a nested definition are handled recursively when that definition is parsed.

This traversal is structural. It does not determine whether a conditional definition will execute at runtime.

## 7. Source locations and Unicode handling

`SourceLocation` contains:

- `file_path`
- `start_line` and `end_line` (1-based line numbers)
- `start_column` and `end_column` (zero-based columns when available)

Python AST node `col_offset` and `end_col_offset` values are UTF-8 byte offsets. The parser converts these offsets to Unicode character offsets through `_convert_utf8_offset()` before creating a `SourceLocation`. This keeps source columns consistent for text containing non-ASCII characters.

The end column follows Python's AST convention and is exclusive. For example, a call spanning character columns 11 through 28 has `end_column=29`.

Syntax-error positions are taken from `SyntaxError.offset` and `SyntaxError.end_offset` and converted from their one-based convention to zero-based columns. These error offsets are not passed through the AST UTF-8 byte-offset conversion.

**Contract alignment note:** the current `SourceLocation` schema comment says only that columns are zero-based. The intended parser convention is more specific: zero-based Unicode character offsets. Updating that schema comment to say so is recommended for clarity; it does not change the field types or validation behavior.

## 8. Diagnostics and failure behavior

All diagnostics generated by this parser use `stage="python_ast_parser"`.

| Condition | Severity | Parser result |
|---|---|---|
| Language is not Python | `ERROR` | Returns `None` and a diagnostic. |
| Source content is unavailable | `ERROR` | Returns `None` and a diagnostic. |
| Empty, whitespace-only, or comment-only source | `WARNING` | Returns a module structure and a diagnostic. |
| Invalid or incomplete Python syntax | `ERROR` | Returns `None` and a syntax diagnostic; location is included when available. |
| Valid Python source | No parser diagnostic | Returns a module structure. |

Syntax diagnostics include Python's syntax-error message and, when provided by Python, line and column information. A `SourceLocation` is included when a line number is available.

The parser handles one source file per call. The surrounding pipeline should catch failures at the file-processing boundary and continue with other files so that one invalid file does not stop an entire pull-request analysis.

## 9. Shared code-analysis contracts

The parser consumes and produces models from `app.schemas.code_analysis`.

### 9.1 Structure models

| Model | Role |
|---|---|
| `ImportedName` | Imported name and optional alias. |
| `ImportStatement` | Import form, module, imported names, relative level, and location. |
| `FunctionCall` | Syntactic call information and location. |
| `Parameter` | Parameter name, kind, annotation, and default expression. |
| `FunctionSignature` | Parameters, return annotation, and async flag. |
| `FunctionStructure` | Function/method metadata, signature, calls, nested definitions, and location. |
| `ClassStructure` | Class metadata, inheritance, methods, nested classes, and location. |
| `ModuleStructure` | File-level structure containing imports, classes, functions, and module calls. |

These models use Pydantic validation and generally forbid undeclared extra fields (`extra="forbid"`). Recursive function/class structures are represented through nested model fields.

### 9.2 Relevant enums

- `SupportedLanguage`: `PYTHON`, `UNKNOWN`.
- `ParameterKind`: `POSITIONAL_ONLY`, `POSITIONAL_OR_KEYWORD`, `KEYWORD_ONLY`, `VAR_POSITIONAL`, `VAR_KEYWORD`.
- `DiagnosticSeverity`: `WARNING`, `ERROR`.
- The shared schema package also defines `SymbolKind`, `ChangeType`, and `AnalysisStatus` for other analysis stages.

### 9.3 Pipeline-level result models

`AnalysisDiagnostic` represents a warning or error with severity, message, stage, optional file path, optional source location, and optional evidence.

`AnalysisResult` is the broader pull-request analysis aggregate. It contains repository and pull-request identifiers, base/head commit SHAs, analysis status, analyzed source files, extracted module structures, detected code changes, diagnostics, and a timezone-aware creation timestamp.

`PythonASTParser.parse()` does not construct `AnalysisResult` directly. A higher-level orchestration component is responsible for combining the outputs from multiple files and other analysis stages.

## 10. Important implementation details

- Parsing uses `ast.parse(source=..., filename=..., mode="exec", type_comments=True)`.
- Expression text (decorators, annotations, defaults, bases, call expressions) is produced with `ast.unparse()`.
- Module and import extraction is limited to module-level statements.
- Function calls are extracted from module-level statements and function/method bodies. The current implementation does not separately collect calls from class-body assignments, class decorators, class base expressions, or function decorators/default expressions as their own class/module call records.
- The parser records syntactic names and expressions; it does not resolve dynamic dispatch, aliases to their runtime targets, imported symbol definitions, or cross-file references.
- The parser does not extract variable assignments as first-class symbols, control-flow graphs, data-flow, runtime behavior, or dependency graph edges. Those belong to subsequent analysis components.
- `resolved_target` is currently `None` and is reserved for later resolution logic.
- The parser uses the built-in AST and does not require a third-party parsing framework.

## 11. Testing and quality validation

The parser test suite is located at:

```text
tests/test_python_ast_parser.py
```

The implemented test coverage includes:

- Valid, empty, whitespace-only, and comment-only files.
- Unsupported language and unavailable content.
- Invalid/incomplete syntax and null-byte-containing source.
- Standard, aliased, symbol, and relative imports.
- Multiple functions, async functions, nested functions, nested classes, and definitions inside control-flow blocks.
- Function parameters, defaults, annotations, all parameter kinds, and complex/nested annotations.
- Class inheritance, decorators, docstrings, methods, properties, static methods, class methods, and class keywords.
- Module-level, function-level, method-level, nested, duplicate, and deeply nested calls.
- Calls inside comprehensions, generator expressions, conditional branches, loops, `try`/`except`/`finally`, `with`, and `match` statements.
- Starred arguments, chained expressions, and argument counts.
- Function, class, nested-function, decorator, asynchronous-function, and multiline-call source locations.
- Unicode character offsets and unchanged ASCII offsets.
- Independent parsing of files.

**Recorded validation result for this implementation:**

| Check | Result |
|---|---|
| Parser tests | 76 passed |
| Ruff formatting | Passed |
| Ruff lint checks for parser and tests | Passed |
| Project quality report (Radon) | 46 files analyzed; 0 findings; 0 complexity failures |
| Full project test suite | Reported as completed by the developer; the exact test count is not recorded in this document. |

The Radon report also showed the highest reported function complexity in the analyzed project as 9 (rank B), with no configured complexity failures.

## 12. Running validation

From the repository root, run:

```powershell
uv run ruff format analysis_engine/python_ast_parser.py tests/test_python_ast_parser.py
uv run ruff check analysis_engine/python_ast_parser.py tests/test_python_ast_parser.py
uv run pytest tests/test_python_ast_parser.py -v
```

To run the full project checks:

```powershell
uv run pytest
uv run ruff check .
uv run python scripts/quality_report.py
```

## 13. Example usage

```python
from app.schemas.code_analysis import SourceFile, SupportedLanguage
from analysis_engine.python_ast_parser import PythonASTParser

source_file = SourceFile(
    repository_id="repo-123",
    pull_request_id="pr-456",
    commit_sha="abcdef1234567",
    file_path="src/services/user_service.py",
    language=SupportedLanguage.PYTHON,
    content='''\
"""User service."""

from app.repositories import UserRepository

class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self.repository = repository

    def get_user(self, user_id: int):
        return self.repository.get(user_id)
''',
)

parser = PythonASTParser()
module, diagnostics = parser.parse(source_file)

if module is not None:
    print(module.name)
    print(module.imports)
    print(module.classes)

for diagnostic in diagnostics:
    print(diagnostic.severity, diagnostic.message)
```

The example illustrates the public interface. The parser returns Pydantic structures; it does not execute the source code or fetch the imported repository implementation.

## 14. Future integration points

The parser provides structural facts for later stages. Potential downstream responsibilities include:

1. **Symbol and reference resolution:** resolve imported names, calls, and references to definitions within and across files.
2. **Dependency graph construction:** create relationships between modules, classes, functions, and calls.
3. **Change analysis:** compare base and head structures to identify added, modified, and deleted code entities.
4. **Impact analysis:** trace callers, dependencies, and affected downstream components.
5. **Risk reasoning:** combine structural changes with tests, historical incidents, service relationships, and deployment context.

These are integration directions, not capabilities currently implemented inside `PythonASTParser`.

## 15. Summary

The Python AST Parser currently provides safe, syntax-based extraction of Python module structure, imports, classes, functions, method signatures, nested definitions, and function calls. It produces shared Pydantic contracts with source locations and diagnostics, including Unicode-aware AST column positions. Its responsibility ends at structural parsing; semantic resolution, cross-file dependency analysis, change comparison, and risk prediction are handled by subsequent PreMortem AI components.
