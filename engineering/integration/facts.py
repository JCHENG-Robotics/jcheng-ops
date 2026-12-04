"""Fact extraction shared by observation and diagnosis.

These helpers read committed Git objects through :mod:`conflicts` and never
write to a target repository.  Observation stores their result on the PR
record so a snapshot can be replayed offline without the original clone.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import conflicts


def _version_tuple(value: Any) -> tuple[int, ...] | None:
    if value is None:
        return None
    parts = str(value).strip().lstrip("v").split(".")
    if len(parts) < 2:
        return None
    try:
        values = [int(part) for part in parts[:3]]
    except ValueError:
        return None
    while len(values) < 3:
        values.append(0)
    return tuple(values)


def yaml_at(path: Path, sha: str | None, relative: str) -> dict[str, Any] | None:
    text = conflicts.file_at(path, sha, relative)
    if text is None:
        return None
    try:
        import yaml
    except ImportError:  # pragma: no cover - environment guard
        return None
    try:
        data = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - unreadable input is reported as unknown
        return None
    return data if isinstance(data, dict) else None


def lock_regressions(
    repo_path: Path | None,
    base_sha: str | None,
    head_sha: str | None,
    changed_files: set[str],
) -> dict[str, Any]:
    """Return ``{"regressions": [...], "reason": str|None}``.

    Compares the PR lock with the target baseline lock.  A module version that
    moves backwards or an older ``created_at`` is a silent regression that a
    textual Git merge usually does not flag.
    """
    if "locks/ecosystem.lock.yaml" not in changed_files:
        return {"regressions": [], "reason": None, "evaluated": False}
    if repo_path is None:
        return {"regressions": [], "reason": "repository not available locally", "evaluated": False}
    head = yaml_at(repo_path, head_sha, "locks/ecosystem.lock.yaml")
    base = yaml_at(repo_path, base_sha, "locks/ecosystem.lock.yaml")
    if head is None or base is None:
        return {
            "regressions": [],
            "reason": "lock content unavailable at base or head",
            "evaluated": False,
        }
    regressions: list[dict[str, Any]] = []
    head_modules = head.get("modules")
    base_modules = base.get("modules")
    if not isinstance(head_modules, dict) or not isinstance(base_modules, dict):
        return {
            "regressions": [],
            "reason": "lock modules are missing or malformed; drift cannot be evaluated",
            "evaluated": False,
        }
    unparseable: list[str] = []
    for name in sorted(set(head_modules) & set(base_modules)):
        head_entry = head_modules.get(name) or {}
        base_entry = base_modules.get(name) or {}
        head_version = _version_tuple(head_entry.get("version"))
        base_version = _version_tuple(base_entry.get("version"))
        if head_version is None or base_version is None:
            unparseable.append(name)
            continue
        if head_version and base_version and head_version < base_version:
                regressions.append(
                    {
                        "fact": "locked-module-version-regression",
                        "module": name,
                        "base_version": base_entry.get("version"),
                        "head_version": head_entry.get("version"),
                        "base_commit": base_entry.get("commit"),
                        "head_commit": head_entry.get("commit"),
                        "source": "cached-git",
                    }
                )
    if unparseable:
        return {
            "regressions": regressions,
            "reason": "module versions unparseable for: " + ", ".join(sorted(unparseable)),
            "evaluated": False,
        }
    head_created = str(head.get("created_at") or "")
    base_created = str(base.get("created_at") or "")
    if head_created and base_created and head_created < base_created:
        regressions.append(
            {
                "fact": "lock-created-at-regression",
                "base": base_created,
                "head": head_created,
                "source": "cached-git",
            }
        )
    return {"regressions": regressions, "reason": None, "evaluated": True}


def contract_incompatibility(
    repo_path: Path | None,
    base_sha: str | None,
    head_sha: str | None,
    changed_files: set[str],
) -> dict[str, Any]:
    """Check a changed consumer pin against the interface version in its lock."""
    if "capability.yaml" not in changed_files and "locks/ecosystem.lock.yaml" not in changed_files:
        return {"fact": None, "reason": None, "evaluated": False}
    if repo_path is None:
        return {"fact": None, "reason": "repository not available locally", "evaluated": False}
    capability = yaml_at(repo_path, head_sha, "capability.yaml")
    lock = yaml_at(repo_path, head_sha, "locks/ecosystem.lock.yaml")
    if capability is None:
        return {"fact": None, "reason": "capability.yaml unavailable at head", "evaluated": False}
    contracts = capability.get("contracts") or capability.get("contract") or {}
    if not isinstance(contracts, dict):
        return {"fact": None, "reason": None, "evaluated": True}
    declared = contracts.get("interfaces") or {}
    if not isinstance(declared, dict):
        return {"fact": None, "reason": None, "evaluated": True}
    interface_range = declared.get("range") or declared.get("version") or declared.get("interfaces")
    contract_hash = declared.get("contract_hash") or contracts.get("contract_hash")
    if not interface_range or not contract_hash:
        return {"fact": None, "reason": None, "evaluated": True}
    locked_version = None
    if isinstance(lock, dict):
        repos = lock.get("repos") or {}
        interfaces = repos.get("jcheng-interfaces") if isinstance(repos, dict) else None
        if isinstance(interfaces, dict):
            locked_version = interfaces.get("version")
    if locked_version is None:
        return {"fact": None, "reason": "locked interface version unavailable", "evaluated": False}
    from ..util import version_in_range

    if not version_in_range(str(interface_range), str(locked_version)):
        return {
            "fact": {
                "fact": "declared-range-excludes-locked-version",
                "range": interface_range,
                "locked_interface_version": locked_version,
                "contract_hash": contract_hash,
                "source": "cached-git",
            },
            "reason": None,
            "evaluated": True,
        }
    return {"fact": None, "reason": None, "evaluated": True}
