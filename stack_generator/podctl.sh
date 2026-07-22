#!/usr/bin/env bash
# A3 Multi-UAV pod control — instantiate one frozen DVD Lite pod from a template.
#
#   stack_generator/podctl.sh <up|down|config|status|ports> <pod>
#
# <pod> is a name under stack_generator/pods/ (e.g. md1, md2). Each pod is an
# isolated Docker project (a3-<pod>) with pod-scoped container names, network,
# serial-socket volume, host ports, and artifacts root. Reuses the frozen upstream
# images + read-only overlay files; never edits upstream.
set -euo pipefail

HD_ROOT="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
export HD_ROOT
TEMPLATE="$HD_ROOT/stack_generator/pod.compose.yaml"

cmd="${1:-}"; pod="${2:-}"
[ -n "$cmd" ] && [ -n "$pod" ] || { echo "usage: podctl.sh <up|down|config|status|ports> <pod>" >&2; exit 2; }
ENVFILE="$HD_ROOT/stack_generator/pods/${pod}.env"
[ -f "$ENVFILE" ] || { echo "no pod env: $ENVFILE" >&2; exit 2; }
PROJECT="a3-${pod}"

# per-pod artifacts root exists before the read-write bind mount
sub="$(grep -E '^ARTIFACTS_SUBDIR=' "$ENVFILE" | cut -d= -f2)"
mkdir -p "$HD_ROOT/artifacts/pods/${sub}"

dc() { docker compose -p "$PROJECT" --env-file "$ENVFILE" -f "$TEMPLATE" "$@"; }

case "$cmd" in
  up)     dc up -d ;;
  down)   dc down ;;
  config) dc config ;;
  status) docker ps --filter "label=com.docker.compose.project=$PROJECT" \
            --format '{{.Names}}\t{{.Status}}' ;;
  ports)  grep -E '^(COMPANION_HOST_PORT|SIM_HOST_PORT)=' "$ENVFILE" ;;
  *)      echo "unknown command: $cmd" >&2; exit 2 ;;
esac
