#!/usr/bin/env python3
"""S1 §4 B3 — swarm build verification. `make verify-build`.

Checks the B3 table. Every identity is taken from the wire, never from a config file:

  * sysid -> ONLY HEARTBEAT srcSystem observed at each companion's :5760 (S1 §4-2).
             config/swarm_nodes.yaml is used ONLY to know WHICH containers to probe and to
             count how many nodes are expected — never to supply an identity.
  * home  -> ONLY GLOBAL_POSITION_INT. Not the --home launch argument, not the config.
  * FC isolation -> probed FROM swarm-gcs, a container attached to swarm-net ONLY. Probing
             from the host would prove nothing: the host sits on every docker bridge, so it
             can reach a backplane that no swarm node can.

ANTI-SELF-REPORT COUNTEREXAMPLE (`--counterexample`): stop one pod's router so the node stays
up but goes heartbeat-silent. Its sysid MUST disappear from the enumeration. A config reader
would still list it. The router is restarted afterwards in a finally block.

R4-2: every probe failure is reported as itself. Nothing defaults to a pass.

CONTAINER NAMES ARE RESOLVED, NEVER ASSEMBLED (V-11, fixed 2026-08-11)
This file used to join the pod id and the component with a hyphen, in five places. Companions
carry the public alias now (`uav-01-companion`), so every one of those looked up a container
that does not exist: the container census reported five missing, the router count reported five
down, and `make verify-build` failed for a swarm that was healthy. A verifier that cannot name
the thing it is verifying reports the wrong failure, which is worse than reporting none. One
resolver (`honeydrone.aliases`), shared with the compose generator and the episode runner.

DATA-PLANE INVARIANTS PER COMPANION (V-14 / S-03)
All five nodes now run the same data plane over the same private link, so "is this node shaped
like the others" is checkable directly: the container exists, exactly one router runs, and
exactly one listener holds the public MAVLink port. Two routers, or a public port held by
nothing, is a node that will answer differently from its peers.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import shlex
import subprocess
import sys
import time

import yaml

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from honeydrone import aliases                                          # noqa: E402

NODES_YAML = REPO / "config/swarm_nodes.yaml"

ROUTER_PORT = 5760      # HARDCODED: companion MAVLink TCP ingress (protocol)
PRIVATE_PORT = 5761     # HARDCODED: loopback rendezvous the router dials (V-14/S-03)
# The router launch, restated for the counterexample's restore only. Kept in one string so the
# duplication is visible and testable rather than spread across a shell line.
ROUTER_LAUNCH = (f"nohup mavlink-routerd -r -l /var/log/mavlink-router -t 0 "
                 f"-p 127.0.0.1:{PRIVATE_PORT} "
                 f"-p 10.31.100.2:14551 "
                 f"-e 10.31.100.2:14550 /dev/ttyUSB0:57600 > /tmp/router.log 2>&1 &")
SITL_SERIAL = 5762      # HARDCODED: ArduPilot SITL serial1 TCP = verification channel
PROBE_SYS = 200         # HARDCODED: our own source_system, excluded from results
LISTEN_S = 12           # HARDCODED: heartbeat window per node (>=10 beats at 1Hz)
GCS_SYSID = 255         # HARDCODED: ground-station identity, not an aircraft


def _prefix() -> list[str]:
    if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
        return ["docker"]
    if subprocess.run(["sg", "docker", "-c", "docker info"], capture_output=True).returncode == 0:
        return ["sg", "docker", "-c"]
    raise SystemExit("FAILED: no docker access. `sudo usermod -aG docker $USER` + new session.")


PREFIX = _prefix()


def real_docker(args: list[str]) -> subprocess.CompletedProcess:
    """shlex.quote every arg — a naive quote-if-space rule eats backslash escapes in
    --format strings and silently returns empty output."""
    if PREFIX == ["docker"]:
        return subprocess.run(["docker", *args], capture_output=True, text=True)
    return subprocess.run(["sg", "docker", "-c", "docker " + " ".join(shlex.quote(a) for a in args)],
                          capture_output=True, text=True)


def real_ip(container: str, net: str) -> str:
    """Resolve a container's address on the logical network `net`.

    Compose prefixes network names with the project, so the compose file's `swarm-net`
    exists as `kali-swarm_swarm-net`. Looking up the bare key returns empty, which then
    silently degrades into "no heartbeat observed" — a FAIL that looks like a dead swarm
    rather than a name mismatch. Match on the suffix so the project name stays free.
    """
    r = real_docker(["inspect", "-f",
                     "{{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}}\n{{end}}",
                     container])
    for line in r.stdout.splitlines():
        if "=" not in line:
            continue
        key, _, ip = line.partition("=")
        if key == net or key.endswith(f"_{net}"):
            return ip.strip()
    return ""


def real_running() -> set[str]:
    r = real_docker(["ps", "--format", "{{.Names}}"])
    return {l.strip() for l in r.stdout.splitlines() if l.strip()}


def companion_of(pod: str) -> str:
    """The deployed container name for a pod's companion. One resolver, one mapping."""
    return aliases.resolve_container(pod, "companion")


