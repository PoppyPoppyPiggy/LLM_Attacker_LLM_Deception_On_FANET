#!/usr/bin/env python3
"""Machine-readable environment VERIFY block for Makefile targets.

Usage: env_verify.py <target-name> [mode]
  mode = status   -> print state only (RESULT=PASS if all pods readable)
         hygiene  -> expected state (baseline 16/0 OR reconfigured 17/1 if seg_attacker exists),
                     sitl up, routerd>=1, all disarmed
         baseline -> hygiene AND mode==STABILIZE AND rel_alt~0 (STANDBY on ground)

Reads FC state over the backplane tcp:<fc_ip>:5763 (setup channel). Never touches FC
containers. Exit code 0 on PASS, 1 on FAIL.
"""
import sys, json, subprocess, datetime, pathlib

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from _paths import SWARM_NODES_YAML

from honeydrone import aliases   # noqa: E402

# CONTAINER NAMES ARE RESOLVED, NEVER SPELLED.
#
# This file used to say `f"{p}-companion"` and `f"{p}-flight-controller"`. The companions are
# published under a seeded permutation (`uav-01-companion` .. `uav-05-companion`), so
# `docker exec md1-companion` has never named a running container on this swarm: every exec
# failed, `rd` came back empty, and `make hygiene` reported `routerd=0` on all five pods —
# a FAIL on an environment where `make swarm-health` simultaneously measured 5/5 MAVLink
# round trips through those very routers. Measured 2026-08-16.
#
# `aliases.resolve_container` is the one place that mapping lives, and it is the same function
# wf_plane.py uses to build the FANET, so a rename cannot make these two disagree again.
# `fanet-contract` I-4 already forbids container-name literals outside the alias module; this
# file was the one that got missed.
def _companion(pod: str) -> str:
    return aliases.resolve_container(pod, "companion")


def _fc(pod: str) -> str:
    return aliases.resolve_container(pod, "flight-controller")

TARGET = sys.argv[1] if len(sys.argv) > 1 else "verify"
MODE = sys.argv[2] if len(sys.argv) > 2 else "status"

# Topology comes from the single source, not from literals. The previous hardcoded
# {md1..hd1} / 16-or-17 pair silently mismatched the moment the swarm changed shape.
_CFG = yaml.safe_load(SWARM_NODES_YAML.read_text())
_BP = _CFG["networks"]["backplane_prefix"]
PODS = [n["id"] for n in _CFG["nodes"]]
FC = {n["id"]: f"{_BP}.{n['index']}.2" for n in _CFG["nodes"]}   # FC is .2 on its backplane
ATTACKER = (_CFG.get("attacker") or {}).get("id")


def sh(*a):
    """Run a command. Returns "" ONLY when the command really produced no output.

    Previously this caught every exception and returned "" as well, so a docker daemon that
    could not be reached became `containers=0` and `sitl=down` on every pod — an environment
    that was actually healthy was reported as totally dead, with RESULT=FAIL and no hint that
    the cause was permissions. That is R4-2: a failure must not be substituted with a value
    that reads as a legitimate measurement. Failures now surface via sh_ok().
    """
    ok, out, _ = sh_ok(*a)
    if not ok:
        raise RuntimeError(f"FAILED: command failed: {' '.join(a)}")
    return out


def sh_ok(*a):
    """(ok, stdout, why). Non-raising form for callers that must distinguish
    'ran and found nothing' from 'could not run at all'."""
    try:
        r = subprocess.run(a, capture_output=True, text=True, timeout=20)
    except Exception as e:
        return False, "", f"{type(e).__name__}: {e}"
    if r.returncode != 0:
        return False, r.stdout.strip(), (r.stderr.strip() or f"rc={r.returncode}")
    return True, r.stdout.strip(), ""


# Preflight: prove the daemon is reachable BEFORE interpreting any count. Without this a
# permission error is indistinguishable from an empty environment.
_ok, _, _why = sh_ok("docker", "info", "--format", "{{.ServerVersion}}")
if not _ok:
    print(f"VERIFY target={TARGET} ts={datetime.datetime.now().isoformat(timespec='seconds')}")
    print(f"FAILED: docker daemon unreachable — {_why}")
    print("HINT=user not in group docker? `sudo usermod -aG docker $USER` then a NEW session.")
    print("EVIDENCE=docker info returned non-zero")
    print("RESULT=FAIL")
    sys.exit(1)

