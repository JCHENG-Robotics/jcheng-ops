#!/usr/bin/env bash
# Read-only weekly Engineering Ops report for this repository.
# Writes only to a temporary workspace and an artifact directory.
set -euo pipefail

REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
REPO_NAME=$(basename "$REPO_DIR")
OUT_DIR="${1:-$REPO_DIR/weekly-report}"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/jcheng-weekly-XXXXXX")
ROOT="$WORK/workspace"
STATE="$WORK/state"
mkdir -p "$ROOT" "$STATE"
ln -s "$REPO_DIR" "$ROOT/$REPO_NAME"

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

cleanup() { rm -rf "$WORK" 2>/dev/null || true; }
trap cleanup EXIT

python3 -m engineering audit --root "$ROOT" --config "$CONFIG" \
  --target worktree --repo "$REPO_NAME" --out "$STATE/audit"
python3 -m engineering health --root "$ROOT" --config "$CONFIG" \
  --scan "$STATE/audit/scan.json" --inventory "$STATE/audit/inventory.json" \
  --out "$STATE/health"
python3 -m engineering cleanup --root "$ROOT" --config "$CONFIG" \
  --dry-run --out "$STATE/cleanup"
python3 -m engineering priority --root "$ROOT" --config "$CONFIG" \
  --out "$STATE/priority"

mkdir -p "$OUT_DIR"
for item in audit health cleanup priority; do
  cp -R "$STATE/$item" "$OUT_DIR/$item"
done
{
  echo "repository: $REPO_NAME"
  echo "generated_at: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "mode: worktree (read-only)"
  echo "files:"
  find "$OUT_DIR" -type f | sort | sed "s|$OUT_DIR/||"
} > "$OUT_DIR/SUMMARY.txt"
echo "weekly report: $OUT_DIR"
