"""Audit Manifest creation and read-only scan orchestration."""

from __future__ import annotations

import json
import platform
import re
from pathlib import Path
from typing import Any

from . import workspace
from .analyzers.base import AnalyzerResult
from .analyzers.cpp_cppcheck import CppCppcheckAnalyzer
from .analyzers.docs import DocsAnalyzer
from .analyzers.python_flake8 import PythonFlake8Analyzer
from .analyzers.shell_bash import ShellBashAnalyzer
from .analyzers.typescript_tsc import TypeScriptTscAnalyzer
from .config import EngineeringConfig, config_fingerprint
from .discovery import discover
from .fingerprint import apply_instance_keys
from . import RULES_VERSION
from .run_dir import assert_owned_run_dir
from .models import (
    AnalyzerReport,
    AuditManifest,
    DiscoveryResult,
    Finding,
    RepoScan,
    ScanResult,
    TargetRecord,
)
from .util import EngineeringError, now_iso, sha256_file, sha256_text, write_json


def _select_repos(
    config: EngineeringConfig,
    discovery: DiscoveryResult,
    explicit: list[str] | None,
    *,
    all_repos: bool = False,
) -> list[str]:
    available = {repo.id for repo in discovery.repos}
    if all_repos:
        return [repo.id for repo in discovery.repos]
    wanted = explicit or list(config.pilot_repos)
    selected = [repo for repo in wanted if repo in available]
    if explicit:
        missing = [repo for repo in explicit if repo not in available]
        if missing:
            raise EngineeringError(
                f"requested repositories are not in the workspace: {', '.join(missing)}",
                exit_code=2,
            )
    return selected


def _cached_target(
    config: EngineeringConfig,
    repo_id: str,
    repo_path: Path,
    local: dict[str, Any],
) -> TargetRecord:
    commit = workspace.resolve_ref(repo_path, config.target.ref)
    fetched_at, age_hours = workspace.ref_freshness(repo_path)
    fresh = age_hours is not None and age_hours <= config.target.stale_after_hours
    return TargetRecord(
        repo=repo_id,
        mode="cached-default",
        ref=config.target.ref,
        commit=commit,
        branch=config.target.ref.removeprefix("origin/"),
        dirty=bool(local.get("dirty")),
        available=bool(commit),
        source="cached-ref",
        fetched_at=fetched_at,
        freshness="fresh" if fresh else "stale" if age_hours is not None else "unknown",
        local_head=local.get("head"),
        local_branch=local.get("branch"),
        upstream=local.get("upstream"),
        ahead=local.get("ahead"),
        behind=local.get("behind"),
    )


def _remote_target(
    config: EngineeringConfig,
    repo_id: str,
    repo_path: Path,
    local: dict[str, Any],
    token: str | None,
) -> TargetRecord:
    slug = workspace.github_slug(workspace.remote_url(repo_path))
    if not slug or not token:
        fallback = _cached_target(config, repo_id, repo_path, local)
        fallback.degraded = True
        fallback.reason = "GitHub API/token unavailable; fell back to cached origin ref"
        return fallback
    try:
        branch, commit = workspace.github_default_branch_sha(slug[0], slug[1], token)
    except EngineeringError as exc:
        fallback = _cached_target(config, repo_id, repo_path, local)
        fallback.degraded = True
        fallback.reason = str(exc)
        return fallback
    return TargetRecord(
        repo=repo_id,
        mode="remote-default",
        ref=f"origin/{branch}",
        commit=commit,
        branch=branch,
        dirty=False,
        available=True,
        source="github-api",
        fetched_at=now_iso(),
        freshness="fresh",
        local_head=local.get("head"),
        local_branch=local.get("branch"),
        upstream=local.get("upstream"),
        ahead=local.get("ahead"),
        behind=local.get("behind"),
    )


