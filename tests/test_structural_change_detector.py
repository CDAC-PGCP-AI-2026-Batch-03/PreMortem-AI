"""Structural comparison and source retrieval integration tests."""

import pytest

from analysis_engine.structural_change_detector import StructuralChangeDetector
from app.schemas.code_analysis import (
    ChangeType,
    SourceFile,
    SourceRetrievalResult,
    SourceRetrievalStatus,
    SupportedLanguage,
    SymbolKind,
)


def source(content: str, path: str = "src/example.py", sha: str = "abcdef123") -> SourceFile:
    return SourceFile(
        repository_id="repo",
        pull_request_id="pr",
        commit_sha=sha,
        file_path=path,
        language=SupportedLanguage.PYTHON,
        content=content,
    )


def compare(
    before: str | None, after: str | None, old_path="src/example.py", new_path="src/example.py"
):
    detector = StructuralChangeDetector()
    old_source = source(before, old_path) if before is not None else None
    new_source = source(after, new_path, "abcdef456") if after is not None else None
    old_module = detector.parser.parse(old_source)[0] if old_source else None
    new_module = detector.parser.parse(new_source)[0] if new_source else None
    return detector.detect(old_module, new_module, old_source, new_source)


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("", "def f():\n    return 1\n", ChangeType.ADDED),
        ("def f():\n    return 1\n", "", ChangeType.DELETED),
        ("def f():\n    return 1\n", "def f():\n    return 2\n", ChangeType.MODIFIED),
    ],
)
def test_function_changes(before, after, expected):
    changes = compare(before, after)
    assert len(changes) == 1
    assert changes[0].symbol_kind == SymbolKind.FUNCTION
    assert changes[0].change_type == expected
    assert changes[0].evidence
    assert changes[0].before_location or changes[0].after_location


def test_formatting_and_line_shifts_are_ignored():
    old = "def f(x):\n    return x + 1\n"
    new = "\n\ndef f( x ):\n    return x+1\n"
    assert compare(old, new) == []


def test_class_method_and_import_changes():
    old = "import os\nclass C:\n    def f(self):\n        return 1\n"
    new = "import sys\nclass C(Base):\n    def f(self):\n        return 2\n"
    changes = compare(old, new)
    assert {(item.symbol_kind, item.change_type) for item in changes} == {
        (SymbolKind.IMPORT, ChangeType.ADDED),
        (SymbolKind.IMPORT, ChangeType.DELETED),
        (SymbolKind.CLASS, ChangeType.MODIFIED),
        (SymbolKind.METHOD, ChangeType.MODIFIED),
    }


def test_added_and_deleted_files():
    assert {item.change_type for item in compare(None, "def f(): pass\n")} == {ChangeType.ADDED}
    assert {item.change_type for item in compare("def f(): pass\n", None)} == {ChangeType.DELETED}


def test_renamed_file_preserves_both_locations():
    changes = compare("def f(): pass\n", "def f(): pass\n", "old.py", "new.py")
    assert len(changes) == 1
    assert changes[0].symbol_kind == SymbolKind.FILE
    assert changes[0].before_location.file_path == "old.py"
    assert changes[0].after_location.file_path == "new.py"


def test_retrieval_failure_does_not_become_deletion():
    result = SourceRetrievalResult(
        file_path="src/example.py",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="abcdef123",
        head_commit_sha="abcdef456",
        base_source=source("def f(): pass\n"),
        status=SourceRetrievalStatus.PARTIAL,
        language=SupportedLanguage.PYTHON,
    )
    changes, diagnostics = StructuralChangeDetector().detect_retrieved(result)
    assert changes == []
    assert len(diagnostics) == 1


def test_parse_failure_does_not_become_deletion():
    result = SourceRetrievalResult(
        file_path="src/example.py",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="abcdef123",
        head_commit_sha="abcdef456",
        base_source=source("def f(): pass\n"),
        head_source=source("def broken(\n"),
        status=SourceRetrievalStatus.COMPLETE,
        language=SupportedLanguage.PYTHON,
    )
    changes, diagnostics = StructuralChangeDetector().detect_retrieved(result)
    assert changes == []
    assert len(diagnostics) == 1


def test_complete_retrieval_flows_through_parser():
    result = SourceRetrievalResult(
        file_path="src/example.py",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="abcdef123",
        head_commit_sha="abcdef456",
        base_source=source("def f(): return 1\n"),
        head_source=source("def f(): return 2\n", sha="abcdef456"),
        status=SourceRetrievalStatus.COMPLETE,
        language=SupportedLanguage.PYTHON,
    )
    changes, diagnostics = StructuralChangeDetector().detect_retrieved(result)
    assert diagnostics == []
    assert len(changes) == 2
    assert {item.symbol_kind for item in changes} == {SymbolKind.FILE, SymbolKind.FUNCTION}


