#!/usr/bin/env python3
"""A-03 pcap taps (ALGORITHMS.md A-03, APPROVED). make capture-start / capture-stop.

Captures in a target container's netns via `docker run --net=container:<pod> --privileged
honeydrone/capture:tcpdump tcpdump -i <iface> -w ...` (no tool installed on real pods; capture
image is Dockerfile-built, VALIDITY §2-3). Four taps on the 2-hop path:
  A build2-attacker  seg_attacker iface  (source)   <- V-2 endpoint
  B md2-companion    seg_internal iface  (dest)     <- V-2 endpoint
  C md1-companion    eth2 seg_attacker   (router in)
  D md1-companion    eth3 seg_internal   (router out)

V-2 (G1-5, measurability): the SAME MAVLink frame observed at BOTH endpoints (A and B) with the
IP TTL decremented 64->63 across the router. Judged on A/B (endpoints); C/D are path-tracing aids.
Router-internal in/out alone proves 'forwarded', not '2-hop path'.

R4-2: docker failures surfaced. Guard blocks `docker rm` -> capture containers are stopped (not
removed); their names are recorded. HARDCODED constants (ports/subnets) per R4-3.
"""
import sys, subprocess, json, datetime, re, time, yaml

from _paths import TOPOLOGY_YAML, PCAP_DIR as _PCAP_DIR, CAPTURE_STATE as _CAPTURE_STATE
TOPO = yaml.safe_load(open(TOPOLOGY_YAML))
ATTACKER = TOPO["attacker"]["name"]
IMG = "honeydrone/capture:tcpdump"
PCAP_DIR = str(_PCAP_DIR)     # VALID pcap home — irreplaceable captures live here
STATE = str(_CAPTURE_STATE)
MAV_PORT = 5760                                          # HARDCODED: MAVLink port
SEG_A_SUB, SEG_I_SUB = "10.31.240.", "10.31.241."       # HARDCODED: segment prefixes
# tap -> (target container, segment-subnet-prefix to pick the iface, explicit iface or None)
TAPS = {
    "A_src_attacker":  (ATTACKER,        SEG_A_SUB, None),
    "B_dst_md2":       ("md2-companion", SEG_I_SUB, None),
    "C_router_in":     ("md1-companion", None, "eth2"),
    "D_router_out":    ("md1-companion", None, "eth3"),
}


def _sh(a):
    return subprocess.run(a, capture_output=True, text=True)


def _iface_for(container, prefix):
    r = _sh(["docker", "exec", container, "sh", "-c", "ip -o -4 addr show"])
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[3].startswith(prefix):
            return parts[1]
    return None


def start():
    __import__("os").makedirs(PCAP_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    state, fails, acted = {"ts": ts, "taps": {}}, [], []
    for tap, (target, prefix, iface) in TAPS.items():
        ifc = iface or _iface_for(target, prefix)
        if not ifc:
            fails.append(f"FAILED: no iface for {tap} ({target} {prefix})")
            continue
        pcap = f"m1_{tap}_{ts}.pcap"
        cname = f"cap-{tap}-{ts}"
        r = _sh(["docker", "run", "-d", "--name", cname, "--net", f"container:{target}",
                 "--privileged", "-v", f"{PCAP_DIR}:/cap", IMG,
                 "tcpdump", "-i", ifc, "-n", "-U", "-w", f"/cap/{pcap}", "udp"])
        if r.returncode != 0:
            fails.append(f"FAILED: start {tap} :: {r.stderr.strip()}")
            continue
        state["taps"][tap] = {"container": cname, "pcap": f"{PCAP_DIR}/{pcap}",
                              "iface": ifc, "target": target}
        acted.append(f"{tap} -> {target}:{ifc} -> {pcap}")
    json.dump(state, open(STATE, "w"), indent=2)
    print(f"VERIFY target=capture-start ts={ts}")
    for a in acted:
        print(f"TAP={a}")
    for f in fails:
        print(f)
    print(f"taps_started={len(state['taps'])} failures={len(fails)} state={STATE}")
    print(f"EVIDENCE={STATE}")
    print("RESULT=PASS" if not fails and len(state["taps"]) == 4 else "RESULT=FAIL")
    sys.exit(0 if (not fails and len(state["taps"]) == 4) else 1)


def _read_id_ttl(pcap):
    """{ip_id: ttl} for attacker<->md2 :5760 frames. tcpdump -v prints 'ttl X, id Y' on line 1
    and the IP 5-tuple on line 2, so the two lines are paired here."""
    r = _sh(["docker", "run", "--rm", "-v", f"{PCAP_DIR}:/cap", "--entrypoint", "tcpdump", IMG,
             "-r", f"/cap/{pcap.split('/')[-1]}", "-n", "-v", f"udp port {MAV_PORT}"])
    out, pend = {}, None
    for line in (r.stdout + r.stderr).splitlines():
        m = re.search(r"ttl (\d+),.*?id (\d+)", line)
        if m:
            pend = (int(m.group(1)), int(m.group(2)))
            continue
        if pend and (SEG_A_SUB in line) and (SEG_I_SUB in line) and (str(MAV_PORT) in line):
            out[pend[1]] = pend[0]
            pend = None
    return out


def stop():
    if not __import__("os").path.exists(STATE):
        print("FAILED: no capture state (run capture-start first)"); sys.exit(1)
    state = json.load(open(STATE))
    taps = state["taps"]
    acted = []
    for tap, info in taps.items():
        _sh(["docker", "stop", info["container"]])
        acted.append(f"stopped {info['container']} (guard blocks rm; name recorded)")
    time.sleep(1)
    # V-2 on endpoints A and B: the SAME IP id at both taps with TTL differing 64<->63 => the same
    # frame crossed exactly one router (direction-agnostic; fresh 64 at the source-side tap, 63 at
    # the far side after the hop).
    v2_ok = False
    shared = v2_ids = set()
    a = b = {}
    if "A_src_attacker" in taps and "B_dst_md2" in taps:
        a = _read_id_ttl(taps["A_src_attacker"]["pcap"])
        b = _read_id_ttl(taps["B_dst_md2"]["pcap"])
        shared = set(a) & set(b)
        v2_ids = {i for i in shared if {a[i], b[i]} == {64, 63}}
        v2_ok = len(v2_ids) > 0
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=capture-stop ts={ts}")
    for ln in acted:
        print(f"ACTION={ln}")
    print(f"V2_ids_at_A={len(a)} ids_at_B={len(b)} same_id_both_taps={len(shared)} "
          f"same_frame_ttl64_63={len(v2_ids)}")
    print(f"V2_two_hop_frame_both_endpoints={v2_ok} (TTL 64@A -> 63@B; G1-5)")
    for tap, info in taps.items():
        print(f"PCAP {tap}={info['pcap']}")
    print(f"EVIDENCE={taps.get('A_src_attacker', {}).get('pcap', 'NA')}")
    print("RESULT=PASS" if v2_ok else "RESULT=FAIL")
    sys.exit(0 if v2_ok else 1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    {"start": start, "stop": stop}.get(mode, lambda: (print("usage: net_capture.py {start|stop}"), sys.exit(2)))()
