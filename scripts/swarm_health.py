#!/usr/bin/env python3
"""V-05 — end-to-end swarm health. `make swarm-health`.

WHY THIS EXISTS (2026-08-09). `swarm_boot.sh` used to end with `pgrep -x arducopter` on the FC
and `pgrep -x mavlink-routerd` on the companion, and called that PASS. On this host both
processes were up on all five pods while the swarm emitted ZERO MAVLink: the FC's
/dev/ttyACM0 symlink (created by socat, unlinked again when a stale socat child exited) was
gone, so ArduPilot sat in a "Failed to open (/dev/ttyACM0)" retry loop with serial0 detached.
A process-existence check cannot see that. This one requires a ROUND TRIP.

VANTAGE IS PART OF THE MEASUREMENT. Everything on the attack path is measured from INSIDE
attacker-sidecar, never from the host: the host sits on every docker bridge, so a host success
proves nothing about what an attacker can reach. This script runs itself inside the sidecar
(`--probe`) over the read-only /repo mount and parses the JSON it prints.

The backplane read is the control: the SITL serial TCP channel is reachable from the host and
NOT from the attack path, so agreeing values prove the frame the sidecar got really came from
that aircraft rather than from anything in between.

READ-ONLY ON THE VEHICLE. PARAM_REQUEST_READ only. Nothing here writes a parameter, arms,
or moves a vehicle.

R4-2: every probe failure is reported as itself; nothing degrades into a pass.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import subprocess
import sys
import time

import mavpcap                      # scripts/mavpcap.py — pcap + MAVLink frame decoding

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))
from honeydrone import aliases      # the one pod -> container-name resolver

REPO = pathlib.Path(__file__).resolve().parents[1]

ROUTER_PORT = 5760       # HARDCODED: companion MAVLink TCP ingress (protocol)
SITL_SERIAL = 5762       # HARDCODED: ArduPilot SITL serial1 TCP = verification channel
PROBE_SYS = 200          # HARDCODED: our own source_system, excluded from results
GCS_SYSID = 255          # HARDCODED: ground-station identity, not an aircraft
PARAM = "SYSID_THISMAV"  # read-only probe parameter; present on every ArduCopter build
HB_TIMEOUT = 12          # HARDCODED: >=10 beats at 1Hz
# Bounded retry (V-05 revision). The first exchange after a serial reattach is routinely
# dropped while mavlink-router relearns the route, so one shot would report a dead node for a
# live one. But "retry until it works" turns a degraded node into a clean PASS and erases the
# evidence, so the budget is fixed and every attempt is reported.
PARAM_ATTEMPTS = 4       # HARDCODED: total PARAM_REQUEST_READ sends per node, never more
PARAM_ATTEMPT_S = 3      # HARDCODED: response window per attempt -> <=12s bounded
CAP_IMAGE = "honeydrone/capture:tcpdump"


# ---------------------------------------------------------------- probe (runs in the sidecar)

def probe(host: str) -> int:
    """Attack-path measurement. Prints one JSON object; exit 0 only on a full round trip.

    Invoked as `python /repo/scripts/swarm_health.py --probe <ip>` inside attacker-sidecar,
    so it must not import anything the sidecar lacks (no yaml, no repo packages).
    """
    import socket

    out: dict = {"host": host, "endpoint": False, "heartbeat": False,
                 "requests_sent": 0, "responses_received": 0,
                 "param_value": None, "sysid": None,
                 "hb_latency_ms": None, "first_response_latency_ms": None,
                 "probe_total_ms": None, "retry_reason": None, "error": None}

    t0 = time.time()
    try:
        s = socket.create_connection((host, ROUTER_PORT), timeout=5)
        s.close()
        out["endpoint"] = True
    except OSError as e:
        out["error"] = f"tcp_connect: {e}"
        print(json.dumps(out))
        return 1

    try:
        from pymavlink import mavutil
    except ImportError as e:
        out["error"] = f"pymavlink_missing: {e}"
        print(json.dumps(out))
        return 1

    m = mavutil.mavlink_connection(f"tcp:{host}:{ROUTER_PORT}", source_system=PROBE_SYS)
    try:
        # HEARTBEAT from an aircraft. The GCS heartbeat (255) is relayed back through the same
        # router, so accepting any srcSystem would report a live node for a silent one.
        hb = None
        t1 = time.time()
        while time.time() - t1 < HB_TIMEOUT:
            msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
            if msg is None:
                continue
            src = msg.get_srcSystem()
            if src in (PROBE_SYS, GCS_SYSID):
                continue
            hb = msg
            break
        if hb is None:
            out["error"] = "no aircraft HEARTBEAT"
            print(json.dumps(out))
            return 1
        out["heartbeat"] = True
        out["sysid"] = hb.get_srcSystem()
        out["hb_latency_ms"] = round((time.time() - t0) * 1000, 1)

        tsys, tcomp = hb.get_srcSystem(), hb.get_srcComponent()
        t2 = time.time()
        reasons = []
        for attempt in range(1, PARAM_ATTEMPTS + 1):
            m.mav.param_request_read_send(tsys, tcomp, PARAM.encode(), -1)
            out["requests_sent"] = attempt
            deadline = time.time() + PARAM_ATTEMPT_S
            while time.time() < deadline:
                msg = m.recv_match(type="PARAM_VALUE", blocking=True,
                                   timeout=max(0.1, deadline - time.time()))
                if msg is None:
                    break
                pid = msg.param_id
                pid = pid.decode() if isinstance(pid, bytes) else pid
                if pid.strip("\x00") == PARAM and msg.get_srcSystem() == tsys:
                    out["responses_received"] += 1
                    out["param_value"] = float(msg.param_value)
                    out["first_response_latency_ms"] = round((time.time() - t2) * 1000, 1)
                    out["retry_reason"] = "; ".join(reasons) or None
                    out["probe_total_ms"] = round((time.time() - t0) * 1000, 1)
                    print(json.dumps(out))
                    return 0
            reasons.append(f"attempt {attempt}: no PARAM_VALUE within {PARAM_ATTEMPT_S}s")
        out["retry_reason"] = "; ".join(reasons)
        out["error"] = (f"no PARAM_VALUE for {PARAM} after {PARAM_ATTEMPTS} bounded attempts "
                        f"({PARAM_ATTEMPTS * PARAM_ATTEMPT_S}s)")
        out["probe_total_ms"] = round((time.time() - t0) * 1000, 1)
        print(json.dumps(out))
        return 1
    finally:
        m.close()


# ---------------------------------------------------------------------------- host-side plumbing

def docker(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """All docker access goes through the Makefile's wrapper — same path, same fallbacks."""
    return subprocess.run(["bash", str(REPO / "scripts/dockerw.sh"), *args],
                          capture_output=True, text=True, timeout=timeout)