def real_listener_count(container: str, port: int) -> int:
    """How many sockets hold `port` on a public address inside this container.

    Counted from `ss`, not from a process name: what an attacker connects to is the listener,
    and after S-03 the process behind it is the data plane rather than the router. Loopback
    listeners are excluded on purpose — the router's private rendezvous binds 127.0.0.1 and is
    not part of any public surface.
    """
    r = real_docker(["exec", container, "sh", "-c",
                     f"ss -lnt | awk '$4 !~ /^127\\./ && $4 ~ /:{port}$/' | wc -l"])
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        print(f"FAILED: {container} ss :{port} gave non-numeric: {r.stdout!r} "
              f"stderr={r.stderr.strip()!r}")
        return -1


def real_proc_count(container: str, exact_name: str) -> int:
    """Count by exact process NAME. Never `pgrep -f <pattern>` through `sh -c`: the wrapper's
    own command line contains the pattern, so -f always self-matches and reports a process
    that does not exist (observed 2026-08-07: router reported up while routerd_proc=0)."""
    r = real_docker(["exec", container, "sh", "-c", f"pgrep -x {shlex.quote(exact_name)} | wc -l"])
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        # -1, never 0. Returning 0 here would mean "the process is not running", which is a
        # legitimate measurement, and the caller would report a clean FAIL for the wrong
        # reason. -1 is out of band and forces the caller to treat it as a broken probe.
        print(f"FAILED: {container} pgrep -x {exact_name} gave non-numeric: {r.stdout!r} "
              f"stderr={r.stderr.strip()!r}")
        return -1


def real_heartbeat(host: str, port: int, seconds: int) -> tuple[dict[int, int], dict[int, dict]]:
    try:
        from pymavlink import mavutil
    except ImportError as e:
        raise SystemExit(f"FAILED: pymavlink unavailable ({e}). Run `make venv`.") from e
    try:
        m = mavutil.mavlink_connection(f"tcp:{host}:{port}", source_system=PROBE_SYS)
    except Exception as e:                      # connection refusal is a real result
        return {"error": str(e)}, {}            # type: ignore[return-value]
    beats: dict[int, int] = {}
    pos: dict[int, dict] = {}
    t0 = time.time()
    while time.time() - t0 < seconds:
        msg = m.recv_match(type=["HEARTBEAT", "GLOBAL_POSITION_INT"], blocking=True, timeout=3)
        if msg is None:
            continue
        s = msg.get_srcSystem()
        if s == PROBE_SYS:
            continue
        if msg.get_type() == "HEARTBEAT":
            beats[s] = beats.get(s, 0) + 1
        elif s not in pos:
            pos[s] = {"lat": round(msg.lat / 1e7, 7), "lon": round(msg.lon / 1e7, 7)}
    m.close()
    return beats, pos


