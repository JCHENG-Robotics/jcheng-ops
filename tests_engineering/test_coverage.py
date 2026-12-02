from __future__ import annotations

from engineering.analyzers.base import AnalyzerResult
from engineering.audit import _repo_coverage


def test_repo_coverage_does_not_use_max_across_analyzers() -> None:
    results = [
        AnalyzerResult(
            analyzer="python",
            version="1",
            status="partial",
            coverage={
                "files_seen": 10,
                "files_applicable": 10,
                "files_executed": 10,
                "files_succeeded": 6,
                "files_failed": 4,
                "files_excluded": 0,
            },
        ),
        AnalyzerResult(
            analyzer="typescript",
            version=None,
            status="unavailable",
            coverage={
                "files_seen": 2,
                "files_applicable": 2,
                "files_executed": 0,
                "files_succeeded": 0,
                "files_failed": 0,
                "files_excluded": 0,
            },
        ),
    ]
    coverage = _repo_coverage(results)
    assert coverage["files_applicable"] == 12
    assert coverage["files_succeeded"] == 6
    assert coverage["files_failed"] == 4
    assert coverage["ratio"] == 0.5
    assert set(coverage["by_analyzer"]) == {"python", "typescript"}
    assert "files_analyzed" not in coverage


def test_failed_files_are_not_counted_as_successful() -> None:
    results = [
        AnalyzerResult(
            analyzer="python",
            version="1",
            status="partial",
            coverage={"files_applicable": 5, "files_executed": 5, "files_succeeded": 0, "files_failed": 5},
        )
    ]
    coverage = _repo_coverage(results)
    assert coverage["files_succeeded"] == 0
    assert coverage["files_failed"] == 5
    assert coverage["ratio"] == 0.0
