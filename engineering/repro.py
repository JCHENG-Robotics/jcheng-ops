"""Trusted, isolated execution of external audit reproduction tests.

Nothing here runs unless a trust entry pins the script hash and the container
image ID. The container has no network, no host credentials, a read-only root
filesystem, dropped capabilities and read-only target mounts. If the isolation
is unavailable, the caller must keep the item at Needs Revalidation.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .util import EngineeringError, now_iso, sha256_file, sha256_text

STATUSES = (
    "passed",
    "failed",
    "error",
    "skipped",
    "xfail",
    "missing",
    "timeout",
    "unknown",
    "untrusted",
    "isolation_unavailable",
    "incomplete_targets",
    "runner_error",
)


@dataclass
class TrustEntry:
    id: str
    path: Path
    sha256: str
    purpose: str
    repos: list[str]
    runner: str
    image: str
    image_id: str
    verification_sha256: str
    expected_tests: list[str]


def load_trust(path: Path) -> list[TrustEntry]:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - environment guard
        raise EngineeringError("PyYAML is required for the repro trust file", exit_code=2) from exc
    if not path.is_file():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = []
    for item in data.get("scripts", []) or []:
        if not isinstance(item, dict):
            continue
        entries.append(
            TrustEntry(
                id=str(item.get("id", "")),
                path=Path(str(item.get("path", ""))).expanduser(),
                sha256=str(item.get("sha256", "")),
                purpose=str(item.get("purpose", "")),
                repos=[str(repo) for repo in item.get("repos", [])],
                runner=str(item.get("runner", "docker")),
                image=str(item.get("image", "")),
                image_id=str(item.get("image_id", "")),
                verification_sha256=str(item.get("verification_sha256", "")),
                expected_tests=[
                    str(name) for name in item.get("expected_tests", [])
                ],
            )
        )
    return entries


def _clean_env(temp_home: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(temp_home),
        "DOCKER_CONFIG": str(temp_home / ".docker"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }


def _docker_image_id(image: str, temp_home: Path) -> str | None:
    try:
        result = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image],
            capture_output=True,
            text=True,
            timeout=15,
            env=_clean_env(temp_home),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _junit_status(case: ET.Element) -> str:
    for child in case:
        if child.tag == "failure":
            return "failed"
        if child.tag == "error":
            return "error"
        if child.tag == "skipped":
            kind = (child.attrib.get("type", "") + " " + child.attrib.get("message", "")).lower()
            return "xfail" if "xfail" in kind else "skipped"
    return "passed"


def parse_junit(path: Path) -> dict[str, str]:
    """Return test name -> strict status; never treat skipped as passed."""
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError) as exc:
        raise EngineeringError(f"cannot parse JUnit XML: {exc}", exit_code=3) from exc
    result: dict[str, str] = {}
    for case in tree.iter("testcase"):
        name = case.attrib.get("name", "")
        classname = case.attrib.get("classname", "")
        if name:
            key = f"{classname}::{name}" if classname else name
            if key in result:
                # A duplicate full id makes the result ambiguous; never let a
                # later "passed" overwrite an earlier skipped/failed case.
                result[key] = "ambiguous"
            else:
                result[key] = _junit_status(case)
    return result


def _patch_script(source: Path, destination: Path, root: str) -> None:
    text = source.read_text(encoding="utf-8")
    patched, count = re.subn(
        r"^REPO_ROOT = Path\(.*\)$",
        f'REPO_ROOT = Path("{root}")',
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise EngineeringError(
            "reproduction script does not expose a single REPO_ROOT assignment",
            exit_code=3,
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(patched, encoding="utf-8")


def _expected_map(
    verification: dict[str, Any], repos: set[str]
) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for finding in verification.get("findings", []) or []:
        if str(finding.get("repo", "")) not in repos:
            continue
        audit_id = str(finding.get("id", ""))
        names = [str(item.get("name", "")) for item in finding.get("repro_tests", []) or []]
        result[audit_id] = [name for name in names if name]
    return result


def _actual_by_name(actual: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    grouped: dict[str, list[str]] = {}
    for full_id, status in actual.items():
        name = full_id.split("::", 1)[1] if "::" in full_id else full_id
        grouped.setdefault(name, []).append(status)
    ambiguous = sorted(name for name, values in grouped.items() if len(values) > 1)
    return {name: values[0] for name, values in grouped.items() if len(values) == 1}, ambiguous


def _classify_suite(
    *,
    expected: list[str],
    actual: dict[str, str],
    timed_out: bool,
) -> tuple[str, str, list[dict[str, Any]]]:
    if timed_out:
        return "timeout", "reproduction container timed out", []
    if not expected:
        return "missing", "no pre-registered reproduction test for this finding", []
    by_name, ambiguous = _actual_by_name(actual)
    tests = [{"name": name, "status": by_name.get(name, "missing")} for name in expected]
    if ambiguous:
        return "unknown", f"duplicate test names: {', '.join(ambiguous[:5])}", tests
    for name in expected:
        if name not in by_name:
            return "missing", f"expected test was not collected: {name}", tests
    for bad in ("error", "failed", "timeout", "skipped", "xfail", "ambiguous", "unknown"):
        bad_tests = [name for name in expected if by_name[name] == bad]
        if bad_tests:
            return bad, f"{bad} expected tests: {', '.join(bad_tests)}", tests
    unexpected = [name for name in expected if by_name[name] != "passed"]
    if unexpected:
        return (
            "unknown",
            f"unrecognised test status for: {', '.join(unexpected[:5])}",
            tests,
        )
    return "passed", "all pre-registered tests passed", tests


def _base_results(expected_map: dict[str, list[str]]) -> dict[str, dict[str, Any]]:
    return {
        audit_id: {
            "status": "isolation_unavailable",
            "expected": names,
            "actual": [],
            "tests": [],
            "reason": "no trusted reproduction runner was used",
            "script_sha256": None,
            "image_id": None,
            "target_commit": None,
            "runner": "docker",
        }
        for audit_id, names in expected_map.items()
    }


def _fail(
    base: dict[str, dict[str, Any]],
    status: str,
    reason: str,
    *,
    script_sha256: str | None = None,
    image_id: str | None = None,
) -> dict[str, dict[str, Any]]:
    for item in base.values():
        item["status"] = status
        item["reason"] = reason
        if script_sha256:
            item["script_sha256"] = script_sha256
        if image_id:
            item["image_id"] = image_id
    return base


def _trusted_entry(
    audit_dir: Path, trust_path: Path
) -> tuple[TrustEntry | None, Path, str | None, str | None]:
    script = audit_dir / "reproduction" / "test_phase3_sys_lrn_tlp.py"
    entry = next(
        (item for item in load_trust(trust_path) if item.path.resolve() == script.resolve()),
        None,
    )
    if entry is None:
        return None, script, None, "reproduction script has no reviewed trust entry"
    actual_hash = sha256_file(script)
    if actual_hash != entry.sha256:
        return entry, script, actual_hash, "reproduction script hash does not match the trust entry"
    return entry, script, actual_hash, None


def _target_error(
    entry: TrustEntry, target_roots: dict[str, Path], out_dir: Path
) -> str | None:
    missing = [repo for repo in entry.repos if repo not in target_roots]
    if missing:
        return "missing frozen targets: " + ", ".join(missing)
    for repo in entry.repos:
        try:
            target_roots[repo].resolve().relative_to(out_dir.resolve())
        except ValueError:
            return f"target {repo} is not an Ops-owned frozen snapshot"
    return None


def _container_command(
    *,
    image_id: str,
    container_name: str,
    script_copy: Path,
    work: Path,
    target_roots: dict[str, Path],
    repos: list[str],
) -> list[str]:
    argv = [
        "docker", "run", "--rm", "--name", container_name, "--network", "none", "--read-only",
        "--tmpfs", "/tmp:rw", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--pids-limit", "256",
        "--memory", "2g", "--cpus", "2", "--user", f"{os.getuid()}:{os.getgid()}",
        "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-v", f"{script_copy}:/repro/test_repro.py:ro",
        "-v", f"{work}:/out:rw", "-w", "/repro",
    ]
    for repo in repos:
        argv += ["-v", f"{target_roots[repo].resolve()}:/targets/{repo}:ro"]
    argv += [
        image_id, "python3", "-m", "pytest", "-q", "-p", "no:cacheprovider",
        "--junitxml=/out/repro.xml", "/repro/test_repro.py",
    ]
    return argv


def _execute_container(
    argv: list[str],
    junit: Path,
    temp_home: Path,
    timeout_s: int,
    container_name: str,
) -> tuple[int, str, str, bool, int, dict[str, str]]:
    started = time.monotonic()
    timed_out = False
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=_clean_env(temp_home),
            check=False,
        )
        exit_code = result.returncode
        stdout = result.stdout
        stderr = result.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = -9
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                text=True,
                timeout=15,
                env=_clean_env(temp_home),
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    duration_ms = int((time.monotonic() - started) * 1000)
    actual = parse_junit(junit) if junit.is_file() else {}
    return exit_code, stdout, stderr, timed_out, duration_ms, actual


def _runner_status(exit_code: int, timed_out: bool) -> str | None:
    if timed_out:
        return "timeout"
    if exit_code in {2, 3, 4, 5, 125, 126, 127}:
        return "runner_error"
    return None


def _record_results(
    base: dict[str, dict[str, Any]],
    expected_map: dict[str, list[str]],
    actual: dict[str, str],
    *,
    timed_out: bool,
    runner_meta: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    for audit_id, expected in expected_map.items():
        status, reason, tests = _classify_suite(
            expected=expected,
            actual=actual if not timed_out else {},
            timed_out=timed_out,
        )
        base[audit_id].update(
            {
                "status": status,
                "reason": reason,
                "actual": sorted(actual),
                "tests": tests,
                **runner_meta,
            }
        )
    return base


def run_trusted_repro(
    *,
    audit_dir: Path,
    target_roots: dict[str, Path],
    target_commits: dict[str, str],
    verification: dict[str, Any],
    trust_path: Path,
    out_dir: Path,
    timeout_s: int = 90,
) -> dict[str, dict[str, Any]]:
    """Run a trusted script in Docker; otherwise return Needs Revalidation data."""
    entry, script, actual_hash, trust_error = _trusted_entry(audit_dir, trust_path)
    if trust_error:
        all_repos = {
            str(finding.get("repo", ""))
            for finding in verification.get("findings", [])
        }
        return _fail(
            _base_results(_expected_map(verification, all_repos)),
            "untrusted",
            trust_error,
            script_sha256=actual_hash,
        )
    assert entry is not None and actual_hash is not None
    expected_map = _expected_map(verification, set(entry.repos))
    base = _base_results(expected_map)
    verification_path = audit_dir / "reproduction" / "phase3_independent_verification.json"
    if not entry.verification_sha256 or not verification_path.is_file():
        return _fail(base, "untrusted", "trust entry has no verification evidence hash", script_sha256=actual_hash)
    if sha256_file(verification_path) != entry.verification_sha256:
        return _fail(base, "untrusted", "verification evidence hash does not match the trust entry", script_sha256=actual_hash)
    expected_union = sorted({name for names in expected_map.values() for name in names})
    if sorted(entry.expected_tests) != expected_union:
        return _fail(base, "untrusted", "trusted expected test set differs from the verification evidence", script_sha256=actual_hash)
    target_error = _target_error(entry, target_roots, out_dir)
    if target_error:
        return _fail(base, "incomplete_targets", target_error, script_sha256=actual_hash)
    if shutil.which("docker") is None:
        return _fail(
            base,
            "isolation_unavailable",
            "docker is not available for isolated reproduction",
            script_sha256=actual_hash,
        )
    with tempfile.TemporaryDirectory(prefix="engineering-repro-") as temp_home_str:
        temp_home = Path(temp_home_str)
        if not entry.image_id:
            return _fail(base, "isolation_unavailable", "trust entry has no image ID", script_sha256=actual_hash)
        image_id = _docker_image_id(entry.image, temp_home)
        if image_id is None:
            return _fail(
                base,
                "isolation_unavailable",
                f"container image is not available: {entry.image}",
                script_sha256=actual_hash,
            )
        if entry.image_id and image_id != entry.image_id:
            return _fail(
                base,
                "isolation_unavailable",
                "container image ID does not match the trust entry",
                script_sha256=actual_hash,
                image_id=image_id,
            )
        work = out_dir / "reproduction"
        work.mkdir(parents=True, exist_ok=True)
        script_copy = work / "test_repro.py"
        _patch_script(script, script_copy, "/targets")
        executed_hash = sha256_file(script_copy)
        junit = work / "repro.xml"
        container_name = f"engineering-repro-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        argv = _container_command(
            image_id=image_id,
            container_name=container_name,
            script_copy=script_copy,
            work=work,
            target_roots=target_roots,
            repos=entry.repos,
        )
        exit_code, stdout, stderr, timed_out, duration_ms, actual = _execute_container(
            argv, junit, temp_home, timeout_s, container_name
        )
        runner_meta = {
            "script_sha256": actual_hash,
            "executed_script_sha256": executed_hash,
            "verification_sha256": entry.verification_sha256,
            "container_name": container_name,
            "image_id": image_id,
            "runner": "docker",
            "runner_version": _docker_version(temp_home),
            "target_commits": {repo: target_commits.get(repo) for repo in entry.repos},
            "duration_ms": duration_ms,
            "exit_code": exit_code,
            "stdout_sha256": sha256_text(stdout),
            "stderr_sha256": sha256_text(stderr),
            "started_at": now_iso(),
        }
        runner_status = _runner_status(exit_code, timed_out)
        if runner_status == "timeout":
            return _record_results(
                base,
                expected_map,
                {},
                timed_out=True,
                runner_meta=runner_meta,
            )
        if runner_status == "runner_error":
            return _fail(
                base,
                "runner_error",
                f"container/pytest runner error (exit {exit_code})",
                script_sha256=actual_hash,
                image_id=image_id,
            )
        return _record_results(
            base,
            expected_map,
            actual,
            timed_out=False,
            runner_meta=runner_meta,
        )


def _docker_version(temp_home: Path) -> str | None:
    try:
        result = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=10,
            env=_clean_env(temp_home),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None