def _locked_targets(
    config: EngineeringConfig,
    discovery: DiscoveryResult,
    selected: list[str],
) -> dict[str, TargetRecord]:
    lock_path = config.workspace.root / "jcheng-system" / "locks" / "ecosystem.lock.yaml"
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - environment guard
        raise EngineeringError("PyYAML is required for locked-baseline", exit_code=2) from exc
    if not lock_path.is_file():
        raise EngineeringError(f"ecosystem lock is missing: {lock_path}", exit_code=3)
    lock = yaml.safe_load(lock_path.read_text(encoding="utf-8")) or {}
    repos = lock.get("repos") or {}
    modules = lock.get("modules") or {}
    created = str(lock.get("created_at") or "")
    result: dict[str, TargetRecord] = {}
    by_id = {repo.id: repo for repo in discovery.repos}
    for repo_id in selected:
        entry = repos.get(repo_id) or modules.get(repo_id)
        if not isinstance(entry, dict) or not entry.get("commit"):
            result[repo_id] = TargetRecord(
                repo=repo_id,
                mode="locked-baseline",
                ref=str(lock.get("release", "")),
                commit=None,
                branch=None,
                dirty=False,
                available=False,
                source="ecosystem-lock",
                fetched_at=created or None,
                freshness="locked",
                reason="repository is not part of the locked runtime combination",
            )
            continue
        local = {}
        if repo_id in by_id:
            path = config.workspace.root / by_id[repo_id].path
            local = workspace.metadata(path)
        result[repo_id] = TargetRecord(
            repo=repo_id,
            mode="locked-baseline",
            ref=str(lock.get("release", "")),
            commit=str(entry["commit"]),
            branch=None,
            dirty=False,
            available=True,
            source="ecosystem-lock",
            fetched_at=created or None,
            freshness="locked",
            local_head=local.get("head"),
            local_branch=local.get("branch"),
            upstream=local.get("upstream"),
            ahead=local.get("ahead"),
            behind=local.get("behind"),
        )
    return result


def create_manifest(
    config: EngineeringConfig,
    *,
    mode: str | None = None,
    repos: list[str] | None = None,
    online: bool = False,
    all_repos: bool = False,
) -> tuple[AuditManifest, DiscoveryResult]:
    """Freeze all target commits for one audit."""
    discovery = discover(config)
    selected = _select_repos(config, discovery, repos, all_repos=all_repos)
    by_id = {repo.id: repo for repo in discovery.repos}
    chosen_mode = mode or config.target.mode
    token = workspace.load_github_token() if online and chosen_mode == "remote-default" else None
    targets: dict[str, TargetRecord] = {}

    if chosen_mode == "locked-baseline":
        targets = _locked_targets(config, discovery, selected)
    else:
        for repo_id in selected:
            repo = by_id[repo_id]
            path = config.workspace.root / repo.path
            local = workspace.metadata(path)
            if chosen_mode == "worktree":
                targets[repo_id] = TargetRecord(
                    repo=repo_id,
                    mode="worktree",
                    ref=local.get("branch") or "worktree",
                    commit=local.get("head"),
                    branch=local.get("branch"),
                    dirty=bool(local.get("dirty")),
                    available=bool(local.get("head")),
                    source="worktree",
                    fetched_at=now_iso(),
                    freshness="worktree",
                    local_head=local.get("head"),
                    local_branch=local.get("branch"),
                    upstream=local.get("upstream"),
                    ahead=local.get("ahead"),
                    behind=local.get("behind"),
                )
            elif chosen_mode == "cached-default":
                targets[repo_id] = _cached_target(config, repo_id, path, local)
            elif chosen_mode == "remote-default":
                targets[repo_id] = _remote_target(config, repo_id, path, local, token)
            else:
                raise EngineeringError(f"unsupported target mode {chosen_mode!r}", exit_code=2)

    ordered = [targets[repo_id] for repo_id in selected]
    stable_targets = [
        {
            "repo": target.repo,
            "mode": target.mode,
            "ref": target.ref,
            "commit": target.commit,
            "dirty": target.dirty,
            "available": target.available,
            "source": target.source,
        }
        for target in ordered
    ]
    payload = json.dumps(stable_targets, sort_keys=True)
    manifest = AuditManifest(
        manifest_id=sha256_text(payload)[:32],
        created_at=now_iso(),
        mode=chosen_mode,
        ref=config.target.ref,
        root=str(config.workspace.root),
        targets=ordered,
        degraded=any(target.degraded or not target.available for target in ordered),
        notes=[
            "Target commit SHAs are frozen before any analyzer runs.",
            "A degraded target is explicitly marked; it is never reported as fresh remote state.",
        ],
    )
    return manifest, discovery


