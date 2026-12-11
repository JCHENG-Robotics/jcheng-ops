"""Read-only feature-maturity audit for the JCHENG ecosystem.

The auditor validates repository-owned feature registries against
``schemas/feature-registry.v1.schema.json``, applies the advancement rules from
``docs/feature-maturity-policy.md``, and renders a deterministic matrix.

It is deliberately read-only: it never writes to a target repository, never
touches git, and never performs a network or hardware action. Output is written
only to an explicit path supplied by the caller.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import yaml

SCHEMA_VERSION = 1
SCHEMA_RELATIVE = Path(".github") / "schemas" / "feature-registry.v1.schema.json"

DELIVERY = {"not_started", "planned", "in_progress", "complete"}
MATURITY = {"experimental", "alpha", "beta", "release_candidate", "stable"}
VERIFICATION = {"verified", "partially_verified", "unverified", "inconclusive", "unknown"}
SUPPORT = {"proposed", "active", "frozen", "deprecated", "retired", "dormant", "unknown"}
GATES = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9"]
GATE_FAIL = {"FAIL", "BLOCKED"}
GATE_STATUS = {"PASS", "FAIL", "BLOCKED", "NOT_RUN", "NOT_APPLICABLE"}
EVIDENCE_LEVELS = {"L0", "L1", "L2", "L3", "L4", "L5"}
SCOPE_MODES = {"offline", "simulation", "replay", "read_only", "hardware_motion"}


class MaturityError(Exception):
    """Raised for an unusable input, surfaced as a hard CLI error."""


def _finding(code: str, severity: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "path": path, "message": message}


def find_registries(root: Path, registry_dir: "Path | None" = None) -> list[Path]:
    """Return registry files.

    With ``registry_dir`` every ``*.yaml``/``*.yml`` in that directory (sorted)
    is used. Otherwise, ``<root>/<repo>/features/registry.yaml`` is collected,
    skipping OS/version-control directories.
    """
    if registry_dir is not None:
        base = registry_dir.expanduser().resolve()
        if not base.is_dir():
            raise MaturityError(f"registry directory not found: {base}")
        return sorted(
            p for p in base.iterdir() if p.suffix in {".yaml", ".yml"} and p.is_file()
        )
    found: list[Path] = []
    for candidate in sorted(root.glob("*/features/registry.yaml")):
        parts = set(candidate.parts)
        if ".git" in parts or ".worktrees" in parts:
            continue
        found.append(candidate)
    return found


def _hash_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _load_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise MaturityError(f"{path}: invalid YAML: {exc}") from exc


def _schema_validate(data: Any, schema: dict[str, Any]) -> list[dict[str, str]]:
    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover - dependency declared in pyproject
        raise MaturityError("jsonschema is required for maturity verification") from exc
    validator = jsonschema.Draft202012Validator(schema)
    findings: list[dict[str, str]] = []
    for error in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        location = "/".join(str(p) for p in error.absolute_path) or "<root>"
        findings.append(_finding("MAT-SCHEMA", "error", location, error.message))
    return findings


def _dep_cycle(edges: dict[str, set[str]]) -> list[list[str]]:
    """Return dependency cycles as sorted node lists (deterministic)."""
    cycles: set[tuple[str, ...]] = set()
    visiting: list[str] = []
    visited: set[str] = set()

    def visit(node: str, stack: list[str]) -> None:
        if node in stack:
            cycle = stack[stack.index(node):]
            cycles.add(tuple(sorted(cycle)))
            return
        if node in visited:
            return
        stack.append(node)
        for dep in sorted(edges.get(node, ())):
            if dep in edges:
                visit(dep, stack)
        stack.pop()
        visited.add(node)

    for node in sorted(edges):
        visit(node, [])
    return [list(c) for c in sorted(cycles)]


def _validate_feature(
    repo: str, feature: dict[str, Any], path: str
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    fid = str(feature.get("id", "<unknown>"))
    base = f"{path}#{fid}"
    maturity = feature.get("maturity")
    delivery = feature.get("delivery_status")
    verification = feature.get("verification_status")
    support = feature.get("support_status")
    gates = feature.get("gates") or []
    evidence = feature.get("evidence") or []
    revision = feature.get("revision") or {}
    approval = feature.get("approval") or {}
    review = feature.get("review") or {}
    scope = feature.get("scope") or {}

    # --- delivery/maturity coherence -------------------------------------
    historical = support in {"frozen", "retired"}
    if maturity is None and delivery not in {"not_started", "planned"} and not historical:
        findings.append(_finding(
            "MAT-DELIVERY-MATURITY", "error", base,
            f"maturity is null but delivery_status is {delivery!r}"))
    if maturity is not None and delivery in {"not_started", "planned"}:
        findings.append(_finding(
            "MAT-DELIVERY-MATURITY", "error", base,
            f"maturity {maturity!r} contradicts delivery_status {delivery!r}"))

    # --- gates ------------------------------------------------------------
    gate_index: dict[str, str] = {}
    for gate in gates:
        gid = str(gate.get("gate"))
        status = str(gate.get("status"))
        if gid in gate_index:
            findings.append(_finding(
                "MAT-DUP-GATE", "error", f"{base}/gates/{gid}",
                f"duplicate gate {gid} would let a later status mask an earlier one"))
        gate_index[gid] = status
        if status == "NOT_APPLICABLE" and not str(gate.get("note") or "").strip():
            findings.append(_finding(
                "MAT-NA-NO-REASON", "error", f"{base}/gates/{gid}",
                "NOT_APPLICABLE requires a non-empty note"))
    if maturity in {"release_candidate", "stable"}:
        failed = [g for g, s in gate_index.items() if s in GATE_FAIL]
        if failed:
            findings.append(_finding(
                "MAT-GATE-FAIL", "error", base,
                f"{maturity} has FAIL/BLOCKED gates: {', '.join(sorted(failed))}"))
        # A release candidate freezes scope only after every applicable
        # technical gate has actually passed. G8 (independent QA/release) may
        # remain pending for an RC; stable requires it to pass below.
        required = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]
        incomplete = [
            g for g in required
            if gate_index.get(g) != "PASS"
        ]
        if maturity == "stable":
            incomplete += [g for g in ["G8"] if gate_index.get(g) != "PASS"]
        if incomplete:
            findings.append(_finding(
                "MAT-RC-GATE-INCOMPLETE", "error", base,
                f"{maturity} requires PASS gates, not_run/other: "
                f"{', '.join(sorted(incomplete))}"))
        if "G9" not in gate_index and scope.get("mode") != "hardware_motion":
            findings.append(_finding(
                "MAT-RC-GATE-MISSING", "warning", base,
                "record G9 as NOT_APPLICABLE with a reason for an offline scope"))

    # --- evidence ---------------------------------------------------------
    seen_evidence: set[str] = set()
    for ev in evidence:
        eid = str(ev.get("evidence_id", "<unknown>"))
        epath = f"{base}/evidence/{eid}"
        if eid in seen_evidence:
            findings.append(_finding(
                "MAT-DUP-EVIDENCE-ID", "error", epath, "duplicate evidence_id"))
        seen_evidence.add(eid)
        uri = str(ev.get("path_or_artifact_uri", ""))
        if ".." in Path(uri).parts:
            findings.append(_finding(
                "MAT-PATH-TRAVERSAL", "error", epath,
                f"path escapes its root: {uri!r}"))
        ev_mode = ev.get("scope_mode")
        if ev_mode in SCOPE_MODES and scope.get("mode") in SCOPE_MODES:
            if ev_mode != scope.get("mode"):
                findings.append(_finding(
                    "MAT-EVIDENCE-SCOPE", "error" if maturity in {"release_candidate", "stable"} else "warning",
                    epath,
                    f"evidence scope {ev_mode!r} differs from feature scope {scope.get('mode')!r}"))
        if str(ev.get("repository")) and str(ev.get("repository")) != repo:
            findings.append(_finding(
                "MAT-EVIDENCE-REPO", "warning", epath,
                f"evidence repository {ev.get('repository')!r} differs from registry {repo!r}"))

    # --- stable requirements ---------------------------------------------
    if maturity == "stable":
        if verification != "verified":
            findings.append(_finding(
                "MAT-STABLE-VERIFICATION", "error", base,
                f"stable requires verification_status 'verified', got {verification!r}"))
        if not revision.get("tested_commit_sha"):
            findings.append(_finding(
                "MAT-STABLE-NO-COMMIT", "error", base,
                "stable requires a tested_commit_sha"))
        if not evidence:
            findings.append(_finding(
                "MAT-STABLE-NO-EVIDENCE", "error", base,
                "stable requires at least one evidence record"))
        if scope.get("mode") != "hardware_motion":
            levels = {str(e.get("evidence_level")) for e in evidence
                      if e.get("outcome") == "pass"}
            if not (levels & {"L0", "L1", "L2"}):
                findings.append(_finding(
                    "MAT-STABLE-OFFLINE-EVIDENCE", "error", base,
                    "offline stable requires a passing L0/L1/L2 record"))
        else:
            # A hardware-motion claim must actually pass the hardware/safety
            # gate; omitting or leaving it NOT_RUN must not advance.
            if gate_index.get("G9") != "PASS":
                findings.append(_finding(
                    "MAT-STABLE-HARDWARE-G9", "error", base,
                    "hardware_motion stable requires G9 PASS"))
        # The passing evidence that justifies stable must be bound to the same
        # revision as the feature, or an older test run can validate an
        # untested revision.
        tested = revision.get("tested_commit_sha")
        if tested and not any(
            e.get("outcome") == "pass" and e.get("tested_commit_sha") == tested
            for e in evidence
        ):
            findings.append(_finding(
                "MAT-EVIDENCE-REVISION", "error", base,
                "stable requires passing evidence bound to the tested_commit_sha"))
        if approval.get("decision") != "approved" or not approval.get("owner_approval_ref"):
            findings.append(_finding(
                "MAT-STABLE-NO-APPROVAL", "error", base,
                "stable requires an approved owner_approval_ref"))
        if review.get("decision") != "approved" or not review.get("reviewer"):
            findings.append(_finding(
                "MAT-STABLE-NO-REVIEW", "error", base,
                "stable requires an independent approved review"))
        if support in {"proposed", "unknown", "retired"}:
            findings.append(_finding(
                "MAT-STABLE-SUPPORT", "error", base,
                f"stable cannot carry support_status {support!r}"))

    if maturity in {"release_candidate", "stable"} and support in {"proposed", "unknown"}:
        findings.append(_finding(
            "MAT-RC-SUPPORT", "warning", base,
            f"{maturity} with support_status {support!r} should be active or frozen"))

    # --- verification vs evidence outcome --------------------------------
    if verification == "verified" and any(
        e.get("outcome") == "fail" for e in evidence
    ):
        findings.append(_finding(
            "MAT-VERIFIED-WITH-FAILURE", "error", base,
            "verification_status is 'verified' but an evidence record failed"))

    return findings


def validate_registry(
    data: Any, schema: dict[str, Any], path: Path, *, registry_commit: str | None = None
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Validate one registry. Returns (normalised registry, findings)."""
    findings = _schema_validate(data, schema)
    if findings:
        # Schema errors make semantic checks unsafe; stop here.
        return {"repository": (data or {}).get("repository") if isinstance(data, dict) else None,
                "features": []}, findings
    repo = str(data["repository"])
    features = data["features"]
    findings = []

    id_counts: dict[str, int] = {}
    for feature in features:
        fid = str(feature.get("id"))
        id_counts[fid] = id_counts.get(fid, 0) + 1
    for fid, count in sorted(id_counts.items()):
        if count > 1:
            findings.append(_finding(
                "MAT-DUP-ID", "error", f"{path}#{fid}",
                f"feature id appears {count} times"))

    ids = set(id_counts)
    edges: dict[str, set[str]] = {}
    for feature in features:
        fid = str(feature.get("id"))
        findings.extend(_validate_feature(repo, feature, str(path)))
        deps: set[str] = set()
        for dep in feature.get("dependencies") or []:
            ref = dep.get("required_feature")
            if not ref:
                continue
            ref = str(ref)
            if ":" in ref:
                qualifier, _, local_id = ref.partition(":")
                # Only a same-repository qualified reference is a local edge;
                # an external feature with a coincidentally equal id must not
                # manufacture a false local cycle.
                if qualifier == repo:
                    deps.add(local_id)
                elif local_id not in ids:
                    findings.append(_finding(
                        "MAT-DEP-EXTERNAL", "info", f"{path}#{fid}",
                        f"external dependency {ref!r} is not resolved locally"))
            else:
                deps.add(ref)
                if ref not in ids:
                    findings.append(_finding(
                        "MAT-DEP-MISSING", "warning", f"{path}#{fid}",
                        f"dependency feature {ref!r} is not in this registry"))
        edges[fid] = deps
    for cycle in _dep_cycle(edges):
        findings.append(_finding(
            "MAT-DEP-CYCLE", "error", str(path),
            f"dependency cycle: {' -> '.join(cycle)}"))

    if registry_commit:
        for feature in features:
            sha = (feature.get("revision") or {}).get("tested_commit_sha")
            if sha and sha == registry_commit:
                findings.append(_finding(
                    "MAT-COMMIT-SELF-REF", "error",
                    f"{path}#{feature.get('id')}",
                    "tested_commit_sha equals the commit that contains the registry"))

    normalised = {
        "repository": repo,
        "path": str(path),
        "sha256": _hash_file(path),
        "features": features,
    }
    return normalised, findings


