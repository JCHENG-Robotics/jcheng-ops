"""Configuration loading for Engineering Ops.

The registry is metadata for facts that cannot be derived from code (layer,
lifecycle, roles). It is not an allow-list: an unregistered repository is
discovered, marked ``unknown`` and reported, so new repositories join the
governance scope without editing a count.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any

from .util import EngineeringError

OPS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = OPS_ROOT / "configs" / "engineering.yaml"
DEFAULT_REPORTS_DIR = Path(
    os.environ.get("JCHENG_ENGINEERING_STATE", "~/.local/state/jcheng/engineering")
).expanduser()

DEFAULT_EXCLUDES = (
    ".worktrees",
    "jcheng-design",
    "jcheng-system-r5",
    "jcheng-system-v020",
    "261201_labpick",
    "jcheng-mobile-bench",
    "jcheng-ecosystem-bootstrap",
)
DEFAULT_PILOTS = (
    "jcheng-studio",
    "jcheng-applications",
    "jcheng-learning",
    "jcheng-system",
    "jcheng-interfaces",
)
DEFAULT_ACTIVITY_REPOSITORIES = (
    "jcheng-ops",
    "jcheng-system",
    "jcheng-interfaces",
    "jcheng-perception",
    "jcheng-mobile",
    "jcheng-learning",
    "jcheng-teleop",
    "jcheng-devices",
    "jcheng-scenarios",
    "jcheng-simulation",
    "jcheng-benchmark",
    "jcheng-studio",
    "jcheng-applications",
    "jcheng-research",
)
DEFAULT_ACTIVITY_STATE = Path(
    os.environ.get("JCHENG_AGENT_ACTIVITY_STATE", "~/.local/state/jcheng/agent-activity")
).expanduser()


@dataclass
class WorkspaceConfig:
    root: Path
    exclude_repos: tuple[str, ...] = DEFAULT_EXCLUDES
    exclude_dirs: tuple[str, ...] = (".git", ".worktrees", "node_modules", "build", "install", "log")
    active_days: int = 14
    residual_days: int = 7


@dataclass
class TargetConfig:
    mode: str = "remote-default"
    ref: str = "origin/main"
    default_branch: str = "main"
    stale_after_hours: int = 24


@dataclass
class RegistryEntry:
    layer: str
    lifecycle: str
    roles: list[str] = field(default_factory=list)


@dataclass
class PythonAnalyzerConfig:
    enabled: bool = True
    select: str = "F,E9"
    max_complexity: int | None = 15
    timeout_s: int = 90


@dataclass
class ToolAnalyzerConfig:
    enabled: bool = True
    timeout_s: int = 120


@dataclass
class AnalyzerConfig:
    python: PythonAnalyzerConfig = field(default_factory=PythonAnalyzerConfig)
    cpp: ToolAnalyzerConfig = field(default_factory=ToolAnalyzerConfig)
    typescript: ToolAnalyzerConfig = field(default_factory=ToolAnalyzerConfig)
    shell: ToolAnalyzerConfig = field(default_factory=lambda: ToolAnalyzerConfig(timeout_s=30))
    docs_enabled: bool = True
    architecture_enabled: bool = False
    contracts_enabled: bool = False


@dataclass
class BudgetConfig:
    max_files_per_repo: int = 5000
    max_seconds_per_repo: int = 180
    max_total_seconds: int = 900


@dataclass
class PriorityConfig:
    """Public weights for the report-only M3 priority model."""

    severity: dict[str, float] = field(
        default_factory=lambda: {"Critical": 5.0, "High": 4.0, "Medium": 3.0, "Low": 2.0, "Info": 1.0}
    )
    confidence: dict[str, float] = field(
        default_factory=lambda: {"high": 1.0, "medium": 0.7, "low": 0.4}
    )
    default_impact: float = 1.0
    effort_floor_days: float = 0.5


@dataclass
class IntegrationConfig:
    """Read-only Integration Governance thresholds.

    These are measurement thresholds, not merge authority.  Changing them
    changes what is *reported* as stale or abandoned, never what may merge.
    """

    stale_pr_days: int = 14
    abandoned_days: int = 30
    stale_branch_days: int = 30
    max_pages: int = 10
    worktree_root: Path = Path("~/jcheng/.worktrees").expanduser()


@dataclass
class AgentActivityConfig:
    """Recording and verification policy for the Agent Activity Registry.

    ``scan_repositories`` is the complete read scope. A repository not listed
    here is recorded as ``declared``/unknown and is never read from disk.
    """

    local_root: Path = DEFAULT_ACTIVITY_STATE
    shared_root: Path = OPS_ROOT / "activity" / "agents"
    workspace_alias: str = "jcheng-workspace"
    machine_alias: str = "operator-laptop"
    scan_repositories: tuple[str, ...] = DEFAULT_ACTIVITY_REPOSITORIES
    repository_paths: dict[str, str] = field(default_factory=dict)
    github_owner: str = "JCHENG-Robotics"
    github_token_file: Path = Path("~/.config/jcheng/github-token").expanduser()
    default_branch: str = "main"
    heartbeat_stale_seconds: int = 900
    heartbeat_interval_seconds: int = 15
    remote_stale_seconds: int = 3600
    display_timezone: str = "Asia/Shanghai"
    max_repositories_per_observe: int = 20


@dataclass
class EngineeringConfig:
    schema_version: int
    workspace: WorkspaceConfig
    target: TargetConfig
    registry: dict[str, RegistryEntry]
    analyzers: AnalyzerConfig
    budget: BudgetConfig
    pilot_repos: tuple[str, ...] = DEFAULT_PILOTS
    audit_dir: Path | None = None
    reports_dir: Path = DEFAULT_REPORTS_DIR
    debt_registry: Path = OPS_ROOT / "engineering" / "technical_debt" / "registry.yaml"
    registry_write_root: Path = OPS_ROOT / "engineering" / "technical_debt"
    repro_trust: Path = OPS_ROOT / "configs" / "repro_trust.yaml"
    integration: IntegrationConfig = field(default_factory=IntegrationConfig)
    priority: PriorityConfig = field(default_factory=PriorityConfig)
    activity: AgentActivityConfig = field(default_factory=AgentActivityConfig)

    def registry_entry(self, repo: str) -> RegistryEntry:
        return self.registry.get(
            repo,
            RegistryEntry(layer="unknown", lifecycle="unregistered", roles=[]),
        )


def _as_tuple(value: Any, default: tuple[str, ...]) -> tuple[str, ...]:
    if value is None:
        return default
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


def _path(value: Any, base: Path) -> Path:
    path = Path(str(value)).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def config_fingerprint(config: EngineeringConfig) -> str:
    """Hash the scan-policy-relevant configuration, not absolute paths."""
    import json

    from .util import sha256_text

    payload = {
        "target_mode": config.target.mode,
        "target_ref": config.target.ref,
        "python": {
            "enabled": config.analyzers.python.enabled,
            "select": config.analyzers.python.select,
            "max_complexity": config.analyzers.python.max_complexity,
        },
        "cpp": config.analyzers.cpp.enabled,
        "typescript": config.analyzers.typescript.enabled,
        "shell": config.analyzers.shell.enabled,
        "docs": config.analyzers.docs_enabled,
        "budget": {
            "max_files_per_repo": config.budget.max_files_per_repo,
            "max_seconds_per_repo": config.budget.max_seconds_per_repo,
            "max_total_seconds": config.budget.max_total_seconds,
        },
        "pilot_repos": list(config.pilot_repos),
        "exclude_repos": list(config.workspace.exclude_repos),
    }
    return sha256_text(json.dumps(payload, sort_keys=True))


def load_config(
    path: Path | str | None = None,
    *,
    root: Path | str | None = None,
    ops_root: Path = OPS_ROOT,
) -> EngineeringConfig:
    """Load a YAML config, falling back to safe defaults."""
    config_path = Path(path).expanduser() if path else (ops_root / "configs" / "engineering.yaml")
    workspace_root = Path(root).expanduser().resolve() if root else Path.cwd().resolve()
    data: dict[str, Any] = {}
    if config_path.is_file():
        try:
            import yaml
        except ImportError as exc:  # pragma: no cover - environment guard
            raise EngineeringError(
                "PyYAML is required to read configs/engineering.yaml; "
                "install it or run without a config file",
                exit_code=2,
            ) from exc
        try:
            loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - config errors are user-facing
            raise EngineeringError(f"cannot parse {config_path}: {exc}", exit_code=2) from exc
        if loaded is not None and not isinstance(loaded, dict):
            raise EngineeringError(f"{config_path} must contain a mapping", exit_code=2)
        data = loaded or {}

    schema_version = int(data.get("schema_version", 1))
    if schema_version != 1:
        raise EngineeringError(f"unsupported config schema_version {schema_version}", exit_code=2)

    workspace_data = data.get("workspace") or {}
    if workspace_data.get("root") not in (None, "", "auto"):
        workspace_root = _path(workspace_data["root"], ops_root)

    workspace = WorkspaceConfig(
        root=workspace_root,
        exclude_repos=_as_tuple(workspace_data.get("exclude_repos"), DEFAULT_EXCLUDES),
        exclude_dirs=_as_tuple(workspace_data.get("exclude_dirs"), WorkspaceConfig.exclude_dirs),
        active_days=int(workspace_data.get("active_days", 14)),
        residual_days=int(workspace_data.get("residual_days", 7)),
    )

    target_data = data.get("target") or {}
    target = TargetConfig(
        mode=str(target_data.get("default", target_data.get("mode", "remote-default"))),
        ref=str(target_data.get("ref", "origin/main")),
        default_branch=str(target_data.get("default_branch", "main")),
        stale_after_hours=int(target_data.get("stale_after_hours", 24)),
    )
    if target.mode not in ("remote-default", "cached-default", "locked-baseline", "worktree"):
        raise EngineeringError(f"unsupported target mode {target.mode!r}", exit_code=2)

    registry: dict[str, RegistryEntry] = {}
    for name, entry in (data.get("registry") or {}).items():
        if not isinstance(entry, dict):
            continue
        registry[str(name)] = RegistryEntry(
            layer=str(entry.get("layer", "unknown")),
            lifecycle=str(entry.get("lifecycle", "unregistered")),
            roles=[str(role) for role in entry.get("roles", [])],
        )

    analyzers_data = data.get("analyzers") or {}
    python_data = analyzers_data.get("python") or {}
    cpp_data = analyzers_data.get("cpp") or {}
    ts_data = analyzers_data.get("typescript") or {}
    shell_data = analyzers_data.get("shell") or {}
    analyzers = AnalyzerConfig(
        python=PythonAnalyzerConfig(
            enabled=bool(python_data.get("enabled", True)),
            select=str(python_data.get("select", "F,E9")),
            max_complexity=(
                int(python_data["max_complexity"])
                if python_data.get("max_complexity") is not None
                else None
            ),
            timeout_s=int(python_data.get("timeout_s", 90)),
        ),
        cpp=ToolAnalyzerConfig(
            enabled=bool(cpp_data.get("enabled", True)),
            timeout_s=int(cpp_data.get("timeout_s", 120)),
        ),
        typescript=ToolAnalyzerConfig(
            enabled=bool(ts_data.get("enabled", True)),
            timeout_s=int(ts_data.get("timeout_s", 120)),
        ),
        shell=ToolAnalyzerConfig(
            enabled=bool(shell_data.get("enabled", True)),
            timeout_s=int(shell_data.get("timeout_s", 30)),
        ),
        docs_enabled=bool(analyzers_data.get("docs", {}).get("enabled", True)),
        architecture_enabled=bool(analyzers_data.get("architecture", {}).get("enabled", False)),
        contracts_enabled=bool(analyzers_data.get("contracts", {}).get("enabled", False)),
    )

    budget_data = data.get("budget") or {}
    budget = BudgetConfig(
        max_files_per_repo=int(budget_data.get("max_files_per_repo", 5000)),
        max_seconds_per_repo=int(budget_data.get("max_seconds_per_repo", 180)),
        max_total_seconds=int(budget_data.get("max_total_seconds", 900)),
    )

    audit_dir_value = data.get("audit_dir")
    audit_dir = _path(audit_dir_value, ops_root) if audit_dir_value else Path(
        "~/JCHENG-AUDIT/2026-11-30"
    ).expanduser()
    reports_dir = _path(
        data.get("reports_dir", str(DEFAULT_REPORTS_DIR)),
        ops_root,
    )
    from .run_dir import assert_output_root

    assert_output_root(reports_dir, workspace.root)
    debt_registry = _path(
        data.get("debt_registry", "engineering/technical_debt/registry.yaml"),
        ops_root,
    )
    registry_write_root = _path(
        data.get("registry_write_root", "engineering/technical_debt"),
        ops_root,
    )
    repro_trust = _path(
        data.get("repro_trust", "configs/repro_trust.yaml"),
        ops_root,
    )

    integration_data = data.get("integration") or {}
    priority_data = data.get("priority") or {}
    priority = PriorityConfig(
        severity={
            str(key): float(value)
            for key, value in (priority_data.get("severity") or PriorityConfig().severity).items()
        },
        confidence={
            str(key): float(value)
            for key, value in (priority_data.get("confidence") or PriorityConfig().confidence).items()
        },
        default_impact=float(priority_data.get("default_impact", 1.0)),
        effort_floor_days=float(priority_data.get("effort_floor_days", 0.5)),
    )

    integration = IntegrationConfig(
        stale_pr_days=int(integration_data.get("stale_pr_days", 14)),
        abandoned_days=int(integration_data.get("abandoned_days", 30)),
        stale_branch_days=int(integration_data.get("stale_branch_days", 30)),
        max_pages=int(integration_data.get("max_pages", 10)),
        worktree_root=_path(integration_data.get("worktree_root", "~/jcheng/.worktrees"), ops_root),
    )
    activity_data = data.get("agent_activity") or {}
    activity = AgentActivityConfig(
        local_root=_path(
            activity_data.get("local_root", str(DEFAULT_ACTIVITY_STATE)),
            ops_root,
        ),
        shared_root=_path(activity_data.get("shared_root", "activity/agents"), ops_root),
        workspace_alias=str(activity_data.get("workspace_alias", "jcheng-workspace")),
        machine_alias=str(activity_data.get("machine_alias", "operator-laptop")),
        scan_repositories=_as_tuple(
            activity_data.get("scan_repositories"), DEFAULT_ACTIVITY_REPOSITORIES
        ),
        repository_paths={
            str(name): str(relative)
            for name, relative in (activity_data.get("repository_paths") or {}).items()
        },
        github_owner=str(activity_data.get("github_owner", "JCHENG-Robotics")),
        github_token_file=_path(
            activity_data.get("github_token_file", "~/.config/jcheng/github-token"),
            ops_root,
        ),
        default_branch=str(activity_data.get("default_branch", "main")),
        heartbeat_stale_seconds=int(activity_data.get("heartbeat_stale_seconds", 900)),
        heartbeat_interval_seconds=int(activity_data.get("heartbeat_interval_seconds", 15)),
        remote_stale_seconds=int(activity_data.get("remote_stale_seconds", 3600)),
        display_timezone=str(activity_data.get("display_timezone", "Asia/Shanghai")),
        max_repositories_per_observe=int(
            activity_data.get("max_repositories_per_observe", 20)
        ),
    )
    if not activity.workspace_alias or not activity.machine_alias:
        raise EngineeringError("agent_activity aliases must be non-empty", exit_code=2)

    return EngineeringConfig(
        schema_version=schema_version,
        workspace=workspace,
        target=target,
        registry=registry,
        analyzers=analyzers,
        budget=budget,
        pilot_repos=_as_tuple(data.get("pilot_repos"), DEFAULT_PILOTS),
        audit_dir=audit_dir,
        reports_dir=reports_dir,
        debt_registry=debt_registry,
        registry_write_root=registry_write_root,
        repro_trust=repro_trust,
        integration=integration,
        priority=priority,
        activity=activity,
    )
