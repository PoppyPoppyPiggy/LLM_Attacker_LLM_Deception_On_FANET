#!/usr/bin/env bash
# reset_single_drone.sh — DESTRUCTIVE, project-scoped cleanup (Track A1).
# Removes ONLY the honeydrone-dvd-single project's containers, network, and
# named volumes. Requires explicit --yes. Never touches other Docker projects.
set -euo pipefail

PROJECT="honeydrone-dvd-single"
SUB="upstream/Damn-Vulnerable-Drone"

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$ROOT" ] || { echo "ERROR: not inside a git repository." >&2; exit 1; }
cd "$ROOT"
COMPOSE="$ROOT/$SUB/docker-compose-lite.yaml"

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }
[ -f "$COMPOSE" ] || { echo "ERROR: compose file missing: $COMPOSE" >&2; exit 1; }

if [ "${1:-}" != "--yes" ]; then
  echo "This will REMOVE project '$PROJECT' containers, its network, and its volumes."
  echo "Other Docker projects are NOT affected."
  echo "Re-run explicitly to proceed:  bash scripts/reset_single_drone.sh --yes"
  exit 2
fi

echo "== docker compose down --volumes --remove-orphans (project '$PROJECT') =="
docker compose --project-name "$PROJECT" -f "$COMPOSE" down --volumes --remove-orphans
echo "== reset complete for project '$PROJECT'. =="