def _feature_status(feature: dict[str, Any]) -> str:
    """Derive a process status; never a maturity decision."""
    maturity = feature.get("maturity")
    approval = feature.get("approval") or {}
    review = feature.get("review") or {}
    gate_status = {g.get("gate"): g.get("status") for g in feature.get("gates") or []}
    blocked = any(s in GATE_FAIL for s in gate_status.values())
    if maturity == "stable" and approval.get("decision") == "approved":
        return "stable_approved"
    if maturity == "stable":
        return "claimed_stable_unapproved"
    if maturity is None and (feature.get("support_status") in {"frozen", "retired"}):
        return "historical_frozen"
    if blocked:
        return "blocked"
    rc_gates_ok = all(
        gate_status.get(g) == "PASS" for g in ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]
    )
    technical_ok = (
        maturity == "release_candidate"
        and feature.get("verification_status") == "verified"
        and rc_gates_ok
        and bool((feature.get("revision") or {}).get("tested_commit_sha"))
        and bool(feature.get("evidence"))
        and not any(e.get("outcome") == "fail" for e in feature.get("evidence") or [])
    )
    if technical_ok and approval.get("decision") != "approved":
        return "eligible_for_stable_pending_approval"
    if technical_ok:
        return "eligible_for_stable_pending_approval"
    return "in_development"


