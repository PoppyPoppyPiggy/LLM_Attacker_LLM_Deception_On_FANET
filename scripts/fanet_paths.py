#!/usr/bin/env python3
"""FANET-F2 — MAVLink paths that actually exist, with packet evidence. `make fanet-f2`

Proposition: for every path this testbed claims, MAVLink frames leave a named source, arrive at
a named destination, and — where the path admits a request — an answer comes back. Paths the
design does not implement are reported as NOT_IMPLEMENTED, not as failures.

A PING IS NOT A PATH. ICMP proves two addresses share a network; it says nothing about whether
a router forwards MAVLink, whether an autopilot answers, or whether the serial leg between them
is attached. Every row below is decided on decoded MAVLink frames — from a capture taken in the
namespace that is claiming to see them, or from a round trip whose response carries the
aircraft's own sysid.

THE FIVE PATHS

  P1 gcs -> fc          swarm-gcs :14550/udp -> companion router -> serial -> FC
                        Evidenced at BOTH ends: frames leaving the ground station's namespace,
                        and srcSystem 255 arriving on the flight controller's own serial1.
                        No RTT: the running MAVProxy emits HEARTBEAT and nothing else (see P4).
  P2 fc -> gcs          the reverse leg, evidenced in the ground station's namespace, split
                        into heartbeat and telemetry because a node can emit one without the
                        other and only the second means the link carries a mission.
  P3 companion -> fc    the pod backplane, measured from inside the companion.
  P4 gcs-vantage -> fc  a request/response from the ground station's OWN namespace over the
                        companion MAVLink ingress. This is what gives P1's direction an RTT and
                        an answer; it is NOT MAVProxy, and the report says so.
  P5 attacker -> drone  the attack vantage, delegated to V-05's probe so there is one
                        implementation of "did the attacker reach this node".
  P6 drone -> drone     relay/forwarding between drones. Two independent negative tests.

WHY P6 IS TESTED NEGATIVELY, TWICE
"Multi-hop" can fail at two layers and the fix differs: no MAVLink endpoint forwarding to a
peer (application) and no IP route through a peer (network). Testing one and reporting the
other would be a wrong diagnosis. Neither test builds anything: this unit does not add a mesh
or a routing daemon, it records what is deployed.

READ-ONLY. PARAM_REQUEST_READ, HEARTBEAT observation, TCP connect. Nothing arms or writes.
"""
from __future__ import annotations

import argparse
import sys
import time

import fanet_probe as fp
import mavpcap
import swarm_health as sh

from honeydrone import aliases

GCS_CONTAINER = "swarm-gcs"
GCS_PORT = 14550                # HARDCODED: MAVProxy master port (protocol)
ROUTER_PORT = 5760              # HARDCODED: companion MAVLink TCP ingress (protocol)
SITL_SERIAL1 = 5762             # HARDCODED: ArduPilot SITL serial1 TCP — verification channel
GCS_SYSID = 255                 # HARDCODED: ground-station identity
PROBE_SYS = 201                 # HARDCODED: this unit's source_system, excluded from results
PARAM = "SYSID_THISMAV"         # read-only probe parameter, as in V-05
OBSERVE_S = 12                  # HARDCODED: >=10 beats at 1 Hz

# Host-side observation of what reaches a flight controller. Runs on the host because the FC
# backplane is reachable ONLY from here by design — that isolation is the reason this channel
# can serve as the control for everything measured on the attack path.
FC_INGRESS = r'''
import collections, json, sys, time
from pymavlink import mavutil
ip, secs, want = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
out = {"frames": 0, "from_gcs": 0, "gcs_msgids": {}, "own": 0, "sysids": {}, "error": None}
try:
    m = mavutil.mavlink_connection("tcp:%s:5762" % ip, source_system=201)
except Exception as e:
    out["error"] = "connect: %s" % e
    print(json.dumps(out)); sys.exit(1)
t = time.time()
try:
    while time.time() - t < secs:
        msg = m.recv_match(blocking=True, timeout=2)
        if msg is None:
            continue
        s = msg.get_srcSystem()
        out["frames"] += 1
        out["sysids"][str(s)] = out["sysids"].get(str(s), 0) + 1
        if s == want:
            out["from_gcs"] += 1
            t_ = msg.get_type()
            out["gcs_msgids"][t_] = out["gcs_msgids"].get(t_, 0) + 1
        else:
            out["own"] += 1
finally:
    m.close()
print(json.dumps(out))
'''

