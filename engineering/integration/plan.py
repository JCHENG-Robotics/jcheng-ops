"""Integration planner: DAG, topological order, waves and critical path.

Ordering edges only; ``supersede-candidate`` edges are reported but never used
to order work because intent is not proven.  Same-repository PRs are placed in
different waves even without an explicit edge, so the plan never proposes two
simultaneous merges into one branch.
"""

from __future__ import annotations


from .model import IntegrationDependency, IntegrationFinding, IntegrationPlan, PullRequestRecord

_ORDERING_KINDS = {
    "stacked",
    "shared-file",
    "cross-repo-contract",
    "lock-order",
    "declared",
}
_BLOCKING_TYPES = {
    "merge-conflict",
    "failed-ci",
    "missing-ci",
    "branch-protection-blocking",
    "contract-incompatibility",
    "ecosystem-lock-drift",
    "cross-repo-dependency-blocking",
}


def _node(record: PullRequestRecord) -> str:
    return record.key


def _find_cycles(nodes: list[str], edges: list[IntegrationDependency]) -> list[list[str]]:
    adjacency: dict[str, list[str]] = {node: [] for node in nodes}
    for edge in edges:
        source = f"{edge.from_repo}#{edge.from_pr}"
        target = f"{edge.to_repo}#{edge.to_pr}"
        if source in adjacency and target in adjacency:
            adjacency[source].append(target)

    cycles: list[list[str]] = []
    colour: dict[str, int] = {node: 0 for node in nodes}
    stack: list[str] = []

    def visit(node: str) -> None:
        colour[node] = 1
        stack.append(node)
        for neighbour in sorted(adjacency.get(node, [])):
            if colour.get(neighbour, 0) == 0:
                visit(neighbour)
            elif colour.get(neighbour) == 1:
                if neighbour in stack:
                    start = stack.index(neighbour)
                    cycle = stack[start:] + [neighbour]
                    if cycle not in cycles:
                        cycles.append(cycle)
        stack.pop()
        colour[node] = 2

    for node in sorted(nodes):
        if colour.get(node, 0) == 0:
            visit(node)
    return cycles


def _topological(nodes: list[str], edges: list[IntegrationDependency]) -> tuple[list[str], list[str]]:
    indegree = {node: 0 for node in nodes}
    adjacency: dict[str, list[str]] = {node: [] for node in nodes}
    for edge in edges:
        source = f"{edge.from_repo}#{edge.from_pr}"
        target = f"{edge.to_repo}#{edge.to_pr}"
        if source not in adjacency or target not in adjacency:
            continue
        # ``source`` depends on ``target``, so ``target`` must be processed first.
        if source not in adjacency[target]:
            adjacency[target].append(source)
            indegree[source] += 1
    ready = sorted(node for node in nodes if indegree[node] == 0)
    order: list[str] = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for dependent in sorted(adjacency.get(node, [])):
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                ready.append(dependent)
                ready.sort()
    remaining = sorted(node for node in nodes if node not in set(order))
    return order, remaining


def _waves(
    order: list[str],
    nodes: list[str],
    edges: list[IntegrationDependency],
    records: dict[str, PullRequestRecord],
) -> list[list[str]]:
    prereqs: dict[str, set[str]] = {node: set() for node in nodes}
    repo_of: dict[str, str] = {node: records[node].repository for node in nodes if node in records}
    for edge in edges:
        source = f"{edge.from_repo}#{edge.from_pr}"
        target = f"{edge.to_repo}#{edge.to_pr}"
        if source in prereqs and target in prereqs:
            prereqs[source].add(target)
    wave_of: dict[str, int] = {}
    waves: list[list[str]] = []
    # Nodes left out of the topological order (cycles) are appended last.
    for node in order:
        dep_waves = [wave_of[dep] for dep in sorted(prereqs[node]) if dep in wave_of]
        candidate = (max(dep_waves) + 1) if dep_waves else 0
        while True:
            if candidate >= len(waves):
                waves.append([])
            if not any(repo_of.get(existing) == repo_of.get(node) for existing in waves[candidate]):
                waves[candidate].append(node)
                wave_of[node] = candidate
                break
            candidate += 1
    return [sorted(wave) for wave in waves]


