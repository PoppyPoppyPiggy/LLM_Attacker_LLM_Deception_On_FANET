#!/usr/bin/env python3
"""S1 §2-2 B1 — upstream single-drone baseline verification. `make upstream-verify`.

Proves the UPSTREAM DVD baseline actually runs on Kali before we extend it to a swarm
(S1 §0-1: never skip the baseline). Every identity here comes from a LIVE observation:

  * sysid  -> ONLY from received HEARTBEAT srcSystem. No parm file, no compose, no
              topology.yaml, no platform_map. (S1 §4-2 anti-self-report.)
  * home   -> ONLY from GLOBAL_POSITION_INT. Not from the --home launch argument.
  * SITL   -> ONLY from a real `arducopter` process in the FC container.

Container IPs come from `docker inspect` because that is an infrastructure fact, not an
identity claim.

Why the attacker vantage is companion:5760 and not the FC: upstream wires SITL serial0 to
a pty (`--serial0=uart:/dev/ttyACM0`) bridged over a UNIX socket on a shared volume, so the
FC<->companion MAVLink never touches a network interface. mavlink-routerd on the companion
is the only network ingress. The FC's own TCP ports (5762/5763, SITL serial1/2) are the
out-of-band verification channel and must NOT be the attack vantage.

R4-2: every probe failure is surfaced as FAILED/absent; nothing is defaulted to a pass.
"""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import shlex
import subprocess
import sys
import time

# HARDCODED: upstream docker-compose-lite.yaml container names (upstream fact, not ours).
FC = "flight-controller-lite"
COMPANION = "companion-computer-lite"
GCS = "ground-control-station-lite"
SIM = "simulator-lite"
EXPECTED = [FC, COMPANION, GCS, SIM]

NET = "simulator"          # HARDCODED: upstream compose network name
MGMT_PORT = 8000           # HARDCODED: simulator mgmt console (upstream)
ROUTER_PORT = 5760         # HARDCODED: mavlink-router TCP server = attacker vantage (protocol)
SITL_SERIAL_PORTS = (5762, 5763)  # HARDCODED: ArduPilot SITL serial1/2 TCP = verification channel
PROBE_SYS = 200            # HARDCODED: our probe's own source_system, excluded from results
LISTEN_S = 20              # HARDCODED: heartbeat observation window (>= 20 beats at 1Hz)


def _docker_prefix() -> list[str]:
    """Return the argv prefix that can talk to the docker daemon, or raise.

    A fresh `usermod -aG docker` does not apply to an already-running login session, so we
    fall back to `sg docker -c` rather than silently reporting the stack as absent.
    """
    if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
        return ["docker"]
    if subprocess.run(["sg", "docker", "-c", "docker info"], capture_output=True).returncode == 0:
        return ["sg", "docker", "-c"]
    raise SystemExit(
        "FAILED: no docker access. Run `sudo usermod -aG docker $USER`, then start a NEW session."
    )


PREFIX = _docker_prefix()


def real_docker(args: list[str]) -> subprocess.CompletedProcess:
    """Run a docker command through whichever access path works. Never swallows failure.

    `sg docker -c` takes ONE command string, so argv has to be re-serialised. Every argument
    must go through shlex.quote: a naive "quote only if it contains a space" rule silently
    corrupts `--format '{{.Names}}\\t{{.Status}}'` — the shell eats the backslash, the tab
    never arrives, and the parse below returns "no containers running" for a healthy stack.
    """
    if PREFIX == ["docker"]:
        return subprocess.run(["docker", *args], capture_output=True, text=True)
    cmd = "docker " + " ".join(shlex.quote(a) for a in args)
    return subprocess.run(["sg", "docker", "-c", cmd], capture_output=True, text=True)


def real_running() -> dict[str, str]:
    r = real_docker(["ps", "--format", "{{.Names}}\t{{.Status}}"])
    out = {}
    for line in r.stdout.strip().splitlines():
        if "\t" in line:
            n, s = line.split("\t", 1)
            out[n] = s
    return out


def real_ip(container: str) -> str:
    """Resolve the container's address on network NET, tolerant of a compose project prefix.

    Upstream's compose pins `name: simulator`, so the bare key matches today. But a fixed-key
    lookup returns EMPTY the moment a project prefix appears (compose names networks
    `<project>_<net>`), and that empty string flows onward as "unreachable / no heartbeat" —
    a name mismatch that reads as a dead stack. Matching the suffix removes that failure mode.
    """
    r = real_docker(["inspect", "-f",
                     "{{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}}\n{{end}}",
                     container])
    for line in r.stdout.splitlines():
        key, _, ip = line.partition("=")
        if key == NET or key.endswith(f"_{NET}"):
            return ip.strip()
    return ""


def real_proc(container: str, pattern: str) -> list[str]:
    r = real_docker(["exec", container, "sh", "-c",
                     f"ps -eo args | grep -E '{pattern}' | grep -v grep"])
    return [l for l in r.stdout.strip().splitlines() if l.strip()]


