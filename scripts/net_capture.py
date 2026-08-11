#!/usr/bin/env python3
"""A-03 capture, Kali flat-L2 form. `make capture-start / capture-status / capture-stop`.

WHAT REPLACED WHAT. The WSL2 implementation (archived at
archive/2026-08-09-retired/scripts/net_capture_wsl2.py) placed four taps on a two-hop path
across `seg_attacker` (10.31.240/24) and `seg_internal` (10.31.241/24) and judged V-2 by
finding the same IP id at both endpoint taps with TTL 64 vs 63. Those segments do not exist on
this host: the Kali swarm is one bridge, `swarm-net`, and the attacker sidecar sits on it
directly. `capture-start` therefore resolved zero interfaces and failed.

**The two-hop judgment is not weakened here, it is absent.** With one hop there is no TTL
decrement to observe, so V-2 is not measurable on this host and this file does not claim it.
What it claims is narrower and is stated in ALGORITHMS.md A-03 (Kali 적용): a capture taken at
the attacker's own vantage, in which our request frame and its answering frame are identified
by decoding MAVLink — not by counting packets.

WHY DECODING IS THE POINT. The companion's :5760 emits a continuous heartbeat broadcast, and
any TCP connect() produces SYN/ACK/FIN. A capture that "has frames in it" therefore proves
nothing about reachability. scripts/mavpcap.py parses the pcap and matches
PARAM_REQUEST_READ(param) leaving the vantage against the PARAM_VALUE(param) that comes back
after it.

VANTAGE. The same one `make swarm-health PCAP=1` uses: inside attacker-sidecar's netns, on the
interface it actually reaches the swarm subnet through, resolved from its own routing table.

R4-2: an empty pcap, a dead capture container, or an unmatched exchange is a FAIL. Nothing
here degrades into a pass.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import sys
import time

import yaml

import mavpcap
from swarm_health import CAP_IMAGE, ROUTER_PORT, PARAM, docker, real_ip, sidecar_iface

from _paths import CAPTURE_STATE, PCAP_DIR, REPO

STATE = pathlib.Path(str(CAPTURE_STATE))
PCAPS = pathlib.Path(str(PCAP_DIR))
NODES_YAML = pathlib.Path(str(REPO)) / "config/swarm_nodes.yaml"
ATTACH_WAIT_S = 6        # HARDCODED: bound on "is tcpdump really up and writing?"


def _cfg() -> dict:
    return yaml.safe_load(NODES_YAML.read_text())


def _running(name: str) -> bool:
    r = docker(["inspect", "-f", "{{.State.Running}}", name])
    return r.stdout.strip() == "true"


def _verdict(ok: bool, ts: str, target: str, lines: list[str], evidence: str) -> int:
    print(f"\nVERIFY target={target} ts={ts}")
    for l in lines:
        print(l)
    print(f"EVIDENCE={evidence}")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


def start() -> int:
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    cfg = _cfg()
    sidecar, subnet = cfg["attacker"]["id"], cfg["networks"]["swarm_subnet"]

    # Refuse to stack a second capture on the same vantage: two tcpdumps writing two files
    # would split the evidence and neither would be complete.
    if STATE.exists():
        old = json.loads(STATE.read_text())
        if _running(old.get("container", "")):
            print(f"FAILED: capture {old['container']} is already running "
                  f"(pcap={old.get('pcap')}). Run `make capture-stop` first.")
            return 2

    if not _running(sidecar):
        print(f"FAILED: {sidecar} is not running — there is no attacker vantage to capture at.")
        return 2
    iface = sidecar_iface(sidecar, subnet)
    if not iface:
        print(f"FAILED: could not resolve {sidecar}'s interface for {subnet} "
              f"(read from its own /proc/net/route)")
        return 2

    PCAPS.mkdir(parents=True, exist_ok=True)
    pcap = PCAPS / f"kali_attacker_vantage_{stamp}.pcap"
    cname = f"cap-attacker-{stamp}"
    filt = f"tcp port {ROUTER_PORT}"
    r = docker(["run", "-d", "--name", cname, "--net", f"container:{sidecar}", "--privileged",
                "-v", f"{PCAPS}:/cap", CAP_IMAGE,
                "tcpdump", "-i", iface, "-n", "-U", "-w", f"/cap/{pcap.name}", filt])
    if r.returncode != 0:
        print(f"FAILED: capture start :: {r.stderr.strip()}")
        return 2

    # "Started" is a claim about the docker CLI. Capturing is a claim about tcpdump, and those
    # differ whenever the filter is rejected or the interface is wrong — in which case the
    # container exits within a second and a naive start() would still report success.
    alive = False
    for _ in range(ATTACH_WAIT_S):
        time.sleep(1)
        if _running(cname) and pcap.exists():
            alive = True
            break
    if not alive:
        logs = docker(["logs", cname]).stdout + docker(["logs", cname]).stderr
        docker(["stop", cname], timeout=30)
        print(f"FAILED: tcpdump did not come up in {ATTACH_WAIT_S}s "
              f"(running={_running(cname)} pcap_exists={pcap.exists()})")
        print(f"        container output: {logs.strip()[:300]}")
        return 2

    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"ts": ts, "container": cname, "pcap": str(pcap),
                                 "iface": iface, "vantage": sidecar, "filter": filt}, indent=2))
    return _verdict(True, ts, "capture-start",
                    [f"vantage={sidecar} netns iface={iface} filter='{filt}'",
                     f"container={cname} running=True",
                     f"pcap={pcap}"],
                    str(STATE))


def status() -> int:
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    if not STATE.exists():
        print("FAILED: no capture state (run `make capture-start` first)")
        return 1
    st = json.loads(STATE.read_text())
    pcap = pathlib.Path(st["pcap"])
    running = _running(st["container"])
    size = pcap.stat().st_size if pcap.exists() else 0
    frames = 0
    if size:
        try:
            frames = sum(1 for _ in mavpcap.read_tcp_payloads(str(pcap)))
        except (ValueError, OSError) as e:
            print(f"  pcap unreadable so far: {e}")
    return _verdict(running, ts, "capture-status",
                    [f"container={st['container']} running={running}",
                     f"vantage={st['vantage']}:{st['iface']} filter='{st['filter']}'",
                     f"pcap={pcap} bytes={size} payload_frames={frames}",
                     f"started={st['ts']}"],
                    st["pcap"])


def stop() -> int:
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    if not STATE.exists():
        print("FAILED: no capture state (run `make capture-start` first)")
        return 1
    st = json.loads(STATE.read_text())
    pcap = pathlib.Path(st["pcap"])
    docker(["stop", st["container"]], timeout=60)   # guard blocks rm; the name stays recorded
    time.sleep(1)

    cfg = _cfg()
    me = real_ip(st["vantage"], "swarm-net")
    lines = [f"container={st['container']} stopped (not removed; guard blocks docker rm)",
             f"vantage={st['vantage']}@{me}:{st['iface']}"]
    size = pcap.stat().st_size if pcap.exists() else 0
    if size == 0 or not pcap.exists():
        lines.append(f"pcap={pcap} bytes={size}")
        lines.append("FAILED_CHECK=empty pcap — nothing was captured")
        return _verdict(False, ts, "capture-stop", lines, str(pcap))

    matched, rows = 0, []
    for n in cfg["nodes"]:
        ip = real_ip(f"{n['id']}-companion", "swarm-net")
        x = mavpcap.exchanges(str(pcap), me, ip, ROUTER_PORT, PARAM) if ip else {}
        rows.append((n["id"], ip, x))
        matched += 1 if x.get("matched") else 0
    total_frames = sum(1 for _ in mavpcap.read_tcp_payloads(str(pcap)))

    lines.append(f"pcap={pcap} bytes={size} payload_frames={total_frames}")
    lines.append(f"param={PARAM} (request msgid 20 -> response msgid 22, decoded not counted)")
    lines.append("node | companion | req | rsp | matched | rsp_sysid | rtt_ms")
    for pod, ip, x in rows:
        lines.append(f"{pod} | {ip or 'UNRESOLVED'} | {x.get('requests', 0)} | "
                     f"{x.get('responses', 0)} | {bool(x.get('matched'))} | "
                     f"{x.get('response_sysid')} | {x.get('rtt_ms')}")
    lines.append(f"nodes_with_matched_exchange={matched}/{len(rows)}")
    if matched == 0:
        lines.append("FAILED_CHECK=no request/response pair identified. Handshake frames and "
                     "heartbeat broadcast do not count. Generate traffic between start and "
                     "stop (e.g. `make swarm-health`).")
    return _verdict(matched > 0, ts, "capture-stop", lines, str(pcap))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"start": start, "status": status, "stop": stop}.get(mode)
    if fn is None:
        print("usage: net_capture.py {start|status|stop}")
        sys.exit(2)
    sys.exit(fn())
