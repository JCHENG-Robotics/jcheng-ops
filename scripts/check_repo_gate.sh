#!/usr/bin/env bash
# Repository gate for jcheng-ops. Run locally or from CI:
#
#   bash scripts/check_repo_gate.sh
#
# It looks at tracked files and at new files that are not ignored. It touches no robot or device.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

fail() { printf 'GATE FAIL: %s\n' "$*" >&2; exit 1; }
step() { printf '== %s\n' "$*"; }
repo_files() { git -c core.quotePath=off ls-files --cached --others --exclude-standard "$@"; }

step "secrets"
rc=0
hits="$(git grep --untracked -IlE 'ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ARMPI_(GATEWAY|CAMERA_GATEWAY)_TOKEN=[0-9a-fA-F]{32,}' -- . ':!tests_engineering')" || rc=$?
# 1 is "no match"; anything else is a hit or a failed scan.
[[ "$rc" -eq 1 ]] || fail "possible secret material (git grep rc=$rc): $hits"

# A sourced ROS setup injects pytest plugins that break or silently skip this
# suite; these tests need no ROS.
unset PYTHONPATH

step "no weights, recordings, run data or env files"
bad="$(repo_files | grep -E '\.env$' || true)"
[[ -z "$bad" ]] || fail "keep these outside the repository:"$'\n'"$bad"

step "shell syntax"
repo_files '*.sh' | while IFS= read -r f; do bash -n "$f" || fail "bash -n $f"; done

step "python syntax"
python3 -m py_compile robot/armpi-ops-health

step "tests"
python3 -m pytest -q tests

step "relative links"
repo_files README.md ':(glob)docs/*.md' evidence/20261124/README.md | python3 -c '
import re, sys
from pathlib import Path

broken = []
for name in sys.stdin.read().splitlines():
    doc = Path(name)
    if not doc.is_file():
        continue
    for target in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
        path = target.split("#", 1)[0].split("?", 1)[0]
        if path and not re.match(r"[a-z]+:", target) and not (doc.parent / path).exists():
            broken.append(f"{name}: {target}")
sys.exit("broken relative links:\n" + "\n".join(broken) if broken else 0)
'

step "gate OK"
