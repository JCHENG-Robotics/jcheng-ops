"""Technical-debt registry, audit import and conservative revalidation."""

from __future__ import annotations

import fcntl
import json
import re
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

from .config import EngineeringConfig
from .fingerprint import fingerprint
from .models import (
    DEBT_STATUSES,
    DebtItem,
)
from . import workspace
from .util import EngineeringError, atomic_write_text, now_iso, sha256_text

TRANSITIONS = {
    "Discovered": {"Confirmed", "False Positive", "Deferred", "Accepted Risk"},
    "Confirmed": {"Planned", "Deferred", "Accepted Risk", "False Positive"},
    "Planned": {"In Progress", "Deferred", "Accepted Risk", "False Positive"},
    "In Progress": {"Verification", "Deferred", "False Positive"},
    "Verification": {"Resolved", "In Progress", "False Positive"},
    "Resolved": set(),
    "Accepted Risk": {"Confirmed", "Deferred", "Resolved"},
    "Deferred": {"Confirmed", "Planned", "False Positive"},
    "False Positive": set(),
}


def empty_registry() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "updated_at": now_iso(),
        "next_id": 1,
        "audit_stats": {},
        "items": [],
    }


def load_registry(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return empty_registry()
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - environment guard
        raise EngineeringError("PyYAML is required for the debt registry", exit_code=2) from exc
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise EngineeringError(f"debt registry {path} is not a mapping", exit_code=2)
    data.setdefault("schema_version", 1)
    data.setdefault("next_id", 1)
    data.setdefault("items", [])
    data.setdefault("audit_stats", {})
    return data


def save_registry(path: Path, registry: dict[str, Any]) -> None:
    import yaml

    registry["updated_at"] = now_iso()
    atomic_write_text(
        path,
        yaml.safe_dump(registry, sort_keys=False, allow_unicode=True, width=100),
    )


def items(registry: dict[str, Any]) -> list[DebtItem]:
    return [DebtItem.from_dict(item) for item in registry.get("items", [])]


@contextmanager
def registry_lock(path: Path):
    """Serialize read-modify-write registry updates across processes."""
    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def assert_registry_write_path(path: Path, allowed_root: Path) -> None:
    """Reject writes outside the Ops registry root or inside another git repo."""
    resolved = Path(path).expanduser().resolve()
    root = Path(allowed_root).expanduser().resolve()
    if resolved != root and root not in resolved.parents:
        raise EngineeringError(
            f"registry write path {resolved} is outside {root}", exit_code=2
        )
    current = resolved.parent
    ops_top = workspace.top_level(root)
    while True:
        if (current / ".git").exists():
            top = workspace.top_level(current)
            if top is None or ops_top is None or top.resolve() != ops_top.resolve():
                raise EngineeringError(
                    f"registry write path {resolved} is inside another git repository",
                    exit_code=2,
                )
        if current.parent == current:
            break
        current = current.parent


def _next_id(registry: dict[str, Any]) -> str:
    number = int(registry.get("next_id", 1))
    registry["next_id"] = number + 1
    return f"TD-{number:04d}"


def _display_path(path: Path) -> str:
    """Return a portable path for committed evidence."""
    text = str(path)
    home = str(Path.home())
    if text.startswith(home + "/"):
        return "~" + text[len(home) :]
    return text


CLOSURE_KINDS = ("reproduction", "target_commit_scan", "regression_test", "independent_review")


def _validate_closed_evidence(evidence: dict[str, Any] | None) -> None:
    if not evidence:
        raise EngineeringError(
            "Resolved requires closed evidence (new source evidence, a valid "
            "reproduction, or an independent review)",
            exit_code=2,
        )
    kind = evidence.get("kind")
    if kind not in CLOSURE_KINDS:
        raise EngineeringError(
            f"Resolved closed evidence kind must be one of {', '.join(CLOSURE_KINDS)}",
            exit_code=2,
        )
    target = str(evidence.get("target_commit") or "")
    if not __import__("re").fullmatch(r"[0-9a-f]{7,40}", target):
        raise EngineeringError(
            "Resolved closed evidence requires a target_commit (7-40 hex)",
            exit_code=2,
        )


def set_status(
    registry: dict[str, Any],
    debt_id: str,
    new_status: str,
    *,
    path: Path,
    note: str = "",
    closed_evidence: dict[str, Any] | None = None,
    allowed_root: Path,
) -> DebtItem:
    if new_status not in DEBT_STATUSES:
        raise EngineeringError(f"unknown debt status {new_status!r}", exit_code=2)
    assert_registry_write_path(path, allowed_root)
    if new_status == "Resolved":
        _validate_closed_evidence(closed_evidence)
    with registry_lock(path):
        current_registry = load_registry(path)
        for index, item in enumerate(current_registry.get("items", [])):
            if item.get("debt_id") != debt_id:
                continue
            current = str(item.get("status", "Discovered"))
            if new_status not in TRANSITIONS.get(current, set()):
                raise EngineeringError(
                    f"illegal transition {current} -> {new_status} for {debt_id}",
                    exit_code=2,
                )
            item["status"] = new_status
            item["last_confirmed"] = now_iso()
            if note:
                item.setdefault("evidence", []).append(
                    {"kind": "status_note", "note": note, "at": now_iso()}
                )
            if closed_evidence:
                item["closed_evidence"] = closed_evidence
            current_registry["items"][index] = item
            save_registry(path, current_registry)
            return DebtItem.from_dict(item)
    raise EngineeringError(f"unknown debt id {debt_id}", exit_code=2)


def collect_audit_stats(audit_dir: Path) -> dict[str, Any]:
    """Count the raw audit batches and the independent-verification record."""
    severity: dict[str, int] = {}
    by_repo: dict[str, int] = {}
    total = 0
    batches = 0
    for path in sorted((audit_dir / "batches").glob("*/*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        batches += 1
        repo = str(data.get("repo") or path.parent.name)
        findings = data.get("findings") or []
        total += len(findings)
        by_repo[repo] = by_repo.get(repo, 0) + len(findings)
        for finding in findings:
            key = str(finding.get("severity", "Unknown"))
            severity[key] = severity.get(key, 0) + 1
    progress_count = None
    progress_path = audit_dir / "AUDIT_PROGRESS.md"
    if progress_path.is_file():
        match = re.search(r"原始 Finding[^\d]*(\d+)", progress_path.read_text(encoding="utf-8"))
        if match:
            progress_count = int(match.group(1))
    verification_path = audit_dir / "reproduction" / "phase3_independent_verification.json"
    verified = 0
    if verification_path.is_file():
        data = json.loads(verification_path.read_text(encoding="utf-8"))
        verified = len(data.get("findings") or [])
    batch_fingerprints = []
    for path in sorted((audit_dir / "batches").glob("*/*.json")):
        try:
            batch_fingerprints.append(f"{path.name}:{len(path.read_bytes())}")
        except OSError:
            continue
    return {
        "source": _display_path(audit_dir),
        "captured_at": now_iso(),
        "batches": batches,
        "batch_set_sha256": sha256_text("\n".join(batch_fingerprints)),
        "raw_findings_total": total,
        "raw_by_severity": dict(sorted(severity.items())),
        "raw_by_repo": dict(sorted(by_repo.items())),
        "progress_recorded": progress_count,
        "verified_confirmed": verified,
        "m0_reference_total": 1191,
        "count_delta_note": (
            f"M0 reported 1,191 raw findings; the batch set captured at import has "
            f"{total}; AUDIT_PROGRESS.md records {progress_count}. The audit "
            "directory was updated between M0 and M1, so the counts are not "
            "interchangeable. Imported debt is limited to the 11 independently "
            "verified findings."
        ),
        "counting_basis": (
            "raw_findings_total counts every finding object in batches/*/*.json; "
            "progress_recorded is the last value written in AUDIT_PROGRESS.md. "
            "The batch set hash makes the imported snapshot reproducible."
        ),
    }


def load_verified_findings(audit_dir: Path) -> list[dict[str, Any]]:
    path = audit_dir / "reproduction" / "phase3_independent_verification.json"
    if not path.is_file():
        raise EngineeringError(f"verified audit record is missing: {path}", exit_code=3)
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("findings") or [])


def audit_baseline_commits(audit_dir: Path) -> dict[str, str]:
    path = audit_dir / "AUDIT_COVERAGE.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    result: dict[str, str] = {}
    for repo, entry in (data.get("repositories") or {}).items():
        commit = entry.get("head_sha")
        if commit:
            result[str(repo)] = str(commit)
    return result


def _relative_locations(
    finding: dict[str, Any], workspace_root: Path, repo: str
) -> list[str]:
    result = []
    prefix = str(workspace_root.resolve())
    repo_prefix = repo + "/"
    for location in finding.get("exact_locations") or []:
        raw = str(location.get("file", ""))
        if raw.startswith(prefix + "/"):
            raw = raw[len(prefix) + 1 :]
        if raw.startswith(repo_prefix):
            raw = raw[len(repo_prefix) :]
        if raw:
            result.append(raw)
    return result


def _classify(
    *,
    target_root: Path | None,
    repro: dict[str, Any] | None,
    repro_attempted: bool,
) -> tuple[str, str]:
    if target_root is None:
        return "Needs Revalidation", "target baseline is unavailable"
    if not repro_attempted:
        return "Historical Confirmed", "no current isolated reproduction was run"
    if repro is None:
        return "Needs Revalidation", "no reproduction result exists for this finding"
    status = str(repro.get("status", "unknown"))
    reason = str(repro.get("reason") or f"reproduction status: {status}")
    if status == "passed":
        return "Currently Confirmed", reason
    if status == "fixed":
        return "Fixed", reason
    return "Needs Revalidation", f"{status}: {reason}"


def _import_audit_impl(
    config: EngineeringConfig,
    audit_dir: Path,
    target_roots: dict[str, Path],
    *,
    target_commits: dict[str, str] | None = None,
    registry_path: Path | None = None,
    repro_results: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[DebtItem]]:
    registry_path = registry_path or config.debt_registry
    registry = load_registry(registry_path)
    verified = load_verified_findings(audit_dir)
    baseline = audit_baseline_commits(audit_dir)
    stats = collect_audit_stats(audit_dir)
    registry["audit_stats"] = stats
    repro_attempted = repro_results is not None
    repro = repro_results or {}
    if repro_attempted:
        stats["repro_run"] = {
            "attempted": True,
            "results": {
                audit_id: {
                    "status": item.get("status"),
                    "reason": item.get("reason"),
                    "script_sha256": item.get("script_sha256"),
                    "image_id": item.get("image_id"),
                    "runner": item.get("runner"),
                    "runner_version": item.get("runner_version"),
                    "exit_code": item.get("exit_code"),
                    "duration_ms": item.get("duration_ms"),
                    "executed_script_sha256": item.get("executed_script_sha256"),
                    "verification_sha256": item.get("verification_sha256"),
                }
                for audit_id, item in sorted(repro.items())
            },
        }
    existing = {item.get("debt_key"): item for item in registry.get("items", [])}
    imported: list[DebtItem] = []
    for finding in verified:
        audit_id = str(finding.get("id", ""))
        repo = str(finding.get("repo", ""))
        target_root = target_roots.get(repo)
        target_commit = (target_commits or {}).get(repo)
        relative = _relative_locations(finding, config.workspace.root, repo)
        repro_item = repro.get(audit_id)
        outcome, reason = _classify(
            target_root=target_root,
            repro=repro_item,
            repro_attempted=repro_attempted,
        )
        original_locations = finding.get("exact_locations") or []
        locations = []
        for index, location in enumerate(original_locations):
            if index < len(relative):
                locations.append({"file": relative[index], "lines": location.get("lines")})
        audit_source_path = _display_path(audit_dir)
        fp = fingerprint(
            rule_id=f"AUDIT-{audit_id}",
            repo=repo,
            path=relative[0] if relative else None,
            symbol=audit_id,
            message=str(finding.get("title", "")),
            version="v1",
        )
        debt_key = f"audit:{audit_id}"
        status = "Confirmed" if outcome in {"Currently Confirmed", "Historical Confirmed"} else "Verification" if outcome == "Fixed" else "Discovered"
        priority = "P0" if finding.get("independent_severity") == "Critical" else "P1" if finding.get("independent_severity") == "High" else "P2"
        item = existing.get(debt_key)
        if item is None:
            item = DebtItem(
                debt_id=_next_id(registry),
                debt_key=debt_key,
                title=str(finding.get("title", audit_id)),
                repo=repo,
                status=status,
                severity=str(finding.get("independent_severity", "Medium")),
                confidence="high",
                priority=priority,
                revalidation_status=outcome,
                description=str(finding.get("title", "")),
                impact="Independent audit finding; see audit evidence and reproduction tests.",
                remediation="Review the finding in the owning repository; remediation requires separate authorization.",
                effort_size="M",
                effort_days=2.0,
                risk="Unknown until the owning repository reviews the fix.",
                owner=repo,
                first_seen=str(date.today()),
                last_confirmed=str(date.today()),
                fingerprints=[fp],
                locations=locations,
                evidence=[
                    {
                        "kind": "imported_audit",
                        "audit_id": audit_id,
                        "audit_dir": audit_source_path,
                        "audit_baseline_commit": baseline.get(repo),
                        "target_commit": target_commit,
                        "verification": "phase3_independent_verification.json",
                        "revalidation_reason": reason,
                        "repro_status": (repro_item or {}).get("status"),
                        "repro_script_sha256": (repro_item or {}).get("script_sha256"),
                        "repro_image_id": (repro_item or {}).get("image_id"),
                        "repro_runner_version": (repro_item or {}).get("runner_version"),
                        "repro_exit_code": (repro_item or {}).get("exit_code"),
                        "repro_duration_ms": (repro_item or {}).get("duration_ms"),
                        "repro_executed_script_sha256": (repro_item or {}).get("executed_script_sha256"),
                        "repro_container_name": (repro_item or {}).get("container_name"),
                        "repro_verification_sha256": (repro_item or {}).get("verification_sha256"),
                        "repro_target_commits": (repro_item or {}).get("target_commits"),
                        "repro_expected": (repro_item or {}).get("expected"),
                        "repro_actual": (repro_item or {}).get("actual"),
                        "repro_tests": (repro_item or {}).get("tests"),
                    }
                ],
                audit_source={
                    "id": audit_id,
                    "path": audit_source_path,
                    "baseline_commit": baseline.get(repo),
                    "target_commit": target_commit,
                    "verdict": finding.get("verdict"),
                },
                repro_tests=list(finding.get("repro_tests") or []),
            )
            registry["items"].append(item.to_dict())
            existing[debt_key] = registry["items"][-1]
        else:
            item["revalidation_status"] = outcome
            item["last_confirmed"] = str(date.today())
            item["severity"] = str(finding.get("independent_severity", item.get("severity")))
            item["priority"] = priority
            current_status = str(item.get("status", "Discovered"))
            if outcome == "Fixed" and current_status in {"Discovered", "Confirmed"}:
                item["status"] = "Verification"
            elif outcome == "Currently Confirmed" and current_status == "Discovered":
                item["status"] = "Confirmed"
            evidence = item.setdefault("evidence", [])
            evidence.append(
                {
                    "kind": "revalidation",
                    "at": now_iso(),
                    "outcome": outcome,
                    "reason": reason,
                    "target_commit": target_commit,
                    "repro_status": (repro_item or {}).get("status"),
                    "repro_script_sha256": (repro_item or {}).get("script_sha256"),
                    "repro_image_id": (repro_item or {}).get("image_id"),
                    "repro_runner_version": (repro_item or {}).get("runner_version"),
                    "repro_exit_code": (repro_item or {}).get("exit_code"),
                    "repro_duration_ms": (repro_item or {}).get("duration_ms"),
                    "repro_executed_script_sha256": (repro_item or {}).get("executed_script_sha256"),
                    "repro_container_name": (repro_item or {}).get("container_name"),
                    "repro_verification_sha256": (repro_item or {}).get("verification_sha256"),
                    "repro_expected": (repro_item or {}).get("expected"),
                    "repro_actual": (repro_item or {}).get("actual"),
                    "repro_tests": (repro_item or {}).get("tests"),
                }
            )
        imported.append(DebtItem.from_dict(existing[debt_key]))
    registry["audit_stats"]["imported_ids"] = sorted(
        item.audit_source.get("id", "") for item in imported if item.audit_source
    )
    save_registry(registry_path, registry)
    return registry, imported


def import_audit(
    config: EngineeringConfig,
    audit_dir: Path,
    target_roots: dict[str, Path],
    *,
    target_commits: dict[str, str] | None = None,
    registry_path: Path | None = None,
    repro_results: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[DebtItem]]:
    path = Path(registry_path).expanduser() if registry_path else config.debt_registry
    assert_registry_write_path(path, config.registry_write_root)
    with registry_lock(path):
        return _import_audit_impl(
            config,
            audit_dir,
            target_roots,
            target_commits=target_commits,
            registry_path=path,
            repro_results=repro_results,
        )


def summary(registry: dict[str, Any]) -> dict[str, Any]:
    current = items(registry)
    by_status: dict[str, int] = {}
    by_revalidation: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for item in current:
        by_status[item.status] = by_status.get(item.status, 0) + 1
        by_revalidation[item.revalidation_status] = (
            by_revalidation.get(item.revalidation_status, 0) + 1
        )
        by_severity[item.severity] = by_severity.get(item.severity, 0) + 1
    return {
        "total": len(current),
        "by_status": dict(sorted(by_status.items())),
        "by_revalidation": dict(sorted(by_revalidation.items())),
        "by_severity": dict(sorted(by_severity.items())),
        "imported_audit_items": sum(
            1 for item in current if item.audit_source.get("id")
        ),
    }
