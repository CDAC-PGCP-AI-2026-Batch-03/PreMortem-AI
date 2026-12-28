import pytest
from pydantic import ValidationError

from app.schemas.code_analysis import (
    AnalysisDiagnostic,
    AnalysisResult,
    AnalysisStatus,
    ChangeType,
    ClassStructure,
    CodeChange,
    DiagnosticSeverity,
    Evidence,
    FunctionCall,
    FunctionSignature,
    FunctionStructure,
    ImportStatement,
    ModuleStructure,
    Parameter,
    SourceFile,
    SourceLocation,
    SupportedLanguage,
    SymbolKind,
)
from app.schemas.code_analysis.enums import ParameterKind
from app.schemas.code_analysis.structure import ImportedName


def make_loc(
    start: int = 1,
    end: int = 5,
    start_column: int | None = None,
    end_column: int | None = None,
) -> SourceLocation:
    return SourceLocation(
        file_path="src/app.py",
        start_line=start,
        end_line=end,
        start_column=start_column,
        end_column=end_column,
    )


# -------------------------------------------------------------------
# Source model tests
# -------------------------------------------------------------------


def test_source_file_requires_content_or_ref():
    source_file = SourceFile(
        repository_id="org/repo",
        pull_request_id="1",
        commit_sha="abc1234",
        file_path="src/app.py",
        language=SupportedLanguage.PYTHON,
        content="x = 1",
    )

    assert source_file.content == "x = 1"

    with pytest.raises(ValidationError):
        SourceFile(
            repository_id="org/repo",
            pull_request_id="1",
            commit_sha="abc1234",
            file_path="src/app.py",
        )


def test_source_file_accepts_content_reference():
    source_file = SourceFile(
        repository_id="org/repo",
        pull_request_id="1",
        commit_sha="abc1234",
        file_path="src/app.py",
        content_ref="blob://org/repo/abc1234/src/app.py",
    )

    assert source_file.content_ref is not None
    assert source_file.language == SupportedLanguage.UNKNOWN


def test_source_file_rejects_empty_identifiers():
    with pytest.raises(ValidationError):
        SourceFile(
            repository_id="",
            pull_request_id="1",
            commit_sha="abc1234",
            file_path="src/app.py",
            content="x = 1",
        )

    with pytest.raises(ValidationError):
        SourceFile(
            repository_id="org/repo",
            pull_request_id="1",
            commit_sha="abc1234",
            file_path="",
            content="x = 1",
        )


# -------------------------------------------------------------------
# Source location tests
# -------------------------------------------------------------------


def test_location_rejects_invalid_line_bounds():
    with pytest.raises(ValidationError):
        make_loc(start=8, end=2)


def test_location_rejects_invalid_column_bounds():
    with pytest.raises(ValidationError):
        make_loc(
            start=5,
            end=5,
            start_column=20,
            end_column=10,
        )


def test_location_accepts_valid_column_bounds():
    location = make_loc(
        start=5,
        end=5,
        start_column=2,
        end_column=15,
    )

    assert location.start_column == 2
    assert location.end_column == 15


def test_location_rejects_missing_required_fields():
    with pytest.raises(ValidationError):
        SourceLocation(
            file_path="src/app.py",
            start_line=1,
        )


# -------------------------------------------------------------------
# Import model tests
# -------------------------------------------------------------------


def test_import_statement_preserves_multiple_aliases():
    location = make_loc()

    statement = ImportStatement(
        module="typing",
        names=[
            ImportedName(name="List", alias="L"),
            ImportedName(name="Dict", alias="D"),
        ],
        is_from_import=True,
        relative_level=0,
        location=location,
    )

    assert len(statement.names) == 2
    assert statement.names[0].alias == "L"
    assert statement.names[1].alias == "D"


def test_import_statement_supports_relative_imports():
    statement = ImportStatement(
        module="services",
        names=[ImportedName(name="UserService")],
        is_from_import=True,
        relative_level=2,
        location=make_loc(),
    )

    assert statement.relative_level == 2
    assert statement.is_from_import is True


def test_import_statement_supports_normal_imports():
    statement = ImportStatement(
        names=[ImportedName(name="os", alias="operating_system")],
        is_from_import=False,
        location=make_loc(),
    )

    assert statement.names[0].name == "os"
    assert statement.names[0].alias == "operating_system"


# -------------------------------------------------------------------
# Function signature and parameter tests
# -------------------------------------------------------------------


def test_parameter_kinds():
    parameters = [
        Parameter(
            name="a",
            kind=ParameterKind.POSITIONAL_ONLY,
        ),
        Parameter(
            name="b",
            kind=ParameterKind.POSITIONAL_OR_KEYWORD,
        ),
        Parameter(
            name="args",
            kind=ParameterKind.VAR_POSITIONAL,
        ),
        Parameter(
            name="precision",
            kind=ParameterKind.KEYWORD_ONLY,
            default_value="2",
        ),
        Parameter(
            name="kwargs",
            kind=ParameterKind.VAR_KEYWORD,
        ),
    ]

    assert parameters[0].kind == ParameterKind.POSITIONAL_ONLY
    assert parameters[1].kind == ParameterKind.POSITIONAL_OR_KEYWORD
    assert parameters[2].kind == ParameterKind.VAR_POSITIONAL
    assert parameters[3].kind == ParameterKind.KEYWORD_ONLY
    assert parameters[4].kind == ParameterKind.VAR_KEYWORD


