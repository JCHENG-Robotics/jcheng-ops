#!/usr/bin/env bash
# Three recording nodes with minimal typing: start -> phase -> end.
#
#   scripts/agent-activity.sh start --agent zcode --title "<task>" \
#       --objective "<goal>" --acceptance "<criterion>" --repository jcheng-ops
#   scripts/agent-activity.sh phase --summary "<what moved>" --next-action "<next>"
#   scripts/agent-activity.sh end --status completed --summary "<truthful result>" \
#       --verification not_run
#   scripts/agent-activity.sh show
#
# Environment:
#   AGENT_ACTIVITY_CONFIG     optional config file (passed as --config)
#   AGENT_ACTIVITY_STATE_DIR  local state directory (default:
#                             ~/.local/state/jcheng/agent-activity)
#
# The script only calls the existing `activity` CLI. It never commits, pushes,
# merges, sends motion or reads agent conversations. `phase` does not fake a
# heartbeat and `end` never defaults to "verified".
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE_DIR="${AGENT_ACTIVITY_STATE_DIR:-$HOME/.local/state/jcheng/agent-activity}"
STATE_FILE="$STATE_DIR/current-run.json"
CONF_ARGS=()
if [[ -n "${AGENT_ACTIVITY_CONFIG:-}" ]]; then
    CONF_ARGS=(--config "$AGENT_ACTIVITY_CONFIG")
fi

usage() {
    sed -n '2,18p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

run_cli() {
    ( cd "$ROOT" && python3 -m engineering activity "$@" "${CONF_ARGS[@]}" )
}

json_field() {
    python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"
}

require_state() {
    if [[ ! -f "$STATE_FILE" ]]; then
        echo "no active run; call start first" >&2
        exit 2
    fi
}

active_run() {
    python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_id"])' "$STATE_FILE"
}

command="${1:-}"
[[ -n "$command" ]] || usage 2
shift

case "$command" in
    start)
        agent=""
        task_args=()
        run_args=()
        while [[ $# -gt 0 ]]; do
            case "$1" in
                --agent)
                    agent="${2:-}"; shift 2 ;;
                --title|--objective|--task-id|--created-at)
                    task_args+=("$1" "${2:-}"); shift 2 ;;
                --acceptance|--related)
                    task_args+=("$1" "${2:-}"); shift 2 ;;
                --repository|--summary|--next-action|--identity-source|--workspace-alias|--machine-alias|--run-id)
                    run_args+=("$1" "${2:-}"); shift 2 ;;
                --online|--fixture|--observe-scope)
                    run_args+=("$1"); shift ;;
                *)
                    echo "unknown start option: $1" >&2; exit 2 ;;
            esac
        done
        if [[ -z "$agent" ]]; then
            echo "start requires --agent" >&2
            exit 2
        fi
        task_json="$(run_cli task create "${task_args[@]}" --json)"
        task_id="$(printf '%s' "$task_json" | json_field task_id)"
        run_json="$(run_cli run start --task "$task_id" --agent "$agent" "${run_args[@]}" --json)"
        run_id="$(printf '%s' "$run_json" | json_field run_id)"
        mkdir -p "$STATE_DIR"
        python3 - "$STATE_FILE" "$task_id" "$run_id" "$agent" <<'PY'
import json
import sys
from datetime import datetime, timezone

path, task_id, run_id, agent = sys.argv[1:5]
with open(path, "w", encoding="utf-8") as handle:
    json.dump(
        {
            "task_id": task_id,
            "run_id": run_id,
            "agent": agent,
            "started_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        },
        handle,
        indent=2,
        sort_keys=True,
    )
    handle.write("\n")
PY
        echo "task=$task_id run=$run_id (state: $STATE_FILE)"
        ;;
    phase)
        require_state
        run_cli run update --run "$(active_run)" "$@"
        ;;
    end)
        require_state
        run_id="$(active_run)"
        run_cli run end --run "$run_id" "$@"
        rm -f "$STATE_FILE"
        echo "run $run_id closed; state cleared"
        ;;
    show)
        require_state
        cat "$STATE_FILE"
        ;;
    *)
        usage 2
        ;;
esac
