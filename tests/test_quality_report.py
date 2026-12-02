import json

import pytest

from scripts import quality_report


def test_analyze_file_with_simple_function(tmp_path):
    """A simple function should have low complexity and no findings."""
    source_file = tmp_path / "sample.py"
    source_file.write_text(
        "def add(a, b):\n"
        "    return a + b\n",
        encoding="utf-8",
    )

    result = quality_report.analyze_file(source_file)

    assert result["file"] == str(source_file)
    assert result["complexity"][0]["name"] == "add"
    assert result["complexity"][0]["complexity"] == 1
    assert result["findings"] == []


def test_analyze_file_detects_high_complexity(tmp_path):
    """A function with many branches should produce a high-complexity finding."""
    source_file = tmp_path / "complex.py"

    conditions = "\n".join(
        f"    if value == {i}:\n        result = {i}"
        for i in range(11)
    )

    source_file.write_text(
        f"def complex_function(value):\n{conditions}\n    return value\n",
        encoding="utf-8",
    )

    result = quality_report.analyze_file(source_file)

    assert any(
        finding["type"] == "high_complexity"
        for finding in result["findings"]
    )


def test_main_generates_json_report(tmp_path, monkeypatch):
    """main() should scan Python files and generate a JSON report."""
    source_dir = tmp_path / "source"
    report_dir = tmp_path / "reports"
    source_dir.mkdir()

    (source_dir / "sample.py").write_text(
        "def add(a, b):\n"
        "    return a + b\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(quality_report, "SOURCE_DIR", source_dir)
    monkeypatch.setattr(quality_report, "REPORT_DIR", report_dir)

    quality_report.main()

    report_path = report_dir / "quality-report.json"

    assert report_path.exists()

    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["tool"] == "radon"
    assert report["summary"]["files_analyzed"] == 1
    assert report["summary"]["complexity_failures"] == 0


def test_main_exits_when_complexity_is_too_high(tmp_path, monkeypatch):
    """main() should return a failing exit status for high complexity."""
    source_dir = tmp_path / "source"
    report_dir = tmp_path / "reports"
    source_dir.mkdir()

    conditions = "\n".join(
        f"    if value == {i}:\n        result = {i}"
        for i in range(11)
    )

    (source_dir / "complex.py").write_text(
        f"def complex_function(value):\n{conditions}\n    return value\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(quality_report, "SOURCE_DIR", source_dir)
    monkeypatch.setattr(quality_report, "REPORT_DIR", report_dir)

    with pytest.raises(SystemExit) as exc_info:
        quality_report.main()

    assert exc_info.value.code == 1