def write_manifest(manifest: AuditManifest, out_dir: Path) -> Path:
    path = out_dir / "audit-manifest.json"
    write_json(path, manifest.to_dict())
    return path


def prepare_targets(
    config: EngineeringConfig,
    manifest: AuditManifest,
    out_dir: Path,
    *,
    online: bool,
) -> tuple[dict[str, Path], dict[str, str]]:
    """Materialise frozen targets under the Ops output directory."""
    assert_owned_run_dir(out_dir, config.reports_dir)
    snapshot_root = out_dir / "targets"
    if snapshot_root.exists():
        snapshot_root = out_dir / "targets-reused"
        suffix = 1
        while snapshot_root.exists():
            snapshot_root = out_dir / f"targets-reused-{suffix}"
            suffix += 1
    snapshot_root.mkdir(parents=True, exist_ok=False)
    roots: dict[str, Path] = {}
    errors: dict[str, str] = {}
    token = workspace.load_github_token() if online else None

    for target in manifest.targets:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", target.repo) or target.repo in {".", ".."}:
            errors[target.repo] = "unsafe repository name in the audit manifest"
            continue
        if not target.available or not target.commit:
            errors[target.repo] = target.reason or "target commit is unavailable"
            continue
        if target.mode == "worktree":
            roots[target.repo] = config.workspace.root / target.repo
            continue
        repo_path = config.workspace.root / target.repo
        dest = snapshot_root / target.repo
        try:
            workspace.archive_to(repo_path, target.commit, dest)
            roots[target.repo] = dest
            continue
        except EngineeringError as archive_error:
            slug = workspace.github_slug(workspace.remote_url(repo_path))
            if online and token and slug:
                try:
                    workspace.download_github_tarball(
                        slug[0], slug[1], target.commit, dest, token
                    )
                    roots[target.repo] = dest
                    continue
                except EngineeringError as download_error:
                    errors[target.repo] = f"{archive_error}; {download_error}"
                    continue
            errors[target.repo] = str(archive_error)
    return roots, errors


def _analyzer_list(config: EngineeringConfig) -> list[Any]:
    analyzers: list[Any] = []
    if config.analyzers.python.enabled:
        analyzers.append(PythonFlake8Analyzer())
    if config.analyzers.cpp.enabled:
        analyzers.append(CppCppcheckAnalyzer())
    if config.analyzers.typescript.enabled:
        analyzers.append(TypeScriptTscAnalyzer())
    if config.analyzers.shell.enabled:
        analyzers.append(ShellBashAnalyzer())
    if config.analyzers.docs_enabled:
        analyzers.append(DocsAnalyzer())
    return analyzers


def _repo_status(results: list[AnalyzerResult]) -> str:
    statuses = [result.status for result in results]
    if not statuses:
        return "failed"
    if all(status in {"not_applicable", "complete"} for status in statuses):
        return "complete"
    if all(status in {"failed", "unavailable"} for status in statuses):
        return "failed"
    return "partial"