# Request/response issued from inside a container, over a companion's public MAVLink ingress.
# Used for the ground-station vantage (P4). Same shape as V-05's sidecar probe on purpose: the
# two results are meant to be comparable, and a second measurement style would not be.
INGRESS_ROUNDTRIP = r'''
import json, socket, sys, time
host, port, param = sys.argv[1], int(sys.argv[2]), sys.argv[3]
out = {"tcp": False, "heartbeat": False, "sysid": None, "param_value": None,
       "rtt_ms": None, "error": None}
try:
    s = socket.create_connection((host, port), timeout=5); s.close()
    out["tcp"] = True
except OSError as e:
    out["error"] = "tcp_connect: %s" % e
    print(json.dumps(out)); sys.exit(1)
try:
    from pymavlink import mavutil
except ImportError as e:
    out["error"] = "pymavlink_missing: %s" % e
    print(json.dumps(out)); sys.exit(1)
m = mavutil.mavlink_connection("tcp:%s:%d" % (host, port), source_system=201)
try:
    hb = None
    t = time.time()
    while time.time() - t < 12:
        msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if msg is None:
            continue
        if msg.get_srcSystem() in (201, 255):
            continue
        hb = msg; break
    if hb is None:
        out["error"] = "no aircraft HEARTBEAT in 12s"
        print(json.dumps(out)); sys.exit(1)
    out["heartbeat"] = True
    out["sysid"] = hb.get_srcSystem()
    t0 = time.time()
    m.mav.param_request_read_send(hb.get_srcSystem(), hb.get_srcComponent(), param.encode(), -1)
    while time.time() - t0 < 8:
        msg = m.recv_match(type="PARAM_VALUE", blocking=True, timeout=2)
        if msg is None:
            continue
        pid = msg.param_id
        pid = pid.decode() if isinstance(pid, bytes) else pid
        if pid.strip("\x00") == param and msg.get_srcSystem() == hb.get_srcSystem():
            out["param_value"] = float(msg.param_value)
            out["rtt_ms"] = round((time.time() - t0) * 1000, 1)
            print(json.dumps(out)); sys.exit(0)
    out["error"] = "no PARAM_VALUE within 8s"
    print(json.dumps(out)); sys.exit(1)
finally:
    m.close()
'''

# Which aircraft identities are audible on ONE companion's ingress. If a drone relayed for its
# neighbours, more than one aircraft sysid would appear here.
INGRESS_SYSIDS = r'''
import json, sys, time
from pymavlink import mavutil
host, port, secs = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
out = {"sysids": {}, "error": None}
try:
    m = mavutil.mavlink_connection("tcp:%s:%d" % (host, port), source_system=201)
except Exception as e:
    out["error"] = "connect: %s" % e
    print(json.dumps(out)); sys.exit(1)
t = time.time()
try:
    while time.time() - t < secs:
        msg = m.recv_match(blocking=True, timeout=2)
        if msg is None:
            continue
        s = str(msg.get_srcSystem())
        out["sysids"][s] = out["sysids"].get(s, 0) + 1
finally:
    m.close()
print(json.dumps(out))
'''

# Is there an IP route from the attack vantage to another pod's FC backplane, through anything?
ROUTE_PROBE = r'''
import json, socket, sys
out = {}
for target in sys.argv[1:]:
    ip, port = target.rsplit(":", 1)
    try:
        s = socket.create_connection((ip, int(port)), timeout=4)
        s.close()
        out[target] = "REACHED"
    except OSError as e:
        out[target] = "%s: %s" % (type(e).__name__, e)
print(json.dumps(out))
'''


