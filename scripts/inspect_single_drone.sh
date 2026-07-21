#!/usr/bin/env bash
# inspect_single_drone.sh — read-only status/log/network inspection (Track A1).
# Does not start, stop, or modify anything. Scoped to honeydrone-dvd-single.
# Prints NOT_RUNNING (not a stack trace) when a container is absent/stopped.
set -euo pipefail

PROJECT="honeydrone-dvd-single"
SUB="upstream/Damn-Vulnerable-Drone"
CONTAINERS=(flight-controller-lite companion-computer-lite ground-control-station-lite simulator-lite)

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$ROOT" ] || { echo "ERROR: not inside a git repository." >&2; exit 1; }
cd "$ROOT"
COMPOSE="$ROOT/$SUB/docker-compose-lite.yaml"

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }
[ -f "$COMPOSE" ] || { echo "ERROR: compose file missing: $COMPOSE" >&2; exit 1; }

echo "== compose ps =="
docker compose --project-name "$PROJECT" -f "$COMPOSE" ps || true

echo; echo "== per-container detail =="
for c in "${CONTAINERS[@]}"; do
  if ! docker inspect "$c" >/dev/null 2>&1; then
    echo "  [$c] NOT_RUNNING (no such container)"; continue
  fi
  status="$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null || echo '?')"
  restarts="$(docker inspect -f '{{.RestartCount}}' "$c" 2>/dev/null || echo '?')"
  echo "  [$c] status=$status restarts=$restarts"
  if [ "$status" != "running" ]; then echo "    NOT_RUNNING (status=$status)"; continue; fi
  # UART socket (FC + companion share /sockets)
  case "$c" in
    flight-controller-lite|companion-computer-lite)
      echo "    uart socket (/sockets):"
      docker exec "$c" sh -c 'ls -l /sockets 2>/dev/null || echo "(none)"' 2>/dev/null | sed 's/^/      /' || echo "      (exec failed)"
      ;;
  esac
  # listen ports (tool may be absent inside the container)
  echo "    listen ports:"
  docker exec "$c" sh -c 'command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null || (command -v netstat >/dev/null 2>&1 && netstat -ltn 2>/dev/null) || echo "(no ss/netstat)"' 2>/dev/null | sed 's/^/      /' || echo "      (exec failed)"
  # key processes
  echo "    processes (ardupilot/mavlink/mavproxy):"
  docker exec "$c" sh -c 'ps -ef 2>/dev/null | grep -iE "ardupilot|arducopter|mavlink|mavproxy|mavlink-router" | grep -v grep || echo "(none)"' 2>/dev/null | sed 's/^/      /' || echo "      (exec failed)"
done

echo; echo "== recent logs (tail 200) =="
docker compose --project-name "$PROJECT" -f "$COMPOSE" logs --tail=200 2>/dev/null || echo "  NOT_RUNNING (no logs)"

echo; echo "== docker network 'simulator' (name -> IPv4) =="
docker network inspect simulator \
  --format '{{range .Containers}}{{.Name}}	{{.IPv4Address}}{{"\n"}}{{end}}' 2>/dev/null \
  || echo "  network 'simulator' not present (stack not up)"

echo; echo "== upstream integrity (must stay clean at pinned SHA) =="
git -C "$SUB" rev-parse HEAD
if [ -z "$(git -C "$SUB" status --porcelain 2>/dev/null || true)" ]; then
  echo "  submodule working tree: clean"
else
  echo "  WARNING: submodule has local changes:"; git -C "$SUB" status --short
fi
