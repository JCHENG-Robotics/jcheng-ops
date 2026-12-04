from __future__ import annotations

import json
from pathlib import Path

from engineering.repro import (
    _classify_suite,
    _patch_script,
    load_trust,
    parse_junit,
    run_trusted_repro,
)
from engineering.util import sha256_file


def _junit(tmp_path: Path) -> Path:
    path = tmp_path / "repro.xml"
    path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
  <testcase name="test_sys001_ok" />
  <testcase name="test_sys002_fail"><failure message="boom" /></testcase>
  <testcase name="test_sys003_error"><error message="bad" /></testcase>
  <testcase name="test_sys004_skip"><skipped type="pytest.skip" message="skip" /></testcase>
  <testcase name="test_sys005_xfail"><skipped type="pytest.xfail" message="xfail" /></testcase>
</testsuite></testsuites>
""",
        encoding="utf-8",
    )
    return path


def test_junit_statuses_are_strict(tmp_path: Path) -> None:
    statuses = parse_junit(_junit(tmp_path))
    assert statuses["test_sys001_ok"] == "passed"
    assert statuses["test_sys002_fail"] == "failed"
    assert statuses["test_sys003_error"] == "error"
    assert statuses["test_sys004_skip"] == "skipped"
    assert statuses["test_sys005_xfail"] == "xfail"


def test_skipped_or_missing_expected_tests_never_pass() -> None:
    assert _classify_suite(
        expected=["a"],
        actual={"a": "skipped"},
        timed_out=False,
    )[0] == "skipped"
    assert _classify_suite(
        expected=["a", "b"],
        actual={"a": "passed"},
        timed_out=False,
    )[0] == "missing"
    # Additional tests belong to other findings in the same suite; they do
    # not make an individual expected test set incomplete.
    assert _classify_suite(
        expected=["a"],
        actual={"a": "passed", "extra": "passed"},
        timed_out=False,
    )[0] == "passed"
    assert _classify_suite(
        expected=["a"],
        actual={"a": "passed"},
        timed_out=False,
    )[0] == "passed"


def test_untrusted_script_is_not_executed(tmp_path: Path) -> None:
    audit = tmp_path / "audit"
    (audit / "reproduction").mkdir(parents=True)
    script = audit / "reproduction" / "test_phase3_sys_lrn_tlp.py"
    script.write_text('REPO_ROOT = Path("/x")\ndef test_sys001_x():\n    assert True\n', encoding="utf-8")
    trust = tmp_path / "trust.yaml"
    trust.write_text(
        f"""
schema_version: 1
scripts:
  - id: x
    path: "{script}"
    sha256: "sha256:{'0' * 64}"
    repos: [jcheng-system]
    runner: docker
    image: image
    image_id: "sha256:{'0' * 64}"
""",
        encoding="utf-8",
    )
    verification = {"findings": [{"id": "SYS-001", "repo": "jcheng-system", "repro_tests": [{"name": "test_sys001_x"}]}]}
    out = tmp_path / "out"
    out.mkdir()
    results = run_trusted_repro(
        audit_dir=audit,
        target_roots={},
        target_commits={},
        verification=verification,
        trust_path=trust,
        out_dir=out,
    )
    assert results["SYS-001"]["status"] == "untrusted"
    assert results["SYS-001"]["script_sha256"] == sha256_file(script)


def test_missing_isolation_degrades(tmp_path: Path, monkeypatch) -> None:
    audit = tmp_path / "audit"
    (audit / "reproduction").mkdir(parents=True)
    script = audit / "reproduction" / "test_phase3_sys_lrn_tlp.py"
    script.write_text('REPO_ROOT = Path("/x")\ndef test_sys001_x():\n    assert True\n', encoding="utf-8")
    verification = {"findings": [{"id": "SYS-001", "repo": "jcheng-system", "repro_tests": [{"name": "test_sys001_x"}]}]}
    verification_path = audit / "reproduction" / "phase3_independent_verification.json"
    verification_path.write_text(json.dumps(verification), encoding="utf-8")
    trust = tmp_path / "trust.yaml"
    trust.write_text(
        f"""
schema_version: 1
scripts:
  - id: x
    path: "{script}"
    sha256: "{sha256_file(script)}"
    verification_sha256: "{sha256_file(verification_path)}"
    repos: [jcheng-system]
    runner: docker
    image: image
    image_id: "sha256:{'0' * 64}"
    expected_tests: [test_sys001_x]
