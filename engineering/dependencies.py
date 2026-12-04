"""Repository-level dependency topology and cycle detection (M2).

Read-only.  Edges are derived from committed/working files:

* ROS ``package.xml`` package dependencies, collapsed to repositories through
  the package-name index;
* cross-repository Python imports (runtime code, tests excluded);
* declared ``capability.yaml`` contract/API ranges.

External packages are listed separately with license and vulnerability status
``unknown``.  The module never edits a manifest, lock or contract and never
imports a target repository.
"""

from __future__ import annotations

import ast
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import ParseError

from . import workspace
from .config import EngineeringConfig
from .util import sha256_text

SCHEMA = "dependency-graph.v1"
_SKIP_DIRS = {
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
    ".venv",
    "venv",
}
_TEST_DIRS = {"tests", "test", "tests_ros", "testing"}
_DEP_TAGS = ("depend", "exec_depend", "build_depend", "build_export_depend", "test_depend")
_REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9_.-]+)")
_STDLIB = set(getattr(__import__("sys"), "stdlib_module_names", ()))
_OUTSIDE_LAYERS = {"SIM", "BENCH", "RESEARCH"}


def _walk(root: Path, suffixes: tuple[str, ...] | None = None, *, include_tests: bool = False):
    for dirpath, dirnames, filenames in __import__("os").walk(root):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in _SKIP_DIRS and (include_tests or name not in _TEST_DIRS)
        )
        for name in sorted(filenames):
            if suffixes is not None and Path(name).suffix.lower() not in suffixes:
                continue
            if not include_tests and (name.startswith("test_") or name == "conftest.py"):
                continue
            yield Path(dirpath) / name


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


_VENDOR_PARTS = {"vendor", "driver", "sdk", "armpi", "third_party", "third-party"}


def _package_index(
    root: Path, repos: list[str]
) -> tuple[dict[str, str], dict[str, dict[str, Any]], list[str], set[str]]:
    """Map ROS package name -> repository, with per-repo package details."""
    index: dict[str, str] = {}
    packages: dict[str, dict[str, Any]] = {}
    vendor_packages: set[str] = set()
    unknown: list[str] = []
    for repo in repos:
        repo_root = root / repo
        if not repo_root.is_dir():
            continue
        for path in _walk(repo_root, (".xml",), include_tests=True):
            if path.name != "package.xml":
                continue
            try:
                tree = ET.parse(path)
            except (ParseError, OSError) as exc:
                unknown.append(f"{repo}:{path.relative_to(repo_root)}:{exc}")
                continue
            node = tree.getroot()
            name = (node.findtext("name") or "").strip()
            if not name:
                continue
            depends = sorted(
                {
                    (child.text or "").strip()
                    for tag in _DEP_TAGS
                    for child in node.findall(tag)
                    if (child.text or "").strip()
                }
            )
            relative = str(path.relative_to(repo_root))
            vendor = any(part.lower() in _VENDOR_PARTS for part in Path(relative).parts)
            existing = index.get(name)
            if existing is not None and existing != repo:
                unknown.append(
                    f"package name collision: {name} in {existing} and {repo}; first owner wins"
                )
            else:
                index[name] = repo
            if vendor:
                vendor_packages.add(name)
            packages.setdefault(repo, {})[name] = {
                "path": relative,
                "depends": depends,
                "vendor": vendor,
            }
    return index, packages, unknown, vendor_packages


def _module_repo(module: str, prefix_map: dict[str, str], package_index: dict[str, str]) -> str | None:
    top = module.split(".", 1)[0]
    if top in package_index:
        return package_index[top]
    for prefix, repo in prefix_map.items():
        if top == prefix or top.startswith(prefix + "_"):
            return repo
    return None