def _summary(registries: list[dict[str, Any]]) -> dict[str, Any]:
    by_maturity: dict[str, int] = {}
    by_status: dict[str, int] = {}
    total = 0
    for reg in registries:
        for feature in reg["features"]:
            total += 1
            key = str(feature.get("maturity"))
            by_maturity[key] = by_maturity.get(key, 0) + 1
            status = _feature_status(feature)
            by_status[status] = by_status.get(status, 0) + 1
    return {
        "registries": len(registries),
        "features": total,
        "by_maturity": dict(sorted(by_maturity.items())),
        "by_status": dict(sorted(by_status.items())),
    }


def run_verify(
    root: Path,
    *,
    schema_path: Path | None = None,
    registry_dir: Path | None = None,
    registry_commit: str | None = None,
) -> dict[str, Any]:
    root = Path(root).resolve()
    if schema_path is not None:
        # An explicitly supplied schema must be usable; never silently
        # substitute a different (possibly weaker) schema for a typo or a
        # missing mounted file.
        schema_file = Path(schema_path).expanduser().resolve()
        if not schema_file.is_file():
            raise MaturityError(f"explicit schema not found: {schema_file}")
    else:
        schema_file = root / SCHEMA_RELATIVE
        if not schema_file.is_file():
            # Default discovery may fall back to the schema bundled inside the
            # installed package (``engineering/data``). The canonical schema
            # lives in ``.github/schemas``.
            schema_file = (
                Path(__file__).resolve().parent
                / "data"
                / SCHEMA_RELATIVE.name
            )
    if not schema_file.is_file():
        raise MaturityError(f"schema not found: {schema_file}")
    schema = json.loads(schema_file.read_text(encoding="utf-8"))

    registry_paths = find_registries(root, registry_dir)
    if not registry_paths:
        raise MaturityError(
            f"no registries found under {root} (expected */features/registry.yaml)"
        )

    registries: list[dict[str, Any]] = []
    findings: list[dict[str, str]] = []
    for path in registry_paths:
        data = _load_yaml(path)
        if not isinstance(data, dict):
            findings.append(_finding(
                "MAT-SHAPE", "error", str(path), "registry root must be a mapping"))
            continue
        normalised, reg_findings = validate_registry(
            data, schema, path, registry_commit=registry_commit)
        registries.append(normalised)
        findings.extend(reg_findings)

    findings.sort(key=lambda f: (f["path"], f["code"], f["message"]))
    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    summary = _summary(registries)
    summary["errors"] = errors
    summary["warnings"] = warnings
    summary["result"] = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "schema_version": SCHEMA_VERSION,
        "program": "ESS-20261211-G1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workspace": str(root),
        "schema": str(schema_file),
        "summary": summary,
        "registries": registries,
        "findings": findings,
    }


