from pathlib import Path
from typing import Protocol

from app.schemas.code_analysis import FileMetadata, SourceFile, SupportedLanguage

EXTENSION_LANGUAGE_MAP: dict[str, SupportedLanguage] = {
    ".py": SupportedLanguage.PYTHON,
    ".js": SupportedLanguage.JAVASCRIPT,
    ".jsx": SupportedLanguage.JAVASCRIPT,
    ".ts": SupportedLanguage.TYPESCRIPT,
    ".tsx": SupportedLanguage.TYPESCRIPT,
    ".java": SupportedLanguage.JAVA,
    ".go": SupportedLanguage.GO,
}


def detect_language(file_path: str) -> SupportedLanguage:
    suffix = Path(file_path).suffix.lower()
    return EXTENSION_LANGUAGE_MAP.get(suffix, SupportedLanguage.UNKNOWN)


def is_test_path(file_path: str) -> bool:
    parts = {p.lower() for p in Path(file_path).parts}
    name = Path(file_path).name.lower()
    return (
        "tests" in parts
        or "test" in parts
        or name.startswith("test_")
        or name.endswith(
            ("_test.py", ".spec.ts", ".test.ts", ".spec.js", ".test.js", "test.java", "_test.go")
        )
    )


class BlobFetcher(Protocol):
    def fetch_content(self, repository_id: str, commit_sha: str, file_path: str) -> str | None: ...


class SourceRetriever:
    def __init__(self, fetcher: BlobFetcher, max_inline_bytes: int = 200_000) -> None:
        self._fetcher = fetcher
        self._max_inline_bytes = max_inline_bytes

    def retrieve_files(
        self,
        *,
        repository_id: str,
        pull_request_id: str,
        commit_sha: str,
        file_paths: list[str],
        blob_refs: dict[str, str] | None = None,
    ) -> list[SourceFile]:
        refs = blob_refs or {}
        results: list[SourceFile] = []

        for file_path in file_paths:
            raw = self._fetcher.fetch_content(repository_id, commit_sha, file_path)
            content: str | None = None
            content_ref: str | None = refs.get(file_path)
            line_count: int | None = None
            byte_size: int | None = None

            if raw is not None:
                encoded = raw.encode("utf-8", errors="replace")
                byte_size = len(encoded)
                line_count = raw.count("\n") + (1 if raw else 0)
                if byte_size <= self._max_inline_bytes:
                    content = raw
                elif content_ref is None:
                    content_ref = f"blob://{repository_id}/{commit_sha}/{file_path}"

            if content is None and content_ref is None:
                content_ref = f"blob://{repository_id}/{commit_sha}/{file_path}"

            results.append(
                SourceFile(
                    repository_id=repository_id,
                    pull_request_id=pull_request_id,
                    commit_sha=commit_sha,
                    file_path=file_path,
                    language=detect_language(file_path),
                    content=content,
                    content_ref=content_ref,
                    metadata=FileMetadata(
                        line_count=line_count,
                        byte_size=byte_size,
                        is_test_file=is_test_path(file_path),
                    ),
                )
            )

        return results
