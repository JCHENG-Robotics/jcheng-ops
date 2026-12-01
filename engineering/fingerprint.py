"""Stable finding identity and de-duplication.

A finding's identity must survive line shifts, re-scans and message wording
that does not change the underlying rule. Line and column numbers are
deliberately excluded from the fingerprint; they are updated on re-scan.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

_RULE_ALIASES = {
    "F401": "unused-import",
    "F841": "unused-local",
    "F811": "redefinition",
    "F821": "undefined-name",
    "F823": "undefined-local",
    "E999": "syntax-error",
    "C901": "complex-function",
    "W291": "trailing-whitespace",
    "W293": "blank-line-whitespace",
    "SH-SYNTAX": "shell-syntax",
    "DISC-001": "unregistered-repository",
    "WORKTREE-DIRTY": "worktree-dirty",
    "WORKTREE-ABANDONED": "worktree-abandoned-candidate",
    "DOC-MISSING": "doc-missing",
    "DOC-STATUS": "doc-status-invalid",
    "DOC-VERSION-DRIFT": "doc-version-drift",
    "CONTRACT-MANIFEST-MISSING": "contract-manifest-missing",
    "CONTRACT-MANIFEST-LEGACY": "contract-manifest-legacy",
    "CONTRACT-MANIFEST-INVALID": "contract-manifest-invalid",
    "CONTRACT-PIN-MISMATCH": "contract-pin-mismatch",
    "CONTRACT-NOT-IN-LOCK": "contract-not-in-lock",
}

_SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}


def canonical_rule(rule_id: str) -> str:
    """Map a tool-specific rule id to a stable canonical rule name."""
    rule = (rule_id or "unknown").strip()
    if rule in _RULE_ALIASES:
        return _RULE_ALIASES[rule]
    if rule.startswith("ARCH-"):
        return "architecture-" + rule[5:].lower()
    if rule.startswith("CPP-"):
        return "cpp-" + rule[4:].lower()
    if rule.startswith("TS"):
        return "typescript-" + rule.lower()
    if rule.startswith("AUDIT-"):
        return "audit-" + rule[6:].lower()
    return rule.lower().replace("_", "-")


def normalize_path(path: str | None, root: str | Path | None = None) -> str:
    if not path:
        return ""
    value = str(path).replace("\\", "/")
    if root:
        prefix = str(Path(root).resolve()).replace("\\", "/").rstrip("/")
        if value.startswith(prefix + "/"):
            value = value[len(prefix) + 1 :]
    while value.startswith("./"):
        value = value[2:]
    return value


def normalize_message(message: str, root: str | Path | None = None) -> str:
    value = str(message or "")
    if root:
        prefix = str(Path(root).resolve()).replace("\\", "/").rstrip("/")
        value = value.replace(prefix, "<workspace>")
    value = re.sub(r"\b[A-Za-z]:\\[^\s:]+", "<path>", value)
    value = re.sub(r"/(?:home|tmp|var|opt)/[^\s:]+", "<path>", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def fingerprint(
    *,
    rule_id: str,
    repo: str,
    path: str | None,
    symbol: str | None,
    message: str,
    root: str | Path | None = None,
) -> str:
    payload = "\x00".join(
        (
            canonical_rule(rule_id),
            repo,
            normalize_path(path, root),
            symbol or "",
            normalize_message(message, root),
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def finding_id(fp: str) -> str:
    return "F-" + fp[:16]


def debt_key(*, rule_id: str, repo: str, subject: str) -> str:
    canonical = canonical_rule(rule_id)
    slug = re.sub(r"[^a-z0-9]+", "-", subject.lower()).strip("-")[:48]
    return f"{canonical}:{repo}:{slug}"


def severity_rank(severity: str) -> int:
    return _SEVERITY_ORDER.get(severity, 99)
