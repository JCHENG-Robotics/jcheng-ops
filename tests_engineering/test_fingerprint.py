from __future__ import annotations

from engineering.fingerprint import canonical_rule, fingerprint, normalize_path


def test_fingerprint_is_stable_across_line_changes() -> None:
    first = fingerprint(
        rule_id="F401",
        repo="repo-a",
        path="src/a.py",
        symbol=None,
        message="'os' imported but unused",
    )
    second = fingerprint(
        rule_id="F401",
        repo="repo-a",
        path="/tmp/workspace/src/a.py",
        symbol=None,
        message="'os' imported but unused",
        root="/tmp/workspace",
    )
    assert first == second


def test_fingerprint_changes_with_a_different_file() -> None:
    first = fingerprint(rule_id="F401", repo="r", path="a.py", symbol=None, message="unused")
    second = fingerprint(rule_id="F401", repo="r", path="b.py", symbol=None, message="unused")
    assert first != second


def test_rule_aliases_are_canonical() -> None:
    assert canonical_rule("F401") == "unused-import"
    assert canonical_rule("ARCH-B4") == "architecture-b4"
    assert canonical_rule("CPP-nullPointer") == "cpp-nullpointer"
    assert normalize_path("./src/a.py") == "src/a.py"


def _run(root, config):
    from engineering.analyzers.python_flake8 import PythonFlake8Analyzer
    from engineering.fingerprint import apply_instance_keys

    result = PythonFlake8Analyzer().run(
        repo_id="repo-a", repo_root=root, commit="a", scan_id="s", config=config
    )
    apply_instance_keys(result.findings, root)
    return {finding.fingerprint: finding for finding in result.findings}


def test_duplicate_f821_instances_are_not_collapsed(repo_factory, config) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "a.py": "def first():\n    print(undefined_name)\n\ndef second():\n    print(undefined_name)\n"
        },
    )
    findings = _run(repo, config)
    assert len(findings) == 2
    assert len(set(findings)) == 2


def test_moving_code_keeps_the_same_identity(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"a.py": "def first():\n    print(undefined_name)\n"})
    before = _run(repo, config)
    (repo / "a.py").write_text(
        "# header\n\n\ndef first():\n    print(undefined_name)\n", encoding="utf-8"
    )
    after = _run(repo, config)
    assert set(before) == set(after)


def test_a_new_identical_issue_is_a_new_finding(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"a.py": "def first():\n    print(undefined_name)\n"})
    before = _run(repo, config)
    (repo / "a.py").write_text(
        "def first():\n    print(undefined_name)\n\ndef second():\n    print(undefined_name)\n",
        encoding="utf-8",
    )
    after = _run(repo, config)
    assert len(after) == 2
    assert len(set(before) & set(after)) == 1


def test_severity_change_does_not_change_identity(repo_factory, config) -> None:
    repo = repo_factory("repo-a", files={"a.py": "def first():\n    print(undefined_name)\n"})
    findings = _run(repo, config)
    finding = next(iter(findings.values()))
    fingerprint_before = finding.fingerprint
    finding.severity = "Critical"
    assert finding.fingerprint == fingerprint_before