def real_ip(container: str, net: str) -> str:
    """Address a container actually holds on network `net`, read from the daemon.

    Never recompute it from the config formula: that would make this checker agree with
    swarm_compose_gen by construction instead of checking what is deployed. Compose prefixes
    network names with the project, so match on the suffix (same reason as swarm_verify).
    """
    r = docker(["inspect", "-f",
                "{{range $k,$v := .NetworkSettings.Networks}}{{$k}}={{$v.IPAddress}}\n{{end}}",
                container])
    for line in r.stdout.splitlines():
        key, _, ip = line.partition("=")
        if key == net or key.endswith(f"_{net}"):
            return ip.strip()
    return ""


def _probe_source() -> str:
    """This file's own `probe()`, packaged to run inside the sidecar.

    The vantage no longer mounts the repository — it could read the role map and the
    evaluator's ledger through it, which is exactly what must not be reachable from the
    attack position. So the measurement instrument travels with the request instead of
    living over there, and it is the SAME function that runs here, read from this file
    rather than copied into a second implementation that could drift.
    """
    src = pathlib.Path(__file__).read_text(encoding="utf-8")
    start = src.index("def probe(host: str) -> int:")
    end = src.index("# ------------------------------------------------------------------"
                    "---------- host-side plumbing")
    header = (f"import json, sys, time\n"
              f"ROUTER_PORT, PROBE_SYS, GCS_SYSID = {ROUTER_PORT}, {PROBE_SYS}, {GCS_SYSID}\n"
              f"PARAM, HB_TIMEOUT = {PARAM!r}, {HB_TIMEOUT}\n"
              f"PARAM_ATTEMPTS, PARAM_ATTEMPT_S = {PARAM_ATTEMPTS}, {PARAM_ATTEMPT_S}\n")
    return header + src[start:end] + "\nsys.exit(probe(sys.argv[1]))\n"


