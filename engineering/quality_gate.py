"""M4 CI quality-gate runner.

Evaluates an existing scan against an approved health snapshot with a
configurable policy. Advisory mode never blocks; enforce mode returns the gate
exit code. Exceeding the budget degrades to ``unknown`` (exit 3), never a pass.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .config import EngineeringConfig
from .gate import baseline_from_snapshot, evaluate as evaluate_gate
from .models import SEVERITIES, GateResult
from .util import EngineeringError

SCHEMA = "ci-gate-result.v1"
DEFAULT_POLICY: dict[str, Any] = {
    "block_severities": ["Critical", "High"],
    "advisory": True,
    "budget_seconds": 540,
}


def load_policy(path: Path | None) -> dict[str, Any]:
    policy = dict(DEFAULT_POLICY)
    if path is None:
        return policy
    if not path.is_file():
        raise EngineeringError(f"quality-gate policy not found: {path}", exit_code=2)
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise EngineeringError("PyYAML is required for the quality-gate policy", exit_code=2) from exc
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        raise EngineeringError(f"cannot parse quality-gate policy {path}: {exc}", exit_code=2) from exc
    if not isinstance(data, dict):
        raise EngineeringError(f"quality-gate policy {path} is not a mapping", exit_code=2)
    gate = data.get("gate", data)
    if not isinstance(gate, dict):
        raise EngineeringError("quality-gate policy `gate` must be a mapping", exit_code=2)
    unknown = set(gate) - {"block_severities", "advisory", "budget_seconds"}
    if unknown:
        raise EngineeringError(
            "unsupported quality-gate policy keys: " + ", ".join(sorted(unknown)),
            exit_code=2,
        )
    if "block_severities" in gate:
        values = gate.get("block_severities")
        if not isinstance(values, list) or not values:
            raise EngineeringError("block_severities must be a non-empty list", exit_code=2)
        for value in values:
            if value not in SEVERITIES:
                raise EngineeringError(f"unknown severity in policy: {value!r}", exit_code=2)
        policy["block_severities"] = [str(value) for value in values]
    if "advisory" in gate:
        if not isinstance(gate["advisory"], bool):
            raise EngineeringError("advisory must be a boolean", exit_code=2)
        policy["advisory"] = gate["advisory"]
    if "budget_seconds" in gate:
        budget = gate["budget_seconds"]
        if isinstance(budget, bool) or not isinstance(budget, (int, float)):
            raise EngineeringError("budget_seconds must be a positive number", exit_code=2)
        if not math.isfinite(float(budget)) or budget <= 0:
            raise EngineeringError("budget_seconds must be a positive finite number", exit_code=2)
        policy["budget_seconds"] = float(budget)
    return policy


def _degraded_result(baseline_ref: str, policy: dict[str, Any], reason: str) -> GateResult:
    return GateResult(
        result="unknown",
        exit_code=3,
        baseline_ref=baseline_ref,
        thresholds={"block_severities": list(policy["block_severities"])},
        new_findings=[],
        existing_findings=0,
        waivers_applied=[],
        unknowns=[reason],
        escalated_findings=[],
        incomparable_reasons=[reason],
    )


def evaluate_pr_gate(
    scan: Any,
    baseline_snapshot: dict[str, Any],
    policy: dict[str, Any],
    *,
    advisory: bool | None = None,
    elapsed_seconds: float | None = None,
    expired_waivers: list[str] | None = None,
) -> dict[str, Any]:
    if elapsed_seconds is not None and (
        elapsed_seconds < 0 or not math.isfinite(float(elapsed_seconds))
    ):
        raise EngineeringError("elapsed_seconds must be a finite non-negative number", exit_code=2)
    try:
        baseline = baseline_from_snapshot(baseline_snapshot)
    except ValueError as exc:
        raise EngineeringError(f"invalid baseline snapshot: {exc}", exit_code=2) from exc
    baseline_ref = str((baseline_snapshot.get("baseline") or {}).get("target_ref") or "baseline")
    budget = float(policy["budget_seconds"])
    degraded = False
    if elapsed_seconds is not None and elapsed_seconds > budget:
        result = _degraded_result(
            baseline_ref,
            policy,
            f"gate budget exceeded: {elapsed_seconds:.1f}s > {budget:.1f}s",
        )
        degraded = True
    else:
        result = evaluate_gate(
            scan,
            baseline,
            baseline_ref=baseline_ref,
            block_severities=tuple(policy["block_severities"]),
            expired_waivers=expired_waivers,
        )
    effective_advisory = policy["advisory"] if advisory is None else advisory
    exit_code = 0 if effective_advisory else result.exit_code
    return {
        "schema_version": SCHEMA,
        "advisory": bool(effective_advisory),
        "degraded": degraded,
        "elapsed_seconds": elapsed_seconds,
        "budget_seconds": budget,
        "result": result.to_dict(),
        "gate_exit_code": result.exit_code,
        "exit_code": exit_code,
        "policy": {
            "block_severities": list(policy["block_severities"]),
            "advisory": policy["advisory"],
            "budget_seconds": budget,
        },
        "limitations": [
            "Advisory mode records a failure but does not block the PR.",
            "A budget overrun degrades to unknown/exit 3, never a pass.",
            "Changed-only scans remain gate-ineligible by design.",
            "This runner does not change branch protection or required checks.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    result = report["result"]
    lines = [
        "# CI quality gate",
        "",
        f"> mode **{'advisory' if report['advisory'] else 'enforce'}** · "
        f"result **{result['result']}** · exit **{report['exit_code']}**"
        + (" · **degraded**" if report["degraded"] else ""),
        "",
        f"- baseline: `{result['baseline_ref']}`",
        f"- block severities: {', '.join(report['policy']['block_severities'])}",
        f"- budget: {report['budget_seconds']}s"
        + (f" (elapsed {report['elapsed_seconds']}s)" if report.get("elapsed_seconds") is not None else ""),
        f"- new findings: {len(result.get('new_findings', []))}",
        f"- escalated findings: {len(result.get('escalated_findings', []))}",
        "",
    ]
    if result.get("incomparable_reasons"):
        lines.extend(["## Unknown", ""])
        lines.extend([f"- {item}" for item in result["incomparable_reasons"]])
        lines.append("")
    if result.get("new_findings"):
        lines.extend(["## New findings", ""])
        for item in result["new_findings"]:
            lines.append(f"- {item.get('finding_id')} {item.get('repo')} {item.get('severity')}: {item.get('message')}")
        lines.append("")
    if result.get("escalated_findings"):
        lines.extend(["## Escalated findings", ""])
        for item in result["escalated_findings"]:
            lines.append(f"- {item.get('fingerprint')} {item.get('repo')}: {item.get('before')} → {item.get('after')}")
        lines.append("")
    lines.extend(["## Limitations", ""])
    lines.extend([f"- {item}" for item in report["limitations"]])
    lines.append("")
    return "\n".join(lines)