def _repo_coverage(results: list[AnalyzerResult]) -> dict[str, Any]:
    """Per-analyzer coverage; never collapse different languages with max()."""
    keys = (
        "files_seen",
        "files_applicable",
        "files_executed",
        "files_succeeded",
        "files_failed",
        "files_excluded",
    )
    totals: dict[str, Any] = {
        key: sum(int(result.coverage.get(key, 0)) for result in results)
        for key in keys
    }
    totals["by_analyzer"] = {
        result.analyzer: dict(result.coverage) for result in results
    }
    applicable = totals["files_applicable"]
    totals["ratio"] = (
        round(totals["files_succeeded"] / applicable, 4) if applicable else None
    )
    totals["note"] = (
        "Per-analyzer sums; a repository is not represented by a single-language ratio."
    )
    return totals


def _not_rescanned_scan(target: Any, reason: str) -> tuple[RepoScan, list[Finding]]:
    return (
        RepoScan(
            repo=target.repo,
            commit=target.commit,
            status="partial",
            target_source=target.source,
            analyzers=[],
            coverage={"not_rescanned": True, "reason": reason},
            errors=[reason],
        ),
        [],
    )


def _inheritance_error(
    target: Any,
    previous_scan: ScanResult | None,
    context: dict[str, Any],
    tool_versions: dict[str, str],
) -> str | None:
    if previous_scan is None:
        return "no previous scan was supplied for an unchanged repository"
    previous_repo = next(
        (repo for repo in previous_scan.repos if repo.repo == target.repo), None
    )
    if previous_repo is None:
        return "the previous scan has no record for this repository"
    if previous_repo.commit != target.commit:
        return "the previous scan target commit differs from the current target"
    if previous_scan.mode != target.mode:
        return "the previous scan target mode differs from the current target"
    if previous_scan.manifest_degraded:
        return "the previous scan target manifest is degraded"
    previous_target = next(
        (item for item in previous_scan.targets if item.get("repo") == target.repo),
        None,
    )
    if (
        previous_target is None
        or not previous_target.get("available", False)
        or previous_target.get("degraded")
        or previous_target.get("freshness") not in {"fresh", "worktree", "locked"}
    ):
        return "the previous scan target is unavailable, degraded or stale"
    if previous_scan.status != "complete":
        return "the previous scan was not complete"
    if previous_scan.changed_only:
        return "the previous scan was itself changed-only"
    if previous_scan.config_hash != context["config_hash"]:
        return "the previous scan configuration hash differs"
    if previous_scan.policy_hash != context["policy_hash"]:
        return "the previous scan policy hash differs"
    if previous_scan.rules_version != context["rules_version"]:
        return "the previous scan rule version differs"
    if previous_scan.fingerprint_version != "v2":
        return "the previous scan fingerprint version is not v2"
    if previous_scan.tool_versions != tool_versions:
        return "the previous scan tool versions differ"
    analyzer_status = {item.analyzer: item.status for item in previous_repo.analyzers}
    if previous_repo.status != "complete" or not analyzer_status:
        return "the previous scan coverage is incomplete"
    if any(
        status not in {"complete", "not_applicable"}
        for status in analyzer_status.values()
    ):
        return "the previous scan has an incomplete analyzer"
    return None


def _inherited_scan(
    target: Any,
    previous_scan: ScanResult | None,
    context: dict[str, Any],
    tool_versions: dict[str, str],
) -> tuple[RepoScan, list[Finding]]:
    error = _inheritance_error(target, previous_scan, context, tool_versions)
    if error:
        return _not_rescanned_scan(target, error)
    assert previous_scan is not None
    previous_repo = next(repo for repo in previous_scan.repos if repo.repo == target.repo)
    inherited = [
        Finding.from_dict(finding.to_dict())
        for finding in previous_scan.findings
        if finding.repo == target.repo
    ]
    for finding in inherited:
        finding.observation = "inherited"
        finding.baseline_state = "existing"
    return (
        RepoScan(
            repo=target.repo,
            commit=target.commit,
            status="complete",
            target_source=target.source,
            analyzers=previous_repo.analyzers,
            coverage={
                **previous_repo.coverage,
                "inherited": True,
                "source_scan_id": previous_scan.scan_id,
                "not_rescanned": True,
            },
            errors=[
                "repository was not rescanned; findings inherited from a compatible baseline scan"
            ],
        ),
        inherited,
    )


