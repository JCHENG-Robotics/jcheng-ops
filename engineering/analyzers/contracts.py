"""Contract and ecosystem-lock checks.

The contract hash and the lock are authoritative in ``jcheng-interfaces`` and
``jcheng-system``. This adapter reads them and reports shape/coverage drift; it
never recomputes the contract hash and never edits a pin.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterator

from .. import workspace
from ..config import EngineeringConfig
from ..util import run_command, sha256_text, version_in_range
from .base import AnalyzerResult, BaseAnalyzer


class ContractsAnalyzer(BaseAnalyzer):
    id = "contracts"
    category = "contract"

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
        raise NotImplementedError("contracts is an ecosystem-level analyzer")

    def run_ecosystem(
        self,
        *,
        root: Path,
        scan_id: str,
        config: EngineeringConfig,
    ) -> AnalyzerResult:
        started = time.monotonic()
        lock_path = root / "jcheng-system" / "locks" / "ecosystem.lock.yaml"
        if not lock_path.is_file():
            return self.result(
                status="unavailable",
                version=None,
                findings=[],
                coverage={"lock": str(lock_path)},
                error="ecosystem lock is missing",
                started=started,
            )
        lock = self._load_lock(lock_path)
        if lock is None:
            return self.result(
                status="unavailable",
                version=None,
                findings=[],
                coverage={"lock": str(lock_path)},
                error="PyYAML is required or the ecosystem lock is not readable",
                started=started,
            )
        interfaces_pin = (lock.get("repos") or {}).get("jcheng-interfaces") or {}
        locked_version = str(interfaces_pin.get("version", ""))
        locked_hash = str(interfaces_pin.get("contract_hash", ""))
        modules = lock.get("modules") if isinstance(lock.get("modules"), dict) else {}
        schema_path = root / "jcheng-interfaces" / "schemas" / "capability-manifest.v1.schema.json"
        validator = self._validator(schema_path)
        counts = {"v1_valid": 0, "v1_invalid": 0, "legacy": 0, "missing": 0, "total": 0}
        findings = []
        schema_unavailable = False

        for repo_id, manifest_path in self._manifest_paths(root, config):
            counts["total"] += 1
            if not manifest_path.is_file():
                counts["missing"] += 1
                findings.append(self._missing_finding(repo_id, scan_id))
                continue
            manifest, error = self._read_manifest(manifest_path)
            if error:
                counts["v1_invalid"] += 1
                findings.append(self._invalid(repo_id, scan_id, "capability.yaml", error))
                continue
            if not manifest or manifest.get("schema_version") != 1:
                counts["legacy"] += 1
                findings.append(self._legacy_finding(repo_id, scan_id))
                continue
            valid, shape_findings, validator_missing = self._shape_findings(
                repo_id, manifest, validator, scan_id
            )
            schema_unavailable = schema_unavailable or validator_missing
            if valid:
                counts["v1_valid"] += 1
            else:
                counts["v1_invalid"] += 1
            findings.extend(shape_findings)
            findings.extend(
                self._pin_findings(
                    repo_id=repo_id,
                    manifest=manifest,
                    modules=modules,
                    locked_hash=locked_hash,
                    locked_version=locked_version,
                    repo_dir=manifest_path.parent,
                    scan_id=scan_id,
                    config=config,
                )
            )

        lock_ok, lock_error = self._verify_lock(root)
        if lock_error:
            findings.append(self._lock_error_finding(scan_id, lock_error))
        status = "partial" if schema_unavailable else "complete"
        error = "jsonschema unavailable; v1 shape was not validated" if schema_unavailable else None
        return self.result(
            status=status,
            version=None,
            findings=findings,
            coverage={
                "lock_release": lock.get("release"),
                "locked_interfaces": locked_version,
                "locked_hash": locked_hash,
                "locked_modules": sorted(modules),
                "lock_ok": lock_ok,
                "manifest_counts": counts,
                "lock_sha256": sha256_text(json.dumps(lock, sort_keys=True)),
            },
            error=error,
            started=started,
        )

    @staticmethod
    def _load_lock(path: Path) -> dict[str, Any] | None:
        try:
            import yaml
        except ImportError:
            return None
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - report as unavailable
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _manifest_paths(root: Path, config: EngineeringConfig) -> Iterator[tuple[str, Path]]:
        for repo_dir in sorted(root.iterdir(), key=lambda path: path.name):
            if not repo_dir.is_dir():
                continue
            if repo_dir.name in config.workspace.exclude_repos:
                continue
            if repo_dir.name in {".worktrees", "node_modules", "build", "install", "log"}:
                continue
            if not (repo_dir / ".git").exists() and repo_dir.name != ".github":
                if not (repo_dir / "capability.yaml").is_file():
                    continue
            yield repo_dir.name, repo_dir / "capability.yaml"

    @staticmethod
    def _read_manifest(path: Path) -> tuple[dict[str, Any] | None, str | None]:
        try:
            import yaml
        except ImportError:
            return None, "PyYAML is required to read capability.yaml"
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - report, do not crash
            return None, f"manifest parse error: {exc}"
        if not isinstance(data, dict):
            return None, "manifest is not a mapping"
        return data, None

    def _shape_findings(
        self,
        repo_id: str,
        manifest: dict[str, Any],
        validator: Any,
        scan_id: str,
    ) -> tuple[bool, list[Any], bool]:
        if validator is None:
            return True, [], True
        errors = sorted(validator.iter_errors(manifest), key=lambda error: list(error.path))
        if not errors:
            return True, [], False
        first = errors[0]
        return (
            False,
            [
                self._invalid(
                    repo_id,
                    scan_id,
                    "capability.yaml",
                    f"schema violation at {list(first.path)}: {first.message}",
                )
            ],
            False,
        )

    def _pin_findings(
        self,
        *,
        repo_id: str,
        manifest: dict[str, Any],
        modules: dict[str, Any],
        locked_hash: str,
        locked_version: str,
        repo_dir: Path,
        scan_id: str,
        config: EngineeringConfig,
    ) -> list[Any]:
        contract = manifest.get("contract") if isinstance(manifest.get("contract"), dict) else {}
        if repo_id not in modules:
            return self._not_in_lock_findings(repo_id, manifest, scan_id, config)
        module_commit = str((modules.get(repo_id) or {}).get("commit", ""))
        worktree_head = (
            workspace.git_text(repo_dir, "rev-parse", "HEAD")
            if (repo_dir / ".git").exists()
            else None
        )
        stale = bool(module_commit and worktree_head and module_commit != worktree_head)
        stale_note = (
            " (worktree is not at the locked commit; baseline_stale)" if stale else ""
        )
        findings = []
        if contract.get("contract_hash") != locked_hash:
            findings.append(
                self._pin_finding(
                    repo_id=repo_id,
                    commit=worktree_head,
                    scan_id=scan_id,
                    message="manifest contract_hash differs from the locked interfaces hash"
                    + stale_note,
                    stale=stale,
                )
            )
        spec = str(contract.get("interfaces", ""))
        if locked_version and not version_in_range(spec, locked_version):
            findings.append(
                self._pin_finding(
                    repo_id=repo_id,
                    commit=worktree_head,
                    scan_id=scan_id,
                    message=f"interfaces range {spec!r} does not include locked {locked_version}"
                    + stale_note,
                    stale=stale,
                )
            )
        return findings

    def _pin_finding(
        self,
        *,
        repo_id: str,
        commit: str | None,
        scan_id: str,
        message: str,
        stale: bool,
    ):
        finding = self.finding(
            repo_id=repo_id,
            commit=commit,
            scan_id=scan_id,
            rule_id="CONTRACT-PIN-MISMATCH",
            severity="High",
            confidence="low" if stale else "high",
            file="capability.yaml",
            line=None,
            symbol=repo_id,
            message=message,
            remediation="Re-pin through a reviewed contract migration; do not auto-update.",
        )
        finding.baseline_state = "stale" if stale else "unknown"
        return finding

    def _not_in_lock_findings(
        self,
        repo_id: str,
        manifest: dict[str, Any],
        scan_id: str,
        config: EngineeringConfig,
    ) -> list[Any]:
        layer = config.registry_entry(repo_id).layer
        safety = manifest.get("safety")
        safety_class = safety.get("class") if isinstance(safety, dict) else None
        if layer not in {"L3", "L4"} or safety_class == "offline":
            return []
        return [
            self.finding(
                repo_id=repo_id,
                commit=None,
                scan_id=scan_id,
                rule_id="CONTRACT-NOT-IN-LOCK",
                severity="Medium",
                confidence="medium",
                file="capability.yaml",
                line=None,
                symbol=repo_id,
                message=(
                    "runtime capability repository has no ecosystem-lock entry; "
                    "its independent pin is not part of a verified combination"
                ),
                remediation=(
                    "Either add it to the lock through the system release process "
                    "or document why it is outside."
                ),
            )
        ]

    def _missing_finding(self, repo_id: str, scan_id: str):
        return self.finding(
            repo_id=repo_id,
            commit=None,
            scan_id=scan_id,
            rule_id="CONTRACT-MANIFEST-MISSING",
            severity="High" if repo_id in {"jcheng-system", "jcheng-interfaces"} else "Medium",
            confidence="high",
            file="capability.yaml",
            line=None,
            symbol=repo_id,
            message="no capability manifest",
            remediation="Add capability-manifest.v1 or record a reviewed exception.",
        )

    def _legacy_finding(self, repo_id: str, scan_id: str):
        return self.finding(
            repo_id=repo_id,
            commit=None,
            scan_id=scan_id,
            rule_id="CONTRACT-MANIFEST-LEGACY",
            severity="Medium",
            confidence="high",
            file="capability.yaml",
            line=None,
            symbol=repo_id,
            message="manifest does not declare schema_version 1",
            remediation="Migrate through the contract-review process; do not rewrite unilaterally.",
        )

    def _lock_error_finding(self, scan_id: str, message: str):
        return self.finding(
            repo_id="jcheng-system",
            commit=None,
            scan_id=scan_id,
            rule_id="CONTRACT-LOCK-ERROR",
            severity="High",
            confidence="high",
            file="locks/ecosystem.lock.yaml",
            line=None,
            symbol="verify_lock",
            message=message,
            remediation="Reconcile the lock and the pinned contract through the system release process.",
        )

    def _invalid(self, repo_id: str, scan_id: str, path: str, message: str):
        return self.finding(
            repo_id=repo_id,
            commit=None,
            scan_id=scan_id,
            rule_id="CONTRACT-MANIFEST-INVALID",
            severity="High",
            confidence="high",
            file=path,
            line=None,
            symbol=repo_id,
            message=message,
            remediation="Fix the manifest or the contract schema through the owning review process.",
        )

    @staticmethod
    def _validator(schema_path: Path):
        if not schema_path.is_file():
            return None
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            return None
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            return Draft202012Validator(schema)
        except Exception:  # noqa: BLE001 - schema validation is best effort
            return None

    @staticmethod
    def _verify_lock(root: Path) -> tuple[bool | None, str | None]:
        script = root / "jcheng-system" / "tools" / "verify_lock.py"
        if not script.is_file():
            return None, None
        result = run_command(
            [
                "python3",
                str(script),
                "--root",
                str(root / "jcheng-system"),
                "--interfaces-root",
                str(root / "jcheng-interfaces"),
            ],
            timeout=30,
        )
        if result.returncode == 0 and "LOCK OK" in result.stdout:
            return True, None
        detail = (result.stderr or result.stdout).strip().splitlines()
        return False, (detail[1].strip() if len(detail) > 1 else detail[0] if detail else "lock check failed")
