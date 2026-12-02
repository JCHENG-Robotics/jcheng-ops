"""Shared analyzer protocol and finding construction."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from ..config import EngineeringConfig
from ..fingerprint import canonical_rule, fingerprint, finding_id
from ..models import Finding
from ..util import sha256_text


@dataclass
class AnalyzerResult:
    analyzer: str
    version: str | None
    status: str
    findings: list[Finding] = field(default_factory=list)
    coverage: dict = field(default_factory=dict)
    error: str | None = None
    duration_ms: int = 0


class BaseAnalyzer:
    """An analyzer that can be unavailable without failing the whole scan."""

    id = "base"
    category = "quality"

    def probe(self) -> tuple[bool, str | None, str | None]:
        """Return ``(available, version, reason)``."""
        return True, None, None

    def run(
        self,
        *,
        repo_id: str,
        repo_root: Path,
        commit: str | None,
        scan_id: str,
        config: EngineeringConfig,
    ) -> AnalyzerResult:
        raise NotImplementedError

    def result(
        self,
        *,
        status: str,
        version: str | None,
        findings: list[Finding],
        coverage: dict,
        error: str | None,
        started: float,
    ) -> AnalyzerResult:
        return AnalyzerResult(
            analyzer=self.id,
            version=version,
            status=status,
            findings=findings,
            coverage=coverage,
            error=error,
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    def finding(
        self,
        *,
        repo_id: str,
        commit: str | None,
        scan_id: str,
        rule_id: str,
        severity: str,
        confidence: str,
        file: str | None,
        line: int | None,
        symbol: str | None,
        message: str,
        remediation: str | None,
        category: str | None = None,
    ) -> Finding:
        fp = fingerprint(
            rule_id=rule_id,
            repo=repo_id,
            path=file,
            symbol=symbol,
            message=message,
        )
        return Finding(
            finding_id=finding_id(fp),
            fingerprint=fp,
            scan_id=scan_id,
            repo=repo_id,
            repo_commit=commit,
            rule_id=rule_id,
            canonical_rule=canonical_rule(rule_id),
            analyzer=self.id,
            analyzer_version=None,
            category=category or self.category,
            severity=severity,
            confidence=confidence,
            file=file,
            line=line,
            end_line=line,
            symbol=symbol,
            message=message,
            remediation=remediation,
            evidence_sha256=sha256_text(f"{repo_id}:{file}:{line}:{message}"),
        )
