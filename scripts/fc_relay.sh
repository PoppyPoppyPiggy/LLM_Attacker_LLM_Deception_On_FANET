#!/usr/bin/env bash
# V-06 — FC serial relay reconcile. invoked by scripts/swarm_boot.sh and scripts/swarm_health.py
#
# THE FAULT THIS REPLACES
# The FC container's entrypoint runs `socat pty,link=/dev/ttyACM0,... unix-listen:...,fork`.
# The parent creates ONE pty and the accepted children INHERIT it — and socat's cleanup
# unlinks the `link=` name when ANY of them exits. So a sibling that dies late deletes the
# name a live relay is still serving, ArduPilot loses serial0, and the pod goes MAVLink-silent
# with every process still running (observed 2026-08-09 on all five pods).
#
# Re-creating that symlink on a timer only wins the race more often. The fix is to stop
# sharing the name: SITL is launched against a device name THIS repo owns ($LINK below), which
# socat has never heard of and therefore cannot unlink. /dev/ttyACM0 stays socat's business.
#
# THIS SCRIPT NEVER STARTS A RELAY. socat is owned by the container entrypoint; spawning a
# second one would put two readers on the same pty and split the byte stream. When the relay
# count is not exactly 1 this script reports the fact and exits non-zero, having changed
# nothing. Recovery of the relay itself is a companion-container matter, not ours.
#
# --check-only makes it a pure observer (swarm_health.py calls it that way: a health check
# that repairs what it measures cannot report what it found).
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"
PYV="$REPO/.venv/bin/python"
DOCKER="bash $REPO/scripts/dockerw.sh"

LINK="/dev/fcserial"        # HARDCODED: the name WE own. Must match swarm_boot.sh's --serial0.
STATE="/tmp/fc_relay.state" # inside the FC container; records pid+starttime of the seen relay
STALE_WAIT_S=5              # HARDCODED: bounded wait for a departing sibling to actually exit

CHECK_ONLY=0
PODS=()
for a in "$@"; do
  case "$a" in
    --check-only) CHECK_ONLY=1 ;;
    *) PODS+=("$a") ;;
  esac
done

[ -x "$PYV" ] || { echo "FAILED: $PYV missing. Run \`make venv\`."; exit 2; }

POD_LIST="$($PYV - "${PODS[@]+"${PODS[@]}"}" <<'PY'
import sys, yaml, pathlib
cfg = yaml.safe_load(pathlib.Path("config/swarm_nodes.yaml").read_text())
want = set(sys.argv[1:])
for n in cfg["nodes"]:
    if not want or n["id"] in want:
        print(n["id"])
PY
)"
[ -n "$POD_LIST" ] || { echo "FAILED: no nodes resolved (bad POD name?)"; exit 2; }

# The in-container program. Written once and reused per pod so every node runs byte-identical
# logic (DESIGN §6: a per-node implementation difference would itself be a tell).
#
# It speaks one line of key=value on stdout and uses the exit code for the verdict:
#   0 = invariants hold (link already correct, or corrected when allowed)
#   1 = invariants violated; nothing was changed
read -r -d '' RECONCILE <<'SH'
set -u
LINK="$1"; STATE="$2"; CHECK_ONLY="$3"; STALE_WAIT_S="$4"

# The listener is the socat whose parent is NOT socat; relays are its socat children. Both
# hold the same inherited pty, so "has a pts fd" cannot tell them apart — parentage can.
comm_of()  { cat "/proc/$1/comm" 2>/dev/null; }
ppid_of()  { awk '{print $4}' "/proc/$1/stat" 2>/dev/null; }
start_of() { awk '{print $22}' "/proc/$1/stat" 2>/dev/null; }   # jiffies since boot; pid reuse guard
pts_of()   { ls -l "/proc/$1/fd" 2>/dev/null | grep -o '/dev/pts/[0-9][0-9]*' | sort -u; }

listener=""
for p in $(pgrep -x socat 2>/dev/null); do
  if [ "$(comm_of "$(ppid_of "$p")")" != "socat" ]; then listener="$p"; break; fi
done
[ -n "$listener" ] || { echo "relay_count=0 reason=no_socat_listener"; exit 1; }

relays_now() {
  for p in $(pgrep -x socat 2>/dev/null); do
    [ "$(ppid_of "$p")" = "$listener" ] || continue
    # A process on its way out still appears in pgrep. Zombies are not relays.
    [ "$(awk '{print $3}' "/proc/$p/stat" 2>/dev/null)" = "Z" ] && continue
    echo "$p"
  done
}