""",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    target = out / "targets" / "jcheng-system"
    target.mkdir(parents=True)
    monkeypatch.setattr("engineering.repro.shutil.which", lambda _: None)
    results = run_trusted_repro(
        audit_dir=audit,
        target_roots={"jcheng-system": target},
        target_commits={"jcheng-system": "a" * 40},
        verification=verification,
        trust_path=trust,
        out_dir=out,
    )
    assert results["SYS-001"]["status"] == "isolation_unavailable"


def test_patch_requires_repo_root(tmp_path: Path) -> None:
    source = tmp_path / "source.py"
    source.write_text("print('no root')\n", encoding="utf-8")
    try:
        _patch_script(source, tmp_path / "dest.py", "/targets")
    except Exception as exc:  # noqa: BLE001 - expected guard
        assert "REPO_ROOT" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("script without REPO_ROOT was accepted")


def test_trust_file_parsing(tmp_path: Path) -> None:
    path = tmp_path / "trust.yaml"
    path.write_text(
        """
schema_version: 1
scripts:
  - id: x
    path: "~/x.py"
    sha256: "sha256:abc"
    repos: [a, b]
    runner: docker
    image: image
    image_id: "sha256:def"
""",
        encoding="utf-8",
    )
    entries = load_trust(path)
    assert entries[0].id == "x"
    assert entries[0].repos == ["a", "b"]


def test_runner_exit_codes_are_conservative() -> None:
    from engineering.repro import _runner_status

    assert _runner_status(0, False) is None
    assert _runner_status(1, False) is None
    assert _runner_status(2, False) == "runner_error"
    assert _runner_status(5, False) == "runner_error"
    assert _runner_status(125, False) == "runner_error"
    assert _runner_status(0, True) == "timeout"


def test_duplicate_test_names_are_ambiguous() -> None:
    from engineering.repro import _classify_suite

    status, reason, _ = _classify_suite(
        expected=["same"],
        actual={"A::same": "passed", "B::same": "passed"},
        timed_out=False,
    )
    assert status == "unknown"
    assert "duplicate" in reason


def test_verification_hash_mismatch_is_untrusted(tmp_path: Path) -> None:
    audit = tmp_path / "audit"
    (audit / "reproduction").mkdir(parents=True)
    script = audit / "reproduction" / "test_phase3_sys_lrn_tlp.py"
    script.write_text('REPO_ROOT = Path("/x")\ndef test_sys001_x():\n    assert True\n', encoding="utf-8")
    verification = {"findings": [{"id": "SYS-001", "repo": "jcheng-system", "repro_tests": [{"name": "test_sys001_x"}]}]}
    verification_path = audit / "reproduction" / "phase3_independent_verification.json"
    verification_path.write_text(json.dumps(verification), encoding="utf-8")
    trust = tmp_path / "trust.yaml"
    trust.write_text(
        f"""
schema_version: 1
scripts:
  - id: x
    path: "{script}"
    sha256: "{sha256_file(script)}"
    verification_sha256: "sha256:{'0' * 64}"
    repos: [jcheng-system]
    runner: docker
    image: image
    image_id: "sha256:{'0' * 64}"
    expected_tests: [test_sys001_x]
""",
        encoding="utf-8",
    )
    results = run_trusted_repro(
        audit_dir=audit,
        target_roots={},
        target_commits={},
        verification=verification,
        trust_path=trust,
        out_dir=tmp_path / "out",
    )
    assert results["SYS-001"]["status"] == "untrusted"


def test_duplicate_full_test_ids_are_ambiguous_never_passed(tmp_path: Path) -> None:
    path = tmp_path / "dup.xml"
    path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
  <testcase classname="suite" name="test_dup"><skipped type="pytest.skip" /></testcase>
  <testcase classname="suite" name="test_dup" />
</testsuite></testsuites>
""",
        encoding="utf-8",
    )
    statuses = parse_junit(path)
    assert statuses["suite::test_dup"] == "ambiguous"
    status, reason, _ = _classify_suite(
        expected=["test_dup"],
        actual={"test_dup": "ambiguous"},
        timed_out=False,
    )
    assert status != "passed"
    assert "ambiguous" in reason
