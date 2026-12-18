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


def make_loc(start=1, end=5) -> SourceLocation:
    return SourceLocation(file_path="src/app.py", start_line=start, end_line=end)


def test_source_file_requires_content_or_ref():
    sf = SourceFile(
        repository_id="org/repo",
        pull_request_id="1",
        commit_sha="abc1234",
        file_path="src/app.py",
        language=SupportedLanguage.PYTHON,
        content="x = 1",
    )
    assert sf.content == "x = 1"
    with pytest.raises(ValidationError):
        SourceFile(
            repository_id="org/repo",
            pull_request_id="1",
            commit_sha="abc1234",
            file_path="src/app.py",
        )


def test_location_and_missing_fields():
    with pytest.raises(ValidationError):
        SourceLocation(file_path="src/app.py", start_line=8, end_line=2)
    with pytest.raises(ValidationError):
        AnalysisResult(repository_id="org/repo")


def test_nested_and_json_roundtrip():
    loc = make_loc()
    fn = FunctionStructure(
        name="run",
        qualified_name="Worker.run",
        is_method=True,
        signature=FunctionSignature(
            parameters=[Parameter(name="self"), Parameter(name="n", type_annotation="int")]
        ),
        calls=[FunctionCall(callee_name="step", location=loc)],
        location=loc,
    )
    mod = ModuleStructure(
        file_path="src/app.py",
        commit_sha="def5678",
        language=SupportedLanguage.PYTHON,
        imports=[ImportStatement(module="os", location=loc)],
        classes=[
            ClassStructure(name="Worker", qualified_name="Worker", methods=[fn], location=loc)
        ],
    )
    res = AnalysisResult(
        repository_id="org/repo",
        pull_request_id="1",
        base_commit_sha="abc1234",
        head_commit_sha="def5678",
        status=AnalysisStatus.COMPLETED,
        structures=[mod],
        changes=[
            CodeChange(
                change_type=ChangeType.MODIFIED,
                symbol_kind=SymbolKind.SIGNATURE,
                symbol_name="Worker.run",
                file_path="src/app.py",
                evidence=[Evidence(description="Added param n", location=loc)],
            )
        ],
        diagnostics=[
            AnalysisDiagnostic(
                severity=DiagnosticSeverity.WARNING, message="warn", stage="ast_parsing"
            )
        ],
    )
    restored = AnalysisResult.model_validate_json(res.model_dump_json())
    assert restored == res


@pytest.mark.parametrize(
    "ct", [ChangeType.ADDED, ChangeType.MODIFIED, ChangeType.DELETED, ChangeType.UNCHANGED]
)
def test_change_types(ct):
    c = CodeChange(
        change_type=ct, symbol_kind=SymbolKind.FUNCTION, symbol_name="f", file_path="src/app.py"
    )
    assert c.change_type == ct
