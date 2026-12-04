"""Isolated three-way conflict analysis.

The analysis never touches a target working tree.  It uses Git objects that
are already present in the local object store and performs the merge in one of
two read-only ways:

* ``git merge-tree --write-tree`` (Git >= 2.38) for the conflicted-path set;
* ``git show <rev>:<path>`` plus ``git merge-file -p`` in a private temporary
  directory for the conflict hunks.

If the required commits are not present locally, the result is ``unknown`` with
an explicit reason.  The module never fetches, checks out, resets or writes to
the target repository.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import tempfile
from typing import Any

from ..util import run_command

_C_LOCALE = {"LC_ALL": "C", "LANG": "C"}
_MAX_DETAIL_FILES = 20
_MAX_REGIONS_PER_FILE = 50


@dataclass
class ConflictRegion:
    start: int
    end: int

    def to_dict(self) -> dict[str, int]:
        return {"start": self.start, "end": self.end}


@dataclass
class ConflictFile:
    path: str
    regions: list[ConflictRegion] = field(default_factory=list)
    binary: bool = False
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "file": self.path,
            "conflict_regions": [region.to_dict() for region in self.regions],
            "binary": self.binary,
        }
        if self.reason:
            data["reason"] = self.reason
        return data


@dataclass
class ConflictResult:
    status: str
    merge_base: str | None
    conflicted_files: list[ConflictFile]
    auto_merged_files: list[str]
    reason: str | None
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "merge_base": self.merge_base,
            "conflicted_files": [item.to_dict() for item in self.conflicted_files],
            "auto_merged_files": sorted(self.auto_merged_files),
            "reason": self.reason,
            "source": self.source,
        }

    @property
    def has_conflict(self) -> bool:
        return self.status == "conflict"


def _git(repo: Path, *args: str, timeout: int = 30) -> Any:
    return run_command(["git", "-C", str(repo), *args], timeout=timeout, env=_C_LOCALE)


def _object_present(repo: Path, sha: str | None) -> bool:
    if not sha:
        return False
    return _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def merge_base(repo: Path, base_sha: str, head_sha: str) -> str | None:
    result = _git(repo, "merge-base", base_sha, head_sha)
    if result.returncode != 0:
        return None
    value = result.stdout.strip()
    return value or None


def _object_directory(repo: Path) -> Path | None:
    """Return the repository's object directory without writing to it."""
    value = _git(repo, "rev-parse", "--git-common-dir")
    if value.returncode != 0 or not value.stdout.strip():
        return None
    common = Path(value.stdout.strip())
    if not common.is_absolute():
        common = (repo / common).resolve()
    objects = common / "objects"
    return objects if objects.is_dir() else None


def _merge_tree(repo: Path, base_sha: str, head_sha: str) -> tuple[str, list[str], str | None]:
    """Return ``(status, conflicted_paths, reason)`` using ``merge-tree``.

    ``--write-tree`` writes a tree object.  It is redirected to a private object
    directory with the repository's object store as a read-only alternate, so
    the target `.git/objects` is never modified.
    """
    objects = _object_directory(repo)
    if objects is None:
        return "unknown", [], "cannot resolve the repository object directory"
    with tempfile.TemporaryDirectory(prefix="jcheng-ig-objects-") as temporary:
        private_objects = Path(temporary) / "objects"
        private_objects.mkdir()
        env = {
            **_C_LOCALE,
            "GIT_OBJECT_DIRECTORY": str(private_objects),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(objects),
        }
        result = run_command(
            ["git", "-C", str(repo), "merge-tree", "--write-tree", "--name-only", base_sha, head_sha],
            timeout=60,
            env=env,
        )
    if result.returncode == 0:
        return "clean", [], None
    if result.returncode != 1:
        return "unknown", [], (result.stderr or result.stdout or "merge-tree failed").strip()[:500]

    lines = result.stdout.splitlines()
    # The first line is the resulting tree OID.  With --name-only the
    # conflicted paths follow, then a blank line and the informational text.
    paths: list[str] = []
    for line in lines[1:]:
        if not line.strip():
            break
        if line.startswith(("Auto-merging", "CONFLICT", "warning:", "error:")):
            continue
        paths.append(line)
    if not paths:
        # Fall back to informational "CONFLICT ... in <path>" lines.
        for line in lines:
            if "CONFLICT" in line and " in " in line:
                paths.append(line.rsplit(" in ", 1)[-1].strip())
    return "conflict", sorted({path for path in paths if path}), None


def _blob(repo: Path, revision: str, path: str) -> bytes | None:
    result = run_command(
        ["git", "-C", str(repo), "show", f"{revision}:{path}"],
        timeout=30,
        env=_C_LOCALE,
    )
    if result.returncode != 0:
        return None
    return result.stdout.encode("utf-8", errors="surrogateescape")


def _regions(merge_output: str) -> list[ConflictRegion]:
    regions: list[ConflictRegion] = []
    start: int | None = None
    for number, line in enumerate(merge_output.splitlines(), start=1):
        if line.startswith("<<<<<<<"):
            start = number
        elif line.startswith(">>>>>>>") and start is not None:
            regions.append(ConflictRegion(start=start, end=number))
            start = None
            if len(regions) >= _MAX_REGIONS_PER_FILE:
                break
    return regions


