#!/usr/bin/env bash
set -Eeuo pipefail
# Optional tmux convenience wrapper for the long V2 collection. tmux is NOT a hard dependency —
# scripts/run_scientific_integrated.sh runs fine directly without this.
REPO="${REPO:-$HOME/honeydrone}"
SESSION="${SESSION:-honeydrone-v2}"
MODE="${1:-all}"
command -v tmux >/dev/null 2>&1 || { echo "tmux not installed; run directly: ./scripts/run_scientific_integrated.sh $MODE" >&2; exit 1; }
if tmux has-session -t "$SESSION" 2>/dev/null; then
  exec tmux attach -t "$SESSION"
fi
tmux new-session -d -s "$SESSION" -c "$REPO" "./scripts/run_scientific_integrated.sh $MODE; echo; echo '[session finished — press any key]'; read -r -n1"
exec tmux attach -t "$SESSION"
