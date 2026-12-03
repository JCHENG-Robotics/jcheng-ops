"""Owner-controlled trust configuration for closure baselines (OPS-01).

The approved baseline list lives outside the repository working tree in an
Owner-controlled file. A compare argument selects a commit; it cannot grant
trust by itself. This is not PKI; it only separates the caller's input from the
externally maintained approval list.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

DEFAULT_TRUST_CONFIG = Path.home() / ".config" / "jcheng" / "ops-trust.yaml"
_SHA = re.compile(r"^[0-9a-f]{40}$")


def trust_config_path() -> Path:
    return Path(os.getenv("JCHENG_OPS_TRUST_CONFIG", str(DEFAULT_TRUST_CONFIG))).expanduser()


def approved_baselines(path: Path | None = None) -> set[str]:
    """Return full-SHA approved Ops commits; malformed/missing is empty."""
    target = path or trust_config_path()
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return set()
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return set()
    values = data.get("approved_baselines")
    if not isinstance(values, list):
        return set()
    approved: set[str] = set()
    for value in values:
        if isinstance(value, str) and _SHA.fullmatch(value.strip().lower()):
            approved.add(value.strip().lower())
    return approved


def is_approved_baseline(commit: str | None, path: Path | None = None) -> bool:
    """Only a complete fixed SHA in the Owner list is approved."""
    if not commit or not _SHA.fullmatch(commit.strip().lower()):
        return False
    return commit.strip().lower() in approved_baselines(path)
