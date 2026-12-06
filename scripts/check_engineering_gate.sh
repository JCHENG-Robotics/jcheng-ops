#!/usr/bin/env bash
# Engineering Ops repository gate. Read-only; it never scans a real robot.
#
#   bash scripts/check_engineering_gate.sh
#
# It checks the package structure, compiles the modules, runs the offline unit
# and integration tests, and verifies that no runtime dependency leaked in.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() { printf 'ENGINEERING GATE FAIL: %s\n' "$*" >&2; exit 1; }
step() { printf '== %s\n' "$*"; }

step "required files"
while IFS= read -r path; do
    [[ -e "$path" ]] || fail "missing $path"
done <<'EOF'
engineering/__init__.py
engineering/__main__.py
engineering/cli.py
engineering/config.py
engineering/workspace.py
engineering/discovery.py
engineering/models.py
engineering/fingerprint.py
engineering/audit.py
engineering/debt.py
engineering/health.py
engineering/compare.py
engineering/gate.py
engineering/quality_gate.py
engineering/dependencies.py
engineering/contract_matrix.py
engineering/trends.py
engineering/cleanup.py
engineering/priority.py
engineering/integration/__init__.py
engineering/integration/model.py
engineering/reporting.py
engineering/run_dir.py
engineering/repro.py
engineering/analyzers/base.py
engineering/analyzers/python_flake8.py
engineering/analyzers/cpp_cppcheck.py
engineering/analyzers/typescript_tsc.py
engineering/analyzers/shell_bash.py
engineering/analyzers/docs.py
engineering/analyzers/architecture.py
engineering/analyzers/contracts.py
engineering/release/__init__.py
engineering/release/gitrepo.py
engineering/release/model.py
engineering/release/audit.py
engineering/release/debt.py
engineering/release/plan.py
engineering/release/compatibility.py
engineering/release/manifest.py
engineering/release/verify.py
engineering/release/status.py
docs/engineering-ops/RELEASE-GOVERNANCE.md
engineering/activity/__init__.py
engineering/activity/clock.py
engineering/activity/models.py
engineering/activity/store.py
engineering/activity/observe.py
engineering/activity/redact.py
engineering/activity/state.py
engineering/activity/report.py
engineering/activity/validate.py
engineering/activity/wrapper.py
engineering/activity/cli.py
configs/engineering.yaml
configs/repro_trust.yaml
schemas/finding.v1.schema.json
schemas/debt.v1.schema.json
schemas/inventory.v1.schema.json
schemas/scan.v1.schema.json
schemas/health-snapshot.v1.schema.json
schemas/audit-manifest.v1.schema.json
schemas/gate-result.v1.schema.json
schemas/integration-run.v1.schema.json
schemas/integration-finding.v1.schema.json
schemas/dependency-graph.v1.schema.json
schemas/contract-matrix.v1.schema.json
schemas/trend-series.v1.schema.json
schemas/cleanup-report.v1.schema.json
schemas/priority-report.v1.schema.json
schemas/ci-gate-result.v1.schema.json
configs/quality-gates.yaml
schemas/agent-activity.event.v1.schema.json
schemas/agent-activity.task.v1.schema.json
schemas/agent-activity.run.v1.schema.json
schemas/agent-activity.repository.v1.schema.json
schemas/agent-activity.evidence.v1.schema.json
SCHEMA_OWNERSHIP.md
docs/engineering-ops/M0-ASSESSMENT.md
docs/engineering-ops/M1.1-QA-REPORT.md
docs/engineering-ops/M1.2-QA-REPORT.md
docs/engineering-ops/M0-DECISIONS.md
docs/engineering-ops/README.md
docs/AGENT_ACTIVITY.md
docs/agent-activity/USAGE.zh-CN.md
EOF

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
