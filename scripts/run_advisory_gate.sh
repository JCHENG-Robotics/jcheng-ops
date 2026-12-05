#!/usr/bin/env bash
# Advisory M4 gate: baseline from origin/<base> and the current working tree.
# Read-only; writes only to a temporary workspace and the Ops state root.
# This is NOT a required check and does not change branch protection.
set -euo pipefail

REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
BASELINE_REF="origin/main"
REPO_NAME=$(basename "$REPO_DIR")
OUT_DIR=""
BUDGET_SECONDS=540

while [[ $# -gt 0 ]]; do
  case "$1" in
    --baseline-ref) BASELINE_REF="$2"; shift 2 ;;
    --repo-name) REPO_NAME="$2"; shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --budget-seconds) BUDGET_SECONDS="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

WORK=$(mktemp -d "${TMPDIR:-/tmp}/jcheng-advisory-gate-XXXXXX")
BASELINE_ROOT="$WORK/baseline"
CURRENT_ROOT="$WORK/current"
STATE="$WORK/state"
mkdir -p "$BASELINE_ROOT" "$CURRENT_ROOT" "$STATE"

cleanup() {
  git -C "$REPO_DIR" worktree remove --force "$BASELINE_ROOT/$REPO_NAME" >/dev/null 2>&1 || true
  rm -rf "$WORK" 2>/dev/null || true
}
trap cleanup EXIT

git -C "$REPO_DIR" rev-parse --verify "$BASELINE_REF^{commit}" >/dev/null
git -C "$REPO_DIR" worktree add --detach "$BASELINE_ROOT/$REPO_NAME" "$BASELINE_REF" >/dev/null
ln -s "$REPO_DIR" "$CURRENT_ROOT/$REPO_NAME"

SOURCE_CONFIG="$REPO_DIR/configs/engineering.yaml"
CONFIG="$WORK/engineering.yaml"
python3 - "$SOURCE_CONFIG" "$CONFIG" "$STATE" <<'PYCONFIG'
import sys
import yaml

source, target, state = sys.argv[1:]
data = yaml.safe_load(open(source, encoding="utf-8")) or {}
data["reports_dir"] = state
open(target, "w", encoding="utf-8").write(yaml.safe_dump(data, sort_keys=False))
PYCONFIG
START=$(date +%s)

echo "== baseline audit ($BASELINE_REF) =="
python3 -m engineering audit --root "$BASELINE_ROOT" --config "$CONFIG" \
  --target worktree --repo "$REPO_NAME" --out "$STATE/advisory/baseline-audit"
python3 -m engineering health --root "$BASELINE_ROOT" --config "$CONFIG" \
  --scan "$STATE/advisory/baseline-audit/scan.json" \
  --inventory "$STATE/advisory/baseline-audit/inventory.json" \
  --out "$STATE/advisory/baseline-health"

echo "== current audit =="
python3 -m engineering audit --root "$CURRENT_ROOT" --config "$CONFIG" \
  --target worktree --repo "$REPO_NAME" --out "$STATE/advisory/current-audit"
python3 -m engineering health --root "$CURRENT_ROOT" --config "$CONFIG" \
  --scan "$STATE/advisory/current-audit/scan.json" \
  --inventory "$STATE/advisory/current-audit/inventory.json" \
  --out "$STATE/advisory/current-health"

END=$(date +%s)
ELAPSED=$((END - START))
echo "== advisory gate (elapsed ${ELAPSED}s, budget ${BUDGET_SECONDS}s) =="
python3 -m engineering ci-gate --root "$CURRENT_ROOT" --config "$CONFIG" \
  --scan "$STATE/advisory/current-audit/scan.json" \
  --baseline "$STATE/advisory/baseline-health/health.json" \
  --advisory --elapsed-seconds "$ELAPSED" \
  --out "$STATE/advisory/gate"

REPORT="$STATE/advisory/gate/ci-gate.json"
if [[ -n "$OUT_DIR" ]]; then
  mkdir -p "$OUT_DIR"
  cp "$REPORT" "$OUT_DIR/ci-gate.json"
  cp "$STATE/advisory/gate/ci-gate.md" "$OUT_DIR/ci-gate.md" 2>/dev/null || true
  echo "advisory report: $OUT_DIR/ci-gate.json"
else
  echo "advisory report: $REPORT"
fi
