import pytest
from pydantic import ValidationError

from app.schemas.code_analysis import (
    ChangeType,
    SourceFile,
    SourceRetrievalResult,
    SourceRetrievalStatus,
    SupportedLanguage,
)


@pytest.fixture
def source_file() -> SourceFile:
    return SourceFile(
        repository_id="1",
        pull_request_id="42",
        commit_sha="a" * 40,
        file_path="app/main.py",
        language=SupportedLanguage.PYTHON,
        content="print('Hello World')",
    )


def test_source_retrieval_result_with_both_sources(source_file):
    result = SourceRetrievalResult(
        file_path="app/main.py",
        change_type=ChangeType.MODIFIED,
        language=SupportedLanguage.PYTHON,
        base_commit_sha="a" * 40,
        head_commit_sha="b" * 40,
        base_source=source_file,
        head_source=source_file.model_copy(
            update={
                "commit_sha": "b" * 40,
                "content": "print('Updated')",
            }
        ),
        status=SourceRetrievalStatus.COMPLETE,
    )

    assert result.status == SourceRetrievalStatus.COMPLETE
    assert result.base_source.content == "print('Hello World')"
    assert result.head_source.content == "print('Updated')"


def test_source_retrieval_result_with_added_file(source_file):
    result = SourceRetrievalResult(
        file_path="app/main.py",
        change_type=ChangeType.ADDED,
        language=SupportedLanguage.PYTHON,
        base_commit_sha="a" * 40,
        head_commit_sha="b" * 40,
        head_source=source_file.model_copy(update={"commit_sha": "b" * 40}),
        status=SourceRetrievalStatus.COMPLETE,
    )

    assert result.base_source is None
    assert result.head_source is not None


def test_source_retrieval_result_with_deleted_file(source_file):
    result = SourceRetrievalResult(
        file_path="app/main.py",
        change_type=ChangeType.DELETED,
        language=SupportedLanguage.PYTHON,
        base_commit_sha="a" * 40,
        head_commit_sha="b" * 40,
        base_source=source_file,
        status=SourceRetrievalStatus.COMPLETE,
    )

    assert result.base_source is not None
    assert result.head_source is None


def test_source_retrieval_result_defaults_warnings_and_errors():
    result = SourceRetrievalResult(
        file_path="README.md",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="a" * 40,
        head_commit_sha="b" * 40,
        status=SourceRetrievalStatus.FAILED,
    )

    assert result.warnings == []
    assert result.errors == []


def test_source_retrieval_result_rejects_invalid_commit_sha():
    with pytest.raises(ValidationError):
        SourceRetrievalResult(
            file_path="app/main.py",
            change_type=ChangeType.MODIFIED,
            base_commit_sha="abc",
            head_commit_sha="b" * 40,
            status=SourceRetrievalStatus.FAILED,
        )


def test_source_file_requires_content_or_content_ref():
    with pytest.raises(ValidationError):
        SourceFile(
            repository_id="1",
            pull_request_id="42",
            commit_sha="a" * 40,
            file_path="app/main.py",
        )
