from app.schemas.code_analysis import SupportedLanguage
from app.services.code_analysis_source_retriever import (
    SourceRetriever,
    detect_language,
    is_test_path,
)


class FakeFetcher:
    def fetch_content(self, repository_id: str, commit_sha: str, file_path: str) -> str | None:
        if file_path.endswith(".py"):
            return "def add(a, b):\n    return a + b\n"
        return None


def test_language_and_test_path_detection():
    assert detect_language("src/engine.py") == SupportedLanguage.PYTHON
    assert detect_language("web/app.tsx") == SupportedLanguage.TYPESCRIPT
    assert is_test_path("tests/test_engine.py") is True
    assert is_test_path("src/engine.py") is False


def test_retrieve_files_inline_and_ref_fallback():
    retriever = SourceRetriever(FakeFetcher())
    files = retriever.retrieve_files(
        repository_id="org/repo",
        pull_request_id="42",
        commit_sha="ef19003",
        file_paths=["src/engine.py", "assets/logo.png"],
    )
    assert len(files) == 2
    assert files[0].content is not None
    assert files[0].metadata.line_count == 3
    assert files[1].content is None
    assert files[1].content_ref == "blob://org/repo/ef19003/assets/logo.png"
