"""Read-only Git and filesystem access.

No function in this module checks out, resets, stashes, cleans, rebases or
otherwise changes a target repository. ``git archive`` writes a temporary
tarball outside the target and is used to inspect a frozen commit without
touching the working tree.
"""

from __future__ import annotations

import json
import shutil
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .util import EngineeringError, run_command, sha256_text

GITHUB_API = "https://api.github.com"


def git(repo: Path, *args: str, timeout: int = 15) -> Any:
    return run_command(["git", "-C", str(repo), *args], timeout=timeout)


def git_text(repo: Path, *args: str, timeout: int = 15) -> str:
    result = git(repo, *args, timeout=timeout)
    return result.stdout.strip() if result.returncode == 0 else ""


def git_ok(repo: Path, *args: str, timeout: int = 15) -> bool:
    return git(repo, *args, timeout=timeout).returncode == 0


def top_level(path: Path) -> Path | None:
    result = git(path, "rev-parse", "--show-toplevel", timeout=10)
    if result.returncode != 0:
        return None
    value = result.stdout.strip()
    return Path(value).resolve() if value else None


def is_linked_worktree(path: Path) -> bool:
    git_dir = git_text(path, "rev-parse", "--git-dir")
    common = git_text(path, "rev-parse", "--git-common-dir")
    if not git_dir or not common:
        return False
    return Path(git_dir).resolve() != Path(common).resolve()


def remote_url(path: Path) -> str | None:
    value = git_text(path, "remote", "get-url", "origin")
    return value or None


def github_slug(url: str | None) -> tuple[str, str] | None:
    if not url:
        return None
    value = url.strip()
    if value.startswith("git@github.com:"):
        value = value[len("git@github.com:") :]
    elif value.startswith("ssh://git@github.com/"):
        value = value[len("ssh://git@github.com/") :]
    elif value.startswith("https://github.com/"):
        value = value[len("https://github.com/") :]
    else:
        return None
    value = value.removesuffix(".git").strip("/")
    parts = value.split("/")
    if len(parts) != 2:
        return None
    return parts[0], parts[1]


def load_github_token() -> str | None:
    path = Path("~/.config/jcheng/github-token").expanduser()
    if not path.is_file():
        return None
    token = path.read_text(encoding="utf-8").strip()
    return token or None


