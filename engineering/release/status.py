"""Channel and release status summary.

Reads ``<workspace>/.github/releases/*.json`` and ``*.md`` when present. Absent
release records are reported as ``no-releases``; the per-repository summary is
still produced from trusted Git baselines.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError
from .model import CHANNELS, STATUS_SCHEMA, ReleaseReport, finding, normalize_channel


def _read_releases(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    releases: list[dict[str, Any]] = []
    markdown: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    releases_dir = root / ".github" / "releases"
    if not releases_dir.is_dir():
        return releases, markdown, findings
    for path in sorted(releases_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            findings.append(
                finding(
                    "STATUS-RELEASE-UNREADABLE",
                    repository=None,
                    severity="Medium",
                    message=f"{path.name}: {exc}",
                )
            )
            continue
        if not isinstance(data, dict):
            findings.append(
                finding(
                    "STATUS-RELEASE-INVALID",
                    repository=None,
                    severity="Medium",
                    message=f"{path.name}: release record is not an object",
                )
            )
            continue
        channel = normalize_channel(data.get("channel"))
        blockers = data.get("blockers")
        releases.append(
            {
                "file": path.name,
                "format": "json",
                "channel": channel or "unknown",
                "ecosystem_version": data.get("ecosystem_version"),
                "release_date": data.get("release_date"),
                "repository_count": len(data.get("repositories") or []),
                "blockers": len(blockers) if isinstance(blockers, list) else None,
            }
        )
    for path in sorted(releases_dir.glob("*.md")):
        try:
            first_line = path.read_text(encoding="utf-8").splitlines()[0]
        except (OSError, IndexError):
            first_line = ""
        markdown.append({"file": path.name, "title": first_line.lstrip("# ").strip()})
    return releases, markdown, findings


def run_status(
    config: EngineeringConfig,
    *,
    selected: list[str] | None = None,
    online: bool = False,
    stamp: str | None = None,
) -> ReleaseReport:
    from .audit import run_audit
    from .compatibility import run_compatibility
    from .debt import run_debt
    from .plan import run_plan

    root = config.workspace.root.resolve()
    releases, markdown, findings = _read_releases(root)
    audit_report = run_audit(config, selected=selected, online=online, stamp=stamp)
    findings.extend(audit_report.findings)
    debt_payload = run_debt(
        config, audit_payload=audit_report.to_dict(), online=online, stamp=stamp
    ).to_dict()
    compatibility_payload: dict[str, Any] | None
    try:
        compatibility_payload = run_compatibility(
            config, selected=selected, online=online, stamp=stamp
        ).to_dict()
        findings.extend(
            item for item in compatibility_payload.get("findings", []) if item.get("severity") != "Info"
        )
    except EngineeringError as exc:
        compatibility_payload = None
        findings.append(
            finding(
                "STATUS-COMPATIBILITY-UNKNOWN",
                repository=None,
                severity="Info",
                message=str(exc),
            )
        )
    plan_payload = run_plan(
        config,
        audit_payload=audit_report.to_dict(),
        debt_payload=debt_payload,
        compatibility_payload=compatibility_payload,
        online=online,
        stamp=stamp,
    ).to_dict()
    debt_by_repo = {
        record["repository"]: record for record in debt_payload.get("repositories", [])
    }
    plan_by_repo = {
        record["repository"]: record for record in plan_payload.get("repositories", [])
    }
    behind = set(
        (compatibility_payload or {}).get("consumers_behind_latest_interfaces_tag", [])
    )
    repositories: list[dict[str, Any]] = []
    for record in audit_report.repositories:
        name = record["repository"]
        debt = debt_by_repo.get(name) or {}
        plan = plan_by_repo.get(name) or {}
        repositories.append(
            {
                "repository": name,
                "repository_version": record.get("consistent_version")
                or (record.get("repository_versions") or [None])[0],
                "latest_tag": (record.get("latest_tag") or {}).get("tag"),
                "commits_since_latest_tag": debt.get("commits_since_release"),
                "release_debt_level": (debt.get("release_debt") or {}).get("level"),
                "behind_interfaces_latest_tag": name in behind,
                "blockers": len(plan.get("blockers") or []),
                "blocker_details": plan.get("blockers") or [],
            }
        )

    channel_index: dict[str, dict[str, Any]] = {
        name: {"channel": name, "releases": [], "release_count": 0} for name in CHANNELS
    }
    for release in releases:
        channel = release["channel"]
        entry = channel_index.setdefault(
            channel, {"channel": channel, "releases": [], "release_count": 0}
        )
        entry["releases"].append(release)
        entry["release_count"] += 1
    release_blockers = sum(
        release["blockers"] or 0 for release in releases if release["blockers"] is not None
    )
    no_releases = not releases and not markdown
    summary = {
        "releases_present": not no_releases,
        "no_releases": no_releases,
        "release_records": len(releases),
        "markdown_reports": len(markdown),
        "channels_with_releases": sorted(
            key for key, value in channel_index.items() if value["release_count"]
        ),
        "release_blockers": release_blockers,
        "repositories": len(repositories),
        "repositories_with_blockers": sum(1 for item in repositories if item["blockers"]),
    }
    return ReleaseReport(
        command="status",
        schema_version=STATUS_SCHEMA,
        repositories=repositories,
        findings=findings,
        summary=summary,
        generated_at=stamp,
        extra={
            "workspace": str(root),
            "no_releases": no_releases,
            "releases": sorted(releases, key=lambda item: item["file"]),
            "release_markdown": sorted(markdown, key=lambda item: item["file"]),
            "channels": {
                key: {
                    **channel_index[key],
                    "releases": sorted(
                        channel_index[key]["releases"], key=lambda item: item["file"]
                    ),
                }
                for key in sorted(channel_index)
            },
        },
        exit_code=audit_report.exit_code,
    )
