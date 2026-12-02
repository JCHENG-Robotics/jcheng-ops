"""TypeScript analyzer using a repository-local ``tsc`` only.

The adapter never installs TypeScript. A frozen snapshot normally has no
``node_modules``; in that case the result is ``unavailable`` rather than a
silent pass.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from ..config import EngineeringConfig
from ..util import iter_files, run_command, safe_relpath
from .base import AnalyzerResult, BaseAnalyzer

_LINE = re.compile(
    r"^(?P<path>.+?)\((?P<line>\d+),(?P<col>\d+)\):\s*error\s+"
    r"(?P<code>TS\d+):\s*(?P<text>.+)$"
)


class TypeScriptTscAnalyzer(BaseAnalyzer):
    id = "typescript-tsc"
    category = "quality"

    def probe(self) -> tuple[bool, str | None, str | None]:
        return True, None, None

    def _local_tsc(self, root: Path) -> Path | None:
        for candidate in (
            root / "node_modules" / ".bin" / "tsc",
            root / "frontend" / "node_modules" / ".bin" / "tsc",
        ):
            if candidate.is_file():
                return candidate
        return None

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
        files = iter_files(repo_root, (".ts", ".tsx"))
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
        tsc = self._local_tsc(repo_root)
        if tsc is None:
            return self.result(
                status="unavailable",
                version=None,
                findings=[],
                coverage={
                    "files_seen": len(files),
                    "files_applicable": len(files),
                    "files_executed": 0,
                    "files_succeeded": 0,
                    "files_failed": 0,
                    "files_excluded": 0,
                },
                error="no repository-local node_modules/.bin/tsc; not installed by Engineering Ops",
                started=started,
            )
        project_dir = repo_root / "frontend" if (repo_root / "frontend" / "tsconfig.json").is_file() else repo_root
        version_result = run_command([str(tsc), "--version"], timeout=10)
        version = version_result.stdout.strip() or None
        result = run_command(
            [str(tsc), "--noEmit", "--incremental", "false"],
            cwd=project_dir,
            timeout=config.analyzers.typescript.timeout_s,
        )
        findings = []
        for line in result.stdout.splitlines():
            match = _LINE.match(line.strip())
            if not match:
                continue
            findings.append(
                self.finding(
                    repo_id=repo_id,
                    commit=commit,
                    scan_id=scan_id,
                    rule_id=match.group("code"),
                    severity="High",
                    confidence="high",
                    file=safe_relpath(Path(match.group("path")), project_dir),
                    line=int(match.group("line")),
                    symbol=None,
                    message=match.group("text").strip(),
                    remediation="Fix the TypeScript error or document the exception; do not disable the check globally.",
                )
            )
        ok = result.returncode in (0, 1)
        status = "complete" if ok else "partial"
        error = None
        if not ok and result.stderr.strip():
            error = result.stderr.strip()
        return self.result(
            status=status,
            version=version,
            findings=findings,
            coverage={
                "files_seen": len(files),
                "files_applicable": len(files),
                "files_executed": len(files),
                "files_succeeded": len(files) if ok else 0,
                "files_failed": 0 if ok else len(files),
                "files_excluded": 0,
                "project_dir": safe_relpath(project_dir, repo_root),
            },
            error=error,
            started=started,
        )
