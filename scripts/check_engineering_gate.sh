#!/usr/bin/env bash
# Engineering Ops repository gate. Read-only; it never scans a real robot.
#
#   bash scripts/check_engineering_gate.sh
#
# It compiles the modules, runs the offline unit
# and integration tests, and verifies that no runtime dependency leaked in.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() { printf 'ENGINEERING GATE FAIL: %s\n' "$*" >&2; exit 1; }
step() { printf '== %s\n' "$*"; }

step "python syntax"
python3 -m py_compile engineering/*.py engineering/analyzers/*.py engineering/release/*.py

step "no runtime dependency"
python3 - <<'PY'
from pathlib import Path
import sys
for path in Path("engineering").rglob("*.py"):
    text = path.read_text(encoding="utf-8")
    for token in ("import rclpy", "from rclpy", "import serial", "import cv2", "ExecuteMotion"):
        if token in text:
            print(f"forbidden runtime token {token!r} in {path}", file=sys.stderr)
            sys.exit(1)
print("engineering package has no runtime dependency")
PY

step "offline tests"
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests_engineering

step "CLI help"
PYTHONDONTWRITEBYTECODE=1 python3 -m engineering --help >/dev/null

step "gate OK"
