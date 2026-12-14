"""Unified Engineering Ops CLI.

Run from the ecosystem workspace root:

    python3 -m engineering discover
    python3 -m engineering audit --online
    python3 -m engineering debt import-audit --online

The CLI never writes to a target repository. Output defaults to an owned run
directory under ``~/.local/state/jcheng/engineering``, outside every business
repository.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .activity import cli as activity_cli
from .analyzers.architecture import ArchitectureAnalyzer
from .analyzers.contracts import ContractsAnalyzer
from .audit import create_manifest, prepare_targets, read_scan, run_audit, write_manifest
from .closure import load_trusted_index
from .trust import is_approved_baseline
from .compare import compare_snapshots
from .config import EngineeringConfig, load_config
from .debt import (
    import_audit,
    items as debt_items,
    load_registry,
    set_status,
    summary as debt_summary,
)
from .dependencies import build_graph as build_dependency_graph, render_markdown as render_dependencies_markdown
from .contract_matrix import build_matrix as build_contract_matrix, render_markdown as render_contract_matrix
from .cleanup import build_cleanup, render_markdown as render_cleanup_markdown
from .priority import build_priority, render_markdown as render_priority_markdown
from .quality_gate import evaluate_pr_gate, load_policy as load_quality_policy, render_markdown as render_ci_gate_markdown
from .trends import build_trends, ingest as ingest_trends, render_markdown as render_trends_markdown
from .discovery import discover
from .gate import baseline_from_snapshot, evaluate as evaluate_gate
from .health import build_snapshot
from .models import DiscoveryResult, HealthSnapshot
from .run_dir import claim_run_dir
from .release import (
    run_audit as run_release_audit,
    run_compatibility as run_release_compatibility,
    run_debt as run_release_debt,
    run_manifest as run_release_manifest,
    run_plan as run_release_plan,
    run_status as run_release_status,
    run_verify as run_release_verify,
)
from .repro import run_trusted_repro
from . import integration as integration_ops
from . import maturity as maturity_ops
from .integration import store as integration_store
from .integration.dispatch import assert_dispatch_authorized
from .integration.reporting import render_compare
from .reporting import (
    render_audit_markdown,
    render_compare_markdown,
    render_discovery_markdown,
    render_gate_markdown,
    render_health_markdown,
    render_release_audit_markdown,
    render_release_compatibility_markdown,
    render_release_debt_markdown,
    render_release_manifest_markdown,
    render_release_plan_markdown,
    render_release_status_markdown,
    render_release_verify_markdown,
    write_markdown,
)
from .util import EngineeringError, now_iso, sha256_file, write_json


def _workspace_root(config: EngineeringConfig) -> Path:
    root = config.workspace.root
    if root.name == "jcheng-ops" and (root.parent / "jcheng-system").is_dir():
        return root.parent
    return root


def _config(args: argparse.Namespace) -> EngineeringConfig:
    root = Path(args.root).expanduser().resolve() if getattr(args, "root", None) else None
    config = load_config(getattr(args, "config", None), root=root)
    if root is None and config.workspace.root.name == "jcheng-ops":
        parent = config.workspace.root.parent
        if (parent / "jcheng-system").is_dir():
            config.workspace.root = parent
    return config


def _out_dir(config: EngineeringConfig, value: str | None, prefix: str) -> Path:
    allowed = config.reports_dir.expanduser().resolve()
    if value:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = allowed / path
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = allowed / f"{stamp}-{prefix}"
    return claim_run_dir(path, allowed, command=prefix)


def _save_inventory(config: EngineeringConfig, discovery: DiscoveryResult, out_dir: Path) -> Path:
    path = out_dir / "inventory.json"
    write_json(path, discovery.to_dict())
    write_markdown(out_dir / "discovery.md", render_discovery_markdown(discovery))
    return path


def _analyzer_payload(result: Any) -> dict[str, Any]:
    return {
        "schema_version": "analyzer-result.v1",
        "analyzer": result.analyzer,
        "version": result.version,
        "status": result.status,
        "duration_ms": result.duration_ms,
        "coverage": result.coverage,
        "error": result.error,
        "findings": [finding.to_dict() for finding in result.findings],
    }


def _analyzer_markdown(title: str, result: Any) -> str:
    lines = [
        f"# {title}",
        "",
        f"- Analyzer: `{result.analyzer}`",
        f"- Status: **{result.status}**",
        f"- Findings: {len(result.findings)}",
        f"- Duration: {result.duration_ms} ms",
        "",
    ]
    if result.error:
        lines += [f"- Error: {result.error}", ""]
    if result.findings:
        lines += ["| Severity | Repository | Rule | File | Message |", "|---|---|---|---|---|"]
        for finding in result.findings:
            lines.append(
                f"| {finding.severity} | {finding.repo} | {finding.rule_id} | "
                f"{finding.file or '-'} | {finding.message[:160]} |"
            )
    return "\n".join(lines) + "\n"


def cmd_discover(args: argparse.Namespace) -> int:
    config = _config(args)
    discovery = discover(config, include_private=args.include_private)
    out_dir = _out_dir(config, args.out, "discover")
    path = _save_inventory(config, discovery, out_dir)
    print(f"discovered {len(discovery.repos)} repositories; inventory: {path}")
    print(f"worktrees: {json.dumps(discovery.worktree_summary, sort_keys=True)}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    config = _config(args)
    manifest, discovery = create_manifest(
        config,
        mode=args.target,
        repos=args.repo,
        online=args.online,
        all_repos=args.all,
    )
    out_dir = _out_dir(config, args.out, "audit")
    _save_inventory(config, discovery, out_dir)
    write_manifest(manifest, out_dir)
    previous_scan = None
    if args.changed_only:
        if not args.previous_scan:
            raise EngineeringError(
                "--changed-only requires --previous-scan with a complete baseline scan",
                exit_code=2,
            )
        previous_scan = read_scan(Path(args.previous_scan).expanduser())
    scan = run_audit(
        config,
        manifest,
        out_dir,
        online=args.online,
        changed_since=args.baseline if args.changed_only else None,
        previous_scan=previous_scan,
    )
    write_markdown(out_dir / "audit.md", render_audit_markdown(scan))
    print(f"scan {scan.scan_id} status={scan.status} findings={len(scan.findings)}")
    print(f"report: {out_dir / 'audit.md'}")
    if manifest.degraded:
        print("target manifest is degraded; see audit-manifest.json", file=sys.stderr)
    return 0 if scan.status == "complete" else 3


def cmd_architecture(args: argparse.Namespace) -> int:
    config = _config(args)
    root = _workspace_root(config)
    result = ArchitectureAnalyzer().run_ecosystem(root=root, scan_id="architecture", config=config)
    out_dir = _out_dir(config, args.out, "architecture")
    write_json(out_dir / "architecture.json", _analyzer_payload(result))
    write_markdown(
        out_dir / "architecture.md",
        _analyzer_markdown("Architecture boundary check (workspace scope)", result),
    )
    print(f"architecture status={result.status} findings={len(result.findings)}")
    print("scope: workspace worktree; the checker is report-only and is not a runtime proof")
    return 0 if result.status == "complete" else 3


def cmd_ci_gate(args: argparse.Namespace) -> int:
    config = _config(args)
    try:
        scan = read_scan(Path(args.scan).expanduser())
    except (OSError, ValueError) as exc:
        raise EngineeringError(f"cannot read scan: {exc}", exit_code=2) from exc
    baseline_path = Path(args.baseline).expanduser()
    if not baseline_path.is_file():
        raise EngineeringError(f"baseline not found: {baseline_path}", exit_code=2)
    try:
        baseline_payload = json.loads(baseline_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise EngineeringError(f"baseline is not valid JSON: {exc}", exit_code=2) from exc
    policy_path = Path(args.policy).expanduser() if args.policy else None
    policy = load_quality_policy(policy_path)
    advisory = None
    if getattr(args, "advisory", False):
        advisory = True
    if getattr(args, "enforce", False):
        advisory = False
    report = evaluate_pr_gate(
        scan,
        baseline_payload,
        policy,
        advisory=advisory,
        elapsed_seconds=args.elapsed_seconds,
        expired_waivers=_expired_waivers(config.workspace.root),
    )
    out_dir = _out_dir(config, args.out, "ci-gate")
    write_json(out_dir / "ci-gate.json", report)
    write_markdown(out_dir / "ci-gate.md", render_ci_gate_markdown(report))
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(
            f"ci-gate: mode={'advisory' if report['advisory'] else 'enforce'} "
            f"result={report['result']['result']} exit={report['exit_code']}"
            + (" degraded" if report["degraded"] else "")
        )
        print(f"report: {out_dir / 'ci-gate.md'}")
    return report["exit_code"]


def cmd_trends(args: argparse.Namespace) -> int:
    config = _config(args)
    index = Path(args.index).expanduser() if getattr(args, "index", None) else None
    if args.snapshot:
        ingest_result = ingest_trends(config, [Path(item).expanduser() for item in args.snapshot], index=index)
    else:
        ingest_result = None
    report = build_trends(config, index=index, min_cycles=args.min_cycles)
    out_dir = _out_dir(config, args.out, "trends")
    write_json(out_dir / "trends.json", report)
    write_markdown(out_dir / "trends.md", render_trends_markdown(report))
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        if ingest_result:
            print(
                f"trends ingest: added={len(ingest_result['added'])} "
                f"duplicates={len(ingest_result['skipped_duplicates'])} invalid={len(ingest_result['invalid'])}"
            )
        print(
            f"trends: status={report['status']} cycles={report['cycles']}/{report['min_cycles']}"
        )
        print(f"report: {out_dir / 'trends.md'}")
    return 0 if report["status"] == "known" else 3


def cmd_cleanup(args: argparse.Namespace) -> int:
    config = _config(args)
    if getattr(args, "execute", False):
        from .cleanup import assert_cleanup_authorized

        assert_cleanup_authorized(dry_run=False)
    report = build_cleanup(config, dry_run=True)
    out_dir = _out_dir(config, args.out, "cleanup")
    write_json(out_dir / "cleanup.json", report)
    write_markdown(out_dir / "cleanup.md", render_cleanup_markdown(report))
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        s = report["summary"]
        print(
            f"cleanup: candidates={s['candidates']} proposed={s['proposed']} "
            f"protected={s['protected']} dry_run=true"
        )
        print(f"report: {out_dir / 'cleanup.md'}")
    return 0


def cmd_priority(args: argparse.Namespace) -> int:
    config = _config(args)
    registry = Path(args.registry).expanduser() if getattr(args, "registry", None) else None
    report = build_priority(config, registry_path=registry)
    out_dir = _out_dir(config, args.out, "priority")
    write_json(out_dir / "priority.json", report)
    write_markdown(out_dir / "priority.md", render_priority_markdown(report))
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        s = report["summary"]
        print(f"priority: items={s['items']} known={s['known_scores']} unknown={s['unknown_scores']}")
        print(f"report: {out_dir / 'priority.md'}")
    return 0


def cmd_dependencies(args: argparse.Namespace) -> int:
    config = _config(args)
    graph = build_dependency_graph(config)
    if getattr(args, "stamp", False):
        graph["generated_at"] = now_iso()
    out_dir = _out_dir(config, args.out, "dependencies")
    write_json(out_dir / "dependencies.json", graph)
    write_markdown(out_dir / "dependencies.md", render_dependencies_markdown(graph))
    if getattr(args, "json", False):
        print(json.dumps(graph, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(
            f"dependencies: repos={len(graph['repositories'])} edges={len(graph['edges'])} "
            f"cycles={len(graph['cycles'])} external={len(graph['external'])}"
        )
        print(f"report: {out_dir / 'dependencies.md'}")
    return 3 if graph["unknowns"] else 0


def cmd_contract_matrix(args: argparse.Namespace) -> int:
    config = _config(args)
    matrix = build_contract_matrix(config, online=bool(getattr(args, "online", False)))
    if getattr(args, "stamp", False):
        matrix["generated_at"] = now_iso()
    out_dir = _out_dir(config, args.out, "contract-matrix")
    write_json(out_dir / "contract-matrix.json", matrix)
    write_markdown(out_dir / "contract-matrix.md", render_contract_matrix(matrix))
    if getattr(args, "json", False):
        print(json.dumps(matrix, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        s = matrix["summary"]
        print(
            f"contract-matrix: repos={s['repositories']} deviations={s['deviations']} "
            f"confirmed={s['confirmed']} baseline_stale={s['baseline_stale']} out_of_lock={s['out_of_lock']}"
        )
        print(f"report: {out_dir / 'contract-matrix.md'}")
    return 3 if (matrix.get("lock_error") or matrix.get("compatibility_error")) else 0


def cmd_contracts(args: argparse.Namespace) -> int:
    config = _config(args)
    root = _workspace_root(config)
    result = ContractsAnalyzer().run_ecosystem(root=root, scan_id="contracts", config=config)
    out_dir = _out_dir(config, args.out, "contracts")
    write_json(out_dir / "contracts.json", _analyzer_payload(result))
    write_markdown(
        out_dir / "contracts.md",
        _analyzer_markdown("Contract and ecosystem-lock check", result),
    )
    print(f"contracts status={result.status} findings={len(result.findings)}")
    print(f"coverage: {json.dumps(result.coverage, sort_keys=True)}")
    return 0 if result.status == "complete" else 3


def cmd_debt_list(args: argparse.Namespace) -> int:
    config = _config(args)
    path = Path(args.registry).expanduser() if args.registry else config.debt_registry
    registry = load_registry(path)
    current = debt_items(registry)
    if args.json:
        print(json.dumps([item.to_dict() for item in current], indent=2, ensure_ascii=False))
        return 0
    summary = debt_summary(registry)
    print(f"registry: {path}")
    print(f"total={summary['total']} by_status={summary['by_status']}")
    print(f"by_revalidation={summary['by_revalidation']}")
    print("| ID | Status | Severity | Repo | Revalidation | Title |")
    print("|---|---|---|---|---|---|")
    for item in current:
        print(
            f"| {item.debt_id} | {item.status} | {item.severity} | {item.repo} | "
            f"{item.revalidation_status} | {item.title[:100]} |"
        )
    return 0


def cmd_debt_show(args: argparse.Namespace) -> int:
    config = _config(args)
    path = Path(args.registry).expanduser() if args.registry else config.debt_registry
    for item in debt_items(load_registry(path)):
        if item.debt_id == args.id:
            print(json.dumps(item.to_dict(), indent=2, ensure_ascii=False))
            return 0
    raise EngineeringError(f"unknown debt id {args.id}", exit_code=2)


def cmd_debt_import(args: argparse.Namespace) -> int:
    config = _config(args)
    audit_dir = Path(args.audit_dir).expanduser() if args.audit_dir else config.audit_dir
    if audit_dir is None or not audit_dir.is_dir():
        raise EngineeringError(f"audit directory not found: {audit_dir}", exit_code=3)
    repos = args.repo or ["jcheng-system", "jcheng-studio", "jcheng-learning", "jcheng-teleop"]
    manifest, discovery = create_manifest(
        config,
        mode=args.target,
        repos=repos,
        online=args.online,
    )
    out_dir = _out_dir(config, args.out, "debt-import")
    _save_inventory(config, discovery, out_dir)
    write_manifest(manifest, out_dir)
    roots, errors = prepare_targets(config, manifest, out_dir, online=args.online)
    if errors:
        print(f"target preparation warnings: {errors}", file=sys.stderr)
    target_commits = {target.repo: target.commit for target in manifest.targets if target.commit}
    repro_results = None
    if args.allow_repro:
        verification = json.loads(
            (audit_dir / "reproduction" / "phase3_independent_verification.json").read_text(
                encoding="utf-8"
            )
        )
        repro_results = run_trusted_repro(
            audit_dir=audit_dir,
            target_roots=roots,
            target_commits=target_commits,
            verification=verification,
            trust_path=config.repro_trust,
            out_dir=out_dir,
        )
        print(
            "reproduction statuses: "
            + json.dumps(
                {audit_id: item.get("status") for audit_id, item in sorted(repro_results.items())},
                sort_keys=True,
            )
        )
    registry, imported = import_audit(
        config,
        audit_dir,
        roots,
        target_commits=target_commits,
        registry_path=Path(args.registry).expanduser() if args.registry else None,
        repro_results=repro_results,
    )
    summary = debt_summary(registry)
    write_json(out_dir / "debt-import.json", {"summary": summary, "items": [item.to_dict() for item in imported]})
    print(f"imported/revalidated {len(imported)} verified audit findings")
    print(json.dumps(summary, indent=2, sort_keys=True))
    if not args.allow_repro:
        print(
            "no external reproduction was executed; historical items are marked "
            "Historical Confirmed, not Currently Confirmed",
            file=sys.stderr,
        )
    return 0


def cmd_debt_set_status(args: argparse.Namespace) -> int:
    config = _config(args)
    path = Path(args.registry).expanduser() if args.registry else config.debt_registry
    registry = load_registry(path)
    closed_evidence = None
    if args.evidence:
        evidence_path = Path(args.evidence).expanduser()
        if not evidence_path.is_file():
            raise EngineeringError(f"closed evidence not found: {evidence_path}", exit_code=2)
        closed_evidence = {
            "path": evidence_path.name,
            "sha256": sha256_file(evidence_path),
            "kind": args.kind,
            "target_commit": args.target_commit,
        }
    item = set_status(
        registry,
        args.id,
        args.status,
        path=path,
        note=args.note or "",
        closed_evidence=closed_evidence,
        allowed_root=config.registry_write_root,
    )
    print(f"{item.debt_id}: {item.status}")
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    config = _config(args)
    scan_path = Path(args.scan).expanduser()
    if not scan_path.is_file():
        raise EngineeringError(f"scan not found: {scan_path}", exit_code=2)
    scan = read_scan(scan_path)
    inventory_path = Path(args.inventory).expanduser() if args.inventory else scan_path.parent / "inventory.json"
    if not inventory_path.is_file():
        raise EngineeringError(f"inventory not found: {inventory_path}", exit_code=2)
    discovery = DiscoveryResult.from_dict(json.loads(inventory_path.read_text(encoding="utf-8")))
    registry_path = Path(args.registry).expanduser() if args.registry else config.debt_registry
    registry = load_registry(registry_path)
    contracts = None
    architecture = None
    root = _workspace_root(config)
    if args.with_contracts:
        result = ContractsAnalyzer().run_ecosystem(root=root, scan_id="contracts", config=config)
        contracts = _analyzer_payload(result)
    if args.with_architecture:
        result = ArchitectureAnalyzer().run_ecosystem(root=root, scan_id="architecture", config=config)
        architecture = _analyzer_payload(result)
    snapshot = build_snapshot(
        scan,
        discovery,
        registry,
        contracts=contracts,
        architecture=architecture,
        config=config,
    )
    out_dir = _out_dir(config, args.out, "health")
    write_json(out_dir / "health.json", snapshot.to_dict())
    write_markdown(out_dir / "health.md", render_health_markdown(snapshot))
    print(f"health snapshot {snapshot.snapshot_id}; report: {out_dir / 'health.md'}")
    return 0 if scan.status == "complete" else 3


def cmd_compare(args: argparse.Namespace) -> int:
    left = HealthSnapshot.from_dict(json.loads(Path(args.left).read_text(encoding="utf-8")))
    right = HealthSnapshot.from_dict(json.loads(Path(args.right).read_text(encoding="utf-8")))
    closures = None
    if args.closures:
        closures = json.loads(Path(args.closures).expanduser().read_text(encoding="utf-8"))
    result = compare_snapshots(
        left,
        right,
        closures=closures,
        trusted_index=(
            load_trusted_index(commit=args.trust_baseline)
            if closures and is_approved_baseline(args.trust_baseline)
            else None
        ),
        trusted_commit=(
            args.trust_baseline
            if closures and is_approved_baseline(args.trust_baseline)
            else None
        ),
    )
    out_dir = _out_dir(_config(args), args.out, "compare")
    write_json(out_dir / "compare.json", result)
    write_markdown(out_dir / "compare.md", render_compare_markdown(result))
    print(
        f"new={result['findings']['new_count']} "
        f"not_observed={result['findings']['not_observed_count']} "
        f"needs_revalidation={result['findings']['needs_revalidation_count']} "
        f"verified_fixed={result['findings']['verified_fixed_count']} "
        f"persisting={result['findings']['persisting_count']}"
    )
    print(f"report: {out_dir / 'compare.md'}")
    return 0


def _expired_waivers(root: Path) -> list[str]:
    path = root / ".github" / "boundary-waivers.yaml"
    if not path.is_file():
        return []
    try:
        import yaml
    except ImportError:
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - a broken waiver file becomes a gate unknown
        return ["boundary-waivers.yaml is not parseable"]
    expired = []
    for entry in data.get("waivers", []) or []:
        if not isinstance(entry, dict):
            continue
        expires = entry.get("expires")
        if not expires:
            continue
        try:
            if date.fromisoformat(str(expires)) < date.today():
                expired.append(str(entry.get("id", "unknown-waiver")))
        except ValueError:
            expired.append(f"{entry.get('id', 'unknown-waiver')}: invalid expiry")
    return expired


def cmd_gate(args: argparse.Namespace) -> int:
    config = _config(args)
    scan = read_scan(Path(args.scan).expanduser())
    baseline = None
    baseline_ref = args.baseline or "none"
    if args.baseline:
        baseline_path = Path(args.baseline).expanduser()
        if not baseline_path.is_file():
            raise EngineeringError(f"baseline snapshot not found: {baseline_path}", exit_code=2)
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        if "finding_index" not in baseline or "baseline" not in baseline:
            raise EngineeringError(
                "gate baseline must be a health snapshot, not a raw scan",
                exit_code=2,
            )
    result = evaluate_gate(
        scan,
        baseline_from_snapshot(baseline) if baseline else None,
        baseline_ref=baseline_ref,
        block_severities=tuple(args.block or ("Critical", "High")),
        expired_waivers=_expired_waivers(_workspace_root(config)),
    )
    out_dir = _out_dir(config, args.out, "gate")
    write_json(out_dir / "gate.json", result.to_dict())
    write_markdown(out_dir / "gate.md", render_gate_markdown(result))
    print(f"gate result={result.result} exit={result.exit_code}")
    return result.exit_code


def cmd_report(args: argparse.Namespace) -> int:
    config = _config(args)
    snapshot = HealthSnapshot.from_dict(json.loads(Path(args.snapshot).read_text(encoding="utf-8")))
    out_dir = _out_dir(config, args.out, "report")
    write_markdown(out_dir / "health.md", render_health_markdown(snapshot))
    print(f"report: {out_dir / 'health.md'}")
    return 0


def _emit_maturity(payload: dict, output: str | None) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if output:
        path = maturity_ops.write_json(Path(output), payload)
        print(f"maturity: {json.dumps(payload.get('summary', {}), sort_keys=True)}")
        print(f"report: {path}")
    else:
        sys.stdout.write(text)


def cmd_maturity_inventory(args: argparse.Namespace) -> int:
    inventory = maturity_ops.run_inventory(
        Path(args.workspace),
        registry_dir=Path(args.registry_dir) if args.registry_dir else None,
    )
    if args.output:
        path = maturity_ops.write_json(Path(args.output), inventory)
        print(f"inventory: {inventory['count']} features -> {path}")
    else:
        sys.stdout.write(json.dumps(inventory, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return 0


def cmd_maturity_verify(args: argparse.Namespace) -> int:
    report = maturity_ops.run_verify(
        Path(args.workspace),
        schema_path=Path(args.schema) if args.schema else None,
        registry_dir=Path(args.registry_dir) if args.registry_dir else None,
        registry_commit=args.registry_commit,
    )
    _emit_maturity(report, args.output)
    # Advisory by default: warnings do not fail the command; only errors do.
    return 0 if report["summary"]["result"] != "fail" else 2


def cmd_maturity_render(args: argparse.Namespace) -> int:
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    out_dir = Path(args.output_dir).expanduser()
    en = out_dir / "feature-maturity-matrix.md"
    zh = out_dir / "feature-maturity-matrix.zh-CN.md"
    maturity_ops.write_text_output(en, maturity_ops.render_markdown(report, lang="en"))
    maturity_ops.write_text_output(zh, maturity_ops.render_markdown(report, lang="zh-CN"))
    print(f"matrix: {en}")
    print(f"matrix: {zh}")
    return 0


def _integration_observation(args: argparse.Namespace, config: EngineeringConfig):
    snapshot = None
    if getattr(args, "snapshot", None):
        snapshot = integration_ops.load_snapshot(Path(args.snapshot).expanduser())
    return integration_ops.observe(
        config,
        online=bool(getattr(args, "online", False)),
        snapshot=snapshot,
        repos=list(getattr(args, "repo", []) or []) or None,
        pr_refs=list(getattr(args, "pr", []) or []) or None,
        observed_at=getattr(args, "observed_at", None),
    )


def _integration_analysis(config: EngineeringConfig, observation, command: str):
    run_id = integration_ops.run_id_for(observation, command)
    return run_id, integration_ops.analyze(config, observation, run_id, observation.observed_at)


def _emit_integration(
    args: argparse.Namespace,
    config: EngineeringConfig,
    command: str,
    run,
    *,
    exit_code: int = 0,
) -> int:
    out_dir = _out_dir(config, getattr(args, "out", None), f"integration-{command}")
    paths = integration_store.write_run(out_dir, command, run)
    if getattr(args, "json", False):
        print(json.dumps(run.to_dict(), indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(
            f"integration {command}: run={run.run_id} inventory={len(run.inventory)} "
            f"findings={len(run.findings)} plan_nodes={len(run.plan.nodes) if run.plan else 0}"
        )
        print(f"report: {paths['markdown']}")
    return exit_code


def _scan_exit(observation) -> int:
    failures = [
        item
        for item in observation.unknowns
        if "open-pulls:" in item or item.endswith("-truncated")
    ]
    return 3 if failures else 0


def cmd_integration_scan(args: argparse.Namespace) -> int:
    config = _config(args)
    observation = _integration_observation(args, config)
    run = integration_ops.build_run(config, observation, command="scan")
    return _emit_integration(args, config, "scan", run, exit_code=_scan_exit(observation))


def cmd_integration_diagnose(args: argparse.Namespace) -> int:
    config = _config(args)
    observation = _integration_observation(args, config)
    _, analysis = _integration_analysis(config, observation, "diagnose")
    run = integration_ops.build_run(config, observation, command="diagnose", analysis=analysis)
    return _emit_integration(args, config, "diagnose", run, exit_code=_scan_exit(observation))


def cmd_integration_conflicts(args: argparse.Namespace) -> int:
    config = _config(args)
    observation = _integration_observation(args, config)
    _, analysis = _integration_analysis(config, observation, "conflicts")
    run = integration_ops.build_run(config, observation, command="conflicts", analysis=analysis)
    unverified = [
        record
        for record in observation.records
        if record.state == "open" and (record.conflict or {}).get("status") == "unknown"
    ]
    return _emit_integration(
        args, config, "conflicts", run, exit_code=3 if unverified else 0
    )


def cmd_integration_dependencies(args: argparse.Namespace) -> int:
    config = _config(args)
    observation = _integration_observation(args, config)
    dependencies = integration_ops.build_dependencies(
        config, observation.records, allow_local_git=observation.mode != "snapshot"
    )
    analysis = integration_ops.Analysis(dependencies=dependencies, findings=[], plan=None, health=None)
    run = integration_ops.build_run(config, observation, command="dependencies", analysis=analysis)
    return _emit_integration(args, config, "dependencies", run)


def cmd_integration_plan(args: argparse.Namespace) -> int:
    config = _config(args)
    observation = _integration_observation(args, config)
    _, analysis = _integration_analysis(config, observation, "plan")
    run = integration_ops.build_run(config, observation, command="plan", analysis=analysis)
    return _emit_integration(args, config, "plan", run)


def cmd_integration_dispatch(args: argparse.Namespace) -> int:
    config = _config(args)
    if getattr(args, "execute", False) and getattr(args, "dry_run", False):
        raise EngineeringError("--dry-run and --execute are mutually exclusive", exit_code=2)
    dry_run = not bool(getattr(args, "execute", False))
    assert_dispatch_authorized(dry_run=dry_run)
    observation = _integration_observation(args, config)
    run_id, analysis = _integration_analysis(config, observation, "dispatch")
    tasks = integration_ops.dispatch_tasks(config, analysis.findings, run_id)
    run = integration_ops.build_run(
        config, observation, command="dispatch", analysis=analysis, tasks=tasks
    )
    return _emit_integration(args, config, "dispatch", run)


def cmd_integration_verify(args: argparse.Namespace) -> int:
    config = _config(args)
    previous = integration_ops.load_snapshot(Path(args.previous).expanduser())
    observation = _integration_observation(args, config)
    run_id, analysis = _integration_analysis(config, observation, "verify")
    tasks, evidence = integration_ops.verify_run(
        config,
        previous,
        observation,
        created_at=observation.observed_at,
        current_findings=analysis.findings,
    )
    run = integration_ops.build_run(
        config,
        observation,
        command="verify",
        analysis=analysis,
        tasks=tasks,
        evidence=evidence,
    )
    close_states = integration_ops.close_states(run)
    out_dir = _out_dir(config, getattr(args, "out", None), "integration-verify")
    paths = integration_store.write_run(out_dir, "verify", run)
    integration_store.write_close_report(out_dir, run, close_states)
    if getattr(args, "json", False):
        print(json.dumps(run.to_dict(), indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(f"integration verify: run={run_id} evidence={len(evidence)}")
        print(f"report: {paths['markdown']}")
    if not evidence:
        print("integration verify: no evidence produced; nothing was verified", file=sys.stderr)
        return 3
    verdicts = {item.verdict for item in evidence}
    if "stale-evidence" in verdicts or "unknown" in verdicts or "still-blocked" in verdicts:
        return 3
    return 0


def cmd_integration_status(args: argparse.Namespace) -> int:
    config = _config(args)
    observation = _integration_observation(args, config)
    run_id, analysis = _integration_analysis(config, observation, "status")
    tasks = integration_ops.dispatch_tasks(config, analysis.findings, run_id)
    run = integration_ops.build_run(
        config, observation, command="status", analysis=analysis, tasks=tasks
    )
    return _emit_integration(args, config, "status", run, exit_code=_scan_exit(observation))


def cmd_integration_compare(args: argparse.Namespace) -> int:
    config = _config(args)
    left = _read_payload(args.left, "left integration run")
    right = _read_payload(args.right, "right integration run")
    if left is None or right is None:  # pragma: no cover - argparse requires both
        raise EngineeringError("both --left and --right are required", exit_code=2)
    payload = integration_ops.compare_runs(left, right)
    out_dir = _out_dir(config, getattr(args, "out", None), "integration-compare")
    write_json(out_dir / "integration-compare.json", payload)
    write_markdown(out_dir / "integration-compare.md", render_compare(payload))
    if getattr(args, "json", False):
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(f"integration compare: {json.dumps(payload['finding_status_counts'], sort_keys=True)}")
        print(f"report: {out_dir / 'integration-compare.md'}")
    return 0


def _release_stamp(args: argparse.Namespace) -> str | None:
    return now_iso() if getattr(args, "stamp", False) else None


def _read_payload(path: str | None, label: str) -> dict[str, Any] | None:
    if not path:
        return None
    value = Path(path).expanduser()
    if not value.is_file():
        raise EngineeringError(f"{label} input not found: {value}", exit_code=2)
    try:
        data = json.loads(value.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EngineeringError(f"{label} input is not valid JSON: {exc}", exit_code=2) from exc
    if not isinstance(data, dict):
        raise EngineeringError(f"{label} input must be a JSON object", exit_code=2)
    return data


def _emit_release(
    args: argparse.Namespace,
    config: EngineeringConfig,
    command: str,
    payload: dict[str, Any],
    renderer: Any,
    exit_code: int,
) -> int:
    out_dir = _out_dir(config, getattr(args, "out", None), f"release-{command}")
    json_path = out_dir / f"release-{command}.json"
    markdown_path = out_dir / f"release-{command}.md"
    write_json(json_path, payload)
    write_markdown(markdown_path, renderer(payload))
    if getattr(args, "json", False):
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        summary = payload.get("summary") or {}
        print(f"release {command}: {json.dumps(summary, sort_keys=True, ensure_ascii=False)}")
        print(f"report: {markdown_path}")
    return exit_code


def cmd_release_audit(args: argparse.Namespace) -> int:
    config = _config(args)
    report = run_release_audit(
        config,
        selected=args.repo,
        online=args.online,
        stamp=_release_stamp(args),
    )
    return _emit_release(
        args, config, "audit", report.to_dict(), render_release_audit_markdown, report.exit_code
    )


def cmd_release_debt(args: argparse.Namespace) -> int:
    config = _config(args)
    audit_payload = _read_payload(args.audit, "audit")
    report = run_release_debt(
        config,
        audit_payload=audit_payload,
        selected=args.repo,
        online=args.online,
        stamp=_release_stamp(args),
    )
    return _emit_release(
        args, config, "debt", report.to_dict(), render_release_debt_markdown, report.exit_code
    )


def cmd_release_plan(args: argparse.Namespace) -> int:
    config = _config(args)
    report = run_release_plan(
        config,
        audit_payload=_read_payload(args.audit, "audit"),
        debt_payload=_read_payload(args.debt, "debt"),
        compatibility_payload=_read_payload(args.compatibility, "compatibility"),
        selected=args.repo,
        online=args.online,
        channel=args.channel,
        stamp=_release_stamp(args),
    )
    return _emit_release(
        args, config, "plan", report.to_dict(), render_release_plan_markdown, report.exit_code
    )


def cmd_release_compatibility(args: argparse.Namespace) -> int:
    config = _config(args)
    report = run_release_compatibility(
        config,
        selected=args.repo,
        online=args.online,
        stamp=_release_stamp(args),
    )
    return _emit_release(
        args,
        config,
        "compatibility",
        report.to_dict(),
        render_release_compatibility_markdown,
        report.exit_code,
    )


def cmd_release_manifest(args: argparse.Namespace) -> int:
    config = _config(args)
    stamp = _release_stamp(args)
    release_date = args.release_date or (date.today().isoformat() if stamp else None)
    report = run_release_manifest(
        config,
        audit_payload=_read_payload(args.audit, "audit"),
        debt_payload=_read_payload(args.debt, "debt"),
        plan_payload=_read_payload(args.plan, "plan"),
        compatibility_payload=_read_payload(args.compatibility, "compatibility"),
        selected=args.repo,
        online=args.online,
        ecosystem_version=args.ecosystem_version,
        release_date=release_date,
        channel=args.channel,
        stamp=stamp,
    )
    return _emit_release(
        args,
        config,
        "manifest",
        report.to_dict(),
        render_release_manifest_markdown,
        report.exit_code,
    )


def cmd_release_verify(args: argparse.Namespace) -> int:
    config = _config(args)
    report = run_release_verify(
        config,
        Path(args.manifest).expanduser(),
        online=args.online,
        stamp=_release_stamp(args),
    )
    return _emit_release(
        args, config, "verify", report.to_dict(), render_release_verify_markdown, report.exit_code
    )


def cmd_release_status(args: argparse.Namespace) -> int:
    config = _config(args)
    report = run_release_status(
        config,
        selected=args.repo,
        online=args.online,
        stamp=_release_stamp(args),
    )
    return _emit_release(
        args, config, "status", report.to_dict(), render_release_status_markdown, report.exit_code
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jcheng-ops engineering",
        description="Host-side, read-only engineering governance for the JCHENG ecosystem.",
    )
    parser.add_argument("--version", action="version", version=f"engineering {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(target: argparse.ArgumentParser) -> None:
        target.add_argument("--root", help="ecosystem workspace root")
        target.add_argument("--config", help="path to configs/engineering.yaml")
        target.add_argument("--out", help="output directory (default: reports/engineering/<timestamp>-<cmd>)")

    discover_parser = sub.add_parser("discover", help="discover repositories and worktrees")
    add_common(discover_parser)
    discover_parser.add_argument("--include-private", action="store_true", help="include private copies (default: excluded)")
    discover_parser.set_defaults(func=cmd_discover)

    audit_parser = sub.add_parser("audit", help="run the read-only source audit")
    add_common(audit_parser)
    audit_parser.add_argument("--repo", action="append", help="restrict to a repository (repeatable)")
    audit_parser.add_argument("--all", action="store_true", help="scan every discovered repository")
    audit_parser.add_argument("--target", choices=("remote-default", "cached-default", "locked-baseline", "worktree"))
    audit_parser.add_argument("--online", action="store_true", help="read remote-default SHAs from GitHub")
    audit_parser.add_argument("--changed-only", action="store_true", help="skip repositories unchanged since --baseline")
    audit_parser.add_argument("--previous-scan", help="baseline scan.json used to inherit unchanged findings")
    audit_parser.add_argument("--baseline", default="origin/main", help="baseline ref for --changed-only")
    audit_parser.set_defaults(func=cmd_audit)

    architecture_parser = sub.add_parser("architecture", help="run the organization boundary checker")
    add_common(architecture_parser)
    architecture_parser.set_defaults(func=cmd_architecture)

    ci_gate_parser = sub.add_parser("ci-gate", help="advisory/enforce quality gate over an existing scan")
    add_common(ci_gate_parser)
    ci_gate_parser.add_argument("--scan", required=True, help="scan.json")
    ci_gate_parser.add_argument("--baseline", required=True, help="health snapshot baseline JSON")
    ci_gate_parser.add_argument("--policy", help="quality-gate policy YAML")
    mode = ci_gate_parser.add_mutually_exclusive_group()
    mode.add_argument("--advisory", action="store_true", help="never block (default from policy)")
    mode.add_argument("--enforce", action="store_true", help="return the gate exit code")
    ci_gate_parser.add_argument("--elapsed-seconds", type=float, help="measured CI duration")
    ci_gate_parser.add_argument("--json", action="store_true")
    ci_gate_parser.set_defaults(func=cmd_ci_gate)

    trends_parser = sub.add_parser("trends", help="append snapshot IDs and report comparable trends")
    add_common(trends_parser)
    trends_parser.add_argument("--snapshot", action="append", default=[], help="health-snapshot JSON to index")
    trends_parser.add_argument("--index", help="trend index path (default: reports/trends/index.jsonl)")
    trends_parser.add_argument("--min-cycles", type=int, default=3)
    trends_parser.add_argument("--json", action="store_true")
    trends_parser.set_defaults(func=cmd_trends)

    cleanup_parser = sub.add_parser("cleanup", help="report cleanup candidates (dry-run only)")
    add_common(cleanup_parser)
    cleanup_parser.add_argument("--dry-run", action="store_true", help="the only supported mode")
    cleanup_parser.add_argument("--execute", action="store_true", help="refused in M3")
    cleanup_parser.add_argument("--json", action="store_true")
    cleanup_parser.set_defaults(func=cmd_cleanup)

    priority_parser = sub.add_parser("priority", help="report-only debt priority ranking")
    add_common(priority_parser)
    priority_parser.add_argument("--registry", help="debt registry path")
    priority_parser.add_argument("--json", action="store_true")
    priority_parser.set_defaults(func=cmd_priority)

    dependencies_parser = sub.add_parser(
        "dependencies", help="build the cross-repository dependency graph and detect cycles"
    )
    add_common(dependencies_parser)
    dependencies_parser.add_argument("--json", action="store_true", help="print JSON to stdout")
    dependencies_parser.add_argument("--stamp", action="store_true", help="record generated_at")
    dependencies_parser.set_defaults(func=cmd_dependencies)

    matrix_parser = sub.add_parser(
        "contract-matrix", help="matrix of manifests, lock coverage and contract deviations"
    )
    add_common(matrix_parser)
    matrix_parser.add_argument("--online", action="store_true", help="refresh release tags read-only")
    matrix_parser.add_argument("--json", action="store_true")
    matrix_parser.add_argument("--stamp", action="store_true")
    matrix_parser.set_defaults(func=cmd_contract_matrix)

    contracts_parser = sub.add_parser("contracts", help="check manifests and the ecosystem lock")
    add_common(contracts_parser)
    contracts_parser.set_defaults(func=cmd_contracts)

    debt_parser = sub.add_parser("debt", help="technical-debt registry")
    debt_sub = debt_parser.add_subparsers(dest="debt_command", required=True)
    debt_list = debt_sub.add_parser("list", help="list registered debt")
    add_common(debt_list)
    debt_list.add_argument("--registry")
    debt_list.add_argument("--json", action="store_true")
    debt_list.set_defaults(func=cmd_debt_list)
    debt_show = debt_sub.add_parser("show", help="show one debt item")
    add_common(debt_show)
    debt_show.add_argument("id")
    debt_show.add_argument("--registry")
    debt_show.set_defaults(func=cmd_debt_show)
    debt_import = debt_sub.add_parser("import-audit", help="import verified historical findings")
    add_common(debt_import)
    debt_import.add_argument("--audit-dir")
    debt_import.add_argument("--repo", action="append")
    debt_import.add_argument("--target", choices=("remote-default", "cached-default", "locked-baseline", "worktree"))
    debt_import.add_argument("--online", action="store_true")
    debt_import.add_argument("--allow-repro", action="store_true", help="run the trusted isolated reproduction suite")
    debt_import.add_argument("--registry")
    debt_import.set_defaults(func=cmd_debt_import)
    debt_status = debt_sub.add_parser("set-status", help="transition a debt item")
    add_common(debt_status)
    debt_status.add_argument("id")
    debt_status.add_argument("status", choices=("Discovered", "Confirmed", "Planned", "In Progress", "Verification", "Resolved", "Accepted Risk", "Deferred", "False Positive"))
    debt_status.add_argument("--note")
    debt_status.add_argument("--evidence", help="closed evidence file (required for Resolved)")
    debt_status.add_argument(
        "--kind",
        choices=("reproduction", "target_commit_scan", "regression_test", "independent_review"),
        default="regression_test",
        help="closed evidence kind (required for Resolved)",
    )
    debt_status.add_argument("--target-commit", help="target commit for Resolved closure")
    debt_status.add_argument("--registry")
    debt_status.set_defaults(func=cmd_debt_set_status)

    health_parser = sub.add_parser("health", help="build a health snapshot")
    add_common(health_parser)
    health_parser.add_argument("--scan", required=True)
    health_parser.add_argument("--inventory")
    health_parser.add_argument("--registry")
    health_parser.add_argument("--with-contracts", action="store_true")
    health_parser.add_argument("--with-architecture", action="store_true")
    health_parser.set_defaults(func=cmd_health)

    compare_parser = sub.add_parser("compare", help="compare two health snapshots")
    add_common(compare_parser)
    compare_parser.add_argument("--from", dest="left", required=True)
    compare_parser.add_argument("--to", dest="right", required=True)
    compare_parser.add_argument("--closures", help="fingerprint -> closure evidence JSON")
    compare_parser.add_argument(
        "--trust-baseline",
        help="Owner-approved Ops commit containing closure_evidence.yaml",
    )
    compare_parser.set_defaults(func=cmd_compare)

    gate_parser = sub.add_parser("gate", help="evaluate new findings against a baseline")
    add_common(gate_parser)
    gate_parser.add_argument("--scan", required=True)
    gate_parser.add_argument("--baseline", help="baseline health snapshot JSON")
    gate_parser.add_argument("--block", action="append", choices=("Critical", "High", "Medium", "Low", "Info"))
    gate_parser.set_defaults(func=cmd_gate)

    report_parser = sub.add_parser("report", help="render a health snapshot as Markdown")
    add_common(report_parser)
    report_parser.add_argument("--snapshot", required=True)
    report_parser.set_defaults(func=cmd_report)

    maturity_parser = sub.add_parser(
        "maturity", help="read-only feature-maturity audit and matrix generation")
    maturity_sub = maturity_parser.add_subparsers(dest="maturity_command", required=True)

    inv = maturity_sub.add_parser("inventory", help="list registered features")
    inv.add_argument("--workspace", required=True, help="ecosystem workspace root")
    inv.add_argument("--registry-dir", help="directory of registry YAML files")
    inv.add_argument("--output", help="write JSON here (default: stdout)")
    inv.set_defaults(func=cmd_maturity_inventory)

    ver = maturity_sub.add_parser("verify", help="validate registries and advancement rules")
    ver.add_argument("--workspace", required=True, help="ecosystem workspace root")
    ver.add_argument("--schema", help="feature-registry schema path")
    ver.add_argument("--registry-dir", help="directory of registry YAML files")
    ver.add_argument("--registry-commit", help="commit that contains the registry (self-reference check)")
    ver.add_argument("--output", help="write JSON here (default: stdout)")
    ver.set_defaults(func=cmd_maturity_verify)

    ren = maturity_sub.add_parser("render", help="render a verification report as a matrix")
    ren.add_argument("--report", required=True, help="verification report JSON")
    ren.add_argument("--output-dir", required=True, help="directory for the EN/ZH matrices")
    ren.set_defaults(func=cmd_maturity_render)

    release_parser = sub.add_parser(
        "release", help="read-only ecosystem release governance"
    )
    release_sub = release_parser.add_subparsers(dest="release_command", required=True)

    def add_release_common(target: argparse.ArgumentParser) -> None:
        add_common(target)
        target.add_argument("--repo", action="append", help="restrict to a repository (repeatable)")
        target.add_argument("--online", action="store_true", help="refresh facts with git ls-remote")
        target.add_argument("--json", action="store_true", help="print the JSON report to stdout")
        target.add_argument("--stamp", action="store_true", help="write a generated_at timestamp")

    release_audit = release_sub.add_parser("audit", help="per-repository release declarations")
    add_release_common(release_audit)
    release_audit.set_defaults(func=cmd_release_audit)

    release_debt = release_sub.add_parser("debt", help="measure release debt since the latest tag")
    add_release_common(release_debt)
    release_debt.add_argument("--audit", help="release audit JSON (default: recompute)")
    release_debt.set_defaults(func=cmd_release_debt)

    release_plan = release_sub.add_parser("plan", help="recommend the next SemVer bump")
    add_release_common(release_plan)
    release_plan.add_argument("--audit", help="release audit JSON")
    release_plan.add_argument("--debt", help="release debt JSON")
    release_plan.add_argument("--compatibility", help="compatibility JSON")
    release_plan.add_argument(
        "--channel",
        choices=(
            "development",
            "experimental",
            "release-candidate",
            "stable",
            "dev",
            "rc",
        ),
        default="stable",
        help="formal channel (dev and rc are accepted aliases)",
    )
    release_plan.set_defaults(func=cmd_release_plan)

    release_compat = release_sub.add_parser("compatibility", help="consumer contract matrix and lock drift")
    add_release_common(release_compat)
    release_compat.set_defaults(func=cmd_release_compatibility)

    release_manifest = release_sub.add_parser("manifest", help="build a candidate release manifest")
    add_release_common(release_manifest)
    release_manifest.add_argument("--audit", help="release audit JSON")
    release_manifest.add_argument("--debt", help="release debt JSON")
    release_manifest.add_argument("--plan", help="release plan JSON")
    release_manifest.add_argument("--compatibility", help="compatibility JSON")
    release_manifest.add_argument("--ecosystem-version", help="ecosystem version (default: null)")
    release_manifest.add_argument("--release-date", help="ISO date (default: null unless --stamp)")
    release_manifest.add_argument(
        "--channel",
        choices=(
            "development",
            "experimental",
            "release-candidate",
            "stable",
            "dev",
            "rc",
        ),
        default="stable",
        help="formal channel (dev and rc are accepted aliases)",
    )
    release_manifest.set_defaults(func=cmd_release_manifest)

    release_verify = release_sub.add_parser("verify", help="verify a candidate manifest")
    add_release_common(release_verify)
    release_verify.add_argument("--manifest", required=True, help="candidate release manifest JSON")
    release_verify.set_defaults(func=cmd_release_verify)

    release_status = release_sub.add_parser("status", help="channel and repository release status")
    add_release_common(release_status)
    release_status.set_defaults(func=cmd_release_status)

    integration_parser = sub.add_parser(
        "integration", help="read-only integration governance (IG-01)"
    )
    integration_sub = integration_parser.add_subparsers(dest="integration_command", required=True)

    def add_integration_common(target: argparse.ArgumentParser) -> None:
        add_common(target)
        target.add_argument("--online", action="store_true", help="read-only GitHub API observation")
        target.add_argument("--snapshot", help="replay a saved integration run/snapshot JSON")
        target.add_argument("--repo", action="append", default=[], help="restrict to a repository")
        target.add_argument("--pr", action="append", default=[], help="include <repository>#<number>")
        target.add_argument(
            "--observed-at",
            help="override the observation timestamp (ISO 8601; determinism/tests)",
        )
        target.add_argument("--json", action="store_true", help="print the JSON report")

    integration_scan = integration_sub.add_parser("scan", help="build the PR inventory")
    add_integration_common(integration_scan)
    integration_scan.set_defaults(func=cmd_integration_scan)

    integration_diagnose = integration_sub.add_parser("diagnose", help="classify integration problems")
    add_integration_common(integration_diagnose)
    integration_diagnose.set_defaults(func=cmd_integration_diagnose)

    integration_conflicts = integration_sub.add_parser("conflicts", help="isolated three-way conflict analysis")
    add_integration_common(integration_conflicts)
    integration_conflicts.set_defaults(func=cmd_integration_conflicts)

    integration_dependencies = integration_sub.add_parser("dependencies", help="PR dependency graph")
    add_integration_common(integration_dependencies)
    integration_dependencies.set_defaults(func=cmd_integration_dependencies)

    integration_plan = integration_sub.add_parser("plan", help="integration order, waves and critical path")
    add_integration_common(integration_plan)
    integration_plan.set_defaults(func=cmd_integration_plan)

    integration_dispatch = integration_sub.add_parser(
        "dispatch", help="generate remediation handoff tasks (dry-run only)"
    )
    add_integration_common(integration_dispatch)
    integration_dispatch.add_argument(
        "--dry-run",
        action="store_true",
        help="generate the dry-run handoff (the default)",
    )
    integration_dispatch.add_argument(
        "--execute",
        action="store_true",
        help="refused in IG-01; write dispatch requires IG-02 authorization",
    )
    integration_dispatch.set_defaults(func=cmd_integration_dispatch)

    integration_verify = integration_sub.add_parser("verify", help="re-check remediation evidence")
    add_integration_common(integration_verify)
    integration_verify.add_argument(
        "--previous", required=True, help="previous integration run JSON with tasks"
    )
    integration_verify.set_defaults(func=cmd_integration_verify)

    integration_status = integration_sub.add_parser("status", help="integration health summary")
    add_integration_common(integration_status)
    integration_status.set_defaults(func=cmd_integration_status)

    integration_compare = integration_sub.add_parser(
        "compare", help="compare two integration runs (never calls a disappearance a fix)"
    )
    add_common(integration_compare)
    integration_compare.add_argument("--left", required=True, help="earlier integration run JSON")
    integration_compare.add_argument("--right", required=True, help="later integration run JSON")
    integration_compare.add_argument("--json", action="store_true")
    integration_compare.set_defaults(func=cmd_integration_compare)
    activity_parser = sub.add_parser(
        "activity", help="record, observe and report agent work"
    )
    activity_cli.add_parser(activity_parser)
    activity_parser.set_defaults(func=activity_cli.dispatch)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except EngineeringError as exc:
        print(f"engineering: {exc}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        return 130
    except Exception:  # noqa: BLE001 - CLI boundary
        traceback.print_exc()
        return 4