def _scan_context(config: EngineeringConfig, manifest: AuditManifest) -> dict[str, Any]:
    analyzer_config = {
        "python": {
            "enabled": config.analyzers.python.enabled,
            "select": config.analyzers.python.select,
            "max_complexity": config.analyzers.python.max_complexity,
        },
        "cpp": config.analyzers.cpp.enabled,
        "typescript": config.analyzers.typescript.enabled,
        "shell": config.analyzers.shell.enabled,
        "docs": config.analyzers.docs_enabled,
    }
    config_hash = config_fingerprint(config)
    fingerprint_version = "v2"
    policy_hash = sha256_text(
        json.dumps(
            {
                "config_hash": config_hash,
                "analyzer_config": analyzer_config,
                "rules_version": RULES_VERSION,
                "fingerprint_version": fingerprint_version,
            },
            sort_keys=True,
        )
    )
    waiver_path = config.workspace.root / ".github" / "boundary-waivers.yaml"
    return {
        "config_hash": config_hash,
        "analyzer_config": analyzer_config,
        "rules_version": RULES_VERSION,
        "policy_hash": policy_hash,
        "fingerprint_version": fingerprint_version,
        "waiver_source": str(waiver_path) if waiver_path.is_file() else None,
        "waiver_sha256": sha256_file(waiver_path) if waiver_path.is_file() else None,
        "manifest_degraded": manifest.degraded,
    }


def _probe_versions(analyses: list[Any]) -> dict[str, str]:
    versions = {"python": platform.python_version()}
    for analyzer in analyses:
        try:
            available, version, _ = analyzer.probe()
        except Exception:  # noqa: BLE001 - tool probing is best effort
            continue
        if available and version:
            versions[getattr(analyzer, "id", "unknown")] = version
    return versions


