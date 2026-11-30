import json
import sys
from pathlib import Path

from radon.complexity import cc_rank, cc_visit
from radon.metrics import mi_rank, mi_visit

SOURCE_DIR = Path("app")
REPORT_DIR = Path("reports")

MAX_COMPLEXITY = 10
MIN_MAINTAINABILITY = 20


def analyze_file(file_path):
    source = file_path.read_text(encoding="utf-8")

    complexity_blocks = cc_visit(source)
    maintainability = mi_visit(source, multi=True)

    findings = []

    for block in complexity_blocks:
        if block.complexity > MAX_COMPLEXITY:
            findings.append(
                {
                    "type": "high_complexity",
                    "file": str(file_path),
                    "line": block.lineno,
                    "function": block.name,
                    "complexity": block.complexity,
                    "rank": cc_rank(block.complexity),
                    "severity": "high",
                    "message": (f"{block.name} has complexity {block.complexity}"),
                }
            )

    if maintainability < MIN_MAINTAINABILITY:
        findings.append(
            {
                "type": "low_maintainability",
                "file": str(file_path),
                "line": 1,
                "maintainability_index": round(maintainability, 2),
                "rank": mi_rank(maintainability),
                "severity": "warning",
                "message": "Low file maintainability index",
            }
        )

    return {
        "file": str(file_path),
        "maintainability_index": round(maintainability, 2),
        "complexity": [
            {
                "name": block.name,
                "line": block.lineno,
                "complexity": block.complexity,
                "rank": cc_rank(block.complexity),
            }
            for block in complexity_blocks
        ],
        "findings": findings,
    }


def main():
    REPORT_DIR.mkdir(exist_ok=True)

    results = []
    all_findings = []

    for file_path in SOURCE_DIR.rglob("*.py"):
        result = analyze_file(file_path)

        results.append(result)
        all_findings.extend(result["findings"])

    report = {
        "tool": "radon",
        "version": 1,
        "summary": {
            "files_analyzed": len(results),
            "total_findings": len(all_findings),
            "complexity_failures": sum(f["type"] == "high_complexity" for f in all_findings),
        },
        "results": results,
        "findings": all_findings,
    }

    report_path = REPORT_DIR / "quality-report.json"

    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    for finding in all_findings:
        level = "error" if finding["severity"] == "high" else "warning"

        file_name = finding["file"]
        line = finding["line"]
        message = (
            finding["message"]
            .replace("%", "%25")
            .replace("\r", "%0D")
            .replace("\n", "%0A")
            .replace(":", "%3A")
            .replace(",", "%2C")
        )

        print(f"::{level} file={file_name},line={line}::{message}")

    print(f"Report saved to: {report_path}")

    failures = report["summary"]["complexity_failures"]

    if failures:
        print(f"Found {failures} high complexity issues.")
        sys.exit(1)

    print("Code complexity checks passed!")


if __name__ == "__main__":
    main()
