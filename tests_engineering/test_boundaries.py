from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "engineering"
TOKENS = Path(__file__).resolve().parent / "fixtures" / "forbidden_tokens.txt"


def test_engineering_package_has_no_robot_or_dds_imports() -> None:
    banned = [
        line.strip()
        for line in TOKENS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert banned
    for path in sorted(ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for token in banned:
            assert token not in text, f"{path} contains forbidden token {token!r}"


def test_engineering_package_does_not_import_runtime_ops() -> None:
    for path in sorted(ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "robot.armpi" not in text
        assert "studio_watchdog" not in text
