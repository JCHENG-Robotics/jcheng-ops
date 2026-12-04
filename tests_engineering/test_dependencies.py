"""Offline tests for the M2 repository dependency graph."""

from __future__ import annotations

import json
from pathlib import Path

from engineering import dependencies


def _package(name: str, *depends: str) -> str:
    deps = "".join(f"  <depend>{item}</depend>\n" for item in depends)
    return f"""<?xml version="1.0"?>
<package format="3">
  <name>{name}</name>
  <version>0.1.0</version>
{deps}</package>
"""


def _capability(interfaces: str | None = None, system_api: str | None = None) -> str:
    lines = ["schema_version: 1", "name: x", "version: 0.1.0"]
    if interfaces or system_api:
        lines.append("contract:")
        if interfaces:
            lines.append(f'  interfaces: "{interfaces}"')
            lines.append('  contract_hash: "sha256:deadbeef"')
        if system_api:
            lines.append(f'  system_api: "{system_api}"')
    return "\n".join(lines) + "\n"


def test_graph_from_ros_imports_and_contracts(repo_factory, config, tmp_path: Path) -> None:
    repo_factory(
        "jcheng-system",
        files={
            "package.xml": _package("jcheng_core", "jcheng_perception_msgs"),
            "ros2_ws/src/core/core.py": "import os\n",
            "pyproject.toml": '[project]\nname = "jcheng-system"\ndependencies = ["requests>=2", "numpy"]\n',
        },
    )
    repo_factory(
        "jcheng-perception",
        files={"package.xml": _package("jcheng_perception_msgs")},
    )
    repo_factory(
        "jcheng-mobile",
        files={"pkg/consumer.py": "import jcheng_core\n"},
    )
    repo_factory("jcheng-interfaces")
    repo_factory(
        "jcheng-studio",
        files={
            "capability.yaml": _capability(interfaces=">=0.8,<0.9", system_api=">=0.1,<0.2"),
            "package.json": '{"dependencies": {"react": "^18.0.0"}}\n',
        },
    )
    config.workspace.root = tmp_path

    graph = dependencies.build_graph(config)
    edges = {(edge["from"], edge["to"], edge["kind"]) for edge in graph["edges"]}
    assert ("jcheng-system", "jcheng-perception", "ros-package") in edges
    assert ("jcheng-mobile", "jcheng-system", "python-import") in edges
    assert ("jcheng-studio", "jcheng-interfaces", "declared-contract-interfaces") in edges
    assert ("jcheng-studio", "jcheng-system", "declared-system-api") in edges

    external = {(item["name"], item["kind"]) for item in graph["external"]}
    assert ("requests", "python") in external
    assert ("react", "npm") in external
    assert all(item["license_status"] == "unknown" for item in graph["external"])
    assert graph["cycles"] == []


def test_cycle_detection_positive(repo_factory, config, tmp_path: Path) -> None:
    repo_factory(
        "jcheng-system",
        files={
            "package.xml": _package("jcheng_core"),
            "pkg/a.py": "import jcheng_perception_msgs\n",
        },
    )
    repo_factory(
        "jcheng-perception",
        files={
            "package.xml": _package("jcheng_perception_msgs"),
            "pkg/b.py": "import jcheng_core\n",
        },
    )
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    assert len(graph["cycles"]) == 1
    assert sorted(graph["cycles"][0]) == ["jcheng-perception", "jcheng-system"]


def test_graph_is_deterministic(repo_factory, config, tmp_path: Path) -> None:
    repo_factory(
        "jcheng-system",
        files={
            "package.xml": _package("jcheng_core", "jcheng_perception_msgs"),
            "pyproject.toml": '[project]\nname = "x"\ndependencies = ["requests"]\n',
        },
    )
    repo_factory(
        "jcheng-perception",
        files={"package.xml": _package("jcheng_perception_msgs")},
    )
    config.workspace.root = tmp_path
    first = dependencies.build_graph(config)
    second = dependencies.build_graph(config)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert dependencies.graph_id(first) == dependencies.graph_id(second)


def test_tests_are_excluded_from_runtime_imports(repo_factory, config, tmp_path: Path) -> None:
    repo_factory(
        "jcheng-system",
        files={
            "package.xml": _package("jcheng_core"),
            "tests/test_consumer.py": "import jcheng_perception_msgs\n",
        },
    )
    repo_factory(
        "jcheng-perception",
        files={"package.xml": _package("jcheng_perception_msgs")},
    )
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    assert graph["edges"] == []


def test_vendored_ros_packages_are_labelled(repo_factory, config, tmp_path: Path) -> None:
    repo_factory(
        "jcheng-manipulation",
        files={"driver/ros_msgs/package.xml": _package("vendor_msgs")},
    )
    repo_factory(
        "jcheng-perception",
        files={"pkg/vendor_consumer.py": "from vendor_msgs.msg import State\n"},
    )
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    edges = {(edge["from"], edge["to"], edge["kind"]) for edge in graph["edges"]}
    assert ("jcheng-perception", "jcheng-manipulation", "vendor-package") in edges
    # A vendored dependency is not silently reported as an active repo contract.
    assert not any(
        edge["kind"] in ("ros-package", "python-import")
        and edge["to"] == "jcheng-manipulation"
        for edge in graph["edges"]
    )


def test_local_packages_take_precedence_over_foreign_package_names(
    repo_factory, config, tmp_path: Path
) -> None:
    repo_factory(
        "jcheng-manipulation",
        files={"package.xml": _package("app")},
    )
    repo_factory(
        "jcheng-studio",
        files={
            "app/__init__.py": "",
            "app/domain/visual.py": "x = 1\n",
            "main.py": "import app.domain.visual\n",
        },
    )
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    assert not [edge for edge in graph["edges"] if edge["to"] == "jcheng-manipulation"]


def test_dependency_graph_validates_against_schema(repo_factory, config, tmp_path: Path) -> None:
    jsonschema = __import__("pytest").importorskip("jsonschema")
    repo_factory("jcheng-system", files={"package.xml": _package("jcheng_core")})
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "dependency-graph.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(graph)


def test_taxonomy_outside_repositories_are_labelled(repo_factory, config, tmp_path: Path) -> None:
    repo_factory("jcheng-interfaces")
    repo_factory("jcheng-simulation", files={"capability.yaml": _capability(interfaces=">=0.8,<0.9")})
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    assert "jcheng-simulation" in graph["outside_graph_repositories"]
    outside = [edge for edge in graph["edges"] if edge["to"] == "jcheng-interfaces"]
    assert outside and all(edge["in_dependency_graph"] is False for edge in outside)


def test_package_name_collisions_are_reported(repo_factory, config, tmp_path: Path) -> None:
    repo_factory("repo-a", files={"package.xml": _package("dup_msgs")})
    repo_factory("repo-b", files={"package.xml": _package("dup_msgs")})
    repo_factory("repo-c", files={"pkg/user.py": "from dup_msgs.msg import X\n"})
    config.workspace.root = tmp_path
    graph = dependencies.build_graph(config)
    assert any("package name collision: dup_msgs" in item for item in graph["unknowns"])
    # First owner wins deterministically; the edge is not silently dropped.
    targets = {edge["to"] for edge in graph["edges"] if edge["from"] == "repo-c"}
    assert targets == {"repo-a"}
