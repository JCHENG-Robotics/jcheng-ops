"""Owned, bounded run directories for Engineering Ops.

Every command that writes output gets a unique directory under the configured
Ops reports root. A directory is only treated as owned when it contains the
marker written here; foreign directories are never removed.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from pathlib import Path

from .util import EngineeringError, now_iso, run_command, write_json

OWNER = "jcheng-ops-engineering"
MARKER = ".engineering-run.json"
SCHEMA_VERSION = 1


def _nearest_existing(path: Path) -> Path:
    candidate = path
    while not candidate.exists() and candidate.parent != candidate:
        candidate = candidate.parent
    return candidate


def _git_top_level(path: Path) -> Path | None:
    """Return the worktree root if ``path`` is inside any Git repository."""
    result = run_command(
        ["git", "-C", str(_nearest_existing(path)), "rev-parse", "--show-toplevel"],
        timeout=10,
    )
    value = result.stdout.strip() if result.returncode == 0 else ""
    return Path(value).resolve() if value else None


def assert_output_root(output_root: Path, workspace_root: Path) -> None:
    """Reject an output root inside the workspace or any Git repository.

    ``reports_dir`` is configurable, so the read-only boundary must be enforced
    here rather than trusted from the default value.  Writing reports into a
    scanned business repository would violate ``BOUNDARIES.md``.
    """
    resolved = output_root.expanduser().resolve()
    workspace = workspace_root.expanduser().resolve()
    if resolved == workspace:
        raise EngineeringError(
            f"reports_dir {resolved} must not be the workspace root",
            exit_code=2,
        )
    top = _git_top_level(resolved)
    if top is not None:
        raise EngineeringError(
            f"reports_dir {resolved} is inside a Git repository ({top}); "
            "Ops output must stay outside every business repository",
            exit_code=2,
        )


def is_within(path: Path, root: Path) -> bool:
    try:
        resolved_path = path.resolve()
        resolved_root = root.resolve()
    except OSError:
        return False
    return resolved_path == resolved_root or resolved_root in resolved_path.parents


def claim_run_dir(base: Path, allowed_root: Path, *, command: str) -> Path:
    """Create a unique run directory under ``allowed_root``.

    ``base`` is the caller's requested location. If it already exists, a unique
    child is created, so two concurrent audits cannot overwrite each other.
    """
    allowed = allowed_root.expanduser().resolve()
    requested = base.expanduser().resolve()
    _assert_not_inside_git_repo(requested)
    if not is_within(requested, allowed):
        raise EngineeringError(
            f"output path {requested} is outside the authorized Ops reports root {allowed}",
            exit_code=2,
        )
    candidate = requested
    if candidate.exists():
        if not candidate.is_dir():
            raise EngineeringError(f"output path is not a directory: {candidate}", exit_code=2)
        candidate = requested / _unique_name(command)
    try:
        candidate.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        candidate = requested / _unique_name(command)
        try:
            candidate.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise EngineeringError(
                f"cannot claim a unique run directory under {requested}", exit_code=2
            ) from exc
    write_json(
        candidate / MARKER,
        {
            "schema_version": SCHEMA_VERSION,
            "owner": OWNER,
            "run_id": candidate.name,
            "command": command,
            "created_at": now_iso(),
            "base": str(requested.relative_to(allowed)) if is_within(requested, allowed) else ".",
        },
    )
    return candidate


def _assert_not_inside_git_repo(path: Path) -> None:
    top = _git_top_level(path)
    if top is not None:
        raise EngineeringError(
            f"output path {path} is inside a Git repository ({top}); "
            "Ops output must stay outside every business repository",
            exit_code=2,
        )


def _unique_name(command: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"run-{stamp}-{secrets.token_hex(3)}-{command}"


def assert_owned_run_dir(path: Path, allowed_root: Path) -> None:
    """Reject writes/deletes in a directory not created by Engineering Ops."""
    resolved = path.expanduser().resolve()
    if not is_within(resolved, allowed_root):
        raise EngineeringError(
            f"run directory {resolved} is outside the authorized root", exit_code=2
        )
    marker = resolved / MARKER
    if not marker.is_file():
        raise EngineeringError(
            f"run directory {resolved} has no Engineering Ops ownership marker", exit_code=2
        )
    import json

    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - ownership is a safety boundary
        raise EngineeringError(f"cannot read run marker in {resolved}: {exc}", exit_code=2) from exc
    if data.get("owner") != OWNER:
        raise EngineeringError(f"run directory {resolved} is not owned by Engineering Ops", exit_code=2)
