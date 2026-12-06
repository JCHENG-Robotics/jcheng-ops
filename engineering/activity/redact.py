"""Field whitelist and secret scanning for shared records.

Shared exports are rebuilt from an allow-list of fields; they are never a
"copy the local record and remove a few keys" operation. Every string that
survives the whitelist is additionally scanned for credentials, absolute
paths, environment dumps and signed URLs. A record that trips the scanner is
blocked from publication (with a local diagnostic), never silently cleaned and
released.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .models import (
    ALIAS_RE,
    DIGEST_RE,
    EVIDENCE_RESULTS,
    EVIDENCE_SCHEMA,
    EVIDENCE_TYPES,
    EVENT_TYPES,
    ID_PATTERNS,
    REPO_SCHEMA,
    RUN_SCHEMA,
    SCHEMA_VERSION,
    TASK_SCHEMA,
)

ENVELOPE_FIELDS = (
    "schema_version",
    "event_id",
    "event_type",
    "task_id",
    "run_id",
    "agent",
    "source",
    "occurred_at",
    "observed_at",
    "recorded_at",
    "digest",
)

TASK_FIELDS = {
    "schema_version",
    "task_id",
    "title",
    "objective",
    "acceptance_criteria",
    "created_at",
    "related_task_ids",
}
RUN_FIELDS = {
    "schema_version",
    "run_id",
    "task_id",
    "agent",
    "agent_identity_source",
    "workspace_alias",
    "machine_alias",
    "started_at",
    "updated_at",
    "ended_at",
    "execution_status",
    "summary",
    "blockers",
    "next_action",
    "verification",
    "last_heartbeat_at",
}
# last_heartbeat_at in a shared run snapshot is the initial start time; heartbeat
# events themselves stay local and are never exported.
PATCH_FIELDS = {
    "updated_at",
    "ended_at",
    "execution_status",
    "summary",
    "blockers",
    "next_action",
    "verification",
}
REPO_FIELDS = {
    "schema_version",
    "repository",
    "branch",
    "base_sha",
    "head_sha",
    "worktree_dirty",
    "local_changes_present",
    "remote_verification_status",
    "pr_url",
    "pr_number",
    "delivery_status",
    "ahead",
    "behind",
    "observed_at",
    "source",
    "limitations",
    "purpose",
}
EVIDENCE_FIELDS = {
    "schema_version",
    "evidence_id",
    "evidence_type",
    "evidence_location",
    "related_commit",
    "result",
    "verification_method",
    "verified_at",
    "digest",
    "limitations",
}

FREE_TEXT_FIELDS = {
    "title",
    "objective",
    "summary",
    "next_action",
    "evidence_location",
    "verification_method",
    "limitations",
    "note",
}
STRUCTURED_LIST_FIELDS = {"acceptance_criteria", "related_task_ids", "blockers"}
VERIFICATION_FIELDS = {"status", "method", "verified_at", "note"}

_SECRET_KEY_RE = re.compile(
    r"(?i)(token|secret|password|passwd|api[_-]?key|apikey|authorization|cookie|"
    r"private[_-]?key|credential|session[_-]?id|bearer)"
)
_SECRET_VALUE_PATTERNS = (
    re.compile(r"(?i)\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{12,}"),
    re.compile(r"(?i)\b(?:token|secret|password|passwd|api[_-]?key)\s*[=:]\s*\S+"),
)
# High-entropy hex is only suspicious in free text; structured SHA and digest
# fields are legitimate and are never scanned with this pattern.
_HEX_TOKEN_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")
_ABSOLUTE_PATH_RE = re.compile(
    r"(?<![\w.-])(?:/(?:home|Users|root|tmp|media|mnt|var|opt|srv)/[^\s'\"]+"
    r"|[A-Za-z]:\\\\?Users\\\\?[^\s'\"]+)"
)
_ENV_ASSIGN_RE = re.compile(r"(?m)^\s*[A-Z][A-Z0-9_]{3,}=\S+")
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
_SENSITIVE_QUERY_NAMES = re.compile(
    r"(?i)^(token|access[_-]?token|key|api[_-]?key|sig|signature|x-amz-signature|"
    r"x-amz-credential|x-amz-security-token|credential|expires|auth|code)$"
)


@dataclass
class RedactionResult:
    event: dict[str, Any] | None
    reasons: list[str] = field(default_factory=list)
    dropped_fields: list[int | str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.event is not None


def is_safe_alias(value: Any) -> bool:
    return isinstance(value, str) and bool(ALIAS_RE.match(value))


def _sanitize_url(url: str) -> tuple[str | None, list[str]]:
    reasons: list[str] = []
    parts = urlsplit(url)
    netloc = parts.netloc
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[1]
        reasons.append("url userinfo removed")
    if parts.query:
        names = [chunk.split("=", 1)[0] for chunk in parts.query.split("&") if chunk]
        if any(_SENSITIVE_QUERY_NAMES.match(name) for name in names):
            return None, ["url carries a credential or signed query parameter"]
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment)), reasons


def scan_text(value: str, *, field_name: str = "text", structured: bool = False) -> list[str]:
    """Return human-readable reasons a string must not be published."""
    reasons: list[str] = []
    for pattern in _SECRET_VALUE_PATTERNS:
        if pattern.search(value):
            reasons.append(f"{field_name}: looks like a credential or raw secret")
            break
    if not structured and _HEX_TOKEN_RE.search(value):
        reasons.append(f"{field_name}: contains a high-entropy hex token")
    if _ABSOLUTE_PATH_RE.search(value):
        reasons.append(f"{field_name}: contains an absolute local path")
    if _ENV_ASSIGN_RE.search(value):
        reasons.append(f"{field_name}: looks like an environment dump")
    for url in _URL_RE.findall(value):
        sanitized, url_reasons = _sanitize_url(url)
        if sanitized is None:
            reasons.extend(f"{field_name}: {reason}" for reason in url_reasons)
    return reasons


def sanitize_value(
    value: Any, *, field_name: str, structured: bool = False
) -> tuple[Any, list[str]]:
    if isinstance(value, str):
        reasons = scan_text(value, field_name=field_name, structured=structured)
        if reasons:
            return None, reasons
        cleaned = value
        for url in _URL_RE.findall(value):
            sanitized, url_reasons = _sanitize_url(url)
            if sanitized is not None and sanitized != url:
                cleaned = cleaned.replace(url, sanitized)
        return cleaned, []
    if isinstance(value, list):
        cleaned_items = []
        reasons: list[str] = []
        for index, item in enumerate(value):
            cleaned, item_reasons = sanitize_value(
                item, field_name=f"{field_name}[{index}]", structured=structured
            )
            reasons.extend(item_reasons)
            cleaned_items.append(cleaned)
        return cleaned_items, reasons
    if isinstance(value, dict):
        cleaned_map: dict[str, Any] = {}
        reasons = []
        for key, item in value.items():
            if _SECRET_KEY_RE.search(str(key)):
                reasons.append(f"{field_name}.{key}: key name looks sensitive")
                continue
            cleaned, item_reasons = sanitize_value(
                item, field_name=f"{field_name}.{key}", structured=structured
            )
            reasons.extend(item_reasons)
            cleaned_map[key] = cleaned
        return cleaned_map, reasons
    return value, []


def _pick(source: dict[str, Any], allowed: set[str], *, prefix: str) -> tuple[dict[str, Any], list[str]]:
    picked: dict[str, Any] = {}
    reasons: list[str] = []
    for key in sorted(allowed):
        if key not in source:
            continue
        leaf = key.rsplit(".", 1)[-1]
        structured = leaf not in FREE_TEXT_FIELDS and leaf not in STRUCTURED_LIST_FIELDS
        value, value_reasons = sanitize_value(
            source[key], field_name=f"{prefix}.{key}", structured=structured
        )
        reasons.extend(value_reasons)
        picked[key] = value
    return picked, reasons


def _check_alias(payload: dict[str, Any], field_name: str, reasons: list[str]) -> None:
    if field_name in payload and not is_safe_alias(payload[field_name]):
        reasons.append(f"{field_name}: not a non-sensitive alias")


def _redact_repo(repo: dict[str, Any], index: int) -> tuple[dict[str, Any] | None, list[str]]:
    picked, reasons = _pick(repo, REPO_FIELDS, prefix=f"repository[{index}]")
    if picked.get("schema_version") != REPO_SCHEMA:
        reasons.append("repository: unexpected schema_version")
    if not re.match(
        r"^(?:\.github|[A-Za-z0-9][A-Za-z0-9._-]{1,63})$",
        str(picked.get("repository", "")),
    ):
        reasons.append("repository: name is not a safe repository identifier")
    limitations, limit_reasons = sanitize_value(
        picked.get("limitations", []), field_name=f"repository[{index}].limitations"
    )
    reasons.extend(limit_reasons)
    picked["limitations"] = limitations
    return (None if reasons else picked), reasons


def _redact_evidence(evidence: dict[str, Any], index: int) -> tuple[dict[str, Any] | None, list[str]]:
    picked, reasons = _pick(evidence, EVIDENCE_FIELDS, prefix=f"evidence[{index}]")
    if picked.get("schema_version") != EVIDENCE_SCHEMA:
        reasons.append("evidence: unexpected schema_version")
    if picked.get("evidence_type") not in EVIDENCE_TYPES:
        reasons.append("evidence: invalid evidence_type")
    if picked.get("result") not in EVIDENCE_RESULTS:
        reasons.append("evidence: invalid result")
    digest = picked.get("digest")
    if digest is not None and not DIGEST_RE.match(str(digest)):
        reasons.append("evidence: digest is not a sha256 digest")
    return (None if reasons else picked), reasons


def _redact_run(run: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    picked, reasons = _pick(run, RUN_FIELDS, prefix="run")
    if picked.get("schema_version") != RUN_SCHEMA:
        reasons.append("run: unexpected schema_version")
    for alias in ("workspace_alias", "machine_alias"):
        _check_alias(picked, alias, reasons)
    verification, verification_reasons = _pick(
        picked.get("verification") or {}, VERIFICATION_FIELDS, prefix="run.verification"
    )
    reasons.extend(verification_reasons)
    picked["verification"] = verification
    return (None if reasons else picked), reasons


def redact_event(event: dict[str, Any]) -> RedactionResult:
    """Return a shared-safe event, or a blocked result with reasons."""
    reasons: list[str] = []
    if event.get("fixture"):
        return RedactionResult(None, ["fixture records are never exported"])
    event_type = event.get("event_type")
    if event_type not in EVENT_TYPES:
        return RedactionResult(None, [f"unknown event_type {event_type!r}"])
    if event_type == "run.heartbeat":
        return RedactionResult(None, ["heartbeats stay local"])

    redacted: dict[str, Any] = {}
    for key in ENVELOPE_FIELDS:
        if key not in event:
            continue
        value, value_reasons = sanitize_value(event[key], field_name=key, structured=True)
        reasons.extend(value_reasons)
        redacted[key] = value
    redacted["schema_version"] = SCHEMA_VERSION
    redacted["redaction"] = {"policy": "agent-activity.whitelist.v1", "heartbeats": "local_only"}

    if not ID_PATTERNS["event_id"].match(str(redacted.get("event_id", ""))):
        reasons.append("event: invalid event_id")
    if not ID_PATTERNS["task_id"].match(str(redacted.get("task_id", ""))):
        reasons.append("event: invalid task_id")

    body = event.get("body") or {}
    clean_body: dict[str, Any] = {}
    if event_type == "task.created":
        task, task_reasons = _pick(body.get("task") or {}, TASK_FIELDS, prefix="task")
        reasons.extend(task_reasons)
        if task.get("schema_version") != TASK_SCHEMA:
            reasons.append("task: unexpected schema_version")
        clean_body["task"] = task
    elif event_type == "run.started":
        run, run_reasons = _redact_run(body.get("run") or {})
        reasons.extend(run_reasons)
        clean_body["run"] = run
        repos = []
        for index, repo in enumerate(body.get("repositories", []) or []):
            clean_repo, repo_reasons = _redact_repo(repo, index)
            reasons.extend(repo_reasons)
            repos.append(clean_repo)
        clean_body["repositories"] = repos
    elif event_type in ("run.updated", "run.ended"):
        patch, patch_reasons = _pick(body.get("patch") or {}, PATCH_FIELDS, prefix="patch")
        reasons.extend(patch_reasons)
        verification, verification_reasons = _pick(
            patch.get("verification") or {}, VERIFICATION_FIELDS, prefix="patch.verification"
        )
        reasons.extend(verification_reasons)
        if "verification" in patch:
            patch["verification"] = verification
        clean_body["patch"] = patch
        repos = []
        for index, repo in enumerate(body.get("repositories", []) or []):
            clean_repo, repo_reasons = _redact_repo(repo, index)
            reasons.extend(repo_reasons)
            repos.append(clean_repo)
        clean_body["repositories"] = repos
        evidence = []
        for index, item in enumerate(body.get("evidence", []) or []):
            clean_item, item_reasons = _redact_evidence(item, index)
            reasons.extend(item_reasons)
            evidence.append(clean_item)
        clean_body["evidence"] = evidence
    elif event_type == "run.observed":
        repos = []
        for index, repo in enumerate(body.get("repositories", []) or []):
            clean_repo, repo_reasons = _redact_repo(repo, index)
            reasons.extend(repo_reasons)
            repos.append(clean_repo)
        clean_body["repositories"] = repos
        coverage, coverage_reasons = sanitize_value(
            body.get("coverage", {}), field_name="coverage", structured=True
        )
        reasons.extend(coverage_reasons)
        clean_body["coverage"] = coverage
    elif event_type == "evidence.recorded":
        evidence = []
        for index, item in enumerate(body.get("evidence", []) or []):
            clean_item, item_reasons = _redact_evidence(item, index)
            reasons.extend(item_reasons)
            evidence.append(clean_item)
        clean_body["evidence"] = evidence
    redacted["body"] = clean_body

    if reasons:
        return RedactionResult(None, reasons)
    from .store import event_digest

    redacted["digest"] = event_digest(redacted)
    return RedactionResult(redacted, [])