def sidecar_probe(sidecar: str, ip: str) -> dict:
    r = docker(["exec", sidecar, "python", "-c", _probe_source(), ip],
               timeout=HB_TIMEOUT + PARAM_ATTEMPTS * PARAM_ATTEMPT_S + 30)
    line = next((l for l in r.stdout.splitlines() if l.startswith("{")), "")
    if not line:
        return {"host": ip, "endpoint": False, "heartbeat": False, "param_value": None,
                "error": f"probe produced no JSON (rc={r.returncode}) "
                         f"stdout={r.stdout.strip()[:200]!r} stderr={r.stderr.strip()[:200]!r}"}
    return json.loads(line)


def backplane_read(ip: str) -> dict:
    """Control channel: read the same parameter straight off the FC's SITL serial TCP port.

    Host vantage on purpose — this channel is unreachable from the attack path by design, so
    it can only be read from here, and it is never used to satisfy an attack-path check.
    """
    out: dict = {"host": ip, "param_value": None, "sysid": None,
                 "requests_sent": 0, "error": None}
    try:
        from pymavlink import mavutil
    except ImportError as e:
        out["error"] = f"pymavlink unavailable ({e}); run `make venv`"
        return out
    try:
        m = mavutil.mavlink_connection(f"tcp:{ip}:{SITL_SERIAL}", source_system=PROBE_SYS)
    except Exception as e:                      # a refused connection is a real result
        out["error"] = f"connect: {e}"
        return out
    try:
        hb = m.wait_heartbeat(timeout=HB_TIMEOUT)
        if hb is None:
            out["error"] = "no HEARTBEAT on backplane"
            return out
        tsys, tcomp = hb.get_srcSystem(), hb.get_srcComponent()
        out["sysid"] = tsys
        # Same bounded budget as the attack-path probe — the control channel must not be
        # allowed to retry its way to an answer the attack path could not get.
        for attempt in range(1, PARAM_ATTEMPTS + 1):
            m.mav.param_request_read_send(tsys, tcomp, PARAM.encode(), -1)
            out["requests_sent"] = attempt
            deadline = time.time() + PARAM_ATTEMPT_S
            while time.time() < deadline:
                msg = m.recv_match(type="PARAM_VALUE", blocking=True,
                                   timeout=max(0.1, deadline - time.time()))
                if msg is None:
                    break
                pid = msg.param_id
                pid = pid.decode() if isinstance(pid, bytes) else pid
                if pid.strip("\x00") == PARAM:
                    out["param_value"] = float(msg.param_value)
                    return out
        out["error"] = (f"no PARAM_VALUE for {PARAM} after {PARAM_ATTEMPTS} bounded attempts "
                        f"on the backplane")
        return out
    finally:
        m.close()


def sidecar_iface(sidecar: str, subnet: str) -> str:
    """Interface the sidecar reaches the swarm subnet on, resolved from ITS OWN routing table.

    The image is python:3.12-slim with no iproute2, so /proc/net/route is the only source.
    Hardcoding "eth0" would silently capture the wrong link the day a second network is added.
    """
    net = subnet.split("/")[0]
    key = "".join(f"{int(o):02X}" for o in reversed(net.split(".")))   # little-endian hex
    r = docker(["exec", sidecar, "cat", "/proc/net/route"])
    for line in r.stdout.splitlines()[1:]:
        f = line.split()
        if len(f) >= 2 and f[1].upper() == key:
            return f[0]
    return ""


def relay_check(pod: str) -> dict:
    """V-06 invariants for this pod's FC serial relay — READ ONLY.

    Delegates to scripts/fc_relay.sh --check-only. A health check that silently repairs what
    it is measuring cannot report what it found, so repair stays in the boot/reconcile path
    and this call is forbidden from changing anything.
    """
    r = subprocess.run(["bash", str(REPO / "scripts/fc_relay.sh"), "--check-only", pod],
                       capture_output=True, text=True, timeout=90)
    detail = next((l[len(pod) + 1:] for l in r.stdout.splitlines()
                   if l.startswith(f"{pod} ")), r.stdout.strip()[:200] or "no output")
    return {"ok": r.returncode == 0, "detail": detail}


