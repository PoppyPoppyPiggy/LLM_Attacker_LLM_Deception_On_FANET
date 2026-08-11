#!/usr/bin/env bash
# S1 §3 B2 — boot ArduPilot SITL + mavlink-routerd for each pod. `make swarm-boot [POD=md1]`
#
# WHY A BOOT SCRIPT EXISTS AT ALL
# Neither SITL nor the router starts with the container. Upstream's FC entrypoint (init.sh)
# only sets up socat and then `tail -f /dev/null`; upstream drives SITL from the simulator
# container's Stage 1, which calls get_container("flight-controller") — a FIXED name that
# cannot address a swarm. So for 5 pods we launch SITL ourselves.
#
# NEVER `docker restart` an FC container to recover it: that restarts socat but not ArduPilot,
# leaving a pod that looks up and is silent. This script pkills the SITL processes and
# relaunches them in place (CLAUDE.md §1-5, S1 §5-2).
#
# PER-NODE DIFFERENCES come from config/swarm_nodes.yaml and are exactly two: sysid and home.
# Everything else — image, launch flags, router flags — is byte-identical across all five pods,
# hd1 included. A per-node implementation difference would be the tell (S1 §0-2, DESIGN §6).
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"
PYV="$REPO/.venv/bin/python"
DOCKER="bash $REPO/scripts/dockerw.sh"
GCS_IP="10.31.100.2"        # HARDCODED: swarm-gcs address in swarm_nodes.yaml swarm_subnet
GCS_PORT=14550              # HARDCODED: MAVProxy listen port (protocol)
ROUTER_TCP=5760             # HARDCODED: companion MAVLink TCP ingress (protocol)
SETTLE_S=18                 # HARDCODED: SITL needs ~15s to reach a steady EKF/GPS state
FC_SERIAL="/dev/fcserial"   # HARDCODED: serial name WE own; must match scripts/fc_relay.sh LINK

[ -x "$PYV" ] || { echo "FAILED: $PYV missing. Run \`make venv\`."; exit 2; }

# Resolve pods -> "id sysid lat lon alt hdg" from the single source of truth.
NODE_TABLE="$($PYV - "$@" <<'PY'
import math, sys, yaml, pathlib
cfg = yaml.safe_load(pathlib.Path("config/swarm_nodes.yaml").read_text())
b, s = cfg["base"], cfg["scale_m"]
want = set(sys.argv[1:])
for n in cfg["nodes"]:
    if want and n["id"] not in want:
        continue
    # Local-tangent-plane offset -> WGS84. Adequate at swarm scale (hundreds of metres).
    dlat = (n["north"] * s) / 111320.0
    dlon = (n["east"] * s) / (111320.0 * math.cos(math.radians(b["lat"])))
    print(f'{n["id"]} {n["sysid"]} {b["lat"]+dlat:.7f} {b["lon"]+dlon:.7f} {b["alt_m"]} {b["heading_deg"]}')
PY
)"
[ -n "$NODE_TABLE" ] || { echo "FAILED: no nodes resolved (bad POD name?)"; exit 2; }

FAIL=0
while read -r POD SYSID LAT LON ALT HDG; do
  [ -n "$POD" ] || continue
  # Resolved, not assembled. The companion carries a public alias on the attack network, so
  # "$POD-companion" now names a container that does not exist. One resolver, one mapping.
  FC="$POD-flight-controller"; COMP="$($DOCKER resolve "$POD" companion)"
  echo "=== $POD  sysid=$SYSID  home=$LAT,$LON,$ALT,$HDG ==="

  # 1. Stop any previous SITL in place (NOT a container restart).
  #
  # argv form, one exec per signal — NEVER `sh -c 'pkill -f a; pkill -f b'`. pgrep/pkill skip
  # their OWN pid but not their parent, so inside `sh -c` the wrapper's command line (which
  # contains both patterns) is itself a match: the first pkill kills the wrapper and the rest
  # of the string never runs. In argv form there is no wrapper to match.
  # Verified 2026-08-07: `sh -c 'pgrep -af nonexistentprocess123'` returned its own sh pid.
  $DOCKER exec "$FC" pkill -f sim_vehicle.py >/dev/null 2>&1
  $DOCKER exec "$FC" pkill -x arducopter    >/dev/null 2>&1
  sleep 1

  # 2. Per-pod sysid. ArduPilot honours the FIRST occurrence of a key, so the value must be
  #    REPLACED in place — appending a second SYSID_THISMAV line is silently ignored.
  $DOCKER exec "$FC" sh -c \
    "sed -e 's/^SYSID_THISMAV .*/SYSID_THISMAV    $SYSID/' /ardupilot/drone.parm > /ardupilot/node.parm && \
     grep -c '^SYSID_THISMAV' /ardupilot/node.parm >/dev/null" \
    || { echo "  FAILED: could not write node.parm on $FC"; FAIL=1; continue; }

  # 2b. Reconcile the serial device name BEFORE SITL opens it (V-06, scripts/fc_relay.sh).
  #
  # SITL is pointed at $FC_SERIAL, a name this repo owns, NOT at socat's own /dev/ttyACM0.
  # socat unlinks its `link=` name whenever any of its inherited children exits, so sharing
  # that name means a late-dying sibling can delete the device out from under a live relay
  # (observed 2026-08-09 on all five pods). fc_relay.sh points our name at the pty the single
  # live relay holds, atomically, and fails loudly rather than guessing.
  bash "$REPO/scripts/fc_relay.sh" "$POD" | sed 's/^/  /'
  if [ "${PIPESTATUS[0]}" != 0 ]; then
    echo "  FAILED: $FC serial relay invariants violated — SITL not launched on $POD"
    FAIL=1; continue
  fi

  # 3. Launch SITL detached. Flags are identical to upstream Stage 1 except --custom-location
  #    (per-node home), the per-node param file, and the serial device name above — all three
  #    are byte-identical across pods except the two values swarm_nodes.yaml defines.
  $DOCKER exec -d "$FC" sh -c \
    "cd /ardupilot && nohup Tools/autotest/sim_vehicle.py -v ArduCopter \
       --add-param-file node.parm \
       --custom-location $LAT,$LON,$ALT,$HDG \
       -f quad --no-rebuild --no-mavproxy \
       -A '--serial0=uart:$FC_SERIAL:57600' > /tmp/sitl.log 2>&1 &" \
    || { echo "  FAILED: SITL launch on $FC"; FAIL=1; continue; }
  echo "  SITL launching…"