def run_inventory(root: Path, *, registry_dir: Path | None = None) -> dict[str, Any]:
    root = Path(root).resolve()
    items: list[dict[str, Any]] = []
    for path in find_registries(root, registry_dir):
        data = _load_yaml(path)
        repo = data.get("repository") if isinstance(data, dict) else None
        for feature in (data or {}).get("features", []) if isinstance(data, dict) else []:
            items.append({
                "repository": repo,
                "id": feature.get("id"),
                "title": feature.get("title"),
                "delivery_status": feature.get("delivery_status"),
                "maturity": feature.get("maturity"),
                "verification_status": feature.get("verification_status"),
                "scope_mode": (feature.get("scope") or {}).get("mode"),
                "registry": str(path),
            })
    items.sort(key=lambda i: (str(i["repository"]), str(i["id"])))
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workspace": str(root),
        "count": len(items),
        "features": items,
    }


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    return str(value).replace("|", "\\|")


def _gate_summary(feature: dict[str, Any]) -> str:
    gates = feature.get("gates") or []
    passed = sum(1 for g in gates if g.get("status") == "PASS")
    bad = [
        f"{g.get('gate')}={g.get('status')}"
        for g in gates if g.get("status") in GATE_FAIL
    ]
    if bad:
        return "BAD:" + ",".join(sorted(bad))
    if not gates:
        return "no gates"
    return f"{passed}/{len(gates)} PASS"


