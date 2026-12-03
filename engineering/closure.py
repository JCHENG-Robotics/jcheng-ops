"""Trusted closure evidence verification (OPS-01 / M2.1).

Trust source: a registry-owned closure index committed in this repository
(Owner-approved baseline) plus evidence files under the fixed
``engineering/technical_debt/closure_evidence`` root. A caller may reference a
finding, but cannot designate its own evidence root, reviewer or approval.
Hash equality proves content consistency only, not truth or physical safety.
"""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
from pathlib import Path
from typing import Any

import yaml

OPS_ROOT = Path(__file__).resolve().parents[1]
TRUSTED_INDEX = OPS_ROOT / "engineering" / "technical_debt" / "closure_evidence.yaml"
EVIDENCE_ROOT = OPS_ROOT / "engineering" / "technical_debt" / "closure_evidence"
KINDS = {"reproduction", "independent_review", "regression_test"}


def _git_object(repo_root: Path, commit: str, relative: str) -> bytes | None:
    """Read a regular blob from a Git tree; reject symlink/submodule/tree."""
    try:
        listed = subprocess.run(
            ["git", "-C", str(repo_root), "ls-tree", "-z", commit, "--", relative],
            capture_output=True,
            check=False,
        )
        shown = subprocess.run(
            ["git", "-C", str(repo_root), "cat-file", "-p", f"{commit}:{relative}"],
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if listed.returncode != 0 or shown.returncode != 0 or not listed.stdout:
        return None
    # "<mode> <type> <object>\t<path>\0"
    try:
        meta = listed.stdout.split(b"\t", 1)[0].decode("ascii").split()
    except (IndexError, UnicodeDecodeError):
        return None
    if len(meta) != 3 or meta[0] not in {"100644", "100755"} or meta[1] != "blob":
        return None
    return shown.stdout


def load_trusted_index(
    path: Path | None = None,
    *,
    commit: str | None = None,
    repo_root: Path = OPS_ROOT,
) -> dict[str, Any]:
    """Load the registry-owned closure index from a Git baseline.

    Without an approved baseline commit, the index is empty (Needs Evidence).
    A local working-tree edit cannot become the formal trust source.
    """
    if commit:
        raw = _git_object(
            repo_root, commit, "engineering/technical_debt/closure_evidence.yaml"
        )
    else:
        raw = None
    if raw is None and path is not None:
        try:
            raw = path.read_bytes()
        except OSError:
            return {}
    if raw is None:
        return {}
    try:
        data = yaml.safe_load(raw.decode("utf-8")) or {}
    except (UnicodeDecodeError, yaml.YAMLError):
        return {}
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return {}
    entries = data.get("entries")
    return entries if isinstance(entries, dict) else {}


def _safe_root(root: Path) -> Path | None:
    try:
        info = root.lstat()
    except OSError:
        return None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        return None
    return root.resolve()


def _safe_read(root: Path, relative: str) -> bytes | None:
    """Walk components without following symlinks and read one regular file."""
    if not relative or Path(relative).is_absolute():
        return None
    current = root
    parts = [part for part in Path(relative).parts if part not in ("", ".")]
    if not parts or ".." in parts:
        return None
    for part in parts[:-1]:
        current = current / part
        try:
            info = current.lstat()
        except OSError:
            return None
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            return None
    final = current / parts[-1]
    try:
        info = final.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            return None
        fd = os.open(final, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            return handle.read()
    except OSError:
        return None
    finally:
        if fd >= 0:
            os.close(fd)


def verify_closure(
    reference: Any,
    *,
    fingerprint: str,
    repo: str,
    target_commit: str,
    index: dict[str, Any] | None = None,
    evidence_root: Path | None = None,
    trusted_commit: str | None = None,
    repo_root: Path = OPS_ROOT,
) -> tuple[bool, str]:
    """Validate a caller reference against the trusted index and evidence."""
    if not isinstance(reference, dict):
        return False, "closure reference is not an object"
    entries = (
        load_trusted_index(commit=trusted_commit, repo_root=repo_root)
        if index is None
        else index
    )
    entry = entries.get(fingerprint)
    if not isinstance(entry, dict):
        return False, "no trusted closure entry for fingerprint"
    if entry.get("repo") != repo:
        return False, "trusted repo mismatch"
    if entry.get("target_commit") != target_commit:
        return False, "trusted target commit mismatch"
    if not target_commit:
        return False, "target commit is missing"
    scope = entry.get("scope")
    if not isinstance(scope, str) or not scope.strip():
        return False, "trusted scope is missing"
    if entry.get("kind") not in KINDS:
        return False, "trusted closure kind is not accepted"
    approval = entry.get("approval")
    if not isinstance(approval, dict):
        return False, "trusted approval record is missing"
    if approval.get("decision") != "approved":
        return False, "trusted approval is not approved"
    if not str(approval.get("reviewer", "")).strip():
        return False, "trusted reviewer is missing"
    if not str(approval.get("review_id", "")).strip():
        return False, "trusted review_id is missing"

    evidence_rel = entry.get("evidence_path")
    if not isinstance(evidence_rel, str) or not evidence_rel:
        return False, "trusted evidence path is missing"
    if trusted_commit:
        if Path(evidence_rel).is_absolute() or ".." in Path(evidence_rel).parts:
            return False, "trusted evidence path is unsafe"
        evidence = _git_object(
            repo_root,
            trusted_commit,
            f"engineering/technical_debt/closure_evidence/{evidence_rel}",
        )
        if evidence is None:
            return False, "evidence is missing from the trusted Git baseline"
    else:
        root_dir = _safe_root(evidence_root or EVIDENCE_ROOT)
        if root_dir is None:
            return False, "trusted evidence root is missing or a symlink"
        evidence = _safe_read(root_dir, evidence_rel)
        if evidence is None:
            return False, "evidence is missing, unreadable, symlinked or unsafe"
    actual = "sha256:" + hashlib.sha256(evidence).hexdigest()
    if entry.get("evidence_sha256") != actual:
        return False, "evidence content hash does not match the trusted index"
    return True, "trusted index, content and approval verified"