done <<< "$NODE_TABLE"

echo "--- waiting ${SETTLE_S}s for SITL/EKF to settle ---"
sleep "$SETTLE_S"

# 4. Router per companion. Identical flags on every pod; only the container differs.
while read -r POD SYSID LAT LON ALT HDG; do
  [ -n "$POD" ] || continue
  COMP="$($DOCKER resolve "$POD" companion)"
  # pgrep -x matches the process NAME. Do NOT use `pgrep -f mavlink-routerd` here: -f matches
  # the whole command line, and this very `sh -c "...mavlink-routerd..."` wrapper is itself a
  # running process, so -f always self-matches. That made the check report "already running",
  # skip the launch, and then report router=up for a router that was never started — a false
  # PASS. (Observed 2026-08-07: routerd=0 on all five pods while VERIFY said up.)
  $DOCKER exec "$COMP" sh -c "pgrep -x mavlink-routerd >/dev/null" >/dev/null 2>&1 && {
    echo "  $POD router already running"; continue; }
  $DOCKER exec -d "$COMP" sh -c \
    "nohup mavlink-routerd -r -l /var/log/mavlink-router --tcp-port $ROUTER_TCP \
       -e $GCS_IP:$GCS_PORT /dev/ttyUSB0:57600 > /tmp/router.log 2>&1 &" \
    || { echo "  FAILED: router launch on $COMP"; FAIL=1; }
  echo "  $POD router started"
done <<< "$NODE_TABLE"

sleep 4
echo ""
echo "--- processes (diagnostic only — NOT the verdict) ---"
BOOTED=0; TOTAL=0
while read -r POD SYSID _ _ _ _; do
  [ -n "$POD" ] || continue
  TOTAL=$((TOTAL+1))
  # -x (exact process name), never -f — see the self-match note above.
  S=$($DOCKER exec "$POD-flight-controller" sh -c 'pgrep -x arducopter >/dev/null && echo up || echo DOWN' 2>/dev/null | tr -d '\r')
  R=$($DOCKER exec "$($DOCKER resolve "$POD" companion)" sh -c 'pgrep -x mavlink-routerd >/dev/null && echo up || echo DOWN' 2>/dev/null | tr -d '\r')
  echo "$POD sitl=$S router=$R"
  [ "$S" = up ] && [ "$R" = up ] && BOOTED=$((BOOTED+1))
done <<< "$NODE_TABLE"
echo "booted=$BOOTED/$TOTAL  (process existence — a pod can score 1/1 here and be MAVLink-silent)"

# 5. The verdict. A running process is not a healthy node: on 2026-08-09 all five pods had
# SITL and router up and answered nothing, because the FC's serial device node had been
# unlinked (see step 2b). So the pass/fail decision belongs to the round-trip checker (V-05),
# which measures HEARTBEAT + PARAM_REQUEST_READ/PARAM_VALUE per node FROM THE ATTACKER
# SIDECAR and cross-checks each value against the FC's own backplane. Process counts above
# stay printed because they localise a failure; they no longer decide one.
echo ""
echo "--- health (V-05, decides the verdict) ---"
$PYV "$REPO/scripts/swarm_health.py" "$@"
HEALTH=$?

echo ""
echo "VERIFY target=swarm-boot ts=$(date -Iseconds)"
echo "booted=$BOOTED/$TOTAL launch_errors=$FAIL health_rc=$HEALTH"
echo "EVIDENCE=scripts/swarm_health.py round trip per node (see its own VERIFY block above)"
if [ "$HEALTH" = 0 ] && [ "$FAIL" = 0 ]; then echo "RESULT=PASS"; else echo "RESULT=FAIL"; exit 1; fi
