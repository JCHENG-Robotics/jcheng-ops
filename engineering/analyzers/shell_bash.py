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
                coverage={
                    "files_seen": 0,
                    "files_applicable": 0,
                    "files_executed": 0,
                    "files_succeeded": 0,
                    "files_failed": 0,
                    "files_excluded": 0,
                },
                error=None,
                started=started,
            )
        available, version, reason = self.probe()
        if not available:
            return self.result(
                status="unavailable",
                version=None,
                findings=[],
                coverage={
                    "files_seen": seen,
                    "files_applicable": seen,
                    "files_executed": 0,
                    "files_succeeded": 0,
                    "files_failed": 0,
                    "files_excluded": 0,
                },
                error=reason,
                started=started,
            )
        findings = []
        syntax_errors = 0
        tool_failures = 0
        for path in files:
            result = run_command(
                ["bash", "-n", str(path)],
                cwd=repo_root,
                timeout=config.analyzers.shell.timeout_s,
            )
            if result.returncode == 0:
                continue
            if result.returncode in (1, 2):
                syntax_errors += 1
            else:
                tool_failures += 1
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
        status = "partial" if tool_failures or seen > len(files) else "complete"
        error = f"file budget truncation: {len(files)}/{seen}" if seen > len(files) else None
        return self.result(
            status=status,
            version=version,
            findings=findings,
            coverage={
                "files_seen": seen,
                "files_applicable": len(files),
                "files_executed": len(files),
                "files_succeeded": len(files) - tool_failures,
                "files_failed": tool_failures,
                "files_excluded": seen - len(files),
                "syntax_errors": syntax_errors,
            },
            error=error,
            started=started,
        )