def test_parameter_and_return_annotation_changes():
    changes = compare(
        "def f(value: int) -> int:\n    return value\n",
        "def f(value: str, extra=0) -> str:\n    return value\n",
    )
    assert len(changes) == 1
    assert changes[0].symbol_kind == SymbolKind.FUNCTION
    assert changes[0].before.signature.return_type == "int"
    assert changes[0].after.signature.return_type == "str"
    assert len(changes[0].after.signature.parameters) == 2


def test_identical_names_in_different_scopes_match_independently():
    changes = compare(
        "class A:\n    def run(self): return 1\nclass B:\n    def run(self): return 1\n",
        "class A:\n    def run(self): return 2\nclass B:\n    def run(self): return 1\n",
    )
    assert len(changes) == 1
    assert changes[0].qualified_name == "A.run"


def test_ambiguous_duplicate_identity_is_reported():
    detector = StructuralChangeDetector()
    old_source = source("def f(): return 1\ndef f(): return 2\n")
    new_source = source("def f(): return 3\ndef f(): return 4\n", sha="abcdef456")
    old_module, _ = detector.parser.parse(old_source)
    new_module, _ = detector.parser.parse(new_source)
    changes = detector.detect(old_module, new_module, old_source, new_source)
    assert changes == []
    assert len(detector.diagnostics) == 1
    assert "Ambiguous duplicate" in detector.diagnostics[0].message
    assert detector.diagnostics[0].location is not None


def test_ambiguity_is_returned_by_retrieval_interface():
    result = SourceRetrievalResult(
        file_path="src/example.py",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="abcdef123",
        head_commit_sha="abcdef456",
        base_source=source("def f(): return 1\ndef f(): return 2\n"),
        head_source=source("def f(): return 3\ndef f(): return 4\n", sha="abcdef456"),
        status=SourceRetrievalStatus.COMPLETE,
        language=SupportedLanguage.PYTHON,
    )
    changes, diagnostics = StructuralChangeDetector().detect_retrieved(result)
    assert [item.symbol_kind for item in changes] == [SymbolKind.FILE]
    assert len(diagnostics) == 1
    assert "Ambiguous duplicate" in diagnostics[0].message


def test_change_snapshots_locations_and_evidence():
    change = compare("def f(): return 1\n", "\n\ndef f(): return 2\n")[0]
    assert change.before_location.start_line == 1
    assert change.after_location.start_line == 3
    assert change.evidence[0].location == change.after_location
    assert change.before.qualified_name == change.after.qualified_name == "f"
    assert change.model_validate(change.model_dump()) == change


@pytest.mark.parametrize(
    ("before", "after", "description"),
    [
        ("import numpy as np\n", "import numpy as n\n", "Import alias changed"),
        ("from x import a\n", "from x import a, b\n", "Imported symbols changed"),
    ],
)
def test_import_modification(before, after, description):
    changes = compare(before, after)
    assert len(changes) == 1
    assert changes[0].change_type == ChangeType.MODIFIED
    assert description in changes[0].summary
    assert changes[0].before_location and changes[0].after_location


def test_mixed_import_aliases_do_not_raise():
    changes = compare("import x, x as y\n", "import x\n")
    assert len(changes) == 1
    assert changes[0].change_type == ChangeType.MODIFIED


def test_ambiguous_imports_report_diagnostic():
    detector = StructuralChangeDetector()
    old, _ = detector.parser.parse(source("from x import a\nfrom x import b\n"))
    new, _ = detector.parser.parse(source("from x import c\nfrom x import d\n"))
    assert detector.detect(old, new) == []
    assert any("Ambiguous" in item.message for item in detector.diagnostics)


def test_conditional_function_body_change():
    changes = compare("if flag:\n    def f(): return 1\n", "if flag:\n    def f(): return 2\n")
    assert len(changes) == 1
    assert "Function body modified" in changes[0].summary


def test_unchanged_symbols_can_be_included():
    detector = StructuralChangeDetector()
    old, _ = detector.parser.parse(source("import os\nclass C:\n    def f(self): pass\n"))
    new, _ = detector.parser.parse(source("\nimport os\nclass C:\n    def f(self): pass\n"))
    changes = detector.detect(old, new, include_unchanged=True)
    assert {item.symbol_kind for item in changes} == {
        SymbolKind.CLASS,
        SymbolKind.METHOD,
        SymbolKind.IMPORT,
    }
    assert all(item.change_type == ChangeType.UNCHANGED for item in changes)
    assert any("unavailable" in item.message for item in detector.diagnostics)


def test_class_member_changes_have_class_and_method_records():
    changes = compare(
        "class C:\n    def old(self): pass\n    def keep(self, x): pass\n",
        "class C:\n    def new(self): pass\n    def keep(self, x, y): pass\n",
    )
    class_change = next(item for item in changes if item.symbol_kind == SymbolKind.CLASS)
    assert "Method removed: old" in class_change.summary
    assert "Method added: new" in class_change.summary
    assert "Method signature changed: keep" in class_change.summary
    assert len([item for item in changes if item.symbol_kind == SymbolKind.METHOD]) == 3


