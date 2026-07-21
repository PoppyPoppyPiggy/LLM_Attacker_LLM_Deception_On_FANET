#!/usr/bin/env bash
# stop_single_drone.sh — stop the DVD lite single-drone stack (non-destructive).
# Stops containers only; keeps containers, network, and volumes. Scoped to the
# honeydrone-dvd-single project. Does NOT call upstream stop.sh (sudo + hwsim).
set -euo pipefail

PROJECT="honeydrone-dvd-single"
SUB="upstream/Damn-Vulnerable-Drone"

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$ROOT" ] || { echo "ERROR: not inside a git repository." >&2; exit 1; }
cd "$ROOT"
COMPOSE="$ROOT/$SUB/docker-compose-lite.yaml"

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }
[ -f "$COMPOSE" ] || { echo "ERROR: compose file missing: $COMPOSE" >&2; exit 1; }

echo "== stopping project '$PROJECT' (containers/network/volumes kept) =="
docker compose --project-name "$PROJECT" -f "$COMPOSE" stop
echo "== stopped. Use scripts/reset_single_drone.sh --yes to remove containers/network/volumes. =="
