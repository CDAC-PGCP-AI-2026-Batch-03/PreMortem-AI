from app.schemas.code_analysis import FileMetadata, SourceFile, SupportedLanguage
from app.services.code_analysis_ast_parser import build_default_parser_registry


def _make_source(path: str, lang: SupportedLanguage, content: str | None = None) -> SourceFile:
    return SourceFile(
        repository_id="org/repo",
        pull_request_id="10",
        commit_sha="deadbeef",
        file_path=path,
        language=lang,
        content=content,
        content_ref=None if content is not None else f"blob://org/repo/deadbeef/{path}",
        metadata=FileMetadata(is_test_file=False),
    )


def test_python_parser_extracts_classes_methods_functions_and_imports():
    code = (
        "import os\n"
        "from typing import Any\n\n"
        "def helper(x: int) -> int:\n"
        "    return x + 1\n\n"
        "class Worker:\n"
        "    async def run(self) -> Any:\n"
        "        return os.getcwd()\n"
    )
    registry = build_default_parser_registry()
    parsed = registry.parse(_make_source("app/worker.py", SupportedLanguage.PYTHON, code))

    assert parsed.commit_sha == "deadbeef"
    assert [imp.module for imp in parsed.imports] == ["os", "typing"]
    assert [fn.name for fn in parsed.functions] == ["helper"]
    assert len(parsed.classes) == 1
    assert parsed.classes[0].name == "Worker"
    assert [m.name for m in parsed.classes[0].methods] == ["run"]
    assert parsed.classes[0].methods[0].is_method is True
    assert parsed.classes[0].methods[0].signature.is_async is True
    assert parsed.classes[0].methods[0].signature.return_type == "Any"


def test_python_parser_syntax_error_returns_empty_structure():
    registry = build_default_parser_registry()
    parsed = registry.parse(
        _make_source("app/broken.py", SupportedLanguage.PYTHON, "def broken(:\n")
    )

    assert parsed.classes == []
    assert parsed.functions == []
    assert parsed.imports == []


def test_fallback_for_missing_content_and_unsupported_language():
    registry = build_default_parser_registry()

    ref_only = registry.parse(_make_source("app/big.py", SupportedLanguage.PYTHON, None))
    assert ref_only.functions == []
    assert ref_only.commit_sha == "deadbeef"

    ts_file = registry.parse(
        _make_source("web/index.ts", SupportedLanguage.TYPESCRIPT, "export const x = 1;")
    )
    assert ts_file.language == SupportedLanguage.TYPESCRIPT
    assert ts_file.functions == []
