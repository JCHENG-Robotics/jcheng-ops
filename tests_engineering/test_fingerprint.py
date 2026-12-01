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
