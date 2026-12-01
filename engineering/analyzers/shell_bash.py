"""Shell syntax analyzer using ``bash -n``.

This is not shellcheck. Semantic shell issues are reported as ``Unknown`` in
the health report, not as clean.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..config import EngineeringConfig
from ..util import iter_files, run_command, safe_relpath
from .base import AnalyzerResult, BaseAnalyzer


class ShellBashAnalyzer(BaseAnalyzer):
    id = "shell-bash"
    category = "quality"

    def probe(self) -> tuple[bool, str | None, str | None]:
        result = run_command(["bash", "--version"], timeout=10)
        if result.returncode != 0:
            return False, None, "bash is not installed"
        return True, result.stdout.strip().splitlines()[0] if result.stdout else None, None

    def run(
        self,
        *,
        repo_id: str,
        repo_root: Path,
        commit: str | None,
        scan_id: str,
        config: EngineeringConfig,
    ) -> AnalyzerResult:
        started = time.monotonic()
        files = iter_files(repo_root, (".sh", ".bash"))
        seen = len(files)
        files = files[: config.budget.max_files_per_repo]
        if not files:
            return self.result(
                status="not_applicable",
                version=None,
                findings=[],
                coverage={"files_analyzed": 0, "files_seen": 0},
                error=None,
                started=started,
            )
        available, version, reason = self.probe()
        if not available:
            return self.result(
                status="unavailable",
                version=None,
                findings=[],
                coverage={"files_analyzed": 0, "files_seen": seen},
                error=reason,
                started=started,
            )
        findings = []
        failures = 0
        for path in files:
            result = run_command(
                ["bash", "-n", str(path)],
                cwd=repo_root,
                timeout=config.analyzers.shell.timeout_s,
            )
            if result.returncode == 0:
                continue
            failures += 1
            message = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "bash -n failed"
            findings.append(
                self.finding(
                    repo_id=repo_id,
                    commit=commit,
                    scan_id=scan_id,
                    rule_id="SH-SYNTAX",
                    severity="High",
                    confidence="high",
                    file=safe_relpath(path, repo_root),
                    line=None,
                    symbol=None,
                    message=message,
                    remediation="Fix the shell syntax error and re-run bash -n.",
                )
            )
        status = "partial" if seen > len(files) else "complete"
        error = f"file budget truncation: {len(files)}/{seen}" if seen > len(files) else None
        return self.result(
            status=status,
            version=version,
            findings=findings,
            coverage={"files_analyzed": len(files), "files_seen": seen, "failures": failures},
            error=error,
            started=started,
        )
