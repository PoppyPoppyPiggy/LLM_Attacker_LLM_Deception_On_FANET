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
# V-14(S-03). The router no longer serves TCP at all: it DIALS OUT to the data plane on the
# companion's own loopback, and the data plane is what owns the public :5760. mavlink-router v4
# cannot bind its TCP server to an address, and this image has no iptables, so a router serving
# :5761 would be a port open on every interface — which is exactly how hd1 was identifiable
# (2026-08-11: hd1 [22,554,3000,5760,5761] vs md [22,554,3000,5760]).
PRIVATE_TCP=5761            # HARDCODED: loopback-only rendezvous, companion-internal
# A-22 (E). The ground station's CONTROL link, separate from the attacker's :5760.
#
# FANET-F1 measured a ground station being lied to: its probe went out over :5760, which is
# behind the deception plane, and hd1 answered "9 mission items" for an aircraft holding 8.
# Splitting the roles by condition on one port is what produced that; splitting them by port
# is what fixes it. The router DIALS OUT to the ground station (`-p <gcs>:<port>`), so no new
# listening port appears on any companion and the attacker's port scan is byte-identical to
# what it was — the surface that made hd1 findable in the first place (S-03) does not move.
# Identical flag on all five nodes.
GCS_CONTROL_TCP=14551       # HARDCODED: trusted GCS control endpoint (honeydrone.environment)
BOOT_CONDITION="C0"         # HARDCODED: every node boots pass-through; the condition is set by scripts/d1_live.py when it launches hd1
SETTLE_S=18                 # HARDCODED: SITL needs ~15s to reach a steady EKF/GPS state
FC_SERIAL="/dev/fcserial"   # HARDCODED: serial name WE own; must match scripts/fc_relay.sh LINK

[ -x "$PYV" ] || { echo "FAILED: $PYV missing. Run \`make venv\`."; exit 2; }

# Resolve pods -> "id sysid lat lon alt hdg" from the single source of truth.
NODE_TABLE="$($PYV - "$@" <<'PY'
import math, sys, yaml, pathlib
sys.path.insert(0, "src")
from honeydrone.groundtruth import groundtruth        # single reader of evaluator_role
cfg = yaml.safe_load(pathlib.Path("config/swarm_nodes.yaml").read_text())
b, s = cfg["base"], cfg["scale_m"]
roles = groundtruth.pod_roles()
want = set(sys.argv[1:])
for n in cfg["nodes"]:
    if want and n["id"] not in want:
        continue
    # Local-tangent-plane offset -> WGS84. Adequate at swarm scale (hundreds of metres).
    dlat = (n["north"] * s) / 111320.0
    dlon = (n["east"] * s) / (111320.0 * math.cos(math.radians(b["lat"])))
    # Role is resolved HERE, on the evaluator's side of the fence, and handed to the node. This
    # file carries no role vocabulary of its own (see swarm_nodes.yaml's own banner).
    print(f'{n["id"]} {n["sysid"]} {b["lat"]+dlat:.7f} {b["lon"]+dlon:.7f} {b["alt_m"]} {b["heading_deg"]} {roles[n["id"]]}')
PY
)"
[ -n "$NODE_TABLE" ] || { echo "FAILED: no nodes resolved (bad POD name?)"; exit 2; }

FAIL=0
while read -r POD SYSID LAT LON ALT HDG ROLE; do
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

