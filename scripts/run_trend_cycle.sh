#!/usr/bin/env bash
# Manual M3 trend-cycle collection. No schedule, no target writes.
#
# Each successful run produces one health snapshot with the same mode, target
# ref, config, policy, rules and fingerprint version, then appends its ID to
# the owned trend index. Three such runs (over time) are required before the
# trends command reports a known series.
set -euo pipefail

REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$REPO_DIR"

ROOT="${JCHENG_ROOT:-$HOME/jcheng}"
REPOS="${JCHENG_TREND_REPOS:-jcheng-interfaces jcheng-system jcheng-applications jcheng-learning}"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)

STATE=$(python3 - "$ROOT" <<'PY'
import sys
from engineering.config import load_config

config = load_config(root=sys.argv[1])
print(config.reports_dir.expanduser().resolve())
PY
)

BASE="$STATE/trend-cycles/$STAMP-$$"
echo "trend cycle: root=$ROOT repos=$REPOS"
echo "output: $BASE"

AUDIT_ARGS=(python3 -m engineering audit --root "$ROOT" --target cached-default --out "$BASE/audit")
for repo in $REPOS; do
  AUDIT_ARGS+=(--repo "$repo")
done

echo "== audit (cached-default, read-only) =="
"${AUDIT_ARGS[@]}"

echo "== health snapshot =="
if ! python3 -m engineering health --root "$ROOT" --scan "$BASE/audit/scan.json" --out "$BASE/health"; then
  echo "health did not produce a complete snapshot; this cycle is not comparable" >&2
  exit 3
fi

echo "== index and trend =="
if ! python3 -m engineering trends --root "$ROOT" --snapshot "$BASE/health/health.json" --out "$BASE/trends"; then
  echo "trend is not yet known (fewer than three comparable cycles); the snapshot was indexed"
fi

echo "cycle recorded: $BASE/health/health.json"