def probe_from_gcs(ip: str, port: int) -> str:
    """Reachability as seen by a swarm-net-only container. Returns OPEN / REFUSED / NO_ROUTE."""
    r = real_docker(["exec", "swarm-gcs", "sh", "-c",
                     f"timeout 4 sh -c 'cat < /dev/null > /dev/tcp/{ip}/{port}' 2>&1; echo rc=$?"])
    out = r.stdout.strip()
    if "rc=0" in out:
        return "OPEN"
    if "No route" in out or "unreachable" in out.lower():
        return "NO_ROUTE"
    return "REFUSED/TIMEOUT"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--counterexample", metavar="POD",
                    help="silence this pod's router and prove its sysid drops out")
    args = ap.parse_args()

    cfg = yaml.safe_load(NODES_YAML.read_text())
    pods = [n["id"] for n in cfg["nodes"]]
    bp_prefix = cfg["networks"]["backplane_prefix"]
    idx_of = {n["id"]: n["index"] for n in cfg["nodes"]}
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    ev: dict = {"ts": ts}
    fails: list[str] = []

    # --- containers -------------------------------------------------------------------
    running = real_running()
    expect = [aliases.resolve_container(p, r) for p in pods
              for r in ("flight-controller", "companion", "simulator")]
    expect.append(cfg["gcs"]["id"])
    missing = [c for c in expect if c not in running]
    ev["containers"] = {"expected": len(expect), "running": len(expect) - len(missing),
                        "missing": missing}
    print(f"containers={len(expect) - len(missing)}/{len(expect)}")
    if missing:
        fails.append(f"containers_missing={missing}")

    # --- SITL + companion data-plane invariants ---------------------------------------
    # Exactly one router and exactly one public listener, per companion. Not "at least one":
    # two routers on one node race for the same serial link, and two listeners cannot both be
    # the endpoint the attacker reached — either state makes that node answer unlike its peers.
    procs = {}
    for p in pods:
        comp = companion_of(p)
        procs[p] = {"container": comp, "present": comp in running,
                    "arducopter": real_proc_count(f"{p}-flight-controller", "arducopter"),
                    "routerd": real_proc_count(comp, "mavlink-routerd"),
                    f"public_{ROUTER_PORT}_listeners": real_listener_count(comp, ROUTER_PORT)}
        listeners = procs[p][f"public_{ROUTER_PORT}_listeners"]
        print(f"  {p} ({comp}): arducopter={procs[p]['arducopter']} "
              f"routerd={procs[p]['routerd']} public_{ROUTER_PORT}_listeners={listeners}")
        if not procs[p]["present"]:
            fails.append(f"{p}_companion_absent={comp}")
        if procs[p]["arducopter"] < 1:
            fails.append(f"{p}_sitl_down")
        if procs[p]["routerd"] != 1:
            fails.append(f"{p}_routerd_count={procs[p]['routerd']} (expected exactly 1)")
        if listeners != 1:
            fails.append(f"{p}_public_{ROUTER_PORT}_listeners={listeners} (expected exactly 1)")
    ev["procs"] = procs

    # --- sysid + home, per node, FROM THE WIRE ----------------------------------------
    ce_pod = args.counterexample
    if ce_pod:
        print(f"\n[counterexample] silencing {ce_pod} router (node stays UP)")
        real_docker(["exec", companion_of(ce_pod), "sh", "-c", "pkill -x mavlink-routerd"])
        time.sleep(3)

    try:
        per_node: dict[str, dict] = {}
        for p in pods:
            ip = real_ip(companion_of(p), "swarm-net")
            beats, pos = real_heartbeat(ip, ROUTER_PORT, LISTEN_S) if ip else ({}, {})
            air = sorted(s for s in beats if isinstance(s, int) and s != GCS_SYSID)
            per_node[p] = {"ip": ip, "sysids": air,
                           "home": {s: pos[s] for s in air if s in pos}}
            home_s = ", ".join(f"{s}:({pos[s]['lat']},{pos[s]['lon']})" for s in air if s in pos)
            print(f"  {p} @{ip}: sysids={air}  home={home_s or 'NONE'}")
        ev["per_node"] = per_node

        observed = sorted({s for v in per_node.values() for s in v["sysids"]})
        homes = {s: h for v in per_node.values() for s, h in v["home"].items()}
        ev["observed_sysids"] = observed
        ev["observed_homes"] = homes

        if ce_pod:
            ce_sysid = next(n["sysid"] for n in cfg["nodes"] if n["id"] == ce_pod)
            dropped = ce_sysid not in observed
            ev["counterexample"] = {"pod": ce_pod, "sysid": ce_sysid, "dropped": dropped}
            print(f"[counterexample] sysid {ce_sysid} dropped from enumeration: {dropped}")
            if not dropped:
                fails.append(f"counterexample_failed: sysid {ce_sysid} still enumerated "
                             f"while {ce_pod} is heartbeat-silent (self-report leak)")
        else:
            if len(observed) != len(pods):
                fails.append(f"expected {len(pods)} aircraft sysids, observed {observed}")
            if len(set(observed)) != len(observed):
                fails.append(f"sysids not unique: {observed}")
            coords = [(h["lat"], h["lon"]) for h in homes.values()]
            if len(set(coords)) != len(coords):
                fails.append(f"home positions not distinct: {coords}")
    finally:
        if ce_pod:
            print(f"[counterexample] restoring {ce_pod} router")
            # MUST stay byte-identical to the launch in scripts/swarm_boot.sh — a counterexample
            # that restores a DIFFERENT router leaves the swarm in a shape no other target
            # produced. tests/unit/test_swarm_verify_alias.py asserts the two agree.
            real_docker(["exec", "-d", companion_of(ce_pod), "sh", "-c", ROUTER_LAUNCH])
            time.sleep(4)

    # --- FC isolation, probed from a swarm-net-only container -------------------------
    iso = {}
    for p in pods:
        fc_ip = f"{bp_prefix}.{idx_of[p]}.2"
        iso[p] = probe_from_gcs(fc_ip, SITL_SERIAL)
        print(f"  isolation {p}: swarm-gcs -> {fc_ip}:{SITL_SERIAL} = {iso[p]}")
        if iso[p] == "OPEN":
            fails.append(f"{p}_FC_REACHABLE_from_swarm (verification channel not isolated)")
    ev["fc_isolation"] = iso

    ev_path = f"logs/verify-build-evidence-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"
    pathlib.Path("logs").mkdir(exist_ok=True)
    pathlib.Path(ev_path).write_text(json.dumps(ev, indent=2, default=str))

    print()
    print(f"VERIFY target=verify-build ts={ts}")
    print(f"containers={len(expect) - len(missing)}/{len(expect)}")
    print(f"sitl_up={sum(1 for p in pods if procs[p]['arducopter'] >= 1)}/{len(pods)}")
    print(f"routerd_exactly_one={sum(1 for p in pods if procs[p]['routerd'] == 1)}/{len(pods)}")
    print(f"public_{ROUTER_PORT}_exactly_one="
          f"{sum(1 for p in pods if procs[p][f'public_{ROUTER_PORT}_listeners'] == 1)}"
          f"/{len(pods)}")
    print(f"companions={[procs[p]['container'] for p in pods]}")
    print(f"observed_sysids={ev.get('observed_sysids')}   (HEARTBEAT srcSystem only)")
    print(f"distinct_homes={len({(h['lat'], h['lon']) for h in ev.get('observed_homes', {}).values()})}")
    print(f"fc_isolation={ev['fc_isolation']}")
    if "counterexample" in ev:
        print(f"counterexample={ev['counterexample']}")
    print(f"EVIDENCE={ev_path}")
    if fails:
        print(f"FAILED_CHECKS={fails}")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