def run_audit(
    config: EngineeringConfig,
    manifest: AuditManifest,
    out_dir: Path,
    *,
    online: bool = False,
    changed_since: str | None = None,
    previous_scan: ScanResult | None = None,
) -> ScanResult:
    assert_owned_run_dir(out_dir, config.reports_dir)
    roots, preparation_errors = prepare_targets(
        config, manifest, out_dir, online=online
    )
    analyses = _analyzer_list(config)
    context = _scan_context(config, manifest)
    repo_scans: list[RepoScan] = []
    all_findings: list[Finding] = []
    tool_versions = _probe_versions(analyses)
    errors: list[str] = []
    scan_id = ""

    for target in manifest.targets:
        repo_root = roots.get(target.repo)
        if repo_root is None:
            reason = preparation_errors.get(target.repo, "target is unavailable")
            errors.append(f"{target.repo}: {reason}")
            repo_scans.append(
                RepoScan(
                    repo=target.repo,
                    commit=target.commit,
                    status="failed",
                    target_source=target.source,
                    analyzers=[],
                    coverage={
                        "files_seen": 0,
                        "files_applicable": 0,
                        "files_executed": 0,
                        "files_succeeded": 0,
                        "files_failed": 0,
                        "files_excluded": 0,
                        "ratio": None,
                    },
                    errors=[reason],
                )
            )
            continue
        if changed_since:
            baseline = workspace.resolve_ref(config.workspace.root / target.repo, changed_since)
            if baseline and target.commit and baseline == target.commit:
                inherited_scan, inherited = _inherited_scan(
                    target, previous_scan, context, tool_versions
                )
                all_findings.extend(inherited)
                repo_scans.append(inherited_scan)
                continue
        worktree_before = (
            workspace.tree_hash(repo_root) if target.mode == "worktree" else None
        )
        results: list[AnalyzerResult] = []
        for analyzer in analyses:
            try:
                result = analyzer.run(
                    repo_id=target.repo,
                    repo_root=repo_root,
                    commit=target.commit,
                    scan_id=scan_id or "pending",
                    config=config,
                )
            except Exception as exc:  # noqa: BLE001 - one analyzer must not abort the scan
                result = AnalyzerResult(
                    analyzer=getattr(analyzer, "id", "unknown"),
                    version=None,
                    status="failed",
                    findings=[],
                    coverage={},
                    error=f"analyzer crashed: {exc}",
                )
            results.append(result)
            if result.version:
                tool_versions[result.analyzer] = result.version
        repo_findings = [finding for result in results for finding in result.findings]
        apply_instance_keys(repo_findings, repo_root)
        all_findings.extend(repo_findings)
        status = _repo_status(results)
        repo_errors = [result.error for result in results if result.error]
        if target.mode == "worktree":
            worktree_after = workspace.tree_hash(repo_root)
            if worktree_before != worktree_after:
                status = "partial"
                repo_errors.append("worktree changed during the scan; the target is not frozen")
        repo_scans.append(
            RepoScan(
                repo=target.repo,
                commit=target.commit,
                status=status,
                target_source=target.source,
                analyzers=[
                    AnalyzerReport(
                        analyzer=result.analyzer,
                        version=result.version,
                        status=result.status,
                        findings=len(result.findings),
                        duration_ms=result.duration_ms,
                        coverage=result.coverage,
                        error=result.error,
                    )
                    for result in results
                ],
                coverage=_repo_coverage(results),
                errors=repo_errors,
            )
        )

    if not scan_id:
        scan_payload = {
            "manifest_id": manifest.manifest_id,
            "mode": manifest.mode,
            "targets": [
                {
                    "repo": target.repo,
                    "commit": target.commit,
                    "mode": target.mode,
                    "source": target.source,
                }
                for target in manifest.targets
            ],
            "tool_versions": tool_versions,
            "changed_only": bool(changed_since),
            "baseline_scan_id": previous_scan.scan_id if previous_scan else None,
            "config_hash": context["config_hash"],
            "policy_hash": context["policy_hash"],
            "rules_version": context["rules_version"],
        }
        scan_id = sha256_text(json.dumps(scan_payload, sort_keys=True))[:32]
    for finding in all_findings:
        finding.scan_id = scan_id
    statuses = [repo.status for repo in repo_scans]
    overall = (
        "complete"
        if statuses and all(status == "complete" for status in statuses)
        else "failed"
        if statuses and all(status == "failed" for status in statuses)
        else "partial"
    )
    scan = ScanResult(
        scan_id=scan_id,
        manifest_id=manifest.manifest_id,
        created_at=now_iso(),
        mode=manifest.mode,
        target_ref=manifest.ref,
        repos=repo_scans,
        findings=all_findings,
        status=overall,
        tool_versions=tool_versions,
        errors=errors,
        changed_only=bool(changed_since),
        baseline_scan_id=previous_scan.scan_id if previous_scan else None,
        targets=[
            {
                "repo": target.repo,
                "mode": target.mode,
                "source": target.source,
                "commit": target.commit,
                "freshness": target.freshness,
                "degraded": target.degraded,
                "available": target.available,
            }
            for target in manifest.targets
        ],
        **context,
    )
    write_json(out_dir / "scan.json", scan.to_dict())
    (out_dir / "findings.jsonl").write_text(
        "\n".join(
            json.dumps(finding.to_dict(), ensure_ascii=False, sort_keys=True)
            for finding in scan.findings
        )
        + ("\n" if scan.findings else ""),
        encoding="utf-8",
    )
    return scan


def read_scan(path: Path) -> ScanResult:
    return ScanResult.from_dict(json.loads(path.read_text(encoding="utf-8")))
