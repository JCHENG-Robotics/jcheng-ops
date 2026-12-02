"""Stable finding identity and de-duplication.

A finding's identity must survive line shifts, re-scans and message wording
that does not change the underlying rule. Line and column numbers are
deliberately excluded from the fingerprint; they are updated on re-scan.
"""

from __future__ import annotations

import ast
import hashlib
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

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
    instance_key: str | None = None,
    version: str = "v2",
) -> str:
    """Return a stable fingerprint.

    v1 is the historical format used by imported audit debt. v2 adds a
    line-shift-stable instance key so two identical diagnostics in one file
    are not collapsed into one identity.
    """
    parts = [
        canonical_rule(rule_id),
        repo,
        normalize_path(path, root),
        symbol or "",
        normalize_message(message, root),
    ]
    if version == "v2":
        parts.extend(["v2", instance_key or ""])
    else:
        version = "v1"
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()[:32]


def line_context(root: str | Path | None, path: str | None, line: int | None) -> str:
    if not root or not path or not line or line < 1:
        return ""
    try:
        lines = (Path(root) / path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    if line > len(lines):
        return ""
    value = lines[line - 1].split("#", 1)[0]
    return re.sub(r"\s+", " ", value).strip()


def enclosing_symbol(root: str | Path | None, path: str | None, line: int | None) -> str | None:
    if not root or not path or not line or not str(path).endswith(".py"):
        return None
    try:
        tree = ast.parse(
            (Path(root) / path).read_text(encoding="utf-8", errors="replace")
        )
    except (OSError, SyntaxError):
        return None
    candidates: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end = getattr(node, "end_lineno", node.lineno)
            if node.lineno <= line <= end:
                candidates.append((end - node.lineno, node.name))
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])[1]


def message_key(message: str) -> str:
    quoted = re.findall(r"'([^']+)'|\"([^\"]+)\"", message or "")
    tokens = [left or right for left, right in quoted]
    if tokens:
        return "|".join(tokens)
    return normalize_message(message)


def apply_instance_keys(findings: list[Any], root: str | Path | None) -> None:
    """Recompute v2 identities for a repo's findings in place.

    Line numbers are not part of the identity. The enclosing symbol, normalized
    line text and the ordinal among identical diagnostics in that scope keep
    duplicate instances separate while allowing code to move.
    """
    groups: dict[tuple[str, str, str, str, str, str], list[Any]] = defaultdict(list)
    for finding in findings:
        finding.fingerprint_version = "v2"
        finding.symbol = finding.symbol or enclosing_symbol(root, finding.file, finding.line)
        context = line_context(root, finding.file, finding.line)
        key = (
            finding.rule_id,
            finding.repo,
            finding.file or "",
            finding.symbol or "",
            message_key(finding.message),
            context,
        )
        finding.instance_key = context
        groups[key].append(finding)
    for key, group in groups.items():
        context = key[5]
        for ordinal, finding in enumerate(
            sorted(group, key=lambda item: (item.line or 0, item.message)), 1
        ):
            finding.instance_key = f"{finding.symbol or ''}|{context}|{ordinal}"
            finding.fingerprint = fingerprint(
                rule_id=finding.rule_id,
                repo=finding.repo,
                path=finding.file,
                symbol=finding.symbol,
                message=finding.message,
                root=root,
                instance_key=finding.instance_key,
                version="v2",
            )
            finding.finding_id = finding_id(finding.fingerprint)


def finding_id(fp: str) -> str:
    return "F-" + fp[:16]


def debt_key(*, rule_id: str, repo: str, subject: str) -> str:
    canonical = canonical_rule(rule_id)
    slug = re.sub(r"[^a-z0-9]+", "-", subject.lower()).strip("-")[:48]
    return f"{canonical}:{repo}:{slug}"


def severity_rank(severity: str) -> int:
    return _SEVERITY_ORDER.get(severity, 99)
