"""M2 contract matrix.

Covers every repository manifest and the ecosystem lock, and classifies each
deviation as ``confirmed`` or ``baseline_stale``.  Compatibility comes from the
existing read-only Release Governance compatibility pass; this module does not
recompute a contract hash or edit a pin.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import workspace
from .config import EngineeringConfig
from .release.compatibility import run_compatibility
from .release.model import ReleaseReport
from .util import EngineeringError, sha256_text

SCHEMA = "contract-matrix.v1"
_DEVIATIONS = {"range-ok-hash-stale", "incompatible", "unknown"}


def _yaml(path: Path) -> dict[str, Any] | None:
    try:
        import yaml
    except ImportError:  # pragma: no cover
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    return data if isinstance(data, dict) else None


def _manifest_row(repo_root: Path, repo: str) -> dict[str, Any]:
    path = repo_root / "capability.yaml"
    row: dict[str, Any] = {
        "repository": repo,
        "manifest_present": path.is_file(),
        "manifest_status": "missing",
        "interfaces_range": None,
        "contract_hash": None,
        "system_api_range": None,
    }
    if not path.is_file():
        return row
    data = _yaml(path)
    if data is None:
        row["manifest_status"] = "invalid"
        return row
    if data.get("schema_version") != 1:
        row["manifest_status"] = "legacy"
    else:
        row["manifest_status"] = "valid"
    contract = data.get("contract")
    if isinstance(contract, dict):
        row["interfaces_range"] = contract.get("interfaces")
        row["contract_hash"] = contract.get("contract_hash")
        row["system_api_range"] = contract.get("system_api")
    return row


def _lock_entries(root: Path) -> tuple[dict[str, Any], dict[str, Any], str | None]:
    path = root / "jcheng-system" / "locks" / "ecosystem.lock.yaml"
    if not path.is_file():
        return {}, {}, "ecosystem lock is missing"
    data = _yaml(path)
    if not isinstance(data, dict):
        return {}, {}, "ecosystem lock is unreadable"
    repos = data.get("repos") if isinstance(data.get("repos"), dict) else {}
    modules = data.get("modules") if isinstance(data.get("modules"), dict) else {}
    return repos, modules, None


def _repo_names(config: EngineeringConfig) -> list[str]:
    names = set(config.registry)
    root = config.workspace.root
    if root.is_dir():
        for entry in sorted(root.iterdir()):
            if entry.name in config.workspace.exclude_repos or entry.name == ".worktrees":
                continue
            if entry.name == ".github" or (entry / ".git").exists():
                names.add(entry.name)
    return sorted(name for name in names if name not in config.workspace.exclude_repos)


def _compatibility(config: EngineeringConfig, online: bool) -> tuple[dict[str, Any] | None, str | None]:
    try:
        report: ReleaseReport = run_compatibility(config, online=online)
    except EngineeringError as exc:
        return None, str(exc)
    payload = report.to_dict()
    return payload, None


def _impact(
    config: EngineeringConfig,
    latest_tag: str | None,
    consumer_repos: list[str],
) -> dict[str, Any]:
    if not latest_tag:
        return {"status": "unknown", "reason": "no released interface tag", "changed_files": [], "consumers": consumer_repos}
    interfaces = config.workspace.root / "jcheng-interfaces"
    if not interfaces.is_dir():
        return {"status": "unknown", "reason": "interfaces checkout missing", "changed_files": [], "consumers": consumer_repos}
    head = workspace.resolve_ref(interfaces, "refs/remotes/origin/main") or "HEAD"
    result = workspace.git(
        interfaces,
        "diff",
        "--name-only",
        latest_tag,
        head,
        "--",
        "ros2_ws/src/jcheng_interfaces",
        "schemas",
        timeout=30,
    )
    if result.returncode != 0:
        return {
            "status": "unknown",
            "reason": (result.stderr or "git diff failed").strip()[:300],
            "changed_files": [],
            "consumers": consumer_repos,
        }
    files = sorted(line for line in result.stdout.splitlines() if line)
    return {
        "status": "changed" if files else "unchanged",
        "since_tag": latest_tag,
        "changed_files": files,
        "consumers": consumer_repos,
    }


def build_matrix(config: EngineeringConfig, *, online: bool = False) -> dict[str, Any]:
    root = config.workspace.root.expanduser().resolve()
    repos = _repo_names(config)
    lock_repos, lock_modules, lock_error = _lock_entries(root)
    compat, compat_error = _compatibility(config, online)
    compat_rows = {
        str(item.get("repository")): item
        for item in (compat or {}).get("repositories", [])
        if isinstance(item, dict)
    }

    rows: list[dict[str, Any]] = []
    for repo in repos:
        repo_root = root / repo
        entry = config.registry_entry(repo)
        roles = entry.roles
        lock_entry = lock_modules.get(repo) or lock_repos.get(repo)
        in_lock = isinstance(lock_entry, dict)
        not_applicable = (
            entry.lifecycle in ("frozen", "governance")
            or entry.layer in ("L0", "RESEARCH")
            or "research" in roles
        )
        if not repo_root.is_dir():
            classification = "not_applicable" if not_applicable else "baseline_stale"
            rows.append(
                {
                    "repository": repo,
                    "manifest_present": False,
                    "manifest_status": "missing",
                    "interfaces_range": None,
                    "contract_hash": None,
                    "system_api_range": None,
                    "compatibility_status": "unknown",
                    "compatibility_reason": "repository directory missing",
                    "in_lock": in_lock,
                    "lock_version": None,
                    "lock_commit": None,
                    "classification": classification,
                    "baseline_stale": classification == "baseline_stale",
                    "classification_reason": "repository directory missing",
                    "head": None,
                    "branch": None,
                    "worktree_dirty": False,
                }
            )
            continue
        meta = workspace.metadata(repo_root)
        dirty = bool(meta.get("dirty"))
        manifest = _manifest_row(repo_root, repo)
        if "contracts" in roles and manifest["manifest_status"] == "missing":
            # The contract authority publishes interface_manifest.json, not a
            # consumer capability.yaml.
            manifest["manifest_status"] = "authority"
        compat_entry = compat_rows.get(repo)
        status = compat_entry.get("status") if compat_entry else None
        reason = compat_entry.get("reason") if compat_entry else compat_error
        if manifest["manifest_status"] == "authority":
            status = "authority"
        elif manifest["manifest_status"] in ("missing", "invalid", "legacy"):
            status = status or manifest["manifest_status"]
        if status is None:
            status = "unknown"
        has_contract = bool(
            manifest["interfaces_range"]
            or manifest["contract_hash"]
            or manifest["system_api_range"]
            or in_lock
        )
        classification_reason = None
        if manifest["manifest_status"] == "authority":
            classification, classification_reason = "ok", "contract authority"
        elif manifest["manifest_status"] in ("invalid", "legacy"):
            classification = "baseline_stale"
            classification_reason = f"{manifest['manifest_status']} manifest dialect"
        elif manifest["manifest_status"] == "missing":
            if not_applicable:
                classification, classification_reason = "not_applicable", "no manifest required for this lifecycle/layer"
            else:
                classification = "baseline_stale"
                classification_reason = "manifest missing for a contract-bearing repository"
        elif compat is None:
            classification, classification_reason = "baseline_stale", "compatibility baseline unavailable"
        elif status in ("compatible", "no-contract"):
            classification, classification_reason = "ok", None
        elif status in _DEVIATIONS:
            classification, classification_reason = "confirmed", reason
        else:
            classification, classification_reason = "baseline_stale", reason or "unclassified"
        if dirty and has_contract and classification == "ok":
            classification = "baseline_stale"
            classification_reason = "contract-bearing worktree is dirty"
        rows.append(
            {
                **manifest,
                "compatibility_status": status,
                "compatibility_reason": reason,
                "in_lock": in_lock,
                "lock_version": lock_entry.get("version") if isinstance(lock_entry, dict) else None,
                "lock_commit": lock_entry.get("commit") if isinstance(lock_entry, dict) else None,
                "classification": classification,
                "classification_reason": classification_reason,
                "baseline_stale": classification == "baseline_stale",
                "head": meta.get("head"),
                "branch": meta.get("branch"),
                "worktree_dirty": dirty,
            }
        )

    contracts = [
        row for row in rows if row["interfaces_range"] or row["contract_hash"] or row["system_api_range"]
    ]
    lock_names = set(lock_modules) | set(lock_repos)
    repo_names = {row["repository"] for row in rows}
    lock_orphans = sorted(lock_names - repo_names)
    authority_roles = {"contracts", "runtime-authority", "safety", "motion"}
    out_of_lock = sorted(
        row["repository"]
        for row in contracts
        if row["repository"] not in lock_names
        and not (set(config.registry_entry(row["repository"]).roles) & authority_roles)
    )
    deviations = [
        row for row in rows if row["classification"] not in ("ok", "not_applicable")
    ]
    latest_tag = None
    if compat:
        latest = {
            item.get("latest_interfaces_tag")
            for item in compat.get("repositories", [])
            if isinstance(item, dict)
        }
        latest_tag = sorted(tag for tag in latest if tag)[-1] if any(latest) else None
    impact = _impact(
        config,
        latest_tag,
        sorted(row["repository"] for row in contracts),
    )

    return {
        "schema_version": SCHEMA,
        "matrix_id": "CM-" + sha256_text(
            json.dumps(
                {
                    "rows": [
                        {
                            "repository": row["repository"],
                            "status": row["compatibility_status"],
                            "manifest": row["manifest_status"],
                            "classification": row["classification"],
                            "dirty": row["worktree_dirty"],
                            "lock": row["in_lock"],
                        }
                        for row in rows
                    ]
                },
                sort_keys=True,
            )
        ).removeprefix("sha256:")[:16],
        "generated_at": None,
        "evidence_source": "release-compatibility+worktree-manifests" if compat else "worktree-manifests",
        "lock_error": lock_error,
        "compatibility_error": compat_error,
        "repositories": rows,
        "deviations": deviations,
        "out_of_lock": out_of_lock,
        "lock_orphans": lock_orphans,
        "impact": impact,
        "summary": {
            "repositories": len(rows),
            "valid_manifests": sum(1 for row in rows if row["manifest_status"] == "valid"),
            "invalid_manifests": sum(1 for row in rows if row["manifest_status"] == "invalid"),
            "legacy_manifests": sum(1 for row in rows if row["manifest_status"] == "legacy"),
            "missing_manifests": sum(1 for row in rows if row["manifest_status"] == "missing"),
            "authority_manifests": sum(1 for row in rows if row["manifest_status"] == "authority"),
            "in_lock": sum(1 for row in rows if row["in_lock"]),
            "out_of_lock": len(out_of_lock),
            "lock_orphans": len(lock_orphans),
            "deviations": len(deviations),
            "confirmed": sum(1 for row in rows if row["classification"] == "confirmed"),
            "baseline_stale": sum(1 for row in rows if row["classification"] == "baseline_stale"),
            "not_applicable": sum(1 for row in rows if row["classification"] == "not_applicable"),
            "dirty_worktrees": sum(1 for row in rows if row["worktree_dirty"]),
        },
        "limitations": [
            "Contract compatibility comes from the read-only Release Governance pass over committed Git objects.",
            "The matrix never edits a manifest, lock, tag or contract.",
            "A missing manifest for a non-consumer repository is reported, not treated as a pass.",
        ],
    }


def render_markdown(matrix: dict[str, Any]) -> str:
    lines = [
        "# Contract matrix",
        "",
        f"> matrix `{matrix['matrix_id']}` · source **{matrix['evidence_source']}** · "
        f"deviations **{matrix['summary']['deviations']}**",
        "",
        "| Repository | Manifest | Interfaces range | Contract hash | Compatibility | In lock | Classification |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in matrix["repositories"]:
        lines.append(
            "| {repo} | {manifest} | {range} | {hash} | {status} | {lock} | {classification} |".format(
                repo=row["repository"],
                manifest=row["manifest_status"],
                range=row["interfaces_range"] or "—",
                hash=(row["contract_hash"] or "—")[:22],
                status=row["compatibility_status"],
                lock="yes" if row["in_lock"] else "no",
                classification=row["classification"],
            )
        )
    lines.extend(["", "## Deviations", ""])
    if matrix["deviations"]:
        for row in matrix["deviations"]:
            lines.append(
                f"- `{row['repository']}`: {row['compatibility_status']} "
                f"({row['classification']}) — {row['compatibility_reason'] or 'no reason recorded'}"
            )
    else:
        lines.append("- none")
    lines.extend(["", "## Out of lock", ""])
    lines.extend([f"- `{name}`" for name in matrix["out_of_lock"]] or ["- none"])
    lines.extend(["", "## Contract-change impact", ""])
    impact = matrix["impact"]
    lines.append(f"- status: **{impact.get('status')}**")
    if impact.get("since_tag"):
        lines.append(f"- since tag: `{impact['since_tag']}`")
    if impact.get("changed_files"):
        lines.append("- changed contract files:")
        lines.extend([f"  - `{item}`" for item in impact["changed_files"]])
    lines.append(f"- consumers: {', '.join(impact.get('consumers', [])) or '—'}")
    lines.extend(["", "## Unknowns", ""])
    if matrix.get("lock_error"):
        lines.append(f"- {matrix['lock_error']}")
    if matrix.get("compatibility_error"):
        lines.append(f"- {matrix['compatibility_error']}")
    if not matrix.get("lock_error") and not matrix.get("compatibility_error"):
        lines.append("- none recorded")
    lines.extend(["", "## Limitations", ""])
    lines.extend([f"- {item}" for item in matrix["limitations"]])
    lines.append("")
    return "\n".join(lines)
