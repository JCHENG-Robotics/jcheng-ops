"""Offline tests for M3.0 trends, M3.1 cleanup and M3.2 priority."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from engineering.cleanup import build_cleanup
from engineering.priority import build_priority
from engineering.trends import build_trends, ingest
from engineering.util import EngineeringError


def _snapshot(
    sid: str,
    created: str,
    *,
    policy: str = "policy-a",
    config: str = "config-a",
    value: int = 1,
    changed_only: bool = False,
    status: str = "complete",
) -> dict:
    return {
        "schema_version": "health-snapshot.v1",
        "snapshot_id": sid,
        "created_at": created,
        "baseline": {
            "mode": "remote-default",
            "target_ref": "origin/main",
            "config_hash": config,
            "policy_hash": policy,
            "rules_version": "m1.2",
            "fingerprint_version": "v2",
            "tool_versions": {},
            "analyzer_coverage": {},
            "scan_status": status,
            "changed_only": changed_only,
            "repos": {"repo-a": "a" * 40},
        },
        "metrics": [
            {
                "id": "quality.findings",
                "name": "Findings",
                "value": value,
                "unit": "count",
                "status": "known",
                "method": "test",
                "limitations": "",
                "trend": "unknown",
            }
        ],
        "findings": {"total": value, "by_severity": {}},
        "finding_index": [],
        "debt": {"total": 3, "by_status": {"Confirmed": 2, "Discovered": 1}},
        "worktrees": {},
        "analyzers": [],
        "unknowns": [],
        "limitations": [],
    }


def _write(tmp_path: Path, payload: dict, name: str) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_trends_require_three_comparable_cycles(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    first = _write(tmp_path, _snapshot("s1", "2026-01-01T00:00:00Z", value=5), "s1.json")
    second = _write(tmp_path, _snapshot("s2", "2026-01-02T00:00:00Z", value=4), "s2.json")
    ingest(config, [first, second], index=index)
    report = build_trends(config, index=index)
    assert report["status"] == "insufficient-history"
    assert report["metrics"] == []
    assert report["unknowns"]


def test_trends_known_after_three_cycles_and_dedupe(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    paths = [
        _write(tmp_path, _snapshot("s1", "2026-01-01T00:00:00Z", value=5), "s1.json"),
        _write(tmp_path, _snapshot("s2", "2026-01-02T00:00:00Z", value=4), "s2.json"),
        _write(tmp_path, _snapshot("s3", "2026-01-03T00:00:00Z", value=3), "s3.json"),
    ]
    ingest(config, paths, index=index)
    again = ingest(config, paths, index=index)
    assert len(again["skipped_duplicates"]) == 3
    report = build_trends(config, index=index)
    assert report["status"] == "known"
    assert report["cycles"] == 3
    metric = report["metrics"][0]
    assert metric["values"] == [5, 4, 3]
    assert metric["trend"] == "down"
    assert report["findings"]["delta"] == -2


def test_trends_split_incomparable_policy(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    paths = [
        _write(tmp_path, _snapshot("a1", "2026-01-01T00:00:00Z", policy="a"), "a1.json"),
        _write(tmp_path, _snapshot("a2", "2026-01-02T00:00:00Z", policy="a"), "a2.json"),
        _write(tmp_path, _snapshot("a3", "2026-01-03T00:00:00Z", policy="a"), "a3.json"),
        _write(tmp_path, _snapshot("b1", "2026-01-04T00:00:00Z", policy="b"), "b1.json"),
    ]
    ingest(config, paths, index=index)
    report = build_trends(config, index=index)
    assert report["status"] == "known"
    assert report["cycles"] == 3
    assert "b1" not in report["snapshot_ids"]


def test_trends_exclude_changed_only_and_partial(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    paths = [
        _write(tmp_path, _snapshot("s1", "2026-01-01T00:00:00Z"), "s1.json"),
        _write(tmp_path, _snapshot("s2", "2026-01-02T00:00:00Z", changed_only=True), "s2.json"),
        _write(tmp_path, _snapshot("s3", "2026-01-03T00:00:00Z", status="partial"), "s3.json"),
    ]
    ingest(config, paths, index=index)
    report = build_trends(config, index=index)
    assert report["status"] == "insufficient-history"
    assert report["cycles"] == 1


def test_cleanup_candidates_and_protection(repo_factory, config, tmp_path):
    repo_factory(
        "jcheng-applications",
        files={
            "a.py": "x = 1\n",
            "b.py": "x = 1\n",
            "debug.py": "breakpoint()\n",
            "old.py": "DEPRECATED = True\n",
            "plugin.py": "DEPRECATED = True\n",
            "launch/run.launch.py": "PLUGIN = 'plugin.py'\n",
            "docs/README.md": "# docs\n\n[missing](gone.md)\n",
        },
    )
    repo_factory(
        "jcheng-manipulation",
        files={"frozen_debug.py": "breakpoint()\n", "x.py": "x = 1\n", "y.py": "x = 1\n"},
    )
    config.workspace.root = tmp_path
    report = build_cleanup(config, dry_run=True)
    kinds = {item["kind"] for item in report["candidates"]}
    assert {"duplicate-source", "debug-artifact", "deprecated-marker", "broken-doc-link"} <= kinds
    assert "jcheng-manipulation" in report["excluded_repositories"]
    assert not any(item["repository"] == "jcheng-manipulation" for item in report["candidates"])
    protected = [
        item for item in report["candidates"] if item["repository"] == "jcheng-applications" and "plugin.py" in item["paths"]
    ]
    assert protected and protected[0]["status"] == "protected"
    # Nothing is deleted or modified.
    assert (tmp_path / "jcheng-applications" / "debug.py").is_file()
    assert (tmp_path / "jcheng-applications" / "b.py").is_file()


def test_cleanup_execute_is_refused(repo_factory, config, tmp_path):
    repo_factory("jcheng-applications")
    config.workspace.root = tmp_path
    with pytest.raises(EngineeringError) as exc:
        build_cleanup(config, dry_run=False)
    assert exc.value.exit_code == 3


def _registry(tmp_path: Path) -> Path:
    path = tmp_path / "registry.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "next_id": 3,
                "audit_stats": {},
                "items": [
                    {
                        "debt_id": "TD-0001",
                        "debt_key": "a",
                        "title": "high fast",
                        "repo": "r",
                        "status": "Confirmed",
                        "severity": "High",
                        "confidence": "high",
                        "priority": "P1",
                        "effort": {"size": "S", "estimate_days": 2},
                    },
                    {
                        "debt_id": "TD-0002",
                        "debt_key": "b",
                        "title": "medium slow",
                        "repo": "r",
                        "status": "Confirmed",
                        "severity": "Medium",
                        "confidence": "high",
                        "priority": "P2",
                        "effort": {"size": "L", "estimate_days": 8},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_priority_ranking_and_unknown(tmp_path, config):
    registry = _registry(tmp_path)
    report = build_priority(config, registry_path=registry)
    assert report["items"][0]["debt_id"] == "TD-0001"
    assert report["items"][0]["score"] > report["items"][1]["score"]
    assert report["summary"]["known_scores"] == 2

    config.priority.severity.pop("High")
    report = build_priority(config, registry_path=registry)
    high = next(item for item in report["items"] if item["debt_id"] == "TD-0001")
    assert high["score"] is None
    assert high["score_status"] == "unknown"
    assert report["items"][-1]["debt_id"] == "TD-0001"


def test_m3_schemas_validate(repo_factory, config, tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    index = tmp_path / "trends" / "index.jsonl"
    ingest(
        config,
        [
            _write(tmp_path, _snapshot("s1", "2026-01-01T00:00:00Z"), "s1.json"),
            _write(tmp_path, _snapshot("s2", "2026-01-02T00:00:00Z"), "s2.json"),
            _write(tmp_path, _snapshot("s3", "2026-01-03T00:00:00Z"), "s3.json"),
        ],
        index=index,
    )
    repo_factory("jcheng-applications", files={"a.py": "breakpoint()\n"})
    config.workspace.root = tmp_path
    cleanup_report = build_cleanup(config)
    priority_report = build_priority(config, registry_path=_registry(tmp_path))
    schema_dir = Path(__file__).resolve().parents[1] / "schemas"
    checks = {
        "trend-series.v1.schema.json": build_trends(config, index=index),
        "cleanup-report.v1.schema.json": cleanup_report,
        "priority-report.v1.schema.json": priority_report,
    }
    for name, payload in checks.items():
        schema = json.loads((schema_dir / name).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(schema).validate(payload)


def test_priority_unknown_when_registry_fields_are_missing(tmp_path, config):
    path = tmp_path / "registry-missing.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "next_id": 2,
                "items": [
                    {"debt_id": "TD-0009", "debt_key": "x", "title": "no effort", "repo": "r"},
                ],
            }
        ),
        encoding="utf-8",
    )
    report = build_priority(config, registry_path=path)
    item = report["items"][0]
    assert item["score"] is None
    assert item["score_status"] == "unknown"
    assert any("effort" in value for value in item["unknowns"])


def test_cleanup_does_not_self_protect_on_its_own_name(repo_factory, config, tmp_path):
    repo_factory(
        "jcheng-applications",
        files={"plugin.py": "NAME = 'plugin.py'\nDEPRECATED = True\n"},
    )
    config.workspace.root = tmp_path
    report = build_cleanup(config)
    candidate = next(item for item in report["candidates"] if "plugin.py" in item["paths"])
    assert candidate["dynamic_reference_protected"] is False
    assert candidate["status"] == "proposed"


def test_trend_index_must_stay_in_the_owned_reports_root(tmp_path, config):
    config.reports_dir = tmp_path / "reports"
    snapshot = _write(tmp_path, _snapshot("s1", "2026-01-01T00:00:00Z"), "s1.json")
    with pytest.raises(EngineeringError) as exc:
        ingest(config, [snapshot], index=tmp_path / "outside" / "index.jsonl")
    assert exc.value.exit_code == 2
    assert "outside the owned reports root" in str(exc.value)


def test_trends_reject_missing_comparability_fields(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    payloads = []
    for number, created in enumerate(("2026-01-01", "2026-01-02", "2026-01-03"), 1):
        data = _snapshot(f"m{number}", f"{created}T00:00:00Z", value=number)
        for field in ("config_hash", "policy_hash", "rules_version", "fingerprint_version"):
            data["baseline"].pop(field)
        payloads.append(data)
    paths = [
        _write(tmp_path, payload, f"m{i}.json") for i, payload in enumerate(payloads, 1)
    ]
    ingest(config, paths, index=index)
    report = build_trends(config, index=index)
    assert report["status"] == "insufficient-history"
    assert any("comparability" in item for item in report["unknowns"])


def test_trends_dedupe_existing_index_ids(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    index.parent.mkdir(parents=True)
    entry = {
        "snapshot_id": "x",
        "created_at": "2026-01-01T00:00:00Z",
        "scan_status": "complete",
        "changed_only": False,
        "mode": "m",
        "target_ref": "origin/main",
        "config_hash": "c",
        "policy_hash": "p",
        "rules_version": "r",
        "fingerprint_version": "v2",
        "repos": ["repo-a"],
        "metrics": {},
        "debt": {},
        "findings": {},
    }
    index.write_text("\n".join(json.dumps(entry) for _ in range(3)) + "\n", encoding="utf-8")
    report = build_trends(config, index=index)
    assert report["status"] == "insufficient-history"
    assert report["cycles"] == 1


def test_trends_min_cycles_below_three_is_rejected(tmp_path, config):
    with pytest.raises(EngineeringError) as exc:
        build_trends(config, index=tmp_path / "missing.jsonl", min_cycles=2)
    assert exc.value.exit_code == 2


def test_cleanup_protects_any_duplicate_path_with_a_dynamic_reference(repo_factory, config, tmp_path):
    repo_factory(
        "jcheng-applications",
        files={
            "dupA.py": "x = 1\n",
            "dupB.py": "x = 1\n",
            "launch/go.launch.py": "TARGET = 'dupB.py'\n",
        },
    )
    config.workspace.root = tmp_path
    report = build_cleanup(config)
    candidate = next(item for item in report["candidates"] if item["kind"] == "duplicate-source")
    assert candidate["dynamic_reference_protected"] is True
    assert {impact["path"] for impact in candidate["impact"]} == {"dupA.py", "dupB.py"}


def test_priority_model_id_tracks_all_weights(tmp_path, config):
    registry = _registry(tmp_path)
    first = build_priority(config, registry_path=registry)["model_id"]
    config.priority.effort_floor_days = 1.5
    second = build_priority(config, registry_path=registry)["model_id"]
    assert first != second


def test_trend_markdown_renders_partial_metrics(tmp_path, config):
    from engineering.trends import render_markdown

    index = tmp_path / "trends" / "index.jsonl"
    paths = []
    for number, (created, status) in enumerate(
        (("2026-01-01", "known"), ("2026-01-02", "partial"), ("2026-01-03", "known")), 1
    ):
        data = _snapshot(f"p{number}", f"{created}T00:00:00Z", value=number)
        data["metrics"][0]["status"] = status
        paths.append(_write(tmp_path, data, f"p{number}.json"))
    ingest(config, paths, index=index)
    report = build_trends(config, index=index)
    assert report["status"] == "partial"
    markdown = render_markdown(report)
    assert "## Metrics" in markdown
    assert "## Unknown" in markdown


def test_same_content_observed_twice_is_two_cycles(tmp_path, config):
    index = tmp_path / "trends" / "index.jsonl"
    first = _write(tmp_path, _snapshot("same", "2026-01-01T00:00:00Z", value=5), "a.json")
    second = _write(tmp_path, _snapshot("same", "2026-01-02T00:00:00Z", value=5), "b.json")
    result = ingest(config, [first, second], index=index)
    assert len(result["added"]) == 2
    # Default remains 3; with three observations the series is known and flat.
    third = _write(tmp_path, _snapshot("same", "2026-01-03T00:00:00Z", value=5), "c.json")
    ingest(config, [third], index=index)
    report = build_trends(config, index=index)
    assert report["status"] == "known"
    assert report["cycles"] == 3
    assert len(set(report["cycle_ids"])) == 3
    assert report["metrics"][0]["trend"] == "flat"
