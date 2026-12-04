"""M3.0 — append-only trend index over existing health snapshots.

The index stores only facts already present in a health snapshot. It never
re-scans a repository and never writes to a target. A trend requires at least
three snapshots with the same comparability key; with fewer, the report is
``insufficient-history`` and every trend value is ``unknown``.
"""

from __future__ import annotations

import fcntl
import json
from pathlib import Path
from typing import Any

from .config import EngineeringConfig
from .run_dir import assert_output_root, is_within
from .models import HealthSnapshot
from .util import EngineeringError, now_iso, sha256_text

SCHEMA = "trend-series.v1"
INDEX_SCHEMA = "trend-index.v1"
MIN_CYCLES = 3


def default_index(config: EngineeringConfig) -> Path:
    return config.reports_dir.expanduser() / "trends" / "index.jsonl"


def _read_snapshot(path: Path) -> HealthSnapshot:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EngineeringError(f"cannot read snapshot {path}: {exc}", exit_code=2) from exc
    if not isinstance(data, dict) or data.get("schema_version") != "health-snapshot.v1":
        raise EngineeringError(f"{path} is not a health-snapshot.v1 file", exit_code=2)
    try:
        return HealthSnapshot.from_dict(data)
    except (TypeError, ValueError) as exc:
        raise EngineeringError(f"invalid health snapshot {path}: {exc}", exit_code=2) from exc


def cycle_id_for(snapshot_id: str, created_at: str) -> str:
    """A cycle is an observation, not a content snapshot.

    Identical content observed at a different time is a distinct cycle with a
    flat trend; identical index lines (same content and time) are duplicates.
    """
    return "CY-" + sha256_text(f"{snapshot_id}|{created_at}").removeprefix("sha256:")[:16]


def entry_from_snapshot(snapshot: HealthSnapshot, source: str) -> dict[str, Any]:
    baseline = snapshot.baseline or {}
    return {
        "cycle_id": cycle_id_for(snapshot.snapshot_id, snapshot.created_at),
        "schema_version": INDEX_SCHEMA,
        "snapshot_id": snapshot.snapshot_id,
        "created_at": snapshot.created_at,
        "mode": baseline.get("mode"),
        "target_ref": baseline.get("target_ref"),
        "scan_status": baseline.get("scan_status"),
        "changed_only": bool(baseline.get("changed_only")),
        "config_hash": baseline.get("config_hash"),
        "policy_hash": baseline.get("policy_hash"),
        "rules_version": baseline.get("rules_version"),
        "fingerprint_version": baseline.get("fingerprint_version"),
        "repos": sorted((baseline.get("repos") or {}).keys()),
        "metrics": {
            metric.id: {"value": metric.value, "status": metric.status}
            for metric in snapshot.metrics
        },
        "findings": {
            "total": (snapshot.findings_summary or {}).get("total"),
            "by_severity": (snapshot.findings_summary or {}).get("by_severity", {}),
        },
        "debt": {
            "total": (snapshot.debt_summary or {}).get("total"),
            "by_status": (snapshot.debt_summary or {}).get("by_status", {}),
        },
        "unknowns": list(snapshot.unknowns),
        "source": source,
        "indexed_at": now_iso(),
    }


def comparability_key(entry: dict[str, Any]) -> tuple[Any, ...]:
    return (
        entry.get("mode"),
        entry.get("target_ref"),
        entry.get("config_hash"),
        entry.get("policy_hash"),
        entry.get("rules_version"),
        entry.get("fingerprint_version"),
        tuple(entry.get("repos") or []),
    )


