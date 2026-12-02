"""C/C++ analyzer backed by the installed cppcheck."""

from __future__ import annotations

import re
import time
from pathlib import Path

from ..config import EngineeringConfig
from ..util import iter_files, run_command, safe_relpath
from .base import AnalyzerResult, BaseAnalyzer

_LINE = re.compile(
    r"^(?P<path>.+?):(?P<line>\d+):(?P<severity>error|warning|style|performance|portability):"
    r"(?P<id>[a-zA-Z0-9_]+):(?P<text>.*)$"
)


class CppCppcheckAnalyzer(BaseAnalyzer):
    id = "cpp-cppcheck"
    category = "quality"

    def probe(self) -> tuple[bool, str | None, str | None]:
        result = run_command(["cppcheck", "--version"], timeout=10)
        if result.returncode != 0:
            return False, None, result.stderr.strip() or "cppcheck is not installed"
        version = result.stdout.strip() or result.stderr.strip() or None
        return True, version, None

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
        files = iter_files(repo_root, (".cpp", ".cc", ".cxx", ".c", ".hpp", ".h"))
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
        argv = [
            "cppcheck",
            "--enable=warning,performance,portability",
            "--quiet",
            "--inline-suppr",
            "--template={file}:{line}:{severity}:{id}:{message}",
            *[str(path) for path in files],
        ]
        result = run_command(
            argv,
            cwd=repo_root,
            timeout=config.analyzers.cpp.timeout_s,
        )
        findings = []
        for line in (result.stderr + "\n" + result.stdout).splitlines():
            match = _LINE.match(line.strip())
            if not match:
                continue
            severity = self._severity(match.group("severity"))
            path = safe_relpath(Path(match.group("path")), repo_root)
            findings.append(
                self.finding(
                    repo_id=repo_id,
                    commit=commit,
                    scan_id=scan_id,
                    rule_id="CPP-" + match.group("id"),
                    severity=severity,
                    confidence="medium",
                    file=path,
                    line=int(match.group("line")),
                    symbol=None,
                    message=match.group("text").strip() or match.group("id"),
                    remediation="Review the cppcheck finding in context; it is not a proven defect.",
                    category="quality",
                )
            )
        ok = result.returncode in (0, 1)
        status = "complete" if ok and seen <= len(files) else "partial"
        error = None
        if not ok:
            error = result.stderr.strip() or f"cppcheck exited {result.returncode}"
        if seen > len(files):
            error = (error + "; " if error else "") + f"file budget truncation: {len(files)}/{seen}"
        return self.result(
            status=status,
            version=version,
            findings=findings,
            coverage={
                "files_seen": seen,
                "files_applicable": len(files),
                "files_executed": len(files),
                "files_succeeded": len(files) if ok else 0,
                "files_failed": 0 if ok else len(files),
                "files_excluded": seen - len(files),
            },
            error=error,
            started=started,
        )

    @staticmethod
    def _severity(value: str) -> str:
        return {
            "error": "High",
            "warning": "Medium",
            "performance": "Low",
            "portability": "Low",
            "style": "Info",
        }.get(value, "Medium")