def _local_modules(root: Path, repo: str, package_index: dict[str, str]) -> set[str]:
    """Top-level modules that belong to this repository, not another one."""
    repo_root = root / repo
    names = {name for name, owner in package_index.items() if owner == repo}
    if not repo_root.is_dir():
        return names
    for dirpath, dirnames, filenames in __import__("os").walk(repo_root):
        dirnames[:] = sorted(name for name in dirnames if name not in _SKIP_DIRS)
        if "__init__.py" in filenames:
            names.add(Path(dirpath).name)
        for filename in filenames:
            if filename.endswith(".py") and not filename.startswith("test_") and filename != "conftest.py":
                names.add(Path(filename).stem)
    return names


def _python_imports(root: Path, repo: str) -> tuple[set[str], list[str]]:
    modules: set[str] = set()
    unknown: list[str] = []
    repo_root = root / repo
    if not repo_root.is_dir():
        return modules, unknown
    for path in _walk(repo_root, (".py",)):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, OSError) as exc:
            unknown.append(f"{repo}:{path.relative_to(repo_root)}:{exc}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    modules.add(node.module)
    return modules, unknown


def _declared_contracts(root: Path, repo: str) -> list[dict[str, Any]]:
    manifest = root / repo / "capability.yaml"
    data = _yaml(manifest) if manifest.is_file() else None
    if not data:
        return []
    contract = data.get("contract")
    if not isinstance(contract, dict):
        return []
    edges: list[dict[str, Any]] = []
    interfaces = contract.get("interfaces")
    if interfaces:
        edges.append(
            {
                "from": repo,
                "to": "jcheng-interfaces",
                "kind": "declared-contract-interfaces",
                "declared": True,
                "evidence": {"range": interfaces, "contract_hash": contract.get("contract_hash")},
            }
        )
    system_api = contract.get("system_api")
    if system_api:
        edges.append(
            {
                "from": repo,
                "to": "jcheng-system",
                "kind": "declared-system-api",
                "declared": True,
                "evidence": {"range": system_api},
            }
        )
    return edges


def _external(root: Path, repo: str, package_names: set[str]) -> list[dict[str, Any]]:
    external: list[dict[str, Any]] = []
    repo_root = root / repo
    if not repo_root.is_dir():
        return external

    def add(name: str, kind: str) -> None:
        name = name.strip()
        if not name or name in package_names or name.startswith("jcheng"):
            return
        external.append(
            {
                "name": name,
                "kind": kind,
                "declared_by": repo,
                "license_status": "unknown",
                "vulnerability_status": "unknown",
            }
        )

    pyproject = repo_root / "pyproject.toml"
    if pyproject.is_file():
        try:
            import tomllib

            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - unreadable metadata is not a dependency
            data = {}
        project = data.get("project") if isinstance(data, dict) else None
        if isinstance(project, dict):
            for value in project.get("dependencies", []) or []:
                match = _REQUIREMENT.match(str(value))
                if match:
                    add(match.group(1), "python")
    for requirements in sorted(repo_root.glob("requirements*.txt")):
        for line in requirements.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith(("-", "git+", "http")):
                continue
            match = _REQUIREMENT.match(line)
            if match:
                add(match.group(1), "python")
    package_json = repo_root / "package.json"
    if package_json.is_file():
        try:
            data = json.loads(package_json.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
        if isinstance(data, dict):
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                entries = data.get(section)
                if isinstance(entries, dict):
                    for name in entries:
                        add(str(name), "npm")
    for path in _walk(repo_root, (".xml",), include_tests=True):
        if path.name != "package.xml":
            continue
        try:
            node = ET.parse(path).getroot()
        except (ParseError, OSError):
            continue
        package_name = (node.findtext("name") or "").strip()
        if package_name:
            package_names.add(package_name)
        for tag in _DEP_TAGS:
            for child in node.findall(tag):
                name = (child.text or "").strip()
                if name and name not in package_names and not name.startswith("jcheng"):
                    add(name, "ros")
    return external


def _tarjan(nodes: list[str], adjacency: dict[str, list[str]]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: dict[str, bool] = {}
    stack: list[str] = []
    counter = [0]
    sccs: list[list[str]] = []

    def strongconnect(node: str) -> None:
        index[node] = counter[0]
        low[node] = counter[0]
        counter[0] += 1
        stack.append(node)
        on_stack[node] = True
        for neighbour in sorted(adjacency.get(node, [])):
            if neighbour not in index:
                strongconnect(neighbour)
                low[node] = min(low[node], low[neighbour])
            elif on_stack.get(neighbour):
                low[node] = min(low[node], index[neighbour])
        if low[node] == index[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack[member] = False
                component.append(member)
                if member == node:
                    break
            sccs.append(sorted(component))

    for node in sorted(nodes):
        if node not in index:
            strongconnect(node)
    return sccs


def build_graph(config: EngineeringConfig) -> dict[str, Any]:
    root = config.workspace.root.expanduser().resolve()
    repos = _repo_names(config)
    package_index, packages, unknowns, vendor_packages = _package_index(root, repos)
    prefix_map = {repo.replace("-", "_"): repo for repo in repos}
    edges: list[dict[str, Any]] = []
    external: list[dict[str, Any]] = []
    package_names = set(package_index)

    for repo in repos:
        repo_root = root / repo
        if not repo_root.is_dir():
            unknowns.append(f"{repo}: repository directory missing")
            continue
        for package, detail in sorted((packages.get(repo) or {}).items()):
            for dependency in detail.get("depends", []):
                target = package_index.get(dependency)
                if target is None or target == repo:
                    continue
                edges.append(
                    {
                        "from": repo,
                        "to": target,
                        "kind": "vendor-package" if dependency in vendor_packages else "ros-package",
                        "declared": True,
                        "evidence": {"package": package, "dependency": dependency},
                    }
                )
        modules, import_unknowns = _python_imports(root, repo)
        unknowns.extend(import_unknowns)
        local_modules = _local_modules(root, repo, package_index)
        for module in sorted(modules):
            if module.split(".", 1)[0] in local_modules:
                continue
            target = _module_repo(module, prefix_map, package_index)
            if target is None or target == repo:
                continue
            top = module.split(".", 1)[0]
            edges.append(
                {
                    "from": repo,
                    "to": target,
                    "kind": "vendor-package" if top in vendor_packages else "python-import",
                    "declared": True,
                    "evidence": {"module": module},
                }
            )
        edges.extend(_declared_contracts(root, repo))
        external.extend(_external(root, repo, package_names))

    # Deduplicate edges deterministically.
    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for edge in edges:
        if edge["to"] not in repos:
            continue
        key = (edge["from"], edge["to"], edge["kind"])
        if key in unique:
            existing = unique[key].setdefault("evidence", {})
            if isinstance(existing, dict):
                existing["occurrences"] = int(existing.get("occurrences", 1)) + 1
        else:
            unique[key] = edge
    ordered_edges = [unique[key] for key in sorted(unique)]

    layer_of = {repo: config.registry_entry(repo).layer for repo in repos}
    in_graph = {repo: layer_of.get(repo) not in _OUTSIDE_LAYERS for repo in repos}
    for edge in ordered_edges:
        edge["in_dependency_graph"] = bool(
            in_graph.get(edge["from"], True) and in_graph.get(edge["to"], True)
        )
    adjacency: dict[str, list[str]] = {repo: [] for repo in repos}
    for edge in ordered_edges:
        if edge["in_dependency_graph"]:
            adjacency[edge["from"]].append(edge["to"])
    sccs = _tarjan(repos, adjacency)
    cycles = [component for component in sccs if len(component) > 1 or component[0] in adjacency.get(component[0], [])]

    external_unique: dict[tuple[str, str], dict[str, Any]] = {}
    for item in external:
        key = (item["name"], item["kind"])
        if key in external_unique:
            declared = set(str(external_unique[key]["declared_by"]).split(","))
            declared.add(item["declared_by"])
            external_unique[key]["declared_by"] = ",".join(sorted(declared))
        else:
            external_unique[key] = item

    return {
        "schema_version": SCHEMA,
        "generated_at": None,
        "root_name": root.name,
        "repositories": [
            {
                "repository": repo,
                "layer": config.registry_entry(repo).layer,
                "packages": sorted((packages.get(repo) or {}).keys()),
                "edge_count": sum(1 for edge in ordered_edges if edge["from"] == repo),
                "source": "worktree",
                "in_dependency_graph": in_graph[repo],
                **{
                    key: workspace.metadata(root / repo).get(key)
                    for key in ("head", "branch", "dirty", "uncommitted")
                },
            }
            for repo in repos
        ],
        "edges": ordered_edges,
        "external": [external_unique[key] for key in sorted(external_unique)],
        "cycles": cycles,
        "sccs": sccs,
        "outside_graph_repositories": sorted(repo for repo in repos if not in_graph[repo]),
        "outside_graph_edges": [
            edge for edge in ordered_edges if not edge["in_dependency_graph"]
        ],
        "unknowns": sorted(set(unknowns)),
        "limitations": [
            "Edges come from manifests and Python imports; dynamic imports and HTTP calls that are not declared in capability.yaml are not inferred.",
            "External license and vulnerability status is unknown until a scanner is introduced.",
            "The graph is report-only; it does not edit a manifest, lock or contract.",
        ],
    }


def graph_id(graph: dict[str, Any]) -> str:
    material = json.dumps(
        {
            "edges": graph.get("edges"),
            "repositories": graph.get("repositories"),
            "external": [item.get("name") for item in graph.get("external", [])],
            "cycles": graph.get("cycles"),
            "unknowns": graph.get("unknowns"),
        },
        sort_keys=True,
    )
    return "DEP-" + sha256_text(material).removeprefix("sha256:")[:16]


def render_markdown(graph: dict[str, Any]) -> str:
    lines = [
        "# Ecosystem dependency graph",
        "",
        f"> graph `{graph_id(graph)}` · repositories **{len(graph['repositories'])}** · "
        f"edges **{len(graph['edges'])}** · cycles **{len(graph['cycles'])}**",
        "",
        "## Repositories",
        "",
        "| Repository | Layer | Packages | Outgoing edges |",
        "| --- | --- | --- | --- |",
    ]
    for repo in graph["repositories"]:
        lines.append(
            "| {repository} | {layer} | {packages} | {edge_count} |".format(
                repository=repo["repository"],
                layer=repo["layer"],
                packages=", ".join(repo["packages"]) or "—",
                edge_count=repo["edge_count"],
            )
        )
    lines.extend(["", "## Cross-repository edges", ""])
    if graph["edges"]:
        lines.append("| From | To | Kind | Evidence |")
        lines.append("| --- | --- | --- | --- |")
        for edge in graph["edges"]:
            lines.append(
                f"| {edge['from']} | {edge['to']} | {edge['kind']} | "
                f"`{json.dumps(edge['evidence'], sort_keys=True)}` |"
            )
    else:
        lines.append("_No cross-repository edge was detected._")
    lines.extend(["", "## Cycles", ""])
    if graph["cycles"]:
        for cycle in graph["cycles"]:
            lines.append("- " + " → ".join(cycle))
    else:
        lines.append("- none")
    lines.extend(["", "## External dependencies", ""])
    if graph["external"]:
        lines.append("| Name | Kind | Declared by | License | Vulnerability |")
        lines.append("| --- | --- | --- | --- | --- |")
        for item in graph["external"]:
            lines.append(
                f"| {item['name']} | {item['kind']} | {item['declared_by']} | "
                f"{item['license_status']} | {item['vulnerability_status']} |"
            )
    else:
        lines.append("- none")
    lines.extend(["", "## Unknowns", ""])
    lines.extend([f"- {item}" for item in graph["unknowns"]] or ["- none recorded"])
    lines.extend(["", "## Limitations", ""])
    lines.extend([f"- {item}" for item in graph["limitations"]])
    lines.append("")
    return "\n".join(lines)
