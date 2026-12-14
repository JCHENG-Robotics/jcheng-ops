"""Trusted Git baseline access for release governance.

Release governance reads committed history, never the working tree. The
default (offline) mode uses the locally cached ``refs/remotes/origin/*`` refs
and local tags, which are immutable Git objects. ``--online`` refreshes the
same facts with read-only ``git ls-remote``.

Nothing in this module commits, checks out, fetches, tags, pushes or writes to
a target repository.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cmp_to_key
from pathlib import Path
import re
from typing import Any

from .. import workspace
from ..config import EngineeringConfig
from ..util import EngineeringError, run_command

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
_SEMVER = re.compile(
    r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z][0-9A-Za-z.-]*))?(?:\+[0-9A-Za-z.-]+)?$"
)


@dataclass(frozen=True)
class SemVer:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()

    @property
    def core(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "major": self.major,
            "minor": self.minor,
            "patch": self.patch,
            "prerelease": list(self.prerelease) or None,
            "core": self.core,
        }


def parse_semver(value: str | None) -> SemVer | None:
    if value is None:
        return None
    match = _SEMVER.match(str(value).strip())
    if not match:
        return None
    prerelease = tuple(match.group(4).split(".")) if match.group(4) else ()
    return SemVer(int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease)


def _compare_prerelease(left: tuple[str, ...], right: tuple[str, ...]) -> int:
    if left == right:
        return 0
    if not left:
        return 1
    if not right:
        return -1
    for index in range(max(len(left), len(right))):
        if index >= len(left):
            return -1
        if index >= len(right):
            return 1
        a, b = left[index], right[index]
        a_numeric, b_numeric = a.isdigit(), b.isdigit()
        if a_numeric and b_numeric:
            if int(a) != int(b):
                return -1 if int(a) < int(b) else 1
        elif a_numeric != b_numeric:
            return -1 if a_numeric else 1
        elif a != b:
            return -1 if a < b else 1
    return 0


def compare_semver(left: SemVer, right: SemVer) -> int:
    left_core = (left.major, left.minor, left.patch)
    right_core = (right.major, right.minor, right.patch)
    if left_core != right_core:
        return -1 if left_core < right_core else 1
    return _compare_prerelease(left.prerelease, right.prerelease)


def bump_version(version: SemVer, bump: str) -> SemVer:
    if bump == "major":
        return SemVer(version.major + 1, 0, 0)
    if bump == "minor":
        return SemVer(version.major, version.minor + 1, 0)
    if bump == "patch":
        return SemVer(version.major, version.minor, version.patch + 1)
    return SemVer(version.major, version.minor, version.patch)


def sort_semvers(values: list[SemVer]) -> list[SemVer]:
    return sorted(values, key=cmp_to_key(compare_semver))


@dataclass
class Tag:
    name: str
    sha: str
    date: str | None
    version: SemVer | None
    local: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.name,
            "sha": self.sha,
            "date": self.date,
            "version": self.version.core if self.version else None,
            "local_object": self.local,
        }


@dataclass
class GitRepo:
    name: str
    path: Path
    default_branch: str
    default_sha: str
    tags: list[Tag] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def latest_tag(self) -> Tag | None:
        candidates = [tag for tag in self.tags if tag.version is not None]
        if not candidates:
            return None
        return sorted(candidates, key=cmp_to_key(lambda a, b: compare_semver(a.version, b.version)))[-1]

    def tag_names(self) -> list[str]:
        return sorted(tag.name for tag in self.tags)

    def show(self, sha: str, relative: str) -> str | None:
        result = workspace.git(self.path, "show", f"{sha}:{relative}", timeout=20)
        return result.stdout if result.returncode == 0 else None

    def exists(self, sha: str, relative: str) -> bool:
        return workspace.git_ok(self.path, "cat-file", "-e", f"{sha}:{relative}", timeout=15)

    def tree_files(self, sha: str) -> list[str]:
        result = workspace.git(self.path, "ls-tree", "-r", "--name-only", sha, timeout=30)
        if result.returncode != 0:
            return []
        return sorted(line for line in result.stdout.splitlines() if line)

    def resolve(self, ref: str) -> str | None:
        return workspace.resolve_ref(self.path, ref)

    def is_ancestor(self, ancestor: str, descendant: str | None = None) -> bool:
        """True when ``ancestor`` is a reachable ancestor of ``descendant``.

        A historical manifest records a commit that was the validated state at
        the time; it need not equal today's default-branch head. Reachability
        across the default branch keeps the claim honest without rewriting
        history.
        """
        target = descendant or self.default_sha
        if not target:
            return False
        return workspace.git_ok(
            self.path, "merge-base", "--is-ancestor", ancestor, target, timeout=20
        )


    def log(self, base: str, head: str) -> list[dict[str, str]]:
        """Return commit records from ``base`` (exclusive) to ``head``."""
        revision = head if base == EMPTY_TREE else f"{base}..{head}"
        result = workspace.git(
            self.path,
            "log",
            "--format=%H%x1f%s%x1f%b%x1e",
            revision,
            timeout=60,
        )
        if result.returncode != 0:
            return []
        records: list[dict[str, str]] = []
        for chunk in result.stdout.split("\x1e"):
            chunk = chunk.strip("\n")
            if not chunk:
                continue
            parts = chunk.split("\x1f")
            if len(parts) < 2:
                continue
            records.append(
                {
                    "sha": parts[0].strip(),
                    "subject": parts[1].strip(),
                    "body": parts[2].strip() if len(parts) > 2 else "",
                }
            )
        return records

    def changed_files(self, base: str, head: str) -> list[str]:
        result = workspace.git(
            self.path, "diff", "--name-only", f"{base}", f"{head}", timeout=60
        )
        if result.returncode != 0:
            return []
        return sorted({line for line in result.stdout.splitlines() if line})


def _default_branch_offline(path: Path, config: EngineeringConfig) -> str:
    symbolic = workspace.git_text(path, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if symbolic:
        candidate = symbolic.split("/", 1)[-1]
        if workspace.resolve_ref(path, f"refs/remotes/origin/{candidate}"):
            return candidate
    for candidate in ("main", "master"):
        if workspace.resolve_ref(path, f"refs/remotes/origin/{candidate}"):
            return candidate
    configured = config.target.default_branch
    if workspace.resolve_ref(path, f"refs/remotes/origin/{configured}"):
        return configured
    raise EngineeringError(
        f"{path.name}: no trusted origin/<default> baseline ref is present; "
        "fetch the remote branch or run with --online",
        exit_code=3,
    )


def _ls_remote(path: Path, *args: str) -> str:
    result = run_command(
        ["git", "-C", str(path), "ls-remote", *args],
        timeout=60,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise EngineeringError(
            f"{path.name}: git ls-remote failed: {detail[0] if detail else 'unknown error'}",
            exit_code=3,
        )
    return result.stdout


def _online_default(path: Path) -> tuple[str, str]:
    output = _ls_remote(path, "--symref", "origin", "HEAD")
    branch = None
    sha = None
    for line in output.splitlines():
        if line.startswith("ref: ") and line.endswith("\tHEAD"):
            branch = line[len("ref: refs/heads/") : -len("\tHEAD")]
        elif line.endswith("\tHEAD"):
            sha = line.split("\t", 1)[0]
    if not branch or not sha:
        raise EngineeringError(
            f"{path.name}: git ls-remote returned no default branch for origin",
            exit_code=3,
        )
    if not workspace.git_ok(path, "cat-file", "-e", f"{sha}^{{commit}}", timeout=15):
        raise EngineeringError(
            f"{path.name}: remote default {branch}@{sha[:10]} is not fetched locally; "
            "fetch it before running release governance",
            exit_code=3,
        )
    return branch, sha


def _local_tags(path: Path) -> list[Tag]:
    result = workspace.git(
        path,
        "for-each-ref",
        "--format=%(refname:short)%00%(objectname)%00%(*objectname)%00%(creatordate:iso-strict)",
        "refs/tags",
        timeout=30,
    )
    if result.returncode != 0:
        return []
    tags: list[Tag] = []
    for line in result.stdout.splitlines():
        if not line:
            continue
        parts = line.split("\x00")
        if len(parts) < 4:
            continue
        name, object_sha, peeled_sha, date = parts[0], parts[1], parts[2], parts[3]
        sha = peeled_sha or object_sha
        local = bool(workspace.resolve_ref(path, f"refs/tags/{name}"))
        tags.append(
            Tag(
                name=name,
                sha=sha,
                date=date or None,
                version=parse_semver(name),
                local=local,
            )
        )
    return sorted(tags, key=lambda tag: tag.name)


def _online_tags(path: Path, local: list[Tag]) -> list[Tag]:
    output = _ls_remote(path, "--tags", "origin")
    refs: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        sha, ref = line.split("\t", 1)
        name = ref.removeprefix("refs/tags/")
        if name.endswith("^{}"):
            peeled[name[:-3]] = sha
        else:
            refs[name] = sha
    existing = {tag.name: tag for tag in local}
    tags: list[Tag] = []
    for name, sha in sorted(refs.items()):
        commit = peeled.get(name, sha)
        previous = existing.get(name)
        tags.append(
            Tag(
                name=name,
                sha=commit,
                date=previous.date if previous else None,
                version=parse_semver(name),
                local=workspace.git_ok(path, "cat-file", "-e", f"{commit}^{{commit}}", timeout=15),
            )
        )
    return tags


def open_repo(
    name: str,
    path: Path,
    config: EngineeringConfig,
    *,
    online: bool = False,
) -> GitRepo:
    notes: list[str] = []
    if online:
        for tag in _local_tags(path):
            if tag.sha and not tag.local:
                notes.append(f"tag {tag.name} does not resolve locally")
        branch, sha = _online_default(path)
        local_tags = _local_tags(path)
        tags = _online_tags(path, local_tags)
    else:
        branch = _default_branch_offline(path, config)
        sha = workspace.resolve_ref(path, f"refs/remotes/origin/{branch}")
        tags = _local_tags(path)
        if not sha:
            raise EngineeringError(
                f"{name}: origin/{branch} does not resolve to a commit", exit_code=3
            )
    if not workspace.git_ok(path, "cat-file", "-e", f"{sha}^{{commit}}", timeout=15):
        raise EngineeringError(
            f"{name}: default branch commit {sha[:10]} is not present locally", exit_code=3
        )
    for tag in tags:
        if tag.version is None:
            continue
        if not tag.local:
            notes.append(f"tag {tag.name}@{tag.sha[:10]} is not fetched locally")
    return GitRepo(
        name=name,
        path=path,
        default_branch=branch,
        default_sha=sha,
        tags=tags,
        notes=sorted(set(notes)),
    )


def discover_repo_paths(
    config: EngineeringConfig,
    selected: list[str] | None = None,
) -> list[tuple[str, Path]]:
    """Discover ``jcheng-*`` main checkouts under the configured workspace root.

    This is discovery, not an allow-list: a new repository is picked up without
    editing code. ``selected`` restricts the result and rejects unknown names.
    """
    root = config.workspace.root.resolve()
    if not root.is_dir():
        raise EngineeringError(f"workspace root does not exist: {root}", exit_code=2)
    requested = list(dict.fromkeys(selected or []))
    found: list[tuple[str, Path]] = []
    for entry in sorted(root.iterdir(), key=lambda path: path.name):
        if not entry.is_dir():
            continue
        if entry.name != ".github" and not entry.name.startswith("jcheng-"):
            continue
        if not (entry / ".git").exists():
            continue
        if entry.name in config.workspace.exclude_repos:
            continue
        top = workspace.top_level(entry)
        if top is None or top != entry.resolve():
            continue
        found.append((entry.name, entry))
    available = {name for name, _ in found}
    unknown = [name for name in requested if name not in available]
    if unknown:
        raise EngineeringError(
            "requested repositories are not discovered in the workspace: " + ", ".join(unknown),
            exit_code=2,
        )
    if requested:
        found = [item for item in found if item[0] in requested]
    if not found:
        raise EngineeringError(
            f"no trusted jcheng-* checkout found under {root}; "
            "pass --root to the ecosystem workspace",
            exit_code=3,
        )
    return found


def git_object_exists(path: Path, sha: str) -> bool:
    return workspace.git_ok(path, "cat-file", "-e", f"{sha}^{{commit}}", timeout=15)
