#!/usr/bin/env bash
# run_single_drone.sh — bring up the DVD *lite* single-drone stack (Track A1).
# Calls the upstream compose file EXTERNALLY; does not modify or copy upstream.
# Does NOT run upstream start.sh (that needs sudo + mac80211_hwsim). Read-only
# toward the submodule; scoped to its own compose project.
set -euo pipefail

PROJECT="honeydrone-dvd-single"
PINNED_SHA="d757a31aa7da091c1ee1d649efcd0b3d6ba28580"
SUB="upstream/Damn-Vulnerable-Drone"

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$ROOT" ] || { echo "ERROR: not inside a git repository." >&2; exit 1; }
cd "$ROOT"
COMPOSE="$ROOT/$SUB/docker-compose-lite.yaml"

usage() {
  cat <<EOF
Usage: run_single_drone.sh [--help] [--dry-run] <service...>

Brings up selected DVD lite services under compose project '$PROJECT'.
You MUST name the services to start (no implicit full-stack run — the GCS needs
X11 and first build/pull is heavy). Allowed services come from the compose file.

  --dry-run   Validate + print the planned command; do NOT start anything.
  --help      Show this help and exit.

Examples (headless-friendly):
  run_single_drone.sh flight-controller-lite companion-computer-lite
  run_single_drone.sh --dry-run flight-controller-lite

Compose: $SUB/docker-compose-lite.yaml
NOTE: -lite images build from ubuntu base (ArduPilot/ROS) or pull from Docker
      Hub — large/slow on first run. ground-control-station-lite needs X11.
EOF
}

DRY_RUN=0
SERVICES=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -*) echo "ERROR: unknown option '$1'" >&2; usage >&2; exit 64 ;;
    *) SERVICES+=("$1"); shift ;;
  esac
done

# ---- preconditions --------------------------------------------------------
command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "ERROR: docker daemon not reachable." >&2; exit 1; }
[ -e "$SUB/.git" ] || { echo "ERROR: submodule not initialized: $SUB (run scripts/bootstrap_upstream.sh)." >&2; exit 1; }
[ -f "$COMPOSE" ] || { echo "ERROR: compose file missing: $COMPOSE" >&2; exit 1; }

SHA="$(git -C "$SUB" rev-parse HEAD 2>/dev/null || echo '?')"
if [ "$SHA" != "$PINNED_SHA" ]; then
  echo "ERROR: submodule HEAD $SHA != pinned $PINNED_SHA — refusing to run." >&2
  exit 1
fi

# ---- static validation before any container action ------------------------
docker compose --project-name "$PROJECT" -f "$COMPOSE" config >/dev/null \
  || { echo "ERROR: compose config invalid — not starting." >&2; exit 1; }

# ---- resolve the real service allowlist from the compose file -------------
mapfile -t ALLOWED < <(docker compose --project-name "$PROJECT" -f "$COMPOSE" config --services)

# ---- no service named => print usage and stop (no implicit run) -----------
if [ "${#SERVICES[@]}" -eq 0 ]; then
  echo "No service specified — nothing started. Allowed services:"
  printf '  - %s\n' "${ALLOWED[@]}"
  echo
  usage
  exit 0
fi

# ---- validate requested services against the allowlist --------------------
for s in "${SERVICES[@]}"; do
  ok=0
  for a in "${ALLOWED[@]}"; do [ "$s" = "$a" ] && ok=1 && break; done
  if [ "$ok" -ne 1 ]; then
    echo "ERROR: '$s' is not a compose service. Allowed: ${ALLOWED[*]}" >&2
    exit 64
  fi
done

echo "== existing '$PROJECT' containers (if any) =="
docker compose --project-name "$PROJECT" -f "$COMPOSE" ps || true

if [ "$DRY_RUN" -eq 1 ]; then
  echo
  echo "== DRY-RUN (nothing started) =="
  echo "  docker compose --project-name $PROJECT -f $COMPOSE up -d ${SERVICES[*]}"
  echo "  (images may need build/pull; GCS needs X11 if included)"
  exit 0
fi

echo "== docker compose up -d ${SERVICES[*]} =="
docker compose --project-name "$PROJECT" -f "$COMPOSE" up -d "${SERVICES[@]}"
echo "== started. Inspect with: bash scripts/inspect_single_drone.sh =="