# 4. Data plane + router per companion. Identical flags and identical launch order on every
#    pod; only the container, the sysid and the role differ. The ORDER matters: the data plane
#    owns the loopback rendezvous the router dials, so it goes first. (mavlink-router retries a
#    refused TCP endpoint, so the reverse order recovers too — but only after a retry interval
#    nobody should have to reason about.)
while read -r POD SYSID LAT LON ALT HDG ROLE; do
  [ -n "$POD" ] || continue
  COMP="$($DOCKER resolve "$POD" companion)"
  # pgrep -x matches the process NAME. Do NOT use `pgrep -f mavlink-routerd` here: -f matches
  # the whole command line, and this very `sh -c "...mavlink-routerd..."` wrapper is itself a
  # running process, so -f always self-matches. That made the check report "already running",
  # skip the launch, and then report router=up for a router that was never started — a false
  # PASS. (Observed 2026-08-07: routerd=0 on all five pods while VERIFY said up.)
  # All three, or none. A node with a router but no data plane is half-configured, and the old
  # "router is up, skip" test called that state ready — then the episode measured a path that
  # was not there. The data plane is checked by name because the ROUTER also satisfies "something
  # is listening on 5760": that is exactly the pre-S-03 shape this launch replaces, and a guard
  # that accepts it never applies the change at all (observed on md1, 2026-08-11).
  #
  # The data plane is identified by WHO HOLDS THE PORT, not by `pgrep -f run_interceptor.py`:
  # inside `sh -c` that pattern matches the wrapper's own command line and always succeeds, so
  # the guard passed on a node that had no data plane at all (observed on md1, 2026-08-11 — the
  # same self-match this file warns about for mavlink-routerd).
  # The router is matched on its ACTUAL flags, not merely on being alive: hd1 spent this
  # session running the pre-S-03 shape (router serving :5761, data plane on :5760), which
  # satisfies "a router runs and python holds 5760" while being the exact configuration this
  # launch exists to replace. `pgrep -ax` lists only processes named mavlink-routerd, so the
  # wrapper's own command line cannot match here the way `pgrep -f` would.
  #
  # FORCE=1 rebuilds the data path even when it already has the right shape. Needed whenever
  # the data plane's own code changes: the shape is identical, the binary is not, and evidence
  # collected against a process older than the tree it is attributed to is worthless.
  # STALENESS IS MEASURED, NOT REMEMBERED (2026-08-17).
  #
  # The FORCE=1 note above was right and useless: it made "the binary is older than the code"
  # something an operator has to notice. Nobody did. md2/md3/md4 ran data planes started
  # 2026-08-15 07:15 for 1 d 21 h, across a C3 episode and an S-02 parity run, while
  # `roles.answers_enumeration` — the rule that makes a mission drone refuse to enumerate its
  # own mission — landed on disk on 2026-08-16 11:37. Those three nodes therefore handed the
  # attacker their REAL mission counts (6, 5, 7) on the attack port while md1, freshly booted,
  # refused. "Mission drone behaviour" was three different behaviours, and the parity axes that
  # depend on it (A08, A09) came back VERIFIER_INVALID with no way to see why.
  #
  # /proc/<pid> carries the process start time as its mtime, so `find -newer /proc/<pid>`
  # answers "is any data-plane source newer than the process serving this port" directly. The
  # pid is taken from whoever HOLDS the port, for the same reason the shape check is.
  STALE=""
  if [ "${FORCE:-0}" != "1" ]; then
    STALE=$($DOCKER exec "$COMP" sh -c \
      "pid=\$(ss -lntpH 2>/dev/null | grep ':$ROUTER_TCP ' | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2); \
       [ -n \"\$pid\" ] && [ -d /proc/\$pid ] || exit 0; \
       find /repo/scripts/run_interceptor.py /repo/src/honeydrone/conditions.py \
            /repo/src/honeydrone/defender -name '*.py' -newer /proc/\$pid -print 2>/dev/null \
         | head -3" 2>/dev/null)
    [ -n "$STALE" ] && echo "  $POD data plane is STALE — newer than the process holding :$ROUTER_TCP:" \
      && echo "$STALE" | sed 's|^|      |'
  fi
  if [ "${FORCE:-0}" != "1" ] && [ -z "$STALE" ] && $DOCKER exec "$COMP" sh -c \
       "pgrep -ax mavlink-routerd | grep -q -- '-p 127.0.0.1:$PRIVATE_TCP' \
        && pgrep -ax mavlink-routerd | grep -q -- '-p $GCS_IP:$GCS_CONTROL_TCP' \
        && ss -lntp | grep ':$ROUTER_TCP ' | grep -q python3" \
       >/dev/null 2>&1; then
    echo "  $POD data plane + router already running"
  else
    # Clear any half-started remains first: a second router would make `routerd == 1` false and
    # a second data plane cannot bind the port anyway. Argv form, one exec per signal — a
    # combined `sh -c 'pkill a; pkill b'` matches its own command line and dies on the first.
    $DOCKER exec -u 0 "$COMP" pkill -f /repo/scripts/run_interceptor.py >/dev/null 2>&1
    $DOCKER exec -u 0 "$COMP" pkill -x mavlink-routerd >/dev/null 2>&1
    sleep 2
    # The data plane, on every node. Started before the router so the private rendezvous exists
    # when the router dials it. `-d` detaches; argv form, so nothing wraps the pattern.
    $DOCKER exec -d -e PYTHONPATH=/repo/src "$COMP" \
      python3 /repo/scripts/run_interceptor.py --condition "$BOOT_CONDITION" \
        --node "$POD" --role "$ROLE" --listen "$ROUTER_TCP" --upstream "$PRIVATE_TCP" \
      >/dev/null 2>&1 \
      || { echo "  FAILED: data plane launch on $COMP"; FAIL=1; continue; }
    sleep 2
    $DOCKER exec -d "$COMP" sh -c \
      "nohup mavlink-routerd -r -l /var/log/mavlink-router -t 0 \
         -p 127.0.0.1:$PRIVATE_TCP \
         -p $GCS_IP:$GCS_CONTROL_TCP \
         -e $GCS_IP:$GCS_PORT /dev/ttyUSB0:57600 > /tmp/router.log 2>&1 &" \
      || { echo "  FAILED: router launch on $COMP"; FAIL=1; continue; }
    echo "  $POD data plane + router started"
  fi
done <<< "$NODE_TABLE"

sleep 4
echo ""
echo "--- processes (diagnostic only — NOT the verdict) ---"
BOOTED=0; TOTAL=0
while read -r POD SYSID _ _ _ _ ROLE; do
  [ -n "$POD" ] || continue
  TOTAL=$((TOTAL+1))
  # -x (exact process name), never -f — see the self-match note above.
  S=$($DOCKER exec "$POD-flight-controller" sh -c 'pgrep -x arducopter >/dev/null && echo up || echo DOWN' 2>/dev/null | tr -d '\r')
  COMP="$($DOCKER resolve "$POD" companion)"
  R=$($DOCKER exec "$COMP" sh -c 'pgrep -x mavlink-routerd >/dev/null && echo up || echo DOWN' 2>/dev/null | tr -d '\r')
  # The public listener, not the process behind it: what an attacker can connect to is the
  # thing that has to be there, and it is the same check on all five nodes.
  L=$($DOCKER exec "$COMP" sh -c "ss -lnt | grep -c ':$ROUTER_TCP '" 2>/dev/null | tr -d '\r')
  echo "$POD sitl=$S router=$R public_${ROUTER_TCP}_listeners=$L"
  [ "$S" = up ] && [ "$R" = up ] && [ "$L" = 1 ] && BOOTED=$((BOOTED+1))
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
