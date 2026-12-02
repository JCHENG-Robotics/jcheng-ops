"""Adapter for the organization's existing boundary checker.

The rule authority stays in ``.github``. This module only executes the checker
and normalises its JSON findings; it does not carry a second copy of B1-B12.
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path

from ..config import EngineeringConfig
from ..util import run_command, sha256_text
from .base import AnalyzerResult, BaseAnalyzer


class ArchitectureAnalyzer(BaseAnalyzer):
    id = "architecture-boundaries"
    category = "architecture"

    def probe(self) -> tuple[bool, str | None, str | None]:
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
        raise NotImplementedError("architecture is an ecosystem-level analyzer")

    def run_ecosystem(
        self,
        *,
        root: Path,
        scan_id: str,
        config: EngineeringConfig,
    ) -> AnalyzerResult:
        started = time.monotonic()
        checker = root / ".github" / "scripts" / "check_boundaries.py"
        if not checker.is_file():
            return self.result(
                status="unavailable",
                version=None,
                findings=[],
                coverage={"checker": str(checker)},
                error="organization boundary checker is missing",
                started=started,
            )
        with tempfile.TemporaryDirectory(prefix="engineering-boundary-") as temp_dir:
            out = Path(temp_dir)
            result = run_command(
                ["python3", str(checker), "--root", str(root), "--mode", "report", "--out", str(out)],
                timeout=120,
            )
            report_path = out / "boundary-report.json"
            if result.returncode != 0 or not report_path.is_file():
                return self.result(
                    status="partial",
                    version=None,
                    findings=[],
                    coverage={"checker": str(checker), "rc": result.returncode},
                    error=(result.stderr or result.stdout).strip()[:1000] or "checker produced no report",
                    started=started,
                )
            report = json.loads(report_path.read_text(encoding="utf-8"))
        findings = []
        for item in report.get("findings", []):
            evidence = str(item.get("evidence", ""))
            file, line = self._split_evidence(evidence)
            finding = self.finding(
                repo_id=str(item.get("repo", "ecosystem")),
                commit=None,
                scan_id=scan_id,
                rule_id="ARCH-" + str(item.get("rule", "?")),
                severity=str(item.get("severity", "Medium")),
                confidence="medium",
                file=file,
                line=line,
                symbol=str(item.get("rule", "")),
                message=str(item.get("message", "")),
                remediation=str(item.get("suggestion", "")) or None,
                category="architecture",
            )
            finding.status = str(item.get("status", "open"))
            if item.get("waiver"):
                finding.source_ref = str(item.get("waiver"))
            findings.append(finding)
        return self.result(
            status="complete",
            version=None,
            findings=findings,
            coverage={
                "checker": str(checker),
                "repos": len(report.get("repos", [])),
                "summary": report.get("summary", {}),
                "report_sha256": sha256_text(json.dumps(report, sort_keys=True)),
            },
            error=None,
            started=started,
        )

    @staticmethod
    def _split_evidence(evidence: str) -> tuple[str | None, int | None]:
        if ":" not in evidence:
            return evidence or None, None
        path, _, maybe_line = evidence.rpartition(":")
        if maybe_line.isdigit():
            return path, int(maybe_line)
        return evidence, None
