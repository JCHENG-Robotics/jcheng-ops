#!/usr/bin/env python3
"""Validate the OCU/RSH Safety Debt Register.

Rules:
  * schema_version is 1 and items is a list;
  * every debt_id is unique and matches SD-NNN;
  * status is one of the allowed values;
  * a debt that requires hardware verification is never CLOSED;
  * required fields are present and non-empty.

Usage:
    python3 scripts/check_safety_debt.py [--register PATH] [--json PATH]
Exit code 1 means the register violates the rules.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTER = ROOT / "engineering" / "safety_debt" / "register.yaml"

STATUSES = {
    "OPEN",
    "MITIGATED",
    "PARTIALLY_MITIGATED",
    "VERIFICATION_REQUIRED",
    "BLOCKED",
    "CLOSED",
}
REQUIRED = (
    "debt_id",
    "title",
    "description",
    "hazard_ref",
    "affected_repository",
    "affected_component",
    "source_evidence",
    "status",
    "risk_classification",
    "existing_mitigation",
    "residual_risk",
    "closure_criteria",
    "required_evidence_level",
    "hardware_verification_required",
    "owner",
    "review_status",
    "last_updated",
    "deployment_blocking",
)
_ID = re.compile(r"^SD-\d{3}$")


def check(path: Path) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"ok": False, "errors": [f"missing register: {path}"], "warnings": []}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return {"ok": False, "errors": [f"invalid YAML: {exc}"], "warnings": []}
    if not isinstance(data, dict):
        return {"ok": False, "errors": ["register must be a mapping"], "warnings": []}
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        return {"ok": False, "errors": errors + ["items must be a non-empty list"], "warnings": []}

    seen: set[str] = set()
    status_counts: dict[str, int] = {}
    for index, item in enumerate(items):
        label = f"items[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{label}: must be a mapping")
            continue
        for field in REQUIRED:
            if field not in item:
                errors.append(f"{label}: missing {field}")
            elif field not in ("hardware_verification_required", "deployment_blocking") and not str(item[field]).strip():
                errors.append(f"{label}: empty {field}")
        debt_id = str(item.get("debt_id", ""))
        label = debt_id or label
        if not _ID.match(debt_id):
            errors.append(f"{label}: debt_id must match SD-NNN")
        if debt_id in seen:
            errors.append(f"{label}: duplicate debt_id")
        seen.add(debt_id)
        status = str(item.get("status", ""))
        if status not in STATUSES:
            errors.append(f"{label}: invalid status {status!r}")
        status_counts[status] = status_counts.get(status, 0) + 1
        if not isinstance(item.get("hardware_verification_required"), bool):
            errors.append(f"{label}: hardware_verification_required must be boolean")
        if not isinstance(item.get("deployment_blocking"), bool):
            errors.append(f"{label}: deployment_blocking must be boolean")
        if status == "CLOSED":
            if item.get("hardware_verification_required") is True:
                errors.append(f"{label}: hardware-verified debt cannot be CLOSED")
            if str(item.get("required_evidence_level", "")) in {
                "hardware-lab",
                "hardware",
            }:
                errors.append(f"{label}: hardware evidence debt cannot be CLOSED")
            if not str(item.get("closure_evidence", "")).strip():
                errors.append(f"{label}: CLOSED requires closure_evidence")
        if item.get("review_status") == "pending":
            warnings.append(f"{label}: review pending")

    return {
        "ok": not errors,
        "register": str(path),
        "count": len(items),
        "by_status": status_counts,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--register", default=str(DEFAULT_REGISTER))
    parser.add_argument("--json", default=None)
    args = parser.parse_args()
    report = check(Path(args.register))
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
