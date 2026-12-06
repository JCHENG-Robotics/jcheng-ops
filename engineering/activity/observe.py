"""Bounded, read-only Git and remote observation.

Only repositories named in ``agent_activity.scan_repositories`` are inspected,
and only inside the configured workspace root. The collector never scans the
home directory, never follows a path outside the root, never reads the contents
of untracked files, and never modifies a repository. Remote queries are
optional, read-only, short-timeout and recorded with their own observation
time; a failure becomes ``unavailable``/``unknown``, not "not pushed".
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable

from .clock import now_iso
from .models import new_repository

GIT_TIMEOUT_S = 10
REMOTE_TIMEOUT_S = 12


def _run(
    argv: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = GIT_TIMEOUT_S,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    merged = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", ""),
        "LANG": "C.UTF-8",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if env:
        merged.update(env)
    try:
        return subprocess.run(
            argv,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=merged,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(argv, returncode=-1, stdout="", stderr=str(exc))


def _git(repo: Path, *args: str, timeout: int = GIT_TIMEOUT_S) -> subprocess.CompletedProcess[str]:
    return _run(["git", "-C", str(repo), *args], timeout=timeout)


def _value(result: subprocess.CompletedProcess[str]) -> str | None:
    if result.returncode != 0:
        return None
    text = result.stdout.strip()
    return text or None


def is_within(path: Path, root: Path) -> bool:
    try:
        resolved = path.resolve()
        resolved_root = root.resolve()
    except OSError:
        return False
    return resolved == resolved_root or resolved_root in resolved.parents


def resolve_scope(workspace_root: Path, name: str) -> Path | None:
    """Resolve a configured repository without allowing path escape."""
    if not name or "/" in name or name in (".", "..") or name.startswith(".."):
        return None
    candidate = (workspace_root / name).resolve()
    if not is_within(candidate, workspace_root):
        return None
    if not (candidate / ".git").exists():
        return None
    return candidate


def resolve_configured(
    workspace_root: Path, name: str, paths: dict[str, str] | None = None
) -> Path | None:
    """Resolve an explicit ``name -> relative path`` override, still bounded.

    This is how a linked worktree can be observed under its canonical repository
    name (``.git`` is a file there, not a directory).
    """
    if not paths or name not in paths:
        return resolve_scope(workspace_root, name)
    relative = str(paths[name])
    candidate = (workspace_root / relative).resolve()
    if not is_within(candidate, workspace_root):
        return None
    if not (candidate / ".git").exists():
        return None
    return candidate


def _read_token(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        text = path.expanduser().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def _gh_available() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "gh"
    return str(candidate) if candidate.is_file() else None


def _remote_branch_sha(repo: Path, branch: str) -> tuple[str | None, str]:
    """Return (sha, status). Never treats failure as "not pushed"."""
    result = _git(repo, "ls-remote", "--heads", "origin", branch, timeout=REMOTE_TIMEOUT_S)
    if result.returncode != 0:
        return None, "unavailable"
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].endswith(f"refs/heads/{branch}"):
            return parts[0], "verified"
    return None, "verified"


def _pr_state(
    repo_name: str,
    branch: str,
    *,
    owner: str,
    token: str | None,
    gh_path: str | None,
) -> tuple[dict[str, Any] | None, str]:
    if not gh_path or not token:
        return None, "unavailable"
    environment = {"GH_TOKEN": token, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    result = _run(
        [
            gh_path,
            "pr",
            "list",
            "--repo",
            f"{owner}/{repo_name}",
            "--head",
            branch,
            "--state",
            "all",
            "--limit",
            "5",
            "--json",
            "number,url,state,mergedAt,isDraft,headRefOid",
        ],
        timeout=REMOTE_TIMEOUT_S,
        env=environment,
    )
    if result.returncode != 0:
        return None, "unavailable"
    try:
        rows = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        return None, "unavailable"
    if not isinstance(rows, list) or not rows:
        return None, "verified"
    merged = [row for row in rows if row.get("mergedAt")]
    if merged:
        return merged[0], "verified"
    open_rows = [row for row in rows if row.get("state") == "OPEN"]
    if open_rows:
        return open_rows[0], "verified"
    return rows[0], "verified"


def delivery_from(
    *,
    head_sha: str | None,
    base_sha: str | None,
    worktree_dirty: bool | None,
    remote_sha: str | None,
    remote_status: str,
    pr: dict[str, Any] | None,
    pr_status: str,
) -> tuple[str, bool | None]:
    """Derive delivery status without collapsing distinct facts.

    Returns ``(delivery_status, local_changes_present)``. ``local_changes_present``
    is None when a repository could not be read at all.
    """
    has_commits = bool(head_sha and base_sha and head_sha != base_sha)
    dirty = bool(worktree_dirty)

    pr_matches_head = bool(
        pr
        and (not pr.get("headRefOid") or pr.get("headRefOid") == head_sha)
    )
    if pr_status == "verified" and pr and pr_matches_head:
        if pr.get("mergedAt"):
            return "merged", False
        if pr.get("state") == "OPEN":
            return "pr_open", dirty
        if pr.get("state") == "CLOSED":
            return "pr_closed_unmerged", dirty

    pushed = remote_status == "verified" and bool(head_sha) and head_sha == remote_sha
    if pushed:
        return "pushed", dirty
    if has_commits:
        if remote_status == "verified":
            return "committed_unpushed", True
        if pr_status == "verified" and pr:
            return "pushed", True
        return "unknown", True
    if dirty:
        return "local_only", True
    if remote_status == "verified" and head_sha:
        # A clean branch with no local commits is only "pushed" when the remote
        # actually carries it; an untracked new branch is still local.
        return ("pushed" if remote_sha else "local_only"), False
    return "unknown", None


def observe_repository(
    repo: Path,
    name: str,
    *,
    online: bool,
    owner: str,
    token: str | None,
    gh_path: str | None,
    default_branch: str = "main",
    purpose: str = "work",
) -> dict[str, Any]:
    observed_at = now_iso()
    limitations: list[str] = []
    inside = _value(_git(repo, "rev-parse", "--is-inside-work-tree"))
    if inside != "true":
        return new_repository(
            repository=name,
            branch=None,
            base_sha=None,
            head_sha=None,
            worktree_dirty=None,
            local_changes_present=None,
            remote_verification_status="unknown",
            delivery_status="unknown",
            observed_at=observed_at,
            source="git",
            limitations=["not a readable git worktree"],
            purpose=purpose,
        )

    branch = _value(_git(repo, "rev-parse", "--abbrev-ref", "HEAD"))
    head_sha = _value(_git(repo, "rev-parse", "HEAD"))
    status_text = _git(repo, "status", "--porcelain", "--untracked-files=normal")
    if status_text.returncode != 0:
        worktree_dirty: bool | None = None
        limitations.append("git status failed")
    else:
        worktree_dirty = bool(status_text.stdout.strip())
    if branch == "HEAD":
        branch = None
        limitations.append("detached HEAD; branch-based push and PR state are unknown")

    base_ref = f"refs/remotes/origin/{default_branch}"
    base_sha = _value(_git(repo, "merge-base", "HEAD", base_ref))
    if base_sha is None:
        base_sha = _value(_git(repo, "rev-parse", "--verify", base_ref))
        if base_sha is None:
            limitations.append(f"{default_branch} base ref is unavailable")

    ahead = behind = None
    counts = _value(
        _git(repo, "rev-list", "--left-right", "--count", f"{base_ref}...HEAD")
    )
    if counts:
        parts = counts.split()
        if len(parts) == 2 and all(part.isdigit() for part in parts):
            behind, ahead = int(parts[0]), int(parts[1])

    remote_status = "not_requested"
    remote_sha = None
    pr: dict[str, Any] | None = None
    pr_status = "not_requested"
    if online and branch:
        remote_sha, remote_status = _remote_branch_sha(repo, branch)
        if remote_status == "unavailable":
            limitations.append(
                "remote branch could not be queried; push state unknown, not 'not pushed'"
            )
        pr, pr_status = _pr_state(
            name, branch, owner=owner, token=token, gh_path=gh_path
        )
        if pr_status == "unavailable":
            limitations.append("PR/CI state unavailable or unauthorized; recorded as unknown")
    elif online and not branch:
        remote_status = "unavailable"
    else:
        limitations.append("remote verification was not requested (offline)")

    delivery, local_changes = delivery_from(
        head_sha=head_sha,
        base_sha=base_sha,
        worktree_dirty=worktree_dirty,
        remote_sha=remote_sha,
        remote_status=remote_status,
        pr=pr,
        pr_status=pr_status,
    )
    pr_matches_head = bool(
        pr and (not pr.get("headRefOid") or pr.get("headRefOid") == head_sha)
    )
    if pr and not pr_matches_head:
        limitations.append(
            "a pull request exists for this branch but its head differs from local HEAD; "
            "delivery is not attributed to that PR"
        )
    pr_url = pr.get("url") if pr else None
    pr_number = pr.get("number") if pr else None
    if pr is not None and pr_url:
        from .redact import _sanitize_url  # local import avoids a cycle

        sanitized, _ = _sanitize_url(str(pr_url))
        pr_url = sanitized

    return new_repository(
        repository=name,
        branch=branch,
        base_sha=base_sha,
        head_sha=head_sha,
        worktree_dirty=worktree_dirty,
        local_changes_present=local_changes,
        remote_verification_status=remote_status,
        pr_url=pr_url,
        pr_number=pr_number,
        delivery_status=delivery,
        observed_at=observed_at,
        source="git+remote" if online else "git",
        ahead=ahead,
        behind=behind,
        limitations=limitations,
        purpose=purpose,
    )


def declared_only(name: str, reason: str, *, purpose: str = "work") -> dict[str, Any]:
    return new_repository(
        repository=name,
        branch=None,
        base_sha=None,
        head_sha=None,
        worktree_dirty=None,
        local_changes_present=None,
        remote_verification_status="unknown",
        delivery_status="unknown",
        observed_at=now_iso(),
        source="declared",
        limitations=[reason],
        purpose=purpose,
    )


def observe_scope(
    workspace_root: Path,
    names: Iterable[str],
    *,
    online: bool,
    owner: str,
    token_file: Path | None,
    gh_path: str | None = None,
    default_branch: str = "main",
    paths: dict[str, str] | None = None,
    purpose: str = "work",
) -> list[dict[str, Any]]:
    token = _read_token(token_file) if online else None
    gh = gh_path if gh_path is not None else _gh_available()
    seen: set[str] = set()
    snapshots: list[dict[str, Any]] = []
    for raw in names:
        name = str(raw).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        path = resolve_configured(workspace_root, name, paths)
        if path is None:
            snapshots.append(
                declared_only(
                    name,
                    "repository is not a git checkout under the configured workspace root; "
                    "no local read was performed",
                    purpose=purpose,
                )
            )
            continue
        snapshots.append(
            observe_repository(
                path,
                name,
                online=online,
                owner=owner,
                token=token,
                gh_path=gh,
                default_branch=default_branch,
                purpose=purpose,
            )
        )
    return snapshots
