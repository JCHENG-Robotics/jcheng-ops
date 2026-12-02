"""Ecosystem asset discovery, including development-worktree health.

Discovery is read-only. It never follows nested ``.worktrees`` copies as main
repositories and never deletes or modifies a worktree.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import EngineeringConfig
from .fingerprint import canonical_rule, fingerprint, finding_id
from .models import DiscoveryResult, Finding, RepoRecord, WorktreeRecord
from . import workspace
from .util import EngineeringError, iter_files, now_iso, safe_relpath, sha256_text

LANGUAGE_SUFFIXES = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
    ".sh": "shell",
    ".bash": "shell",
}
DOC_FILES = ("README.md", "README.zh-CN.md", "ROADMAP.md", "CHANGELOG.md", "ACCEPTANCE.md")
BUILD_FILES = {
    "pyproject.toml": "python",
    "setup.py": "python",
    "setup.cfg": "python",
    "package.xml": "ros2",
    "CMakeLists.txt": "colcon",
    "package.json": "npm",
    "Cargo.toml": "cargo",
}
ACCEPTANCE_VOCABULARY = {
    "pass",
    "partial",
    "inconclusive",
    "fail",
    "in progress",
    "complete",
    "verified",
    "partially verified",
    "unverified",
}


def _language_stats(root: Path, max_files: int) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in {".git", ".worktrees", "node_modules", "build", "install", "log", "__pycache__"}
        )
        for name in sorted(filenames):
            language = LANGUAGE_SUFFIXES.get(Path(name).suffix.lower())
            if not language:
                continue
            path = Path(dirpath) / name
            seen += 1
            if seen > max_files:
                break
            entry = counts.setdefault(language, {"files": 0, "lines": 0})
            entry["files"] += 1
            try:
                entry["lines"] += sum(
                    1 for _ in path.open("rb")
                )
            except OSError:
                continue
        if seen > max_files:
            break
    return counts


def _build_systems(root: Path) -> list[str]:
    found: set[str] = set()
    for name, system in BUILD_FILES.items():
        if (root / name).is_file():
            found.add(system)
    if (root / "ros2_ws").is_dir():
        found.add("colcon")
    return sorted(found)


def _read_version(root: Path) -> str | None:
    path = root / "VERSION"
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").strip() or None


def _read_manifest(root: Path) -> dict[str, Any]:
    path = root / "capability.yaml"
    result: dict[str, Any] = {
        "path": "capability.yaml" if path.is_file() else None,
        "status": "missing",
        "schema": None,
        "safety_class": None,
        "hardware_access": None,
        "runtime": None,
        "contract": {},
        "error": None,
    }
    if not path.is_file():
        return result
    try:
        import yaml
    except ImportError:
        result.update(status="unreadable", error="PyYAML is not installed")
        return result
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - report, do not crash
        result.update(status="invalid", error=str(exc))
        return result
    if not isinstance(data, dict):
        result.update(status="invalid", error="manifest is not a mapping")
        return result
    schema = data.get("schema_version")
    result["schema"] = schema
    result["status"] = "v1" if schema == 1 else "legacy"
    safety = data.get("safety") if isinstance(data.get("safety"), dict) else {}
    result["safety_class"] = safety.get("class")
    hardware = data.get("hardware_access")
    result["hardware_access"] = hardware.get("kind") if isinstance(hardware, dict) else hardware
    runtime = data.get("runtime")
    result["runtime"] = {
        "ros_domains": (runtime or {}).get("ros_domains", []),
        "publishes": (runtime or {}).get("publishes", []),
        "subscribes": (runtime or {}).get("subscribes", []),
    } if isinstance(runtime, dict) else None
    contract = data.get("contract") if isinstance(data.get("contract"), dict) else {}
    result["contract"] = {
        "interfaces_range": contract.get("interfaces"),
        "contract_hash": contract.get("contract_hash"),
        "system_api": contract.get("system_api"),
    }
    return result


def _read_docs(root: Path, version: str | None) -> dict[str, Any]:
    present = {name: (root / name).is_file() for name in DOC_FILES}
    acceptance_status = None
    acceptance_path = root / "ACCEPTANCE.md"
    if acceptance_path.is_file():
        text = acceptance_path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r">\s*Status:\s*\*\*([^*]+)\*\*", text)
        if match:
            acceptance_status = match.group(1).strip().split(" as of ")[0].strip()
    readme_version = None
    readme_path = root / "README.md"
    if readme_path.is_file():
        head = "\n".join(readme_path.read_text(encoding="utf-8", errors="replace").splitlines()[:25])
        match = re.search(r"v(\d+\.\d+\.\d+)", head)
        if match:
            readme_version = match.group(1)
    drift = bool(version and readme_version and not version.startswith(readme_version))
    return {
        "files": present,
        "acceptance_status": acceptance_status,
        "acceptance_vocabulary_ok": (
            acceptance_status is not None
            and any(
                acceptance_status.lower().startswith(term)
                for term in ACCEPTANCE_VOCABULARY
            )
        ),
        "readme_version": readme_version,
        "version_drift": drift,
        "four_doc_complete": all(present[name] for name in DOC_FILES[:1] + DOC_FILES[2:]),
    }


def _test_stats(root: Path, max_files: int) -> dict[str, Any]:
    files = iter_files(root, (".py", ".ts", ".tsx"))
    test_files = [
        path
        for path in files
        if "test" in path.name.lower()
        or "tests" in path.parts
        or "test" in path.parts
    ][:max_files]
    functions = 0
    framework_text = ""
    for index, path in enumerate(test_files):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        functions += len(re.findall(r"^\s*(?:async\s+)?def test_|^\s*(?:it|test)\(", text, re.M))
        if index < 20:
            framework_text += text.lower()
    return {
        "test_files": len(test_files),
        "test_functions": functions,
        "frameworks": sorted(
            name
            for name in ("pytest", "vitest", "playwright")
            if name in framework_text
        ),
        "coverage_config": any(
            "cov" in (root / name).read_text(encoding="utf-8", errors="replace").lower()
            for name in ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini")
            if (root / name).is_file()
        ),
    }


def _ci_stats(root: Path) -> dict[str, Any]:
    workflows = sorted((root / ".github" / "workflows").glob("*.yml"))
    merge_group = False
    schedule = False
    for path in workflows:
        text = path.read_text(encoding="utf-8", errors="replace")
        merge_group = merge_group or "merge_group" in text
        schedule = schedule or "\nschedule:" in "\n" + text or "cron:" in text
    return {
        "workflow_count": len(workflows),
        "merge_group": merge_group,
        "schedule": schedule,
    }


def _worktree_state(
    *,
    dirty: bool,
    merged: bool | None,
    last_activity: str | None,
    path: Path,
    main_path: Path,
    active_days: int,
    residual_days: int,
    protected: bool,
) -> tuple[str, str, dict[str, Any]]:
    age_days = _age_days(last_activity) if last_activity else None
    basis = {
        "age_days": age_days,
        "dirty": dirty,
        "merged_into_target": merged,
        "last_activity": last_activity,
        "data_complete": age_days is not None,
        "protected": protected,
    }
    if protected:
        return "protected", "retain (frozen/protected lifecycle)", basis
    if last_activity is None or age_days is None:
        return "unknown", "inspect (missing activity data)", basis
    if dirty or age_days <= active_days:
        return "active", "keep (active)", basis
    if merged and age_days > residual_days and path.resolve() != main_path.resolve():
        return "suspected_abandoned", "review for removal (merged, clean, inactive)", basis
    return "inactive", "retain (inactive; no deletion implied)", basis


def _age_days(timestamp: str) -> float | None:
    try:
        value = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - value).total_seconds() / 86400.0


def _merged_into(repo: Path, head: str | None, target_ref: str) -> bool | None:
    if not head or not workspace.resolve_ref(repo, target_ref):
        return None
    return workspace.git_ok(repo, "merge-base", "--is-ancestor", head, target_ref, timeout=15)


def discover(
    config: EngineeringConfig,
    *,
    include_private: bool = False,
) -> DiscoveryResult:
    root = config.workspace.root.resolve()
    if not root.is_dir():
        raise EngineeringError(f"workspace root does not exist: {root}", exit_code=2)

    excluded: list[dict[str, str]] = []
    repo_records: list[RepoRecord] = []
    findings: list[Finding] = []
    candidates: list[Path] = []

    for entry in sorted(root.iterdir(), key=lambda path: path.name):
        if not entry.is_dir():
            continue
        if not (entry / ".git").exists():
            continue
        if entry.name in config.workspace.exclude_repos:
            reason = "private copy" if "labpick" in entry.name else "duplicate/worktree checkout"
            excluded.append({"id": entry.name, "path": str(entry), "reason": reason})
            continue
        top = workspace.top_level(entry)
        if top is None or top != entry.resolve():
            excluded.append(
                {"id": entry.name, "path": str(entry), "reason": "linked worktree, not a main checkout"}
            )
            continue
        candidates.append(entry)

    main_paths = {path.name: path.resolve() for path in candidates}
    for path in candidates:
        repo_id = path.name
        info = workspace.metadata(path)
        entry = config.registry_entry(repo_id)
        version = _read_version(path)
        manifest = _read_manifest(path)
        docs = _read_docs(path, version)
        languages = _language_stats(path, config.budget.max_files_per_repo)
        tests = _test_stats(path, config.budget.max_files_per_repo)
        ci = _ci_stats(path)
        remote = workspace.remote_url(path)
        worktrees = _collect_worktrees(
            repo_id,
            path,
            config,
            first_activity=info.get("last_activity"),
            main_paths=main_paths,
        )
        record = RepoRecord(
            id=repo_id,
            path=safe_relpath(path, root),
            layer=entry.layer,
            lifecycle=entry.lifecycle,
            roles=entry.roles,
            version=version,
            local_branch=info.get("branch"),
            local_head=info.get("head"),
            upstream=info.get("upstream"),
            ahead=info.get("ahead"),
            behind=info.get("behind"),
            dirty=bool(info.get("dirty")),
            untracked=int(info.get("untracked", 0)),
            detached=bool(info.get("detached")),
            last_activity=info.get("last_activity"),
            remote_url=remote,
            worktree_of=info.get("worktree_of"),
            duplicate_of=None,
            languages=languages,
            build_systems=_build_systems(path),
            manifest=manifest,
            contracts={
                "interfaces_range": (manifest.get("contract") or {}).get("interfaces_range"),
                "contract_hash": (manifest.get("contract") or {}).get("contract_hash"),
                "system_api": (manifest.get("contract") or {}).get("system_api"),
            },
            docs=docs,
            tests=tests,
            ci=ci,
            worktrees=worktrees,
        )
        repo_records.append(record)

        if entry.layer == "unknown":
            findings.append(
                _finding(
                    repo_id=repo_id,
                    commit=record.local_head,
                    rule_id="DISC-001",
                    category="architecture",
                    severity="Medium",
                    confidence="high",
                    file=None,
                    line=None,
                    symbol=repo_id,
                    message=f"repository {repo_id} has no governance registry entry",
                    remediation="Register layer, lifecycle and roles in configs/engineering.yaml.",
                )
            )
        if docs.get("version_drift"):
            findings.append(
                _finding(
                    repo_id=repo_id,
                    commit=record.local_head,
                    rule_id="DOC-VERSION-DRIFT",
                    category="docs",
                    severity="Low",
                    confidence="medium",
                    file="README.md",
                    line=None,
                    symbol=version,
                    message=f"README states v{docs['readme_version']} but VERSION is {version}",
                    remediation="Update the README status block to the released VERSION.",
                )
            )
        for worktree in worktrees:
            if worktree.state == "suspected_abandoned":
                findings.append(
                    _finding(
                        repo_id=repo_id,
                        commit=worktree.head,
                        rule_id="WORKTREE-ABANDONED",
                        category="quality",
                        severity="Info",
                        confidence="medium",
                        file=worktree.path,
                        line=None,
                        symbol=worktree.branch,
                        message=(
                            f"worktree {worktree.path} is clean and its branch appears merged; "
                            "it is a removal candidate for human review"
                        ),
                        remediation="Review the worktree with its owner; do not delete automatically.",
                    )
                )
        outside = [worktree for worktree in worktrees if worktree.policy_note]
        if outside:
            findings.append(
                _finding(
                    repo_id=repo_id,
                    commit=record.local_head,
                    rule_id="WORKTREE-OUTSIDE-ROOT",
                    category="quality",
                    severity="Medium",
                    confidence="high",
                    file=record.path,
                    line=None,
                    symbol=repo_id,
                    message=(
                        f"{len(outside)} worktree(s) are outside the approved "
                        "<workspace>/.worktrees root"
                    ),
                    remediation=(
                        "Review and relocate the worktrees with their owners; "
                        "do not delete branches or uncommitted work automatically."
                    ),
                )
            )

    _mark_duplicates(repo_records)
    summary = _worktree_summary(repo_records, root)
    return DiscoveryResult(
        root=str(root),
        created_at=now_iso(),
        repos=repo_records,
        excluded=excluded,
        findings=findings,
        worktree_summary=summary,
    )


def _collect_worktrees(
    repo_id: str,
    main_path: Path,
    config: EngineeringConfig,
    *,
    first_activity: str | None,
    main_paths: dict[str, Path],
) -> list[WorktreeRecord]:
    records: list[WorktreeRecord] = []
    entries = workspace.list_worktrees(main_path)
    for entry in entries:
        data = workspace.worktree_metadata(repo_id, entry)
        path = Path(data.get("path", "")).expanduser()
        if path.resolve() == main_path.resolve():
            continue
        branch = data.get("branch")
        head = data.get("head")
        merged = _merged_into(main_path, head, config.target.ref)
        state, recommendation, basis = _worktree_state(
            dirty=bool(data.get("dirty")),
            merged=merged,
            last_activity=data.get("last_activity") or first_activity,
            path=path,
            main_path=main_path,
            active_days=config.workspace.active_days,
            residual_days=config.workspace.residual_days,
            protected=config.registry_entry(repo_id).lifecycle == "frozen",
        )
        approved_root = config.workspace.root / ".worktrees"
        policy_note = None
        try:
            path.resolve().relative_to(approved_root.resolve())
        except ValueError:
            policy_note = "outside the approved <workspace>/.worktrees root"
            if str(path).startswith("/tmp/"):
                policy_note = "/tmp is outside the approved <workspace>/.worktrees root"
            recommendation = "review and relocate (worktree is outside the approved root)"
        records.append(
            WorktreeRecord(
                repo=repo_id,
                path=str(path),
                branch=branch,
                head=head,
                upstream=data.get("upstream"),
                ahead=data.get("ahead"),
                behind=data.get("behind"),
                dirty=bool(data.get("dirty")),
                detached=bool(data.get("detached")),
                uncommitted=int(data.get("uncommitted", 0)),
                last_activity=data.get("last_activity") or first_activity,
                duplicate_of=None,
                merged_into_target=merged,
                state=state,
                recommendation=recommendation,
                policy_note=policy_note,
                basis=basis,
            )
        )
    return records


def _mark_duplicates(repos: list[RepoRecord]) -> None:
    seen: dict[tuple[str, str | None, str | None], str] = {}
    for repo in repos:
        key = (repo.remote_url or repo.id, repo.local_branch, repo.local_head)
        if key in seen:
            repo.duplicate_of = seen[key]
        else:
            seen[key] = f"{repo.id}:{repo.path}"
        for worktree in repo.worktrees:
            key = (repo.remote_url or repo.id, worktree.branch, worktree.head)
            path_key = f"{repo.id}:{worktree.path}"
            if key in seen:
                worktree.duplicate_of = seen[key]
            else:
                seen[key] = path_key


def _worktree_summary(repos: list[RepoRecord], root: Path) -> dict[str, Any]:
    worktrees = [worktree for repo in repos for worktree in repo.worktrees]
    states: dict[str, int] = {}
    for worktree in worktrees:
        states[worktree.state] = states.get(worktree.state, 0) + 1
    root_worktrees = root / ".worktrees"
    root_entries = (
        sum(1 for path in root_worktrees.iterdir() if path.is_dir())
        if root_worktrees.is_dir()
        else 0
    )
    return {
        "main_checkouts": len(repos),
        "linked_worktrees": len(worktrees),
        "root_worktrees_dir_entries": root_entries,
        "nested_worktrees": sum(1 for worktree in worktrees if "/.worktrees/" in worktree.path),
        "total": len(worktrees),
        "dirty": sum(1 for worktree in worktrees if worktree.dirty),
        "detached": sum(1 for worktree in worktrees if worktree.detached),
        "duplicates": sum(1 for worktree in worktrees if worktree.duplicate_of),
        "outside_approved_root": sum(1 for worktree in worktrees if worktree.policy_note),
        "tmp_paths": sum(1 for worktree in worktrees if str(worktree.path).startswith("/tmp/")),
        "states": states,
        "recommendations": sorted(
            {worktree.recommendation for worktree in worktrees}
        ),
    }


def _finding(
    *,
    repo_id: str,
    commit: str | None,
    rule_id: str,
    category: str,
    severity: str,
    confidence: str,
    file: str | None,
    line: int | None,
    symbol: str | None,
    message: str,
    remediation: str,
) -> Finding:
    fp = fingerprint(
        rule_id=rule_id,
        repo=repo_id,
        path=file,
        symbol=symbol,
        message=message,
    )
    return Finding(
        finding_id=finding_id(fp),
        fingerprint=fp,
        scan_id="discovery",
        repo=repo_id,
        repo_commit=commit,
        rule_id=rule_id,
        canonical_rule=canonical_rule(rule_id),
        analyzer="discovery",
        analyzer_version=None,
        category=category,
        severity=severity,
        confidence=confidence,
        file=file,
        line=line,
        end_line=line,
        symbol=symbol,
        message=message,
        remediation=remediation,
        evidence_sha256=sha256_text(f"{repo_id}:{file}:{message}"),
        triage_status="candidate",
    )
