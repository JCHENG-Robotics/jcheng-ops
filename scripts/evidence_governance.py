#!/usr/bin/env python3
"""OCU Closure evidence-governance checks.

Validates an evidence manifest and, when an artifact is present locally, its
checksum. It never writes to GitHub and never approves a PR.

Manifest item fields:
  evidence_id, repository, commit_sha, branch, integration_state,
  evidence_level, source_class, artifact{repo_path, sha256, local_path?},
  safety_status, reproduction

Allowed integration_state:
  LOCAL_DEVELOPMENT, PR_OPEN, CI_PASS, REVIEW_REQUIRED, APPROVED, MERGED,
  RELEASED, POST_MERGE_VERIFIED, PRE_MERGE_INTEGRATION
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]

STATES = {
    "LOCAL_DEVELOPMENT",
    "PR_OPEN",
    "CI_PASS",
    "REVIEW_REQUIRED",
    "APPROVED",
    "MERGED",
    "RELEASED",
    "POST_MERGE_VERIFIED",
    "PRE_MERGE_INTEGRATION",
}
SOURCE_CLASSES = {"synthetic", "mock", "recorded", "simulation", "hardware"}
LEVELS = {"L0", "L1", "L2", "L3", "L4", "L5"}
SAFETY = {"NO", "PARTIAL", "YES"}
_SHA = re.compile(r"^[0-9a-f]{7,40}$")


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def check(manifest_path: Path) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    if not manifest_path.is_file():
        return {"ok": False, "errors": [f"missing manifest: {manifest_path}"], "warnings": []}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"ok": False, "errors": [f"invalid JSON: {exc}"], "warnings": []}
    items = data.get("items")
    if not isinstance(items, list) or not items:
        return {"ok": False, "errors": ["items must be a non-empty list"], "warnings": []}

    for index, item in enumerate(items):
        label = str(item.get("evidence_id") or f"items[{index}]")
        state = str(item.get("integration_state", ""))
        if state not in STATES:
            errors.append(f"{label}: invalid integration_state {state!r}")
        level = str(item.get("evidence_level", ""))
        if level not in LEVELS:
            errors.append(f"{label}: invalid evidence_level {level!r}")
        source = str(item.get("source_class", ""))
        if source not in SOURCE_CLASSES:
            errors.append(f"{label}: invalid source_class {source!r}")
        if not _SHA.match(str(item.get("commit_sha", ""))):
            errors.append(f"{label}: commit_sha must be 7-40 hex chars")
        if not str(item.get("reproduction", "")).strip():
            errors.append(f"{label}: reproduction command is required")
        if item.get("safety_status") not in SAFETY:
            errors.append(f"{label}: safety_status must be NO/PARTIAL/YES")
        if str(item.get("safety_status")) == "YES" and level in {"L2", "L3", "L4", "L5"}:
            errors.append(f"{label}: offline L2/L3 evidence cannot claim safety_status YES")
        if level == "L2" and source != "simulation":
            errors.append(f"{label}: L2 evidence must have source_class simulation")
        if level == "L3" and source not in {"recorded"}:
            errors.append(f"{label}: L3 evidence must have source_class recorded")
        if state in {"APPROVED", "MERGED", "RELEASED", "POST_MERGE_VERIFIED"}:
            if not item.get("approved_by"):
                errors.append(f"{label}: {state} requires approved_by from a real review")
        artifact = item.get("artifact") or {}
        if not isinstance(artifact, dict):
            errors.append(f"{label}: artifact must be an object")
            continue
        expected = str(artifact.get("sha256", ""))
        local = artifact.get("local_path")
        if local:
            path = Path(local)
            if not path.is_file():
                errors.append(f"{label}: local artifact missing: {path}")
            elif not expected.startswith("sha256:"):
                errors.append(f"{label}: artifact sha256 must be sha256:<hex>")
            else:
                actual = _sha256(path)
                if actual != expected:
                    errors.append(f"{label}: checksum mismatch ({actual} != {expected})")
        else:
            warnings.append(f"{label}: artifact not present locally; checksum unverified")

    return {
        "ok": not errors,
        "manifest": str(manifest_path),
        "count": len(items),
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--json", default=None)
    args = parser.parse_args()
    report = check(Path(args.manifest))
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