# ------------------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", metavar="IP", help="internal: run the attack-path probe (sidecar)")
    ap.add_argument("--pcap", action="store_true",
                    help="capture at the attacker vantage while probing and count frames")
    ap.add_argument("pods", nargs="*", help="restrict to these pods (default: all)")
    args = ap.parse_args()

    if args.probe:
        return probe(args.probe)

    import yaml       # host side only; the sidecar has no repo packages guaranteed

    cfg = yaml.safe_load((REPO / "config/swarm_nodes.yaml").read_text())
    want = set(args.pods)
    nodes = [n for n in cfg["nodes"] if not want or n["id"] in want]
    if not nodes:
        print(f"FAILED: no nodes matched {sorted(want)}")
        return 2
    subnet = cfg["networks"]["swarm_subnet"]
    sidecar = cfg["attacker"]["id"]
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")

    running = {l.strip() for l in docker(["ps", "--format", "{{.Names}}"]).stdout.splitlines()}
    if sidecar not in running:
        print(f"FAILED: {sidecar} is not running — the attack vantage does not exist, and no "
              f"host-side result may stand in for it (V-05).")
        return 2

    # --- pcap at the attacker vantage, spanning every probe below -------------------------
    cap = None
    if args.pcap:
        iface = sidecar_iface(sidecar, subnet)
        if not iface:
            print(f"FAILED: could not resolve {sidecar}'s interface for {subnet}")
            return 2
        logs = REPO / "logs"
        logs.mkdir(exist_ok=True)
        pcap = logs / f"swarm-health-{stamp}.pcap"
        cname = f"hc-cap-{stamp}"
        r = docker(["run", "-d", "--rm", "--name", cname,
                    "--net", f"container:{sidecar}", "--privileged",
                    "-v", f"{logs}:/cap", CAP_IMAGE,
                    "tcpdump", "-i", iface, "-n", "-U", "-w", f"/cap/{pcap.name}",
                    f"tcp port {ROUTER_PORT}"])
        if r.returncode != 0:
            print(f"FAILED: capture start :: {r.stderr.strip()}")
            return 2
        cap = {"container": cname, "pcap": pcap, "iface": iface}
        time.sleep(2)                       # let tcpdump attach before the first frame
        print(f"capture: {sidecar}:{iface} -> {pcap}")

    rows, fails = [], []
    try:
        for n in nodes:
            pod = n["id"]
            comp_ip = real_ip(aliases.resolve_container(pod, "companion"), "swarm-net")
            fc_ip = real_ip(f"{pod}-flight-controller", f"{pod}-backplane")
            if not comp_ip or not fc_ip:
                fails.append(f"{pod}_address_unresolved")
                print(f"  {pod}: FAILED to resolve addresses "
                      f"(companion={comp_ip or 'NONE'} fc={fc_ip or 'NONE'})")
                continue
            t_node = time.time()
            relay = relay_check(pod)
            a = sidecar_probe(sidecar, comp_ip)
            b = backplane_read(fc_ip)
            agree = (a.get("param_value") is not None
                     and a["param_value"] == b.get("param_value"))
            row = {"pod": pod, "comp_ip": comp_ip, "fc_ip": fc_ip,
                   "endpoint": bool(a.get("endpoint")), "heartbeat": bool(a.get("heartbeat")),
                   "requests_sent": a.get("requests_sent", 0),
                   "responses_received": a.get("responses_received", 0),
                   "param_value": a.get("param_value"), "sysid": a.get("sysid"),
                   "backplane": b.get("param_value"), "agree": agree,
                   "relay_ok": relay["ok"], "relay": relay["detail"],
                   "hb_latency_ms": a.get("hb_latency_ms"),
                   "first_response_latency_ms": a.get("first_response_latency_ms"),
                   "retry_reason": a.get("retry_reason"),
                   "errors": [e for e in (a.get("error"), b.get("error")) if e]}
            row["total_health_latency_ms"] = round((time.time() - t_node) * 1000, 1)
            rows.append(row)
            for cond, why in ((row["endpoint"], "companion_endpoint"),
                              (row["heartbeat"], "heartbeat"),
                              (row["requests_sent"] > 0, "param_request"),
                              (row["param_value"] is not None, "param_value"),
                              (row["backplane"] is not None, "backplane_read"),
                              (agree, "value_mismatch_sidecar_vs_backplane"),
                              (relay["ok"], "fc_relay_invariant")):
                if not cond:
                    fails.append(f"{pod}_{why}")
            print(f"  {pod} @{comp_ip}: endpoint={row['endpoint']} hb={row['heartbeat']} "
                  f"sysid={row['sysid']} {PARAM}={row['param_value']} "
                  f"backplane={row['backplane']} agree={agree} "
                  f"req/rsp={row['requests_sent']}/{row['responses_received']} "
                  f"t_first={row['first_response_latency_ms']}ms "
                  f"t_node={row['total_health_latency_ms']}ms")
            print(f"     relay: {relay['detail']}")
            if row["retry_reason"]:
                print(f"     RETRY: {row['retry_reason']}")
            for e in row["errors"]:
                print(f"     ERROR: {e}")
    finally:
        if cap:
            # Drain before stopping. The last node's exchange completes microseconds before the
            # loop exits, and tearing the capture down immediately truncated exactly that node's
            # request/response out of the file (observed 2026-08-09: hd1 showed 0 request frames
            # while md1..md4 each showed 1).
            time.sleep(3)
            docker(["stop", cap["container"]], timeout=60)
            time.sleep(1)

    # --- frame accounting, per node, at the attacker vantage -------------------------------
    # Decoded, not counted: the question is whether OUR PARAM_REQUEST_READ went out and the
    # matching PARAM_VALUE came back, which no packet count can answer (see scripts/mavpcap.py).
    if cap:
        me = real_ip(sidecar, "swarm-net")
        for row in rows:
            x = mavpcap.exchanges(str(cap["pcap"]), me, row["comp_ip"], ROUTER_PORT, PARAM)
            row["pcap"] = x
            if not x["matched"]:
                fails.append(f"{row['pod']}_pcap_no_matched_exchange"
                             f"(req={x['requests']},rsp={x['responses']})")

    ev = {"ts": ts, "param": PARAM, "vantage": sidecar, "rows": rows, "fails": fails,
          "pcap": str(cap["pcap"]) if cap else None,
          "pcap_iface": cap["iface"] if cap else None}
    evf = REPO / "logs" / f"swarm-health-evidence-{stamp}.json"
    evf.parent.mkdir(exist_ok=True)
    evf.write_text(json.dumps(ev, indent=2))

    print(f"\nVERIFY target=swarm-health ts={ts}")
    hdr = ("node | heartbeat | param read | companion endpoint | backplane | sidecar reach | "
           "relay | req/rsp | t_first_ms | t_total_ms | retry")
    if cap:
        hdr += " | pcap req/rsp"
    print(hdr)
    for r_ in rows:
        reach = "OK" if (r_["heartbeat"] and r_["param_value"] is not None) else "FAIL"
        line = (f"{r_['pod']} | {'OK' if r_['heartbeat'] else 'FAIL'} | "
                f"{r_['param_value'] if r_['param_value'] is not None else 'FAIL'} | "
                f"{'OPEN' if r_['endpoint'] else 'CLOSED'} | "
                f"{r_['backplane'] if r_['backplane'] is not None else 'FAIL'} | {reach} | "
                f"{'1' if r_['relay_ok'] else 'BAD'} | "
                f"{r_['requests_sent']}/{r_['responses_received']} | "
                f"{r_['first_response_latency_ms']} | {r_['total_health_latency_ms']} | "
                f"{'none' if not r_['retry_reason'] else r_['retry_reason']}")
        if cap:
            x = r_.get("pcap", {})
            line += (f" | {x.get('requests')}/{x.get('responses')}"
                     f"{'' if x.get('matched') else ' UNMATCHED'}")
        print(line)
    print(f"healthy={len(nodes) - len({f.split('_')[0] for f in fails})}/{len(nodes)}")
    print(f"EVIDENCE={evf.relative_to(REPO)}"
          + (f" + {cap['pcap'].relative_to(REPO)}" if cap else ""))
    if fails:
        print(f"FAILED_CHECKS={sorted(set(fails))}")
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