def _critical_path(
    nodes: list[str],
    edges: list[IntegrationDependency],
    records: dict[str, PullRequestRecord],
) -> list[str]:
    weight = {
        node: 1 + min(len(records[node].changed_files), 50) if node in records else 1 for node in nodes
    }
    prereqs: dict[str, set[str]] = {node: set() for node in nodes}
    for edge in edges:
        source = f"{edge.from_repo}#{edge.from_pr}"
        target = f"{edge.to_repo}#{edge.to_pr}"
        if source in prereqs and target in prereqs:
            prereqs[source].add(target)
    order, _ = _topological(nodes, edges)
    distance: dict[str, int] = {}
    previous: dict[str, str | None] = {}
    for node in order:
        best = 0
        chosen: str | None = None
        for dep in sorted(prereqs[node]):
            value = distance.get(dep, 0)
            if value > best:
                best = value
                chosen = dep
        distance[node] = weight.get(node, 1) + best
        previous[node] = chosen
    if not order:
        return []
    end = max(order, key=lambda node: (distance.get(node, 0), node))
    path: list[str] = []
    while end:
        path.append(end)
        end = previous.get(end)
    return list(reversed(path))


def build_plan(
    run_id: str,
    records: list[PullRequestRecord],
    edges: list[IntegrationDependency],
    findings: list[IntegrationFinding],
) -> IntegrationPlan:
    open_records = {record.key: record for record in records if record.state == "open"}
    nodes = sorted(open_records)
    ordering_edges = [edge for edge in edges if edge.kind in _ORDERING_KINDS]
    order, remaining = _topological(nodes, ordering_edges)
    cycles = _find_cycles(nodes, ordering_edges)
    waves = _waves(order, nodes, ordering_edges, open_records)
    # Cycle nodes are blocked, but they must still appear in the schedule so an
    # operator can see them. Place each in the earliest wave whose repository
    # is free, after the acyclic work.
    repo_of = {node: open_records[node].repository for node in open_records}
    for node in remaining:
        placed = False
        for wave in waves:
            if not any(repo_of.get(existing) == repo_of.get(node) for existing in wave):
                wave.append(node)
                placed = True
                break
        if not placed:
            waves.append([node])
    waves = [sorted(wave) for wave in waves]
    critical = _critical_path(nodes, ordering_edges, open_records)

    blocking: dict[str, list[str]] = {}
    for finding in findings:
        if finding.finding_type in _BLOCKING_TYPES and finding.pr_number:
            node = f"{finding.repository}#{finding.pr_number}"
            if node in open_records:
                blocking.setdefault(node, []).append(finding.finding_type)

    blocked = [
        {
            "node": node,
            "reasons": sorted(set(reasons)),
            "remediation_required": True,
        }
        for node, reasons in sorted(blocking.items())
    ]

    rationale: dict[str, str] = {}
    incoming: dict[str, list[IntegrationDependency]] = {}
    for edge in ordering_edges:
        source = f"{edge.from_repo}#{edge.from_pr}"
        incoming.setdefault(source, []).append(edge)
    for node in nodes:
        dependencies = sorted(
            {
                f"{edge.to_repo}#{edge.to_pr} ({edge.kind}{', candidate' if not edge.declared else ', declared'})"
                for edge in incoming.get(node, [])
            }
        )
        if dependencies:
            rationale[node] = "waits for " + ", ".join(dependencies)
        elif node in blocking:
            rationale[node] = (
                "has no ordering dependency, but must be remediated before it can merge: "
                + ", ".join(sorted(set(blocking[node])))
            )
        else:
            rationale[node] = "no declared or candidate dependency; placed in the earliest free repository slot"
    for node in remaining:
        rationale[node] = "excluded from the linear order by a dependency cycle; a human must break the cycle"
        if node not in {entry["node"] for entry in blocked}:
            blocked.append({"node": node, "reasons": ["dependency-cycle"], "remediation_required": True})

    return IntegrationPlan(
        run_id=run_id,
        nodes=nodes,
        edges=sorted(edges, key=lambda edge: edge.key),
        order=order,
        waves=waves,
        cycles=cycles,
        blocked=sorted(blocked, key=lambda item: item["node"]),
        critical_path=critical,
        rationale=rationale,
        rescan_required=bool(nodes),
        parallel_groups=[wave for wave in waves if len(wave) > 1],
    )