def _github_json(path: str, token: str, timeout: int = 15) -> dict[str, Any]:
    request = urllib.request.Request(
        GITHUB_API + path,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "jcheng-engineering-ops",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise EngineeringError(f"GitHub API request failed for {path}: {exc}", exit_code=3) from exc


def github_default_branch_sha(
    org: str,
    repo: str,
    token: str,
    *,
    timeout: int = 15,
) -> tuple[str, str]:
    """Return ``(default_branch, commit_sha)`` for a repository."""
    metadata = _github_json(f"/repos/{org}/{repo}", token, timeout=timeout)
    branch = str(metadata.get("default_branch") or "main")
    commit = _github_json(f"/repos/{org}/{repo}/commits/{branch}", token, timeout=timeout)
    sha = str(commit.get("sha") or "")
    if not sha:
        raise EngineeringError(f"GitHub returned no SHA for {org}/{repo}@{branch}", exit_code=3)
    return branch, sha


def resolve_ref(path: Path, ref: str) -> str | None:
    value = git_text(path, "rev-parse", "--verify", f"{ref}^{{commit}}")
    return value or None


def ref_freshness(path: Path) -> tuple[str | None, float | None]:
    """Return ``(fetched_at, age_hours)`` for the cached remote refs."""
    candidates = [
        git_text(path, "rev-parse", "--git-path", "FETCH_HEAD"),
        git_text(path, "rev-parse", "--git-path", "logs/refs/remotes/origin/main"),
        git_text(path, "rev-parse", "--git-path", "refs/remotes/origin/main"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        file_path = Path(candidate)
        if not file_path.is_absolute():
            file_path = (path / file_path).resolve()
        if file_path.is_file():
            timestamp = file_path.stat().st_mtime
            fetched_at = datetime.fromtimestamp(timestamp, tz=timezone.utc).replace(
                microsecond=0
            ).isoformat()
            return fetched_at, round((time.time() - timestamp) / 3600.0, 2)
    return None, None


def metadata(path: Path) -> dict[str, Any]:
    """Read-only metadata for one checkout."""
    branch = git_text(path, "rev-parse", "--abbrev-ref", "HEAD") or None
    detached = branch == "HEAD"
    head = git_text(path, "rev-parse", "HEAD") or None
    upstream = git_text(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if not upstream:
        upstream = "origin/main" if resolve_ref(path, "origin/main") else None
    ahead = behind = None
    if upstream and head:
        ahead_text = git_text(path, "rev-list", "--count", f"{upstream}..HEAD")
        behind_text = git_text(path, "rev-list", "--count", f"HEAD..{upstream}")
        ahead = int(ahead_text) if ahead_text.isdigit() else None
        behind = int(behind_text) if behind_text.isdigit() else None
    status = git(path, "--no-optional-locks", "status", "--porcelain", timeout=20)
    lines = [line for line in status.stdout.splitlines() if line]
    untracked = sum(1 for line in lines if line.startswith("??"))
    return {
        "branch": branch,
        "detached": detached,
        "head": head,
        "upstream": upstream or None,
        "ahead": ahead,
        "behind": behind,
        "dirty": bool(lines),
        "uncommitted": len(lines),
        "untracked": untracked,
        "last_activity": git_text(path, "log", "-1", "--format=%cI") or None,
        "worktree_of": _worktree_of(path),
    }


def _worktree_of(path: Path) -> str | None:
    if not is_linked_worktree(path):
        return None
    entries = list_worktrees(path)
    if entries:
        return entries[0].get("path")
    return None


def list_worktrees(repo: Path) -> list[dict[str, str]]:
    """Parse ``git worktree list --porcelain`` for one repository."""
    result = git(repo, "worktree", "list", "--porcelain", timeout=20)
    if result.returncode != 0:
        return []
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if not line:
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value.strip()
    if current:
        entries.append(current)
    return entries


def worktree_metadata(repo_id: str, entry: dict[str, str]) -> dict[str, Any]:
    path = Path(entry.get("worktree", "")).expanduser()
    branch_ref = entry.get("branch", "")
    branch = branch_ref.removeprefix("refs/heads/") if branch_ref else None
    head = entry.get("HEAD") or None
    detached = branch_ref == "detached" or not branch_ref
    info = {"path": str(path), "branch": branch, "head": head, "detached": detached}
    if path.is_dir():
        live = metadata(path)
        info.update(
            {
                "branch": live.get("branch") if not detached else None,
                "head": live.get("head") or head,
                "upstream": live.get("upstream"),
                "ahead": live.get("ahead"),
                "behind": live.get("behind"),
                "dirty": live.get("dirty", False),
                "uncommitted": live.get("uncommitted", 0),
                "last_activity": live.get("last_activity"),
            }
        )
    return info


def archive_to(repo: Path, commit: str, dest: Path) -> Path:
    """Extract a frozen commit to ``dest`` without touching the checkout."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="engineering-archive-") as temp_dir:
        tar_path = Path(temp_dir) / "repo.tar"
        result = git(repo, "archive", "--format=tar", f"--output={tar_path}", commit, timeout=60)
        if result.returncode != 0:
            raise EngineeringError(
                f"cannot archive {repo.name}@{commit}: {result.stderr.strip()}",
                exit_code=3,
            )
        _safe_extract_tar(tar_path, dest)
    return dest


def download_github_tarball(
    org: str,
    repo: str,
    commit: str,
    dest: Path,
    token: str,
    *,
    timeout: int = 60,
) -> Path:
    """Download a commit tarball to ``dest`` without modifying the checkout."""
    dest.mkdir(parents=True, exist_ok=True)
    url = f"{GITHUB_API}/repos/{org}/{repo}/tarball/{commit}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "jcheng-engineering-ops",
        },
    )
    with tempfile.TemporaryDirectory(prefix="engineering-tarball-") as temp_dir:
        archive_path = Path(temp_dir) / "repo.tar.gz"
        extracted = Path(temp_dir) / "extracted"
        extracted.mkdir()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                archive_path.write_bytes(response.read())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise EngineeringError(
                f"cannot download {org}/{repo}@{commit}: {exc}", exit_code=3
            ) from exc
        _safe_extract_tar(archive_path, extracted)
        entries = list(extracted.iterdir())
        source = extracted
        if len(entries) == 1 and entries[0].is_dir():
            source = entries[0]
        for item in source.iterdir():
            target = dest / item.name
            if target.exists():
                if target.is_dir() and item.is_dir():
                    shutil.copytree(item, target, dirs_exist_ok=True)
                continue
            if item.is_dir():
                shutil.copytree(item, target)
            else:
                shutil.copy2(item, target)
    return dest


def _safe_extract_tar(archive_path: Path, dest: Path) -> None:
    dest = dest.resolve()
    with tarfile.open(archive_path, "r:*") as archive:
        members = []
        for member in archive.getmembers():
            target = (dest / member.name).resolve()
            if dest not in target.parents and target != dest:
                raise EngineeringError(f"unsafe archive member {member.name}", exit_code=3)
            if member.issym() or member.islnk():
                raise EngineeringError(f"archive links are not allowed: {member.name}", exit_code=3)
            members.append(member)
        try:
            archive.extractall(dest, members=members, filter="data")
        except TypeError:  # Python < 3.12
            archive.extractall(dest, members=members)


def file_text_at(repo: Path, commit: str, relative: str) -> str | None:
    result = git(repo, "show", f"{commit}:{relative}", timeout=15)
    return result.stdout if result.returncode == 0 else None


def file_exists_at(repo: Path, commit: str, relative: str) -> bool:
    return git_ok(repo, "cat-file", "-e", f"{commit}:{relative}")


def tree_hash(path: Path) -> str:
    """Hash file names, sizes and mtimes without writing to the directory.

    This is a change detector for a worktree target, not a source-content
    digest. A changed timestamp or size marks the scan partial.
    """
    digest = []
    for item in sorted(path.rglob("*")):
        if not item.is_file() or ".git" in item.parts:
            continue
        stat = item.stat()
        digest.append(
            f"{item.relative_to(path).as_posix()}:{stat.st_size}:{stat.st_mtime_ns}"
        )
    return sha256_text("\n".join(digest))