nc = len(sh("docker", "ps", "-q").split())   # RUNNING only (stopped cap-*/probe-* not counted)
sidecar = len(sh("docker", "ps", "-q", "-f", f"name={ATTACKER}").split()) if ATTACKER else 0
# Expected counts are DERIVED: 3 containers per pod + 1 GCS + 1 attacker sidecar when the
# config declares one. The old literal pair (16/0 baseline, 17/1 "reconfigured", keyed off a
# seg_attacker network) encoded the WSL2 A2-lite layout and cannot describe any other shape.
exp_nc = len(PODS) * 3 + 1 + (1 if ATTACKER else 0)
exp_sc = 1 if ATTACKER else 0
# INFO only: stopped containers pile up because the guard blocks `docker rm` (cap-*/probe-*/
# veth-probe-target/alpine-tcpdump-build). Visible, NOT a FAIL condition. (guard narrowing = post-M1.)
stopped = len(sh("docker", "ps", "-aq", "-f", "status=exited").split())
ts = datetime.datetime.now().isoformat(timespec="seconds")
print(f"VERIFY target={TARGET} ts={ts}")
print(f"containers={nc} sidecar={sidecar} expected={exp_nc}/{exp_sc} "
      f"(pods={len(PODS)} attacker={ATTACKER or 'none'})")
print(f"stopped_containers={stopped}  # INFO (guard blocks docker rm; not a FAIL)")
fail = MODE in ("hygiene", "baseline") and (nc != exp_nc or sidecar != exp_sc)

FCPROG = """
import json
from pymavlink import mavutil
try:
    m=mavutil.mavlink_connection('tcp:%s:5763'); m.wait_heartbeat(timeout=10)
    h=m.messages.get('HEARTBEAT')
    m.mav.request_data_stream_send(m.target_system,1,mavutil.mavlink.MAV_DATA_STREAM_ALL,2,1)
    g=m.recv_match(type='GLOBAL_POSITION_INT',blocking=True,timeout=4)
    print(json.dumps({'mode':mavutil.mode_string_v10(h),
        'armed':bool(h.base_mode&mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
        'alt':round(g.relative_alt/1000.0,1) if g else None}))
except Exception as e:
    # Report WHY, not just None. A bare None cannot be told apart from "FC reachable but
    # silent", and the two need different responses (R4-2).
    print(json.dumps({'mode':None,'armed':None,'alt':None,'why':f'{type(e).__name__}: {e}'}))
"""

for p in PODS:
    # argv form (no `sh -c`), so pgrep cannot match a wrapper carrying the pattern. -x for the
    # binary, since `pgrep -f arducopter` would also count the run_in_terminal_window wrapper.
    _ok, ard, _ = sh_ok("docker", "exec", _fc(p), "pgrep", "-x", "arducopter")
    sitl = "up" if (_ok and ard) else "down"
    _ok, rd, _ = sh_ok("docker", "exec", _companion(p), "pgrep", "-xc", "mavlink-routerd")
    rd = rd if _ok and rd else "0"
    out = subprocess.run(["docker", "exec", "-i", _companion(p), "python3", "-"],
                         input=(FCPROG % FC[p]), capture_output=True, text=True, timeout=30).stdout
    d = {}
    for ln in out.splitlines():
        if ln.strip().startswith("{"):
            try:
                d = json.loads(ln)
            except Exception:
                pass
    mode, armed, alt = d.get("mode"), d.get("armed"), d.get("alt")
    why = f"  why={d['why']}" if d.get("why") else ""
    print(f"pod={p} sitl={sitl} routerd={rd} mode={mode} armed={str(armed).lower()} rel_alt={alt}{why}")
    try:
        rdn = int(rd)
    except ValueError:
        # Do NOT default to 0: that reads as "router not running" and is indistinguishable
        # from a genuine zero. A non-numeric pgrep result means the probe itself misbehaved.
        print(f"FAILED: {p} routerd count not numeric: {rd!r}")
        rdn, fail = -1, True
    # ROUTERD_MIN was 2. That was correct for the WSL2 swarm, where dvd_swarm_boot.sh ran the
    # DVD router twice per companion (one endpoint set per generated conf) so two processes
    # were the healthy steady state. The Kali swarm starts exactly ONE mavlink-routerd per
    # companion (scripts/swarm_boot.sh), which serves the same TCP :5760 ingress plus the GCS
    # UDP destination from a single process. Measured 2026-08-07: routerd=1 on all five pods
    # while containers=16, sitl=up, armed=false, mode=STABILIZE — i.e. a healthy environment
    # that the old threshold reported as FAIL. The criterion was stale, not the environment.
    ROUTERD_MIN = 1   # HARDCODED: one mavlink-routerd per companion is the Kali steady state
    if MODE in ("hygiene", "baseline") and (sitl != "up" or rdn < ROUTERD_MIN or armed is not False):
        fail = True
    if MODE == "baseline" and (mode != "STABILIZE" or (alt is not None and abs(alt) > 1.0)):
        fail = True
    if MODE == "status" and mode is None:
        fail = True

print("RESULT=FAIL" if fail else "RESULT=PASS")
sys.exit(1 if fail else 0)
