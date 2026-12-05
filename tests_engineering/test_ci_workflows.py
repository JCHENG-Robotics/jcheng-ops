"""Guard the CI wiring that branch protection and the merge queue depend on."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def _triggers(name: str) -> dict:
    data = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8")) or {}
    # YAML 1.1 parses the bare key `on` as boolean True.
    return data.get("on", data.get(True)) or {}


def test_required_check_workflows_also_run_on_merge_group():
    # `ops-gate` and `quality gate (enforce)` are required checks. A required
    # check without a merge_group trigger can never report for a queued PR.
    assert "merge_group" in _triggers("ci.yml")
    assert "merge_group" in _triggers("quality-gate-advisory.yml")


def test_base_ref_falls_back_to_the_default_branch():
    # `github.base_ref` is empty on merge_group; the gate must still resolve a
    # baseline instead of fetching `origin/` and failing the required check.
    text = (WORKFLOWS / "quality-gate-advisory.yml").read_text(encoding="utf-8")
    assert text.count(
        "github.base_ref || github.event.repository.default_branch"
    ) == 2
    assert '--baseline-ref "origin/$BASE_REF"' in text


def test_enforce_job_name_matches_the_required_context():
    data = yaml.safe_load(
        (WORKFLOWS / "quality-gate-advisory.yml").read_text(encoding="utf-8")
    )
    names = {job.get("name") for job in data.get("jobs", {}).values()}
    assert "quality gate (enforce)" in names
    assert "advisory quality gate" in names
