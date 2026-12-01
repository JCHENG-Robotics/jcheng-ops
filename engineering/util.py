"""Small, dependency-free helpers shared by Engineering Ops.

The helpers deliberately avoid writing to any target repository. Callers pass
an explicit output directory under ``jcheng-ops``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".worktrees",
    "build",
    "install",
    "log",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    ".tox",
    "dist",
    "coverage",
    "htmlcov",
}


class EngineeringError(RuntimeError):
    """An expected, user-facing Engineering Ops failure."""

    def __init__(self, message: str, exit_code: int = 2) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def safe_relpath(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def iter_files(
    root: Path,
    suffixes: Sequence[str],
    *,
    exclude_dirs: Iterable[str] = SKIP_DIRS,
) -> list[Path]:
    """Return matching files under ``root`` in deterministic order."""
    excluded = set(exclude_dirs)
    wanted = {suffix.lower() for suffix in suffixes}
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in excluded)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() in wanted:
                found.append(path)
    return found


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def atomic_write_text(path: Path, text: str) -> None:
    """Write a file through a temporary sibling, then replace it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def run_command(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = 90,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a read-only command with a hard timeout and no shell."""
    merged = os.environ.copy()
    merged.update(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_OPTIONAL_LOCKS": "0",
        }
    )
    if env:
        merged.update(env)
    try:
        return subprocess.run(
            list(argv),
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=merged,
        )
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(
            list(argv),
            returncode=-9,
            stdout=exc.stdout or "",
            stderr=f"timeout after {timeout}s",
        )
    except OSError as exc:
        return subprocess.CompletedProcess(
            list(argv),
            returncode=-2,
            stdout="",
            stderr=str(exc),
        )


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def parse_version_tuple(value: str) -> tuple[int, ...] | None:
    """Parse a dotted version prefix; return None when not a version."""
    match = re.match(r"^(\d+(?:\.\d+){1,3})", str(value).strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def version_in_range(spec: str, version: str) -> bool:
    """Minimal range check for ``>=x,<y`` style declarations.

    This intentionally covers the ecosystem's declared range syntax only. A
    malformed or unsupported range returns False, which is reported as an
    unknown/attention item rather than silently treated as compatible.
    """
    target = parse_version_tuple(version)
    if target is None:
        return False
    clauses = [clause.strip() for clause in str(spec).split(",") if clause.strip()]
    if not clauses:
        return False
    for clause in clauses:
        match = re.match(r"^(>=|<=|==|>|<)(\d+(?:\.\d+){1,3})$", clause)
        if not match:
            return False
        operator, boundary_text = match.groups()
        boundary = parse_version_tuple(boundary_text)
        if boundary is None:
            return False
        width = max(len(target), len(boundary))
        left = target + (0,) * (width - len(target))
        right = boundary + (0,) * (width - len(boundary))
        if operator == ">=" and not left >= right:
            return False
        if operator == ">" and not left > right:
            return False
        if operator == "<=" and not left <= right:
            return False
        if operator == "<" and not left < right:
            return False
        if operator == "==" and not left == right:
            return False
    return True
