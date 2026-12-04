"""M3.1 — conservative cleanup candidates (dry-run only).

Candidates are reported with an impact analysis and a dynamic-reference check.
Frozen repositories and research evidence are excluded.  Nothing is deleted or
modified; ``--execute`` is refused.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .config import EngineeringConfig
from .util import EngineeringError, sha256_text

SCHEMA = "cleanup-report.v1"
_SOURCE_SUFFIXES = {".py", ".cpp", ".hpp", ".h", ".cc", ".ts", ".tsx", ".js", ".jsx"}
_TEXT_SUFFIXES = _SOURCE_SUFFIXES | {".md", ".yaml", ".yml", ".json", ".xml", ".txt", ".toml", ".cfg", ".ini"}
_SKIP_DIRS = {
    ".git", ".worktrees", "build", "install", "log", "node_modules", "__pycache__",
    ".pytest_cache", ".venv", "venv", "evidence", "datasets", "models", "vendor",
}
_MAX_FILE = 512 * 1024
_MARKERS = ("DEPRECATED", "LEGACY", "TODO(remove)", "FIXME(remove)", "TODO: remove", "FIXME: remove")
_DEBUG = ("pdb.set_trace(", "breakpoint(", "console.log(")
_LINK = re.compile(r"\[[^\]]*\]\((?!https?://|mailto:|#)([^)\s]+)\)")


def _walk(root: Path, suffixes: set[str] | None = None):
    import os

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in _SKIP_DIRS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if suffixes is not None and path.suffix.lower() not in suffixes:
                continue
            try:
                if path.stat().st_size > _MAX_FILE:
                    continue
            except OSError:
                continue
            yield path


def _hidden(config: EngineeringConfig, repo: str) -> bool:
    entry = config.registry_entry(repo)
    return entry.lifecycle == "frozen" or entry.layer == "RESEARCH" or "research" in entry.roles


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _references(repo_root: Path, needle: str, exclude: Path) -> list[str]:
    references: list[str] = []
    if len(needle) < 3:
        return references
    for path in _walk(repo_root, _TEXT_SUFFIXES):
        if path == exclude:
            continue
        text = _text(path)
        if needle in text:
            references.append(str(path.relative_to(repo_root)))
    return sorted(references)


def _dynamic_references(repo_root: Path, candidate: Path) -> list[str]:
    """Search launch/package/config declarations for the candidate name."""
    names = {candidate.name, candidate.stem, str(candidate.relative_to(repo_root))}
    references: list[str] = []
    for path in _walk(repo_root, {".py", ".xml", ".yaml", ".yml", ".json"}):
        if path == candidate:
            continue
        rel = str(path.relative_to(repo_root))
        lowered = rel.lower()
        if not any(token in lowered for token in ("launch", "package.xml", "config", "param", "plugin")):
            continue
        text = _text(path)
        if any(name and name in text for name in names):
            references.append(rel)
    return sorted(references)


def _candidate(
    repo: str,
    kind: str,
    paths: list[str],
    *,
    confidence: str,
    reason: str,
    references: list[dict[str, Any]],
) -> dict[str, Any]:
    fingerprint = sha256_text("|".join([repo, kind, *sorted(paths), reason])).removeprefix("sha256:")
    protected = any(item["dynamic_references"] for item in references)
    return {
        "candidate_id": "CL-" + fingerprint[:16],
        "repository": repo,
        "kind": kind,
        "paths": sorted(paths),
        "confidence": confidence,
        "reason": reason,
        "impact": references,
        "dynamic_reference_protected": protected,
        "status": "protected" if protected else "proposed",
        "recommendation": (
            "Do not delete: a launch/package/config reference exists; review first."
            if protected
            else "Human review required; this report never deletes."
        ),
    }


def _repo_candidates(config: EngineeringConfig, repo: str) -> tuple[list[dict[str, Any]], list[str]]:
    root = config.workspace.root / repo
    candidates: list[dict[str, Any]] = []
    notes: list[str] = []
    if not root.is_dir():
        return candidates, [f"{repo}: repository directory missing"]

    # Duplicate source files.
    by_hash: dict[str, list[Path]] = {}
    for path in _walk(root, _SOURCE_SUFFIXES):
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            continue
        by_hash.setdefault(digest, []).append(path)
    for digest, paths in sorted(by_hash.items()):
        if len(paths) < 2:
            continue
        rels = [str(path.relative_to(root)) for path in paths]
        impact = [
            {
                "path": str(path.relative_to(root)),
                "references": _references(root, path.stem, path),
                "dynamic_references": _dynamic_references(root, path),
            }
            for path in paths
        ]
        candidates.append(
            _candidate(
                repo,
                "duplicate-source",
                rels,
                confidence="low" if any("test" in rel for rel in rels) else "medium",
                reason=f"{len(rels)} files share SHA-256 {digest[:12]}; confirm they are not intentional copies",
                references=impact,
            )
        )

    for path in _walk(root, _TEXT_SUFFIXES):
        text = _text(path)
        rel = str(path.relative_to(root))
        if path.suffix.lower() not in _SOURCE_SUFFIXES and path.suffix.lower() not in {".md", ".yaml", ".yml"}:
            continue
        marker = next((value for value in _MARKERS if value in text), None)
        if marker:
            candidates.append(
                _candidate(
                    repo,
                    "deprecated-marker",
                    [rel],
                    confidence="medium",
                    reason=f"contains marker `{marker}`",
                    references=[
                        {
                            "path": rel,
                            "references": _references(root, path.stem, path),
                            "dynamic_references": _dynamic_references(root, path),
                        }
                    ],
                )
            )
        if path.suffix.lower() in _SOURCE_SUFFIXES and "test" not in rel.lower():
            debug = next((value for value in _DEBUG if value in text), None)
            if debug:
                candidates.append(
                    _candidate(
                        repo,
                        "debug-artifact",
                        [rel],
                        confidence="high",
                        reason=f"runtime code contains `{debug}`",
                        references=[
                            {
                                "path": rel,
                                "references": _references(root, path.stem, path),
                                "dynamic_references": _dynamic_references(root, path),
                            }
                        ],
                    )
                )
        if path.suffix.lower() == ".md":
            for match in _LINK.finditer(text):
                target = match.group(1).split("#", 1)[0]
                if not target:
                    continue
                resolved = (path.parent / target).resolve()
                if not resolved.exists():
                    line = text[: match.start()].count("\n") + 1
                    candidates.append(
                        _candidate(
                            repo,
                            "broken-doc-link",
                            [f"{rel}:{line}"],
                            confidence="high",
                            reason=f"relative link does not resolve: {target}",
                            references=[
                                {
                                    "path": f"{rel}:{line}",
                                    "references": [],
                                    "dynamic_references": [],
                                }
                            ],
                        )
                    )
    return candidates, notes


def assert_cleanup_authorized(*, dry_run: bool) -> None:
    if not dry_run:
        raise EngineeringError(
            "cleanup is dry-run only in M3; deletion requires a separate authorization",
            exit_code=3,
        )


def build_cleanup(config: EngineeringConfig, *, dry_run: bool = True) -> dict[str, Any]:
    assert_cleanup_authorized(dry_run=dry_run)
    names = set(config.registry)
    root = config.workspace.root
    if root.is_dir():
        for entry in sorted(root.iterdir()):
            if entry.name in config.workspace.exclude_repos or entry.name == ".worktrees":
                continue
            if entry.name == ".github" or (entry / ".git").exists():
                names.add(entry.name)
    repos = sorted(
        name
        for name in names
        if name not in config.workspace.exclude_repos and (root / name).is_dir()
    )
    candidates: list[dict[str, Any]] = []
    excluded: list[str] = []
    notes: list[str] = []
    for repo in repos:
        if _hidden(config, repo):
            excluded.append(repo)
            continue
        repo_candidates, repo_notes = _repo_candidates(config, repo)
        candidates.extend(repo_candidates)
        notes.extend(repo_notes)
    candidates.sort(key=lambda item: (item["repository"], item["kind"], item["candidate_id"]))
    return {
        "schema_version": SCHEMA,
        "generated_at": None,
        "dry_run": True,
        "repositories_scanned": len(repos) - len(excluded),
        "excluded_repositories": excluded,
        "candidates": candidates,
        "summary": {
            "candidates": len(candidates),
            "proposed": sum(1 for item in candidates if item["status"] == "proposed"),
            "protected": sum(1 for item in candidates if item["status"] == "protected"),
            "by_kind": {
                kind: sum(1 for item in candidates if item["kind"] == kind)
                for kind in sorted({item["kind"] for item in candidates})
            },
        },
        "unknowns": sorted(notes),
        "limitations": [
            "Candidates are heuristics, not proof of dead or duplicate code.",
            "No deletion, rename or edit is performed; every candidate requires human review.",
            "Frozen repositories and research evidence are excluded.",
            "Dynamic references are detected from launch/package/config text, not by executing ROS.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Cleanup candidates (dry-run)",
        "",
        f"> candidates **{report['summary']['candidates']}** · proposed **{report['summary']['proposed']}** · "
        f"protected **{report['summary']['protected']}** · excluded repos **{len(report['excluded_repositories'])}**",
        "",
        "| Candidate | Repo | Kind | Paths | Confidence | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in report["candidates"]:
        lines.append(
            f"| {item['candidate_id']} | {item['repository']} | {item['kind']} | "
            f"`{', '.join(item['paths'])}` | {item['confidence']} | {item['status']} |"
        )
    if not report["candidates"]:
        lines.append("| — | — | — | — | — | — |")
    lines.extend(["", "## Details", ""])
    for item in report["candidates"]:
        lines.append(f"### {item['candidate_id']} — {item['kind']}")
        lines.append("")
        lines.append(f"- Repository: `{item['repository']}`")
        lines.append(f"- Reason: {item['reason']}")
        lines.append(f"- Status: **{item['status']}** — {item['recommendation']}")
        for impact in item["impact"]:
            lines.append(
                f"- `{impact['path']}`: {len(impact['references'])} reference(s); "
                f"dynamic: {', '.join(impact['dynamic_references']) or 'none'}"
            )
        lines.append("")
    lines.extend(["## Excluded repositories", ""])
    lines.extend([f"- `{name}`" for name in report["excluded_repositories"]] or ["- none"])
    lines.extend(["", "## Limitations", ""])
    lines.extend([f"- {item}" for item in report["limitations"]])
    lines.append("")
    return "\n".join(lines)
