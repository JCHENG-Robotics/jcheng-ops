"""Documentation-set checks for the ecosystem's four-document standard."""

from __future__ import annotations

import re
import time
from pathlib import Path

from ..config import EngineeringConfig
from ..docmeta import declared_version, version_matches
from ..util import sha256_text
from .base import AnalyzerResult, BaseAnalyzer

DOC_FILES = ("README.md", "README.zh-CN.md", "ROADMAP.md", "CHANGELOG.md", "ACCEPTANCE.md")
REQUIRED = ("README.md", "ROADMAP.md", "CHANGELOG.md", "ACCEPTANCE.md")
VOCABULARY = (
    "pass",
    "partial",
    "inconclusive",
    "fail",
    "complete",
    "in progress",
    "verified",
    "partially verified",
    "unverified",
    "deployed",
    "experimental",
    "frozen",
    "archived",
)


class DocsAnalyzer(BaseAnalyzer):
    id = "docs"
    category = "docs"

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
        started = time.monotonic()
        findings = []
        present = {name: (repo_root / name).is_file() for name in DOC_FILES}
        for name in REQUIRED:
            if present[name]:
                continue
            findings.append(
                self.finding(
                    repo_id=repo_id,
                    commit=commit,
                    scan_id=scan_id,
                    rule_id="DOC-MISSING",
                    severity="Medium" if name != "README.zh-CN.md" else "Low",
                    confidence="high",
                    file=name,
                    line=None,
                    symbol=name,
                    message=f"required document {name} is missing",
                    remediation="Add the document following the organization documentation standard.",
                )
            )
        acceptance = repo_root / "ACCEPTANCE.md"
        if acceptance.is_file():
            text = acceptance.read_text(encoding="utf-8", errors="replace")
            match = re.search(r">\s*Status:\s*\*\*([^*]+)\*\*", text)
            if not match:
                findings.append(
                    self.finding(
                        repo_id=repo_id,
                        commit=commit,
                        scan_id=scan_id,
                        rule_id="DOC-STATUS",
                        severity="Low",
                        confidence="medium",
                        file="ACCEPTANCE.md",
                        line=None,
                        symbol=None,
                        message="ACCEPTANCE.md has no parseable status block",
                        remediation="Add a `> Status: **...**` block with the standard vocabulary.",
                    )
                )
            else:
                status = match.group(1).strip().split(" as of ")[0].strip().lower()
                if not any(status.startswith(term) for term in VOCABULARY):
                    findings.append(
                        self.finding(
                            repo_id=repo_id,
                            commit=commit,
                            scan_id=scan_id,
                            rule_id="DOC-STATUS",
                            severity="Low",
                            confidence="medium",
                            file="ACCEPTANCE.md",
                            line=None,
                            symbol=status,
                            message=f"acceptance status {status!r} is not standard vocabulary",
                            remediation="Use Complete/In progress/Planned/Not started or a verification term.",
                        )
                    )
        version = None
        if (repo_root / "VERSION").is_file():
            version = (repo_root / "VERSION").read_text(encoding="utf-8").strip()
        readme = repo_root / "README.md"
        if version and readme.is_file():
            readme_version = declared_version(
                readme.read_text(encoding="utf-8", errors="replace")
            )
            if readme_version and not version_matches(readme_version, version):
                findings.append(
                    self.finding(
                        repo_id=repo_id,
                        commit=commit,
                        scan_id=scan_id,
                        rule_id="DOC-VERSION-DRIFT",
                        severity="Low",
                        confidence="medium",
                        file="README.md",
                        line=None,
                        symbol=version,
                        message=f"README declares v{readme_version} but VERSION is {version}",
                        remediation="Update the explicit README Version declaration to the released VERSION.",
                    )
                )
        return self.result(
            status="complete",
            version=None,
            findings=findings,
            coverage={
                "files_seen": len(DOC_FILES),
                "files_applicable": len(DOC_FILES),
                "files_executed": len(DOC_FILES),
                "files_succeeded": len(DOC_FILES),
                "files_failed": 0,
                "files_excluded": 0,
                "documents_present": sum(present.values()),
                "evidence": sha256_text(str(present)),
            },
            error=None,
            started=started,
        )