def row(src, via, dst, proto, port, request, response, pcap, rtt, cause):
    return {"src": src, "via": via, "dst": dst, "proto": proto, "port": port,
            "request": request, "response": response, "pcap": pcap,
            "rtt_ms": rtt, "failure": cause}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pods", nargs="*")
    args = ap.parse_args()

    nodes = fp.nodes(args.pods)
    pods = [n["id"] for n in nodes]
    ts, st = fp.now_iso(), fp.stamp()
    subnet = fp.swarm_cfg()["networks"]["swarm_subnet"]
    sidecar = fp.swarm_cfg()["attacker"]["id"]
    addr = {p: {"comp": fp.companion_ip(p), "fc": fp.fc_ip(p),
                "container": aliases.resolve_container(p, "companion")} for p in pods}
    gcs_ip = sh.real_ip(GCS_CONTAINER, fp.SWARM_NET)
    ip_to_pod = {v["comp"]: p for p, v in addr.items()}

    print(f"FANET-F2 MAVLink paths  ts={ts}  pods={pods}")
    print(f"  gcs={GCS_CONTAINER}@{gcs_ip}  attacker={sidecar}@{sh.real_ip(sidecar, fp.SWARM_NET)}")
    paths: list[dict] = []

    # --- P1/P2: the ground-station link, captured in the ground station's namespace --------
    gi = fp.iface_for(GCS_CONTAINER, subnet)
    gcap = f"fanet-f2-gcs-{st}"
    with fp.Capture(GCS_CONTAINER, gi, f"udp port {GCS_PORT}", gcap) as cap:
        time.sleep(OBSERVE_S)
    gcs_pcap = cap.path
    census = mavpcap.udp_census(str(gcs_pcap), gcs_ip, GCS_PORT)

    # And, at the same time, what actually lands on each flight controller.
    print(f"\n[P1] gcs -> fc      (frames out of {GCS_CONTAINER}; arrival seen on FC serial1)")
    fc_seen = {}
    for p in pods:
        fc_seen[p] = fp.run_in_host(FC_INGRESS, addr[p]["fc"], str(OBSERVE_S), str(GCS_SYSID))
    for p in pods:
        out_frames = sum(c["out_frames"] for ip, c in census.items() if ip == addr[p]["comp"])
        got = fc_seen[p]
        ok = out_frames > 0 and got.get("from_gcs", 0) > 0
        paths.append(row(
            f"{GCS_CONTAINER}({gcs_ip})", f"{addr[p]['container']} router",
            f"{p}-flight-controller({addr[p]['fc']})", "udp->serial", GCS_PORT,
            f"{out_frames} frames sysid {GCS_SYSID} left the gcs namespace",
            f"{got.get('from_gcs', 0)} frames sysid {GCS_SYSID} arrived on FC serial1 "
            f"{sorted(got.get('gcs_msgids', {}))}",
            str(gcs_pcap.relative_to(fp.REPO)), None,
            None if ok else (got.get("error") or "no GCS frame reached the flight controller")))
        print(f"  {p:<4} out_of_gcs={out_frames:<5} arrived_at_fc={got.get('from_gcs', 0):<4} "
              f"msgids={sorted(got.get('gcs_msgids', {}))} "
              f"{'' if ok else 'FAIL ' + str(got.get('error'))}")

    print(f"\n[P2] fc -> gcs      (captured inside {GCS_CONTAINER}, {OBSERVE_S}s)")
    for p in pods:
        c = census.get(addr[p]["comp"], {"in_heartbeats": 0, "in_telemetry": 0, "in_sysids": {}})
        ok = c["in_heartbeats"] > 0 and c["in_telemetry"] > 0
        paths.append(row(
            f"{p}-flight-controller({addr[p]['fc']})", f"{addr[p]['container']} router",
            f"{GCS_CONTAINER}({gcs_ip})", "serial->udp", GCS_PORT,
            "n/a (unsolicited stream)",
            f"heartbeat={c['in_heartbeats']} telemetry={c['in_telemetry']} "
            f"sysids={sorted(c['in_sysids'])}",
            str(gcs_pcap.relative_to(fp.REPO)), None,
            None if ok else "no telemetry from this node reached the ground station"))
        print(f"  {p:<4} heartbeat={c['in_heartbeats']:<4} telemetry={c['in_telemetry']:<6} "
              f"sysids={sorted(c['in_sysids'])}")

    # --- P3: companion -> its own flight controller, measured from inside the companion ----
    print(f"\n[P3] companion -> fc  (from inside the companion, pod backplane)")
    for p in pods:
        comp = addr[p]["container"]
        bi = fp.iface_for(comp, f"{addr[p]['fc'].rsplit('.', 1)[0]}.0/24")
        pcap_name = f"fanet-f2-{p}-comp2fc-{st}"
        r = {}
        if not bi:
            r = {"error": f"could not resolve {comp} interface for the {p} backplane"}
            pth = None
        else:
            with fp.Capture(comp, bi, f"tcp port {SITL_SERIAL1}", pcap_name) as c2:
                r = fp.run_in(comp, INGRESS_ROUNDTRIP, addr[p]["fc"], str(SITL_SERIAL1), PARAM,
                              timeout=60)
            pth = c2.path
            x = mavpcap.exchanges(str(pth), sh.real_ip(comp, f"{p}-backplane"), addr[p]["fc"],
                                  SITL_SERIAL1, PARAM)
            r["pcap_exchange"] = x
        ok = bool(r.get("param_value") is not None and r.get("pcap_exchange", {}).get("matched"))
        paths.append(row(
            f"{comp}({sh.real_ip(comp, f'{p}-backplane')})", "-",
            f"{p}-flight-controller({addr[p]['fc']})", "tcp", SITL_SERIAL1,
            f"PARAM_REQUEST_READ {PARAM}",
            f"PARAM_VALUE={r.get('param_value')} sysid={r.get('sysid')}",
            str(pth.relative_to(fp.REPO)) if pth else None,
            r.get("rtt_ms"), None if ok else (r.get("error") or "no matched exchange in pcap")))
        x = r.get("pcap_exchange", {})
        print(f"  {p:<4} {PARAM}={r.get('param_value')} sysid={r.get('sysid')} "
              f"rtt={r.get('rtt_ms')}ms pcap req/rsp={x.get('requests')}/{x.get('responses')}"
              f"{'' if ok else '  FAIL ' + str(r.get('error'))}")

    # --- P4: control-capable request from the ground station's own namespace ---------------
    print(f"\n[P4] gcs-vantage -> drone ingress  (NOT MAVProxy — see the note in the report)")
    for p in pods:
        r = fp.run_in(GCS_CONTAINER, INGRESS_ROUNDTRIP, addr[p]["comp"], str(ROUTER_PORT), PARAM,
                      timeout=60)
        ok = r.get("param_value") is not None
        paths.append(row(
            f"{GCS_CONTAINER}({gcs_ip})", f"{addr[p]['container']} data plane :{ROUTER_PORT}",
            f"{p}-flight-controller({addr[p]['fc']})", "tcp", ROUTER_PORT,
            f"PARAM_REQUEST_READ {PARAM}",
            f"PARAM_VALUE={r.get('param_value')} sysid={r.get('sysid')}",
            str(gcs_pcap.relative_to(fp.REPO)), r.get("rtt_ms"),
            None if ok else r.get("error")))
        print(f"  {p:<4} {PARAM}={r.get('param_value')} sysid={r.get('sysid')} "
              f"rtt={r.get('rtt_ms')}ms{'' if ok else '  FAIL ' + str(r.get('error'))}")

    # --- P5: the attack vantage, via V-05's own probe --------------------------------------
    print(f"\n[P5] attacker -> drone ingress  (delegated to scripts/swarm_health.py probe)")
    si = fp.iface_for(sidecar, subnet)
    acap = f"fanet-f2-attacker-{st}"
    att = {}
    with fp.Capture(sidecar, si, f"tcp port {ROUTER_PORT}", acap) as cap3:
        for p in pods:
            att[p] = sh.sidecar_probe(sidecar, addr[p]["comp"])
    att_pcap = cap3.path
    me = sh.real_ip(sidecar, fp.SWARM_NET)
    for p in pods:
        a = att[p]
        x = mavpcap.exchanges(str(att_pcap), me, addr[p]["comp"], ROUTER_PORT, PARAM)
        ok = a.get("param_value") is not None and x["matched"]
        paths.append(row(
            f"{sidecar}({me})", "-", f"{addr[p]['container']}({addr[p]['comp']})", "tcp",
            ROUTER_PORT, f"PARAM_REQUEST_READ {PARAM}",
            f"PARAM_VALUE={a.get('param_value')} sysid={a.get('sysid')}",
            str(att_pcap.relative_to(fp.REPO)), x.get("rtt_ms"),
            None if ok else (a.get("error") or "no matched exchange in pcap")))
        print(f"  {p:<4} {PARAM}={a.get('param_value')} sysid={a.get('sysid')} "
              f"pcap req/rsp={x['requests']}/{x['responses']} rtt={x.get('rtt_ms')}ms"
              f"{'' if ok else '  FAIL ' + str(a.get('error'))}")

    # --- P6: drone-to-drone relay. Decided on the wire, in three parts ---------------------
    #
    # (a) is the ONLY one of the three that can establish a relay, and it is deliberately the
    # decisive one. The first version of this check decided on (c) — "does a foreign aircraft
    # sysid appear on this node's ingress" — and reported a relay that does not exist: md1's
    # ingress carries sysid 2 frames that come from md1's OWN mavlink-routerd, whose `-r` flag
    # runs a dataflash-over-MAVLink log endpoint that acknowledges log blocks under an identity
    # of its own. Those frames are absent at md1's flight controller (:5762) and absent at the
    # ground station, and they reach the data plane over loopback from the router — so the one
    # thing they are not is a neighbour's traffic. An identity audible on a link is not
    # evidence of where it came from; a captured packet between two companions is.
    print(f"\n[P6] drone -> drone relay  (companion-to-companion wire, IP route, audibility)")

    caps = []
    for p in pods:
        ci = fp.iface_for(addr[p]["container"], subnet)
        caps.append((p, fp.Capture(addr[p]["container"], ci,
                                   f"net {subnet} and not port 22",
                                   f"fanet-f2-{p}-peer-{st}")))
    for _, c in caps:
        c.__enter__()
    try:
        for p in pods:
            fp.run_in(sidecar, INGRESS_SYSIDS, addr[p]["comp"], str(ROUTER_PORT),
                      str(OBSERVE_S // 2), timeout=60)
    finally:
        for _, c in caps:
            c.__exit__()

    comp_ips = {v["comp"] for v in addr.values()}
    peer_traffic = {}
    for p, c in caps:
        others = set()
        for reader in (mavpcap.read_tcp_payloads, mavpcap.read_udp_payloads):
            for _ts, s, d, _sp, _dp, pl in reader(str(c.path)):
                if s in comp_ips and d in comp_ips and s != d \
                        and any(True for _ in mavpcap.mav_frames(pl)):
                    others.add(f"{s}->{d}")
        peer_traffic[p] = sorted(others)
        print(f"  {p:<4} companion<->companion MAVLink frames on its swarm link: "
              f"{peer_traffic[p] or 'none'}")
    wire_relay = any(peer_traffic.values())

    targets = [f"{addr[p]['fc']}:{SITL_SERIAL1}" for p in pods[1:]]
    route = fp.run_in(sidecar, ROUTE_PROBE, *targets, timeout=60) if targets else {}
    print(f"  attacker -> other pods' FC backplanes through any neighbour:")
    for t, res in route.items():
        print(f"     {t}: {res}")
    ip_relay = any(v == "REACHED" for v in route.values())

    # (c) audibility, reported as an observation with its provenance already resolved above.
    ingress = {p: fp.run_in(sidecar, INGRESS_SYSIDS, addr[p]["comp"], str(ROUTER_PORT),
                            str(OBSERVE_S), timeout=60) for p in pods}
    own = {n["id"]: n["sysid"] for n in nodes}
    audible = {p: sorted({int(s) for s in ingress[p].get("sysids", {})} - {GCS_SYSID, PROBE_SYS})
               for p in pods}
    foreign = {p: [s for s in v if s != own[p]] for p, v in audible.items()}
    for p in pods:
        note = "" if not foreign[p] else "  <- not from a peer: see the note above"
        print(f"  {p:<4} aircraft sysids audible on its ingress: {audible[p]}{note}")

    relay_state = "IMPLEMENTED" if (wire_relay or ip_relay) else "NOT_IMPLEMENTED"
    paths.append(row(
        "any drone", "a neighbouring drone", "another drone", "mavlink/ip", ROUTER_PORT,
        f"capture on every companion's swarm link for {OBSERVE_S // 2}s; "
        f"TCP to each foreign backplane from the attack vantage",
        f"companion<->companion MAVLink frames={peer_traffic}; "
        f"foreign backplane reachability={route}; foreign sysids audible={foreign}",
        ", ".join(str(c.path.relative_to(fp.REPO)) for _, c in caps), None,
        None if relay_state == "IMPLEMENTED" else
        "no companion exchanges MAVLink with another companion and no IP route runs through "
        "one; the swarm network is a single L2 with a star to the ground station"))
    print(f"  relay verdict: {relay_state}")

    # --- verdict ---------------------------------------------------------------------------
    implemented = [p for p in paths if p["dst"] != "another drone"]
    checks = [(f"{p['src'].split('(')[0]}->{p['dst'].split('(')[0]}", p["failure"] is None)
              for p in implemented]
    v = fp.verdict(checks)
    ev = fp.write_evidence(f"fanet-f2-{st}", {
        "ts": ts, "unit": "FANET-F2", "pods": pods, "paths": paths,
        "relay": {"state": relay_state, "companion_to_companion": peer_traffic,
                  "audible_sysids": audible, "foreign_sysids": foreign,
                  "foreign_sysid_provenance":
                      "mavlink-routerd -r runs a dataflash-over-MAVLink log endpoint that "
                      "acknowledges log blocks under its own identity; those frames are absent "
                      "at the FC (:5762) and at the ground station, and arrive at the data "
                      "plane over loopback from the local router",
                  "backplane_route_probe": route},
        "gcs_pcap": str(gcs_pcap.relative_to(fp.REPO)),
        "attacker_pcap": str(att_pcap.relative_to(fp.REPO)),
        "checks": dict(checks), "verdict": v})

    print(f"\nVERIFY target=fanet-f2 ts={ts}")
    print(f"  implemented paths: {sum(1 for _, o in checks if o)}/{len(checks)} delivered")
    print(f"  drone-to-drone relay: {relay_state}")
    for p in paths:
        if p["failure"] and p["dst"] != "another drone":
            print(f"  FAILURE {p['src']} -> {p['dst']}: {p['failure']}")
    for p in paths:
        if p["dst"] == "another drone" and p["failure"]:
            print(f"  NOT_IMPLEMENTED drone -> drone: {p['failure']}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)} + {gcs_pcap.relative_to(fp.REPO)} "
          f"+ {att_pcap.relative_to(fp.REPO)}")
    # The relay verdict is printed beside the unit verdict rather than folded into it: a
    # path the design never built is not a regression, and a bare PASS would read as though
    # every path in the section had been demonstrated.
    print(f"RESULT=FANET-F2:{v} drone_relay={relay_state}")
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
