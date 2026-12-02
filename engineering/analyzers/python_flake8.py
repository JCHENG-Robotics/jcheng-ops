"""Python analyzer backed by the already-installed flake8.

Only the bug-oriented ``F`` and ``E9`` families are selected by default.
Complexity (``C901``) is included only when configured. The adapter never
installs flake8; if it is missing the result is ``unavailable``.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from ..config import EngineeringConfig
from ..util import iter_files, run_command, safe_relpath
from .base import AnalyzerResult, BaseAnalyzer

_LINE = re.compile(
    r"^(?P<path>.+?):(?P<line>\d+):(?P<col>\d+):\s*(?P<code>[A-Z]\d{3,4})[:\s]+(?P<text>.+)$"
)

_HIGH = {"F821", "F822", "F823", "F811"}
_CRITICAL = {"E999"}
_LOW = {"F401", "F841", "W291", "W293"}


class PythonFlake8Analyzer(BaseAnalyzer):
    id = "python-flake8"
    category = "quality"

    def probe(self) -> tuple[bool, str | None, str | None]:
        result = run_command([sys.executable, "-m", "flake8", "--version"], timeout=10)
        if result.returncode != 0:
            return False, None, result.stderr.strip() or "flake8 is not installed"
        version = result.stdout.strip().splitlines()[0] if result.stdout.strip() else None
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
        files = iter_files(repo_root, (".py",))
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
        select = config.analyzers.python.select
        if config.analyzers.python.max_complexity:
            select = f"{select},C901"
        findings = []
        errors: list[str] = []
        coverage = {
            "files_seen": seen,
            "files_applicable": len(files),
            "files_executed": 0,
            "files_succeeded": 0,
            "files_failed": 0,
            "files_excluded": seen - len(files),
        }
        for start in range(0, len(files), 80):
            chunk = files[start : start + 80]
            argv = [
                sys.executable,
                "-m",
                "flake8",
                f"--select={select}",
                f"--max-complexity={config.analyzers.python.max_complexity or 100}",
                "--format=%(path)s:%(row)d:%(col)d:%(code)s:%(text)s",
                *[str(path) for path in chunk],
            ]
            result = run_command(
                argv,
                cwd=repo_root,
                timeout=config.analyzers.python.timeout_s,
            )
            coverage["files_executed"] += len(chunk)
            if result.returncode not in (0, 1):
                coverage["files_failed"] += len(chunk)
                errors.append(result.stderr.strip() or f"flake8 exited {result.returncode}")
                continue
            coverage["files_succeeded"] += len(chunk)
            for line in result.stdout.splitlines():
                match = _LINE.match(line.strip())
                if not match:
                    continue
                code = match.group("code")
                path = safe_relpath(Path(match.group("path")), repo_root)
                text = match.group("text")
                severity = self._severity(code)
                findings.append(
                    self.finding(
                        repo_id=repo_id,
                        commit=commit,
                        scan_id=scan_id,
                        rule_id=code,
                        severity=severity,
                        confidence="high",
                        file=path,
                        line=int(match.group("line")),
                        symbol=None,
                        message=text,
                        remediation=self._remediation(code),
                    )
                )
        status = "complete"
        if errors or seen > len(files):
            status = "partial"
        if seen > len(files):
            errors.append(
                f"file budget truncation: analyzed {len(files)} of {seen} Python files"
            )
        return self.result(
            status=status,
            version=version,
            findings=findings,
            coverage={**coverage, "select": select},
            error="; ".join(errors) if errors else None,
            started=started,
        )

    @staticmethod
    def _severity(code: str) -> str:
        if code in _CRITICAL:
            return "Critical"
        if code in _HIGH:
            return "High"
        if code in _LOW:
            return "Low"
        return "Medium"

    @staticmethod
    def _remediation(code: str) -> str | None:
        return {
            "F401": "Remove the unused import, or use it explicitly.",
            "F841": "Remove the unused local, or use it in the intended logic.",
            "F821": "Define or import the missing name; do not rely on an implicit global.",
            "F811": "Remove the duplicate definition or rename one of them.",
            "C901": "Split the function or reduce branching; do not suppress the warning without review.",
            "E999": "Fix the syntax error before any runtime claim.",
        }.get(code)