def test_function_signature_preserves_annotations_and_defaults():
    signature = FunctionSignature(
        parameters=[
            Parameter(
                name="value",
                type_annotation="int",
                default_value="10",
            )
        ],
        return_type="str",
        is_async=True,
    )

    assert signature.parameters[0].type_annotation == "int"
    assert signature.parameters[0].default_value == "10"
    assert signature.return_type == "str"
    assert signature.is_async is True


# -------------------------------------------------------------------
# Function call tests
# -------------------------------------------------------------------


def test_function_call_preserves_call_information():
    call = FunctionCall(
        callee_name="create_user",
        call_expression="user_service.create_user(user_id, name='John')",
        argument_count=2,
        enclosing_function="UserController.create",
        location=make_loc(),
    )

    assert call.callee_name == "create_user"
    assert call.argument_count == 2
    assert call.enclosing_function == "UserController.create"
    assert "user_service.create_user" in call.call_expression


# -------------------------------------------------------------------
# Nested structural model tests
# -------------------------------------------------------------------


def test_nested_and_json_roundtrip():
    location = make_loc()

    nested_function = FunctionStructure(
        name="helper",
        qualified_name="Worker.run.helper",
        location=location,
    )

    nested_class = ClassStructure(
        name="Inner",
        qualified_name="Worker.Inner",
        location=location,
    )

    function = FunctionStructure(
        name="run",
        qualified_name="Worker.run",
        is_method=True,
        signature=FunctionSignature(
            parameters=[
                Parameter(
                    name="self",
                    kind=ParameterKind.POSITIONAL_OR_KEYWORD,
                ),
                Parameter(
                    name="n",
                    type_annotation="int",
                    kind=ParameterKind.POSITIONAL_OR_KEYWORD,
                ),
            ]
        ),
        decorators=["staticmethod"],
        calls=[
            FunctionCall(
                callee_name="step",
                call_expression="step()",
                argument_count=0,
                enclosing_function="Worker.run",
                location=location,
            )
        ],
        nested_functions=[nested_function],
        nested_classes=[nested_class],
        location=location,
    )

    module = ModuleStructure(
        name="app",
        file_path="src/app.py",
        commit_sha="def5678",
        language=SupportedLanguage.PYTHON,
        imports=[
            ImportStatement(
                module="typing",
                names=[
                    ImportedName(name="List", alias="L"),
                ],
                is_from_import=True,
                location=location,
            )
        ],
        classes=[
            ClassStructure(
                name="Worker",
                qualified_name="Worker",
                base_classes=["BaseWorker"],
                methods=[function],
                location=location,
            )
        ],
    )

    result = AnalysisResult(
        repository_id="org/repo",
        pull_request_id="1",
        base_commit_sha="abc1234",
        head_commit_sha="def5678",
        status=AnalysisStatus.COMPLETED,
        structures=[module],
        changes=[
            CodeChange(
                change_type=ChangeType.MODIFIED,
                symbol_kind=SymbolKind.SIGNATURE,
                symbol_name="Worker.run",
                file_path="src/app.py",
                before=FunctionSignature(),
                after=FunctionSignature(
                    parameters=[
                        Parameter(
                            name="n",
                            type_annotation="int",
                        )
                    ]
                ),
                evidence=[
                    Evidence(
                        description="Added parameter n",
                        location=location,
                    )
                ],
            )
        ],
        diagnostics=[
            AnalysisDiagnostic(
                severity=DiagnosticSeverity.WARNING,
                message="warn",
                stage="ast_parsing",
            )
        ],
    )

    restored = AnalysisResult.model_validate_json(result.model_dump_json())

    assert restored == result

    restored_function = restored.structures[0].classes[0].methods[0]

    assert restored_function.nested_functions[0].name == "helper"
    assert restored_function.nested_classes[0].name == "Inner"
    assert restored_function.calls[0].enclosing_function == "Worker.run"


# -------------------------------------------------------------------
# Change type tests
# -------------------------------------------------------------------


@pytest.mark.parametrize(
    "change_type",
    [
        ChangeType.ADDED,
        ChangeType.MODIFIED,
        ChangeType.DELETED,
        ChangeType.UNCHANGED,
    ],
)
def test_change_types(change_type):
    before = FunctionStructure(
        name="f",
        qualified_name="f",
        docstring="Previous implementation",
        location=make_loc(),
    )

    after = FunctionStructure(
        name="f",
        qualified_name="f",
        docstring="Updated implementation",
        location=make_loc(),
    )

    snapshots = {
        ChangeType.ADDED: {"before": None, "after": after},
        ChangeType.MODIFIED: {"before": before, "after": after},
        ChangeType.DELETED: {"before": before, "after": None},
        ChangeType.UNCHANGED: {"before": before, "after": before},
    }

    change = CodeChange(
        change_type=change_type,
        symbol_kind=SymbolKind.FUNCTION,
        symbol_name="f",
        file_path="src/app.py",
        **snapshots[change_type],
    )

    assert change.change_type == change_type


# -------------------------------------------------------------------
# Aggregate analysis result validation
# -------------------------------------------------------------------


def test_analysis_result_requires_required_fields():
    with pytest.raises(ValidationError):
        AnalysisResult(repository_id="org/repo")


def test_analysis_result_preserves_commit_information():
    result = AnalysisResult(
        repository_id="org/repo",
        pull_request_id="1",
        base_commit_sha="abc1234",
        head_commit_sha="def5678",
        status=AnalysisStatus.COMPLETED,
    )

    assert result.base_commit_sha == "abc1234"
    assert result.head_commit_sha == "def5678"
