#!/usr/bin/env bash
# A3 Multi-UAV pod control — instantiate frozen DVD Lite pods from one template.
#
#   podctl.sh <up|down|config|render|status|logs|ports> <pod>
#   podctl.sh <up-all|down-all|status-all>
#
# <pod> is a name under stack_generator/pods/ (md1, md2, md3, md4, hd1). Each pod is
# an isolated Docker project (a3-<pod>) with pod-scoped container names, network,
# serial-socket volume, host ports, artifacts root, and vehicle SYSID. Reuses the
# frozen upstream images + read-only overlay files; never edits upstream. All -all
# commands iterate the KNOWN pod list explicitly (never broad name matching).
set -euo pipefail

HD_ROOT="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
export HD_ROOT
TEMPLATE="$HD_ROOT/stack_generator/pod.compose.yaml"
PODS_DIR="$HD_ROOT/stack_generator/pods"

# explicit known pods (deterministic; no partial docker-name matching)
ALL_PODS=(md1 md2 md3 md4 hd1)

dc() {  # dc <pod> <compose-args...>
  local pod="$1"; shift
  local envfile="$PODS_DIR/${pod}.env"
  [ -f "$envfile" ] || { echo "no pod env: $envfile" >&2; exit 2; }
  local sub; sub="$(grep -E '^ARTIFACTS_SUBDIR=' "$envfile" | cut -d= -f2)"
  mkdir -p "$HD_ROOT/artifacts/pods/${sub}"
  docker compose -p "a3-${pod}" --env-file "$envfile" -f "$TEMPLATE" "$@"
}

cmd="${1:-}"; pod="${2:-}"
[ -n "$cmd" ] || { echo "usage: podctl.sh <up|down|config|render|status|logs|ports|up-all|down-all|status-all> [pod]" >&2; exit 2; }

case "$cmd" in
  up)         dc "$pod" up -d ;;
  down)       dc "$pod" down ;;
  config|render) dc "$pod" config ;;
  logs)       dc "$pod" logs --no-color --tail 50 ;;
  status)     docker ps --filter "label=com.docker.compose.project=a3-${pod}" \
                --format '{{.Names}}\t{{.Status}}' ;;
  ports)      grep -E '^(COMPANION_HOST_PORT|SIM_HOST_PORT)=' "$PODS_DIR/${pod}.env" ;;
  up-all)     for p in "${ALL_PODS[@]}"; do echo "== up $p =="; dc "$p" up -d; done ;;
  down-all)   for p in "${ALL_PODS[@]}"; do echo "== down $p =="; dc "$p" down; done ;;
  status-all) for p in "${ALL_PODS[@]}"; do
                docker ps --filter "label=com.docker.compose.project=a3-${p}" \
                  --format '{{.Names}}\t{{.Status}}'; done ;;
  *)          echo "unknown command: $cmd" >&2; exit 2 ;;
esac
