from __future__ import annotations

import json
from pathlib import Path

import pytest

from engineering.analyzers.python_flake8 import PythonFlake8Analyzer
from engineering.audit import create_manifest, run_audit
from engineering.config import config_fingerprint, load_config
from engineering.debt import import_audit
from engineering.discovery import discover
from engineering.gate import evaluate
from engineering.health import build_snapshot
from engineering.run_dir import claim_run_dir

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
jsonschema = pytest.importorskip("jsonschema")


def validate(name: str, payload: dict) -> None:
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(payload)


def _config(tmp_path: Path):
    config = load_config(root=tmp_path)
    config.workspace.root = tmp_path
    config.pilot_repos = ("repo-a",)
    config.reports_dir = tmp_path
    config.debt_registry = tmp_path / "debt" / "registry.yaml"
    return config


def test_finding_schema(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"a.py": "import os\n"})
    result = PythonFlake8Analyzer().run(
        repo_id="repo-a", repo_root=repo, commit="a", scan_id="s", config=config
    )
    assert result.findings
    validate("finding.v1.schema.json", result.findings[0].to_dict())


def test_manifest_scan_health_and_gate_schemas(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "a.py": "print(undefined_name)\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    manifest, discovery = create_manifest(config, mode="worktree", repos=["repo-a"])
    validate("audit-manifest.v1.schema.json", manifest.to_dict())
    out = claim_run_dir(tmp_path / "out", config.reports_dir, command="audit")
    scan = run_audit(config, manifest, out)
    validate("scan.v1.schema.json", scan.to_dict())
    validate("inventory.v1.schema.json", discovery.to_dict())
    snapshot = build_snapshot(scan, discovery, {"items": [], "next_id": 1}, config=config)
    validate("health-snapshot.v1.schema.json", snapshot.to_dict())
    baseline = {
        "mode": scan.mode,
        "scan_status": "complete",
        "changed_only": False,
        "repos": {repo.repo: repo.commit for repo in scan.repos},
        "fingerprint_version": "v2",
        "config_hash": config_fingerprint(config),
        "tool_versions": dict(scan.tool_versions),
        "analyzer_coverage": {
            repo.repo: {analyzer.analyzer: analyzer.status for analyzer in repo.analyzers}
            for repo in scan.repos
        },
        "targets": {item["repo"]: item for item in scan.targets},
        "waiver_source": "none",
        "mixed_baseline": False,
        "finding_index": [],
    }
    gate = evaluate(
        scan, baseline, baseline_ref="empty", config_hash=config_fingerprint(config)
    )
    validate("gate-result.v1.schema.json", gate.to_dict())


def test_debt_schema(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = tmp_path / "audit"
    (audit / "batches" / "x").mkdir(parents=True)
    (audit / "batches" / "x" / "b.json").write_text(
        json.dumps({"repo": "repo-a", "findings": [{"severity": "High"}]}), encoding="utf-8"
    )
    (audit / "AUDIT_PROGRESS.md").write_text("原始 Finding：1\n", encoding="utf-8")
    (audit / "AUDIT_COVERAGE.json").write_text(
        json.dumps({"repositories": {"repo-a": {"head_sha": "a" * 40}}}), encoding="utf-8"
    )
    (audit / "reproduction").mkdir()
    (audit / "reproduction" / "phase3_independent_verification.json").write_text(
        json.dumps(
            {
                "findings": [
                    {
                        "id": "SYS-001",
                        "repo": "repo-a",
                        "title": "t",
                        "independent_severity": "High",
                        "verdict": "CONFIRMED",
                        "exact_locations": [{"file": str(repo / "a.py"), "lines": "1"}],
                        "repro_tests": [],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    config = _config(tmp_path)
    _, imported = import_audit(
        config,
        audit,
        {"repo-a": repo},
        registry_path=config.debt_registry,
    )
    validate("debt.v1.schema.json", imported[0].to_dict())
