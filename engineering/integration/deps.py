"""Build the PR dependency graph.

An edge ``from -> to`` means **``from`` depends on ``to``** and ``from`` must not
merge before ``to``.  Every edge records whether it is a *declared* dependency
(from a committed contract or the ecosystem lock) or an inferred *candidate*.
Candidates are never presented as a formal contract.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from . import conflicts, facts
from .model import DEPENDENCY_KINDS, IntegrationDependency, PullRequestRecord

_CONTRACT_PATH_PREFIXES = (
    "ros2_ws/src/jcheng_interfaces/",
    "schemas/",
)
_CONTRACT_FILES = {
    "VERSION",
    "interface_manifest.json",
    "configs/contract.yaml",
    "locks/ecosystem.lock.yaml",
    "capability.yaml",
}
_CONSUMER_ROLES = {
    "capability",
    "operator-console",
    "task-orchestration",
    "navigation",
    "perception",
    "teleop-intent",
    "offline-learning",
    "device-library",
    "scenario-catalog",
    "simulation-plant",
}


def _repo_path(config: EngineeringConfig, repository: str) -> Path | None:
    candidate = config.workspace.root / repository
    return candidate if candidate.is_dir() else None


def _files(record: PullRequestRecord) -> set[str]:
    return {
        str(item.get("filename"))
        for item in record.changed_files
        if item.get("filename")
    }


def _touches_contract(files: set[str]) -> bool:
    return any(
        any(name.startswith(prefix) for prefix in _CONTRACT_PATH_PREFIXES)
        or name in ("VERSION", "interface_manifest.json")
        for name in files
    )


def _touches_pin(files: set[str]) -> bool:
    return bool(files & _CONTRACT_FILES)


def _overlap(left: set[str], right: set[str]) -> set[str]:
    return left & right


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 1.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _edge(
    dependent: PullRequestRecord,
    prerequisite: PullRequestRecord,
    kind: str,
    *,
    declared: bool,
    confidence: str,
    reason: str,
    evidence: list[dict[str, Any]],
) -> IntegrationDependency:
    return IntegrationDependency(
        from_repo=dependent.repository,
        from_pr=dependent.number,
        to_repo=prerequisite.repository,
        to_pr=prerequisite.number,
        kind=kind,
        declared=declared,
        confidence=confidence,
        evidence=evidence,
        reason=reason,
    )


def _stacked(config: EngineeringConfig, records: list[PullRequestRecord]) -> list[IntegrationDependency]:
    edges: list[IntegrationDependency] = []
    by_repo: dict[str, list[PullRequestRecord]] = {}
    for record in records:
        by_repo.setdefault(record.repository, []).append(record)
    for repo, items in sorted(by_repo.items()):
        path = _repo_path(config, repo)
        if path is None:
            continue
        for left, right in combinations(sorted(items, key=lambda item: item.number), 2):
            if left.head_sha == right.head_sha:
                continue
            # Check both directions: the child PR is not always the higher number.
            if conflicts.is_ancestor(path, left.head_sha, right.head_sha):
                dependent, prerequisite = right, left
            elif conflicts.is_ancestor(path, right.head_sha, left.head_sha):
                dependent, prerequisite = left, right
            else:
                continue
            edges.append(
                _edge(
                    dependent,
                    prerequisite,
                    "stacked",
                    declared=False,
                    confidence="high",
                    reason=(
                        f"{prerequisite.key} head {prerequisite.head_sha} is an ancestor of "
                        f"{dependent.key} head {dependent.head_sha}"
                    ),
                    evidence=[
                        {
                            "fact": "commit-ancestry",
                            "ancestor": prerequisite.head_sha,
                            "descendant": dependent.head_sha,
                            "source": "cached-git",
                        }
                    ],
                )
            )
    return edges


def _shared_files(config: EngineeringConfig, records: list[PullRequestRecord]) -> list[IntegrationDependency]:
    edges: list[IntegrationDependency] = []
    by_repo: dict[str, list[PullRequestRecord]] = {}
    for record in records:
        by_repo.setdefault(record.repository, []).append(record)
    for repo, items in sorted(by_repo.items()):
        for left, right in combinations(sorted(items, key=lambda item: item.number), 2):
            shared = _overlap(_files(left), _files(right))
            if not shared:
                continue
            # The newer PR must wait for the older one; same-repository merges
            # are serialized even when the changes are compatible.
            older, newer = sorted((left, right), key=lambda item: (item.created_at or "", item.number))
            if older.key == newer.key:
                older, newer = left, right
            edges.append(
                _edge(
                    newer,
                    older,
                    "shared-file",
                    declared=False,
                    confidence="medium",
                    reason=(
                        f"{newer.key} and {older.key} both modify {len(shared)} shared file(s); "
                        "same-repository merges must be serialized"
                    ),
                    evidence=[
                        {
                            "fact": "shared-files",
                            "files": sorted(shared),
                            "source": "github-api" if newer.evidence_source == "github-api" else "snapshot",
                        }
                    ],
                )
            )
            left_files, right_files = _files(left), _files(right)
            if left_files < right_files or right_files < left_files:
                superseded, superseding = (left, right) if left_files < right_files else (right, left)
                edges.append(
                    _edge(
                        superseded,
                        superseding,
                        "supersede-candidate",
                        declared=False,
                        confidence="low",
                        reason=(
                            f"{superseded.key} changes a strict subset of {superseding.key}'s files; "
                            "it may be superseded — a human must confirm intent"
                        ),
                        evidence=[
                            {
                                "fact": "changed-file-subset",
                                "subset": sorted(_files(superseded)),
                                "superset": sorted(_files(superseding)),
                                "source": "github-api"
                                if superseded.evidence_source == "github-api"
                                else "snapshot",
                            }
                        ],
                    )
                )
    return edges


def _cross_repo(config: EngineeringConfig, records: list[PullRequestRecord]) -> list[IntegrationDependency]:
    edges: list[IntegrationDependency] = []
    contract_prs = [
        record
        for record in records
        if record.repository == "jcheng-interfaces" and _touches_contract(_files(record))
    ]
    if not contract_prs:
        return edges
    for consumer in records:
        if consumer.repository == "jcheng-interfaces":
            continue
        files = _files(consumer)
        if not _touches_pin(files):
            continue
        for contract in contract_prs:
            edges.append(
                _edge(
                    consumer,
                    contract,
                    "cross-repo-contract",
                    declared=False,
                    confidence="medium",
                    reason=(
                        f"{consumer.key} changes a contract pin while {contract.key} "
                        "changes the contract authority; the authority must merge first"
                    ),
                    evidence=[
                        {
                            "fact": "contract-pin-and-authority",
                            "consumer_files": sorted(files & _CONTRACT_FILES),
                            "contract_pr": contract.key,
                            "source": "github-api"
                            if consumer.evidence_source == "github-api"
                            else "snapshot",
                        }
                    ],
                )
            )
    return edges


def _lock_order(config: EngineeringConfig, records: list[PullRequestRecord]) -> list[IntegrationDependency]:
    edges: list[IntegrationDependency] = []
    lock_prs = [record for record in records if "locks/ecosystem.lock.yaml" in _files(record)]
    if not lock_prs:
        return edges
    module_prs = [
        record
        for record in records
        if record.repository != "jcheng-system"
        and (_files(record) & {"VERSION", "capability.yaml"})
    ]
    for lock_pr in lock_prs:
        # Only order against modules the lock actually pins.
        path = _repo_path(config, lock_pr.repository)
        lock = facts.yaml_at(path, lock_pr.head_sha, "locks/ecosystem.lock.yaml") if path else None
        if not isinstance(lock, dict):
            continue
        modules = lock.get("modules") or {}
        if not isinstance(modules, dict):
            continue
        pinned = set(modules)
        for module_pr in module_prs:
            if module_pr.repository == lock_pr.repository:
                continue
            if pinned and module_pr.repository not in pinned:
                continue
            edges.append(
                _edge(
                    lock_pr,
                    module_pr,
                    "lock-order",
                    declared=False,
                    confidence="low",
                    reason=(
                        f"{lock_pr.key} updates the ecosystem lock; if it pins "
                        f"{module_pr.repository}'s version it depends on {module_pr.key}"
                    ),
                    evidence=[
                        {
                            "fact": "lock-and-module-version",
                            "lock_pr": lock_pr.key,
                            "module_pr": module_pr.key,
                            "source": "github-api"
                            if lock_pr.evidence_source == "github-api"
                            else "snapshot",
                        }
                    ],
                )
            )
    return edges


def build_dependencies(
    config: EngineeringConfig,
    records: list[PullRequestRecord],
    *,
    allow_local_git: bool = True,
) -> list[IntegrationDependency]:
    """Return every candidate or declared PR dependency, deterministically.

    ``allow_local_git=False`` is used for snapshot replay so the graph does not
    depend on whatever repository happens to be cloned next to the snapshot.
    """
    open_records = [record for record in records if record.state == "open"]
    edges: list[IntegrationDependency] = []
    if allow_local_git:
        edges.extend(_stacked(config, open_records))
    edges.extend(_shared_files(config, open_records))
    edges.extend(_cross_repo(config, open_records))
    if allow_local_git:
        edges.extend(_lock_order(config, open_records))

    deduped: dict[str, IntegrationDependency] = {}
    for edge in edges:
        if edge.kind not in DEPENDENCY_KINDS:  # pragma: no cover - defensive
            continue
        deduped.setdefault(edge.key, edge)
    return sorted(deduped.values(), key=lambda edge: edge.key)


def dependency_map(edges: list[IntegrationDependency]) -> dict[str, list[IntegrationDependency]]:
    """Map ``"repo#pr" -> outgoing edges`` (the PR depends on each target)."""
    mapping: dict[str, list[IntegrationDependency]] = {}
    for edge in edges:
        if edge.kind == "supersede-candidate":
            continue
        mapping.setdefault(f"{edge.from_repo}#{edge.from_pr}", []).append(edge)
    for value in mapping.values():
        value.sort(key=lambda edge: edge.key)
    return mapping