def test_rename_metadata_flows_through_retrieval():
    result = SourceRetrievalResult(
        file_path="new.py",
        previous_file_path="old.py",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="abcdef123",
        head_commit_sha="abcdef456",
        base_source=source("def f(): pass\n", path="old.py"),
        head_source=source("def f(): pass\n", path="new.py", sha="abcdef456"),
        status=SourceRetrievalStatus.COMPLETE,
        language=SupportedLanguage.PYTHON,
    )
    changes, diagnostics = StructuralChangeDetector().detect_retrieved(result)
    assert diagnostics == []
    assert len(changes) == 1
    assert changes[0].change_type == ChangeType.MODIFIED
    assert "old.py" in changes[0].summary and "new.py" in changes[0].summary


def test_modified_file_without_structural_changes_has_no_record():
    assert compare("x = 1\n", "x = 2\n") == []


def test_function_evidence_identifies_parameter_and_return_changes():
    changes = compare("def f(x=1) -> int: pass\n", "def f(y=2) -> str: pass\n")
    descriptions = [evidence.description for evidence in changes[0].evidence]
    assert any("Parameter removed or renamed" in item for item in descriptions)
    assert "Return annotation changed" in descriptions
    assert "before signature" in changes[0].evidence[0].snippet
    assert "after signature" in changes[0].evidence[0].snippet


def test_decorator_changes_and_class_addition_deletion():
    changes = compare(
        "@old\ndef f(): pass\n@old\nclass C: pass\n", "@new\ndef f(): pass\n@new\nclass C: pass\n"
    )
    assert any("Function decorator changed" in item.summary for item in changes)
    assert any("Class decorator changed" in item.summary for item in changes)
    assert {item.change_type for item in compare("", "class C: pass\n")} == {ChangeType.ADDED}
    assert {item.change_type for item in compare("class C: pass\n", "")} == {ChangeType.DELETED}


def test_unrelated_symbols_from_same_module_stay_separate():
    changes = compare("from x import a\n", "from x import b\n")
    assert {change.change_type for change in changes} == {ChangeType.ADDED, ChangeType.DELETED}


def test_modified_retrieval_emits_file_metadata():
    result = SourceRetrievalResult(
        file_path="src/example.py",
        change_type=ChangeType.MODIFIED,
        base_commit_sha="abcdef123",
        head_commit_sha="abcdef456",
        base_source=source("x = 1\n"),
        head_source=source("x = 2\n", sha="abcdef456"),
        status=SourceRetrievalStatus.COMPLETE,
        language=SupportedLanguage.PYTHON,
    )
    changes, diagnostics = StructuralChangeDetector().detect_retrieved(result)
    assert diagnostics == []
    assert len(changes) == 1
    assert changes[0].symbol_kind == SymbolKind.FILE
    assert changes[0].change_type == ChangeType.MODIFIED
    assert changes[0].before.commit_sha == "abcdef123"
    assert changes[0].after.commit_sha == "abcdef456"


def test_unchanged_class_and_import_labels_agree_with_change_type():
    detector = StructuralChangeDetector()
    old, _ = detector.parser.parse(source("import os\nclass C: pass\n"))
    new, _ = detector.parser.parse(source("\nimport os\nclass C: pass\n"))
    changes = detector.detect(old, new, include_unchanged=True)
    assert {item.symbol_kind for item in changes} == {SymbolKind.CLASS, SymbolKind.IMPORT}
    assert all(item.change_type == ChangeType.UNCHANGED for item in changes)
    assert all("unchanged" in item.summary for item in changes)
    assert all("unchanged" in item.evidence[0].description for item in changes)


def test_exact_imports_are_matched_before_alias_changes():
    changes = compare(
        "from x import a\nfrom x import b\n", "from x import a\nfrom x import b as c\n"
    )
    assert len(changes) == 1
    assert changes[0].change_type == ChangeType.MODIFIED
    assert "Import alias changed" in changes[0].summary
    assert changes[0].before.names[0].name == "b"


def test_overlapping_direct_imports_match_conservatively():
    changes = compare("import os\n", "import os, sys\n")
    assert len(changes) == 1
    assert changes[0].change_type == ChangeType.MODIFIED
    assert "Imported symbols changed" in changes[0].summary
    unrelated = compare("import os\n", "import sys\n")
    assert {item.change_type for item in unrelated} == {ChangeType.ADDED, ChangeType.DELETED}


def test_class_member_evidence_order_is_stable():
    changes = compare(
        "class C:\n    def z(self): pass\n    def a(self): pass\n",
        "class C:\n    def y(self): pass\n    def b(self): pass\n",
    )
    class_change = next(item for item in changes if item.symbol_kind == SymbolKind.CLASS)
    assert [item.description for item in class_change.evidence] == [
        "Method removed: a",
        "Method removed: z",
        "Method added: b",
        "Method added: y",
    ]