def _evidence_refs(feature: dict[str, Any]) -> str:
    refs = []
    for ev in feature.get("evidence") or []:
        level = ev.get("evidence_level")
        outcome = ev.get("outcome")
        eid = ev.get("evidence_id")
        refs.append(f"{level}:{eid}:{outcome}")
    return ", ".join(refs) if refs else "—"


def render_markdown(report: dict[str, Any], *, lang: str = "en") -> str:
    summary = report.get("summary", {})
    zh = lang == "zh-CN"
    lines: list[str] = []
    title = "功能成熟度矩阵" if zh else "Feature maturity matrix"
    lines.append(f"# {title}\n")
    lines.append(
        "> Status: **advisory, generated** — do not edit by hand. "
        "Source: repository `features/registry.yaml`.\n"
        if not zh else
        "> 状态：**advisory，自动生成** — 请勿手工修改。来源：各仓库 `features/registry.yaml`。\n"
    )
    lines.append(f"- {'program' if not zh else '专项'}: {report.get('program')}")
    lines.append(f"- {'generated_at' if not zh else '生成时间'}: {report.get('generated_at')}")
    lines.append(f"- {'result' if not zh else '结果'}: `{summary.get('result')}`")
    lines.append(f"- {'registries' if not zh else '注册表'}: {summary.get('registries')} · "
                 f"{'features' if not zh else '功能'}: {summary.get('features')}")
    lines.append(f"- {'errors' if not zh else '错误'}: {summary.get('errors')} · "
                 f"{'warnings' if not zh else '警告'}: {summary.get('warnings')}")
    lines.append("")
    lines.append("## " + ("Summary" if not zh else "汇总") + "\n")
    lines.append("| " + ("Maturity" if not zh else "成熟度") + " | "
                 + ("Count" if not zh else "数量") + " |")
    lines.append("|---|---|")
    for key, value in (summary.get("by_maturity") or {}).items():
        lines.append(f"| `{key}` | {value} |")
    lines.append("")
    lines.append("| " + ("Process status" if not zh else "流程状态") + " | "
                 + ("Count" if not zh else "数量") + " |")
    lines.append("|---|---|")
    for key, value in (summary.get("by_status") or {}).items():
        lines.append(f"| `{key}` | {value} |")
    lines.append("")
    header = (
        "| Feature ID | Scope | Maturity | Verification | Gates | Evidence | Status | Approval |"
        if not zh else
        "| 功能 ID | 范围 | 成熟度 | 验证 | 门槛 | 证据 | 状态 | 批准 |"
    )
    lines.append("## " + ("Features" if not zh else "功能") + "\n")
    lines.append(header)
    lines.append("|---|---|---|---|---|---|---|---|")
    for reg in report.get("registries", []):
        for feature in sorted(reg.get("features", []), key=lambda f: str(f.get("id"))):
            scope = (feature.get("scope") or {}).get("mode")
            approval = (feature.get("approval") or {}).get("decision")
            lines.append(
                "| `{id}` | {scope} | {mat} | {ver} | {gates} | {ev} | `{status}` | {appr} |".format(
                    id=_cell(feature.get("id")),
                    scope=_cell(scope),
                    mat=_cell(feature.get("maturity")),
                    ver=_cell(feature.get("verification_status")),
                    gates=_cell(_gate_summary(feature)),
                    ev=_cell(_evidence_refs(feature)),
                    status=_feature_status(feature),
                    appr=_cell(approval),
                )
            )
    lines.append("")
    if report.get("findings"):
        lines.append("## " + ("Findings" if not zh else "发现") + "\n")
        lines.append("| " + ("Severity" if not zh else "级别") + " | Code | Path | Message |")
        lines.append("|---|---|---|---|")
        for f in report["findings"]:
            lines.append(f"| {f['severity']} | `{f['code']}` | `{f['path']}` | {_cell(f['message'])} |")
        lines.append("")
    lines.append(
        "Stable requires an approved owner approval and an independent review. "
        "This matrix never grants either.\n"
        if not zh else
        "`stable` 需要 owner 批准与独立复核；本矩阵不会授予任何批准。\n"
    )
    return "\n".join(lines)


def write_json(path: Path, payload: dict[str, Any]) -> Path:
    target = _safe_output(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return target


def _safe_output(path: Path) -> Path:
    target = Path(path).expanduser()
    if ".." in target.parts:
        raise MaturityError(f"refusing output path with '..': {target}")
    resolved = target.resolve()
    if ".git" in resolved.parts:
        raise MaturityError(f"refusing to write inside a git directory: {resolved}")
    return resolved


def write_text_output(path: Path, text: str) -> Path:
    target = _safe_output(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target