def _load_index(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EngineeringError(f"cannot read trend index {path}: {exc}", exit_code=3) from exc
    entries: list[dict[str, Any]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except ValueError as exc:
            raise EngineeringError(f"corrupt trend index line {number}: {exc}", exit_code=3) from exc
        if isinstance(data, dict):
            entries.append(data)
    unique: dict[str, dict[str, Any]] = {}
    for entry in entries:
        cycle_id = str(
            entry.get("cycle_id")
            or cycle_id_for(str(entry.get("snapshot_id")), str(entry.get("created_at")))
        )
        entry["cycle_id"] = cycle_id
        unique[cycle_id] = entry  # last write wins deterministically
    return [unique[key] for key in sorted(unique)]


def ingest(
    config: EngineeringConfig,
    paths: list[Path],
    *,
    index: Path | None = None,
) -> dict[str, Any]:
    target = (index or default_index(config)).expanduser().resolve()
    allowed = config.reports_dir.expanduser().resolve()
    if not is_within(target, allowed):
        raise EngineeringError(
            f"trend index {target} is outside the owned reports root {allowed}",
            exit_code=2,
        )
    assert_output_root(target.parent, config.workspace.root)
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_suffix(target.suffix + ".lock")
    added: list[str] = []
    skipped: list[str] = []
    invalid: list[str] = []
    with lock_path.open("w", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        existing = {entry.get("cycle_id") for entry in _load_index(target)}
        lines: list[str] = []
        for path in paths:
            try:
                snapshot = _read_snapshot(Path(path))
            except EngineeringError:
                invalid.append(str(path))
                continue
            entry = entry_from_snapshot(snapshot, Path(path).name)
            if entry["cycle_id"] in existing:
                skipped.append(str(entry["cycle_id"]))
                continue
            existing.add(entry["cycle_id"])
            lines.append(json.dumps(entry, sort_keys=True, ensure_ascii=False))
            added.append(snapshot.snapshot_id)
        if lines:
            with target.open("a", encoding="utf-8") as handle:
                for line in lines:
                    handle.write(line + "\n")
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    return {
        "schema_version": "trend-ingest.v1",
        "index": str(target),
        "added": added,
        "skipped_duplicates": skipped,
        "invalid": invalid,
    }


_KEY_FIELDS = ("mode", "target_ref", "config_hash", "policy_hash", "rules_version", "fingerprint_version")


def _complete_key(entry: dict[str, Any]) -> bool:
    return all(entry.get(field) not in (None, "") for field in _KEY_FIELDS) and bool(
        entry.get("repos")
    )


def _select_group(entries: list[dict[str, Any]]) -> tuple[tuple[Any, ...] | None, list[dict[str, Any]], int]:
    skipped_key = sum(
        1
        for entry in entries
        if entry.get("scan_status") == "complete" and not entry.get("changed_only") and not _complete_key(entry)
    )
    usable = [
        entry
        for entry in entries
        if entry.get("scan_status") == "complete"
        and not entry.get("changed_only")
        and _complete_key(entry)
    ]
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for entry in usable:
        groups.setdefault(comparability_key(entry), []).append(entry)
    if not groups:
        return None, [], skipped_key
    key = max(groups, key=lambda item: (len(groups[item]), max(str(entry.get("created_at")) for entry in groups[item])))
    return key, sorted(groups[key], key=lambda entry: str(entry.get("created_at"))), skipped_key


def _trend(values: list[Any]) -> str:
    numeric = [value for value in values if isinstance(value, (int, float)) and not isinstance(value, bool)]
    if len(numeric) < 2:
        return "unknown"
    if numeric[-1] > numeric[0]:
        return "up"
    if numeric[-1] < numeric[0]:
        return "down"
    return "flat"


def build_trends(
    config: EngineeringConfig,
    *,
    index: Path | None = None,
    min_cycles: int = MIN_CYCLES,
) -> dict[str, Any]:
    if min_cycles < MIN_CYCLES:
        raise EngineeringError(
            f"min_cycles must be at least {MIN_CYCLES}; fewer cycles cannot establish a trend",
            exit_code=2,
        )
    target = (index or default_index(config)).expanduser()
    entries = _load_index(target)
    key, series, skipped_key = _select_group(entries)
    if len(series) < min_cycles:
        return {
            "schema_version": SCHEMA,
            "generated_at": None,
            "status": "insufficient-history",
            "series_id": None,
            "cycles": len(series),
            "min_cycles": min_cycles,
            "comparability_key": list(key) if key else None,
            "snapshot_ids": [entry.get("snapshot_id") for entry in series],
            "cycle_ids": [entry.get("cycle_id") for entry in series],
            "metrics": [],
            "debt": {},
            "findings": {},
            "unknowns": sorted(
                {
                    f"only {len(series)} comparable snapshot(s); {min_cycles} are required for a trend",
                    *(
                        [f"{skipped_key} snapshot(s) lack a complete comparability key"]
                        if skipped_key
                        else []
                    ),
                }
            ),
            "limitations": [
                "The index records existing snapshots; it does not create new scans.",
                "Comparability requires identical mode, target ref, policy, config, rules and fingerprint version.",
                "Fewer than the required cycles is unknown, never a flat trend.",
            ],
        }

    metric_ids = sorted({metric for entry in series for metric in (entry.get("metrics") or {})})
    metric_series: list[dict[str, Any]] = []
    for metric_id in metric_ids:
        values = [
            (entry.get("metrics") or {}).get(metric_id, {}).get("value") for entry in series
        ]
        statuses = [
            (entry.get("metrics") or {}).get(metric_id, {}).get("status") for entry in series
        ]
        known = all(status == "known" for status in statuses)
        metric_series.append(
            {
                "id": metric_id,
                "values": values,
                "statuses": statuses,
                "trend": _trend(values) if known else "unknown",
                "status": "known" if known else "partial",
            }
        )
    first, last = series[0], series[-1]
    first_debt = first.get("debt") or {}
    last_debt = last.get("debt") or {}
    debt_added = sorted(
        key
        for key in (last_debt.get("by_status") or {})
        if (last_debt.get("by_status") or {}).get(key, 0)
        > (first_debt.get("by_status") or {}).get(key, 0)
    )
    debt_paid = sorted(
        key
        for key in (first_debt.get("by_status") or {})
        if (first_debt.get("by_status") or {}).get(key, 0)
        > (last_debt.get("by_status") or {}).get(key, 0)
    )
    findings_first = (first.get("findings") or {}).get("total")
    findings_last = (last.get("findings") or {}).get("total")
    overall = "known" if all(metric["status"] == "known" for metric in metric_series) else "partial"
    metric_unknowns = [
        f"metric {metric['id']} is {metric['status']} in at least one cycle"
        for metric in metric_series
        if metric["status"] != "known"
    ]
    series_id = "TR-" + sha256_text(
        "|".join(str(entry.get("cycle_id")) for entry in series)
    ).removeprefix("sha256:")[:16]
    return {
        "schema_version": SCHEMA,
        "generated_at": None,
        "status": overall,
        "series_id": series_id,
        "cycles": len(series),
        "min_cycles": min_cycles,
        "comparability_key": list(key) if key else None,
        "snapshot_ids": [entry.get("snapshot_id") for entry in series],
        "cycle_ids": [entry.get("cycle_id") for entry in series],
        "period": {
            "first": first.get("created_at"),
            "last": last.get("created_at"),
        },
        "metrics": metric_series,
        "debt": {
            "total_first": first_debt.get("total"),
            "total_last": last_debt.get("total"),
            "by_status_first": first_debt.get("by_status", {}),
            "by_status_last": last_debt.get("by_status", {}),
            "debt_added_statuses": debt_added,
            "debt_paid_statuses": debt_paid,
        },
        "findings": {
            "total_first": findings_first,
            "total_last": findings_last,
            "delta": (
                findings_last - findings_first
                if isinstance(findings_first, int) and isinstance(findings_last, int)
                else None
            ),
        },
        "unknowns": sorted(set(metric_unknowns + ([f"{skipped_key} snapshot(s) lack a complete comparability key"] if skipped_key else []))),
        "limitations": [
            "The index records existing snapshots; it does not create new scans.",
            "Comparability requires identical mode, target ref, policy, config, rules and fingerprint version.",
            "A metric that is not `known` in every cycle has an `unknown` trend.",
            "Debt added/paid is derived from registry status counts, not from automatic closure.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Engineering trends",
        "",
        f"> status **{report['status']}** · cycles **{report['cycles']}/{report['min_cycles']}**"
        + (f" · series `{report['series_id']}`" if report.get("series_id") else ""),
        "",
    ]
    if report["status"] not in ("known", "partial"):
        lines.extend(["## Unknown", ""])
        lines.extend([f"- {item}" for item in report["unknowns"]])
    else:
        lines.extend(
            [
                f"- period: {report['period']['first']} → {report['period']['last']}",
                "",
                "## Metrics",
                "",
                "| Metric | Values | Trend | Status |",
                "| --- | --- | --- | --- |",
            ]
        )
        for metric in report["metrics"]:
            lines.append(
                f"| {metric['id']} | {metric['values']} | {metric['trend']} | {metric['status']} |"
            )
        debt = report["debt"]
        if report.get("unknowns"):
            lines.extend(["", "## Unknown", ""])
            lines.extend([f"- {item}" for item in report["unknowns"]])
        lines.extend(
            [
                "",
                "## Debt",
                "",
                f"- total: {debt['total_first']} → {debt['total_last']}",
                f"- added statuses: {', '.join(debt['debt_added_statuses']) or '—'}",
                f"- paid statuses: {', '.join(debt['debt_paid_statuses']) or '—'}",
                "",
                "## Findings",
                "",
                f"- total: {report['findings']['total_first']} → {report['findings']['total_last']} "
                f"(delta {report['findings']['delta']})",
            ]
        )
    lines.extend(["", "## Limitations", ""])
    lines.extend([f"- {item}" for item in report["limitations"]])
    lines.append("")
    return "\n".join(lines)