def real_listening(container: str) -> set[int]:
    r = real_docker(["exec", container, "sh", "-c",
                     "netstat -tln 2>/dev/null || ss -tln"])
    ports = set()
    for line in r.stdout.splitlines():
        for tok in line.split():
            if ":" in tok:
                tail = tok.rsplit(":", 1)[-1]
                if tail.isdigit():
                    ports.add(int(tail))
    return ports


def real_heartbeat(host: str, port: int, seconds: int) -> tuple[dict, dict]:
    """Observe HEARTBEAT/GLOBAL_POSITION_INT from the attacker vantage. Identities are
    taken ONLY from the wire. Returns ({sysid: beats}, {sysid: position})."""
    try:
        from pymavlink import mavutil
    except ImportError as e:  # must run under .venv/bin/python — never fake the observation
        raise SystemExit(f"FAILED: pymavlink unavailable ({e}). Run `make venv`.") from e

    m = mavutil.mavlink_connection(f"tcp:{host}:{port}", source_system=PROBE_SYS)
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
            pos[s] = {"lat": msg.lat / 1e7, "lon": msg.lon / 1e7,
                      "alt_m": msg.alt / 1000.0, "rel_alt_m": msg.relative_alt / 1000.0}
    m.close()
    return beats, pos


def main() -> int:
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    os.makedirs("logs", exist_ok=True)
    ev_path = f"logs/upstream-verify-evidence-{datetime.datetime.now():%Y%m%dT%H%M%S}.json"
    ev: dict = {"ts": ts}
    fails: list[str] = []

    running = real_running()
    ev["containers"] = {n: running.get(n, "ABSENT") for n in EXPECTED}
    missing = [n for n in EXPECTED if n not in running]
    print(f"containers_expected={len(EXPECTED)} running={len(EXPECTED) - len(missing)}")
    for n in EXPECTED:
        print(f"  {n:32} {running.get(n, 'ABSENT')}")
    if missing:
        fails.append(f"containers_missing={missing}")

    fc_ip, comp_ip = real_ip(FC), real_ip(COMPANION)
    ev["ip"] = {FC: fc_ip, COMPANION: comp_ip}
    print(f"ip_fc={fc_ip} ip_companion={comp_ip}")
    if not comp_ip:
        fails.append("companion_ip_unresolved")

    sitl = real_proc(FC, "arducopter|sim_vehicle") if FC in running else []
    ev["sitl_procs"] = sitl
    binary = [p for p in sitl if "/bin/arducopter" in p]
    print(f"sitl_processes={len(sitl)} arducopter_binary={'yes' if binary else 'NO'}")
    if binary:
        print(f"  {binary[0][:150]}")
    else:
        fails.append("arducopter_not_running (trigger Stage 1: make upstream-stage1)")

    fc_ports = real_listening(FC) if FC in running else set()
    verify_ch = sorted(p for p in SITL_SERIAL_PORTS if p in fc_ports)
    ev["fc_listening"] = sorted(fc_ports)
    ev["verification_channel_ports"] = verify_ch
    print(f"fc_listening={sorted(fc_ports)}  verification_channel={verify_ch}")
    if not verify_ch:
        fails.append("no_out_of_band_verification_channel (SITL serial1/2 TCP absent)")

    router = real_proc(COMPANION, "mavlink-routerd") if COMPANION in running else []
    ev["router"] = router
    print(f"mavlink_routerd={'yes' if router else 'NO'}")
    if router:
        print(f"  {router[0][:170]}")
    else:
        fails.append("mavlink_routerd_not_running (trigger Stage 1)")

    beats, pos = ({}, {})
    if comp_ip and router:
        beats, pos = real_heartbeat(comp_ip, ROUTER_PORT, LISTEN_S)
    ev["heartbeat_srcSystem"] = beats
    ev["global_position_int"] = pos
    aircraft = sorted(s for s in beats if s != 255)   # 255 = GCS identity, not an aircraft
    print(f"heartbeat_srcSystem={beats}  aircraft_sysids={aircraft}")
    for s, p in sorted(pos.items()):
        print(f"  sysid={s} home lat={p['lat']:.7f} lon={p['lon']:.7f} "
              f"alt={p['alt_m']:.1f}m rel_alt={p['rel_alt_m']:.1f}m")
    if not aircraft:
        fails.append("no_aircraft_heartbeat_observed")

    pathlib.Path(ev_path).write_text(json.dumps(ev, indent=2))

    print()
    print(f"VERIFY target=upstream-verify ts={ts}")
    print(f"containers_running={len(EXPECTED) - len(missing)}/{len(EXPECTED)}")
    print(f"arducopter={'RUNNING' if binary else 'ABSENT'}")
    print(f"mavlink_routerd={'RUNNING' if router else 'ABSENT'}")
    print(f"aircraft_sysids={aircraft or 'NONE'}   (from HEARTBEAT srcSystem only)")
    print(f"verification_channel_tcp={verify_ch or 'NONE'}")
    print(f"home_from_GLOBAL_POSITION_INT={ {s: (p['lat'], p['lon']) for s, p in pos.items()} }")
    print(f"EVIDENCE={ev_path}")
    if fails:
        print(f"FAILED_CHECKS={fails}")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