def _detail(repo: Path, base: str, ours: str, theirs: str, path: str) -> ConflictFile:
    base_blob = _blob(repo, base, path)
    ours_blob = _blob(repo, ours, path)
    theirs_blob = _blob(repo, theirs, path)
    if ours_blob is None and theirs_blob is None:
        return ConflictFile(path=path, reason="both sides missing")
    if base_blob is None:
        # Add/add on both sides: every side has content but there is no base.
        base_blob = b""
    with tempfile.TemporaryDirectory(prefix="jcheng-ig-conflict-") as temporary:
        root = Path(temporary)
        paths = {}
        for name, content in (("base", base_blob), ("ours", ours_blob or b""), ("theirs", theirs_blob or b"")):
            target = root / name
            target.write_bytes(content)
            paths[name] = target
        result = run_command(
            [
                "git",
                "merge-file",
                "-p",
                "--diff3",
                str(paths["ours"]),
                str(paths["base"]),
                str(paths["theirs"]),
            ],
            timeout=30,
            env=_C_LOCALE,
        )
    if result.returncode < 0:
        return ConflictFile(path=path, reason=(result.stderr or "merge-file failed").strip()[:200])
    if result.returncode == 0:
        return ConflictFile(path=path)
    if "\x00" in result.stdout:
        return ConflictFile(path=path, binary=True)
    return ConflictFile(path=path, regions=_regions(result.stdout))


def analyse(repo_path: Path, base_sha: str | None, head_sha: str | None, *, merge_base_sha: str | None = None) -> ConflictResult:
    """Analyse ``base...head`` without touching any working tree."""
    if not repo_path.is_dir():
        return ConflictResult("unknown", None, [], [], f"repository path not found: {repo_path}", "unknown")
    if not base_sha or not head_sha:
        return ConflictResult("unknown", None, [], [], "base or head SHA is missing", "unknown")
    if not _object_present(repo_path, base_sha):
        return ConflictResult("unknown", None, [], [], f"base commit {base_sha} is not in the local object store", "cached-git")
    if not _object_present(repo_path, head_sha):
        return ConflictResult("unknown", None, [], [], f"head commit {head_sha} is not in the local object store", "cached-git")

    base = merge_base_sha or merge_base(repo_path, base_sha, head_sha)
    status, paths, reason = _merge_tree(repo_path, base_sha, head_sha)
    if status == "unknown":
        return ConflictResult("unknown", base, [], [], reason, "cached-git")
    if status == "clean":
        return ConflictResult("clean", base, [], [], None, "cached-git")

    details: list[ConflictFile] = []
    for path in paths[:_MAX_DETAIL_FILES]:
        details.append(_detail(repo_path, base or base_sha, base_sha, head_sha, path))
    if len(paths) > _MAX_DETAIL_FILES:
        for path in sorted(paths[_MAX_DETAIL_FILES:]):
            details.append(ConflictFile(path=path, reason="detail limit reached"))

    auto_merged: list[str] = []
    diff = _git(repo_path, "diff", "--name-only", base or base_sha, head_sha, timeout=60)
    if diff.returncode == 0:
        auto_merged = sorted(set(diff.stdout.splitlines()) - set(paths))
    return ConflictResult("conflict", base, sorted(details, key=lambda item: item.path), auto_merged, None, "cached-git")


def divergence(repo_path: Path, base_sha: str | None, head_sha: str | None) -> tuple[int | None, int | None]:
    """Return ``(ahead, behind)`` for ``head`` relative to ``base``."""
    if not base_sha or not head_sha:
        return None, None
    ahead = _git(repo_path, "rev-list", "--count", f"{base_sha}..{head_sha}")
    behind = _git(repo_path, "rev-list", "--count", f"{head_sha}..{base_sha}")
    if ahead.returncode != 0 or behind.returncode != 0:
        return None, None
    try:
        return int(ahead.stdout.strip()), int(behind.stdout.strip())
    except ValueError:
        return None, None


def is_ancestor(repo_path: Path, ancestor: str | None, descendant: str | None) -> bool | None:
    if not ancestor or not descendant:
        return None
    result = _git(repo_path, "merge-base", "--is-ancestor", ancestor, descendant)
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    return None


def resolve_branch(repo_path: Path, branch: str) -> str | None:
    """Resolve a cached ``origin/<branch>`` ref, or the local branch."""
    for ref in (f"refs/remotes/origin/{branch}", f"refs/heads/{branch}", branch):
        value = _git(repo_path, "rev-parse", "--verify", f"{ref}^{{commit}}")
        if value.returncode == 0 and value.stdout.strip():
            return value.stdout.strip()
    return None


def commit_time(repo_path: Path, sha: str | None) -> str | None:
    if not sha or not _object_present(repo_path, sha):
        return None
    result = _git(repo_path, "log", "-1", "--format=%cI", sha)
    return result.stdout.strip() or None if result.returncode == 0 else None


def tree_files(repo_path: Path, sha: str | None) -> list[str] | None:
    if not sha or not _object_present(repo_path, sha):
        return None
    result = _git(repo_path, "ls-tree", "-r", "--name-only", sha, timeout=60)
    if result.returncode != 0:
        return None
    return sorted(line for line in result.stdout.splitlines() if line)


def file_at(repo_path: Path, sha: str | None, relative: str) -> str | None:
    if not sha or not _object_present(repo_path, sha):
        return None
    result = _git(repo_path, "show", f"{sha}:{relative}", timeout=30)
    if result.returncode != 0:
        return None
    return result.stdout


def remote_branches(repo_path: Path) -> list[dict[str, str]]:
    """List cached ``origin/*`` branches (no network)."""
    result = _git(repo_path, "for-each-ref", "--format=%(refname:short)%09%(objectname)", "refs/remotes/origin")
    if result.returncode != 0:
        return []
    branches: list[dict[str, str]] = []
    for line in result.stdout.splitlines():
        if "\t" not in line:
            continue
        name, sha = line.split("\t", 1)
        if name.endswith("/HEAD"):
            continue
        branches.append({"branch": name.split("/", 1)[-1], "ref": name, "sha": sha})
    return sorted(branches, key=lambda item: item["branch"])
