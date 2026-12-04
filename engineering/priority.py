"""M3.2 — report-only technical-debt priority model.

Score = severity × confidence × impact / effort(days), with public weights from
configuration.  Missing severity/confidence/effort yields an ``unknown`` score,
never a zero; no debt state is changed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import EngineeringConfig
from .debt import items as debt_items, load_registry
from .util import sha256_text

SCHEMA = "priority-report.v1"


def _impact(item: Any) -> tuple[float | None, str]:
    # The registry has no numeric impact field yet; a documented default is
    # used and the limitation is reported rather than hidden.
    return None, "impact is not a registry field; default weight applied"


def build_priority(config: EngineeringConfig, *, registry_path: Path | None = None) -> dict[str, Any]:
    registry = load_registry(registry_path or config.debt_registry)
    weights = config.priority
    raw_by_id = {
        str(item.get("debt_id")): item
        for item in registry.get("items", [])
        if isinstance(item, dict)
    }
    rows: list[dict[str, Any]] = []
    for item in debt_items(registry):
        raw = raw_by_id.get(item.debt_id) or {}
        severity_weight = weights.severity.get(item.severity)
        confidence_weight = weights.confidence.get(item.confidence)
        impact, impact_note = _impact(item)
        impact_weight = impact if impact is not None else weights.default_impact
        effort = item.effort_days
        unknown: list[str] = []
        if "severity" not in raw:
            unknown.append("severity missing from the registry item")
        elif severity_weight is None:
            unknown.append(f"severity {item.severity!r} has no weight")
        if "confidence" not in raw:
            unknown.append("confidence missing from the registry item")
        elif confidence_weight is None:
            unknown.append(f"confidence {item.confidence!r} has no weight")
        raw_effort = raw.get("effort") if isinstance(raw.get("effort"), dict) else {}
        if "estimate_days" not in raw_effort:
            unknown.append("effort.estimate_days missing from the registry item")
        elif effort is None or effort < 0:
            unknown.append("effort_days is invalid")
        score = None
        if not unknown:
            denominator = max(float(effort), weights.effort_floor_days)
            score = round(
                float(severity_weight) * float(confidence_weight) * impact_weight / denominator,
                4,
            )
        rows.append(
            {
                "debt_id": item.debt_id,
                "title": item.title,
                "repo": item.repo,
                "status": item.status,
                "revalidation_status": item.revalidation_status,
                "severity": item.severity,
                "confidence": item.confidence,
                "effort_days": effort,
                "priority": item.priority,
                "components": {
                    "severity": severity_weight,
                    "confidence": confidence_weight,
                    "impact": impact_weight,
                    "impact_source": impact_note,
                    "effort_days": effort,
                    "effort_floor_days": weights.effort_floor_days,
                },
                "score": score,
                "score_status": "known" if score is not None else "unknown",
                "unknowns": unknown,
            }
        )
    known = [row for row in rows if row["score"] is not None]
    unknown_rows = [row for row in rows if row["score"] is None]
    known.sort(key=lambda row: (-float(row["score"]), row["debt_id"]))
    unknown_rows.sort(key=lambda row: row["debt_id"])
    ordered = known + unknown_rows
    for index, row in enumerate(ordered, 1):
        row["rank"] = index
    return {
        "schema_version": SCHEMA,
        "generated_at": None,
        "model_id": "PR-" + sha256_text(
            "|".join(f"{key}:{value}" for key, value in sorted(weights.severity.items()))
            + "|"
            + "|".join(f"{key}:{value}" for key, value in sorted(weights.confidence.items()))
            + f"|impact:{weights.default_impact}|floor:{weights.effort_floor_days}"
        ).removeprefix("sha256:")[:16],
        "formula": "severity * confidence * impact / max(effort_days, effort_floor_days)",
        "weights": {
            "severity": dict(sorted(weights.severity.items())),
            "confidence": dict(sorted(weights.confidence.items())),
            "default_impact": weights.default_impact,
            "effort_floor_days": weights.effort_floor_days,
        },
        "items": ordered,
        "summary": {
            "items": len(rows),
            "known_scores": len(known),
            "unknown_scores": len(unknown_rows),
        },
        "limitations": [
            "Report-only: no debt status, priority field or repository is modified.",
            "Impact is not a registry field; the documented default is applied and disclosed per item.",
            "A missing severity/confidence/effort produces an unknown score, never zero.",
            "Scores rank review effort; they are not a safety or release verdict.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Debt priority",
        "",
        f"> model `{report['model_id']}` · {report['formula']}",
        "",
        "| Rank | Debt | Repo | Severity | Confidence | Effort (d) | Score | Status |",
        "| ---: | --- | --- | --- | --- | ---: | ---: | --- |",
    ]
    for item in report["items"]:
        lines.append(
            f"| {item['rank']} | {item['debt_id']} | {item['repo']} | {item['severity']} | "
            f"{item['confidence']} | {item['effort_days'] if item['effort_days'] is not None else '—'} | "
            f"{item['score'] if item['score'] is not None else '—'} | {item['score_status']} |"
        )
    lines.extend(["", "## Weights", ""])
    lines.append(
        f"- severity: {report['weights']['severity']}\n"
        f"- confidence: {report['weights']['confidence']}\n"
        f"- default impact: {report['weights']['default_impact']}\n"
        f"- effort floor (days): {report['weights']['effort_floor_days']}"
    )
    lines.extend(["", "## Unknown", ""])
    unknown = [item for item in report["items"] if item["score_status"] == "unknown"]
    lines.extend(
        [f"- {item['debt_id']}: {', '.join(item['unknowns'])}" for item in unknown]
        or ["- none"]
    )
    lines.extend(["", "## Limitations", ""])
    lines.extend([f"- {item}" for item in report["limitations"]])
    lines.append("")
    return "\n".join(lines)