# Bounded wait for a departing sibling. This is the "confirm the previous relay is gone before
# handing over the name" step: while two children exist, either could be the one about to
# unlink, so no handover happens.
waited=0
relays="$(relays_now)"
n=$(printf '%s\n' "$relays" | grep -c .)
while [ "$n" -gt 1 ] && [ "$waited" -lt "$STALE_WAIT_S" ]; do
  sleep 1; waited=$((waited+1))
  relays="$(relays_now)"; n=$(printf '%s\n' "$relays" | grep -c .)
done

if [ "$n" -ne 1 ]; then
  echo "relay_count=$n listener=$listener waited_s=$waited reason=relay_count_not_1 pids=$(echo $relays)"
  exit 1
fi

relay="$relays"
rstart="$(start_of "$relay")"
pts="$(pts_of "$relay" | grep -v '/dev/pts/ptmx')"
np=$(printf '%s\n' "$pts" | grep -c .)
if [ "$np" -ne 1 ]; then
  echo "relay_count=1 relay_pid=$relay reason=pty_ambiguous($np):$(echo $pts)"
  exit 1
fi
[ -c "$pts" ] || { echo "relay_count=1 relay_pid=$relay pts=$pts reason=pty_not_a_live_device"; exit 1; }

# stale vs current, by (pid, start time). A recycled pid with a different start time is a
# different process and must not be mistaken for the one we recorded.
prev="none"
if [ -f "$STATE" ]; then
  . "$STATE" 2>/dev/null
  if [ "${PREV_PID:-}" = "$relay" ] && [ "${PREV_START:-}" = "$rstart" ]; then prev="same"
  elif [ "${PREV_PID:-}" = "$relay" ]; then prev="pid_reused"
  else prev="replaced(${PREV_PID:-none})"; fi
fi

cur="$(readlink "$LINK" 2>/dev/null)"
action="none"
if [ "$cur" != "$pts" ]; then
  if [ "$CHECK_ONLY" = "1" ]; then
    echo "relay_count=1 relay_pid=$relay relay_start=$rstart pts=$pts link=${cur:-MISSING} prev=$prev action=none reason=link_mismatch"
    exit 1
  fi
  # Atomic handover: build the new link under a temporary name, then rename it over the old
  # one. `ln -sf` would unlink first, and anything opening the device in that window would
  # see ENOENT — the very failure this script exists to prevent.
  tmp="${LINK}.new.$$"
  ln -sfn "$pts" "$tmp" || { echo "relay_count=1 relay_pid=$relay reason=symlink_create_failed"; exit 1; }
  mv -Tf "$tmp" "$LINK" || { rm -f "$tmp"; echo "relay_count=1 relay_pid=$relay reason=symlink_rename_failed"; exit 1; }
  action="relinked"
fi

if [ "$CHECK_ONLY" != "1" ]; then
  printf 'PREV_PID=%s\nPREV_START=%s\nPREV_PTS=%s\n' "$relay" "$rstart" "$pts" > "$STATE"
fi
echo "relay_count=1 listener=$listener relay_pid=$relay relay_start=$rstart pts=$pts link=$pts prev=$prev action=$action waited_s=$waited"
exit 0
SH

FAIL=0
echo "VERIFY target=fc-reconcile ts=$(date -Iseconds) mode=$([ "$CHECK_ONLY" = 1 ] && echo check-only || echo reconcile)"
while read -r POD; do
  [ -n "$POD" ] || continue
  # No pipe here: piping to `tr` would make $? the exit status of `tr`, and every pod would
  # report success. The verdict has to come from the container, so strip CR afterwards.
  OUT=$($DOCKER exec -u 0 "$POD-flight-controller" sh -c "$RECONCILE" _ "$LINK" "$STATE" "$CHECK_ONLY" "$STALE_WAIT_S" 2>&1)
  RC=$?
  OUT=$(printf '%s' "$OUT" | tr -d '\r')
  echo "$POD $OUT"
  [ "$RC" = 0 ] || FAIL=$((FAIL+1))
done <<< "$POD_LIST"

echo "EVIDENCE=/proc/<pid>/{stat,fd} inside each FC container; link=$LINK state=$STATE"
if [ "$FAIL" = 0 ]; then echo "RESULT=PASS"; else echo "nodes_failed=$FAIL"; echo "RESULT=FAIL"; exit 1; fi
