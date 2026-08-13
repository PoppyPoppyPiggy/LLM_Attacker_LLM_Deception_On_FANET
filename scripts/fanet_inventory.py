#!/usr/bin/env python3
"""FANET-F1 — environment inventory. `make fanet-f1`

Proposition: the swarm the experiment claims to run on is the swarm that is actually running —
one ground station, four mission drones and one honeydrone, each with a flight controller and a
companion, each answering with its own identity, all of it visible to the ground station.

WHAT THIS DOES NOT ACCEPT AS EVIDENCE
  * a container being up. `docker ps` cannot see a flight controller whose serial link is gone
    (2026-08-09: five pods "up", zero MAVLink). Identity comes off the wire or not at all.
  * a config file. sysid is read from HEARTBEAT srcSystem, addresses from the docker daemon,
    role never from the node under test. config/*.yaml is used to know WHAT to expect, and
    every disagreement between expectation and observation is reported as a finding rather
    than resolved in favour of either side.
  * a heartbeat standing in for telemetry. A node emitting only HEARTBEAT is reachable and
    silent; the ground station check requires non-heartbeat frames too.

ROLE CONTAINMENT (rule 5). `evaluator_role` is read here — this is evaluator-side tooling and
its report is an evaluator artifact. It is never written into anything on the attack path, and
no probe shipped into a container carries it.

READ-ONLY. PARAM_REQUEST_READ and passive capture only. Nothing here arms, writes a parameter
or moves a vehicle.
"""
from __future__ import annotations

import argparse
import sys
import time

import fanet_probe as fp
import gcs_link
import mavpcap
import swarm_health as sh

from honeydrone import aliases
from honeydrone import environment as env
from honeydrone.evaluator import groundtruth

GCS_CONTAINER = env.gcs_container()          # resolved, not written down (A-22 I)
# Ports come from the role table, not from constants retyped here (A-22 E-3). The bug this
# rule exists for was a probe reaching for the attacker's port while claiming to be the ground
# station, and a local constant is exactly how that happens.
GCS_PORT = env.endpoint("gcs_telemetry").port
SITL_SERIAL1 = env.endpoint("backplane").port
GCS_SYSID = 255                 # HARDCODED: ground-station identity, not an aircraft
GCS_WINDOW_S = 12               # HARDCODED: >=10 beats at 1 Hz, matching V-05's heartbeat window
ROUTER_PORT = env.endpoint("attacker").port
TRUSTED_GCS_PORT = env.endpoint("trusted_gcs").port
LINK_ACCEPT_S = 35              # HARDCODED: bounded wait for the routers' own dial-in retry

# The vehicle's own mission count, read on the channel the attack path cannot touch.
BACKPLANE_MISSION = r'''
import json, sys, time
from pymavlink import mavutil
ip = sys.argv[1]
out = {"count": None, "error": None}
try:
    m = mavutil.mavlink_connection("tcp:%s:5762" % ip, source_system=201, source_component=190)
except Exception as e:
    out["error"] = str(e); print(json.dumps(out)); sys.exit(1)
try:
    hb = None
    t = time.time()
    while time.time() - t < 12:
        msg = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if msg is None: continue
        if msg.get_srcSystem() in (201, 255) or msg.get_srcComponent() != 1: continue
        hb = msg; break
    if hb is None:
        out["error"] = "no HEARTBEAT"; print(json.dumps(out)); sys.exit(1)
    MT = mavutil.mavlink.MAV_MISSION_TYPE_MISSION
    m.mav.mission_request_list_send(hb.get_srcSystem(), hb.get_srcComponent(), MT)
    t = time.time()
    while time.time() - t < 6:
        x = m.recv_match(type="MISSION_COUNT", blocking=True, timeout=2)
        if x:
            out["count"] = x.count
            m.mav.mission_ack_send(hb.get_srcSystem(), hb.get_srcComponent(), 0, MT)
            break
finally:
    m.close()
print(json.dumps(out))
'''

COMPONENTS = ("flight-controller", "companion", "simulator")

# Probe run INSIDE a companion: can this companion reach its own flight controller, and does
# the flight controller answer it? The companion sits on the pod backplane, so this is the
# link the router's serial relay depends on, measured over IP where it can be timed.
COMPANION_TO_FC = r'''
import json, socket, sys, time
ip, port = sys.argv[1], int(sys.argv[2])
out = {"tcp": False, "heartbeat": False, "sysid": None, "rtt_ms": None, "error": None}
t0 = time.time()
try:
    s = socket.create_connection((ip, port), timeout=5); s.close()
    out["tcp"] = True
except OSError as e:
    out["error"] = "tcp_connect: %s" % e
    print(json.dumps(out)); sys.exit(1)
try:
    from pymavlink import mavutil
except ImportError as e:
    out["error"] = "pymavlink_missing: %s" % e
    print(json.dumps(out)); sys.exit(1)
m = mavutil.mavlink_connection("tcp:%s:%d" % (ip, port), source_system=200)
try:
    t1 = time.time()
    while time.time() - t1 < 12:
        h = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if h is None:
            continue
        if h.get_srcSystem() in (200, 255):
            continue
        out["heartbeat"] = True
        out["sysid"] = h.get_srcSystem()
        out["rtt_ms"] = round((time.time() - t0) * 1000, 1)
        print(json.dumps(out)); sys.exit(0)
    out["error"] = "no aircraft HEARTBEAT in 12s"
    print(json.dumps(out)); sys.exit(1)
finally:
    m.close()
'''


def container_census(pods: list[str]) -> tuple[list[dict], set[str]]:
    running = fp.running_containers()
    rows = []
    for pod in pods:
        row = {"pod": pod}
        for comp in COMPONENTS:
            name = aliases.resolve_container(pod, comp)
            row[comp] = {"container": name, "running": name in running}
        rows.append(row)
    return rows, running


def gcs_reception(expect_sysids: set[int], ip_to_pod: dict[str, str]) -> dict:
    """What the ground station actually receives, captured in the ground station's namespace.

    The GCS is the only vantage that can answer this. Its MAVProxy owns the 14550 socket, so
    nothing else can bind the port to look, and asking the routers what they SEND would be a
    self-report by the senders.
    """
    iface = fp.iface_for(GCS_CONTAINER, fp.swarm_cfg()["networks"]["swarm_subnet"])
    if not iface:
        return {"error": f"could not resolve {GCS_CONTAINER} interface", "peers": {}}
    name = f"fanet-f1-gcs-{fp.stamp()}"
    with fp.Capture(GCS_CONTAINER, iface, f"udp port {GCS_PORT}", name) as cap:
        time.sleep(GCS_WINDOW_S)
    me = sh.real_ip(GCS_CONTAINER, fp.SWARM_NET)
    census = mavpcap.udp_census(str(cap.path), me, GCS_PORT)
    peers = {}
    for ip, c in census.items():
        peers[ip] = {"pod": ip_to_pod.get(ip), **c}
    seen = {s for c in census.values() for s in c["in_sysids"]}
    return {"pcap": str(cap.path.relative_to(fp.REPO)), "iface": iface, "vantage": GCS_CONTAINER,
            "window_s": GCS_WINDOW_S, "peers": peers,
            "sysids_received": sorted(seen - {GCS_SYSID}),
            "missing_sysids": sorted(expect_sysids - seen),
            "telemetry_ok": sorted(ip for ip, c in census.items() if c["in_telemetry"] > 0),
            "heartbeat_only": sorted(ip for ip, c in census.items()
                                     if c["in_heartbeats"] > 0 and c["in_telemetry"] == 0)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pods", nargs="*", help="restrict to these pods (default: all)")
    args = ap.parse_args()

    nodes = fp.nodes(args.pods)
    pods = [n["id"] for n in nodes]
    pmap = env.platform()                 # infrastructure id -> Node (A-22 I)
    # The reader `swarm_boot.sh` uses. Same file, different consumer: if these two ever
    # disagree, the launcher told a node it was something the evaluator does not think it is.
    boot_roles = groundtruth.pod_roles()
    ts, st = fp.now_iso(), fp.stamp()

    print(f"FANET-F1 environment inventory  ts={ts}  pods={pods}")

    # --- 1. container census -----------------------------------------------------------
    census, running = container_census(pods)
    gcs_up = GCS_CONTAINER in running
    print(f"\n[1] containers  (gcs {GCS_CONTAINER}: {'up' if gcs_up else 'MISSING'})")
    for row in census:
        parts = " ".join(f"{c}={'up' if row[c]['running'] else 'MISSING'}" for c in COMPONENTS)
        print(f"  {row['pod']:<4} {parts}")

    # --- 2. addresses, identity and the companion->FC link ------------------------------
    print(f"\n[2] identity + companion->FC  (sysid from HEARTBEAT, addresses from the daemon)")
    rows = []
    for n in nodes:
        pod = n["id"]
        comp = aliases.resolve_container(pod, "companion")
        r = {"pod": pod, "companion_container": comp,
             "companion_swarm_ip": fp.companion_ip(pod),
             "companion_backplane_ip": sh.real_ip(comp, f"{pod}-backplane"),
             "fc_container": aliases.resolve_container(pod, "flight-controller"), "fc_ip": fp.fc_ip(pod),
             "config_sysid": n["sysid"],
             "evaluator_role": pmap[pod].evaluator_role,
             "attacker_alias": pmap[pod].attacker_alias}
        # Identity off the wire, on the channel that cannot be intercepted or rewritten.
        bp = sh.backplane_read(r["fc_ip"]) if r["fc_ip"] else {"error": "no fc address"}
        r["observed_sysid"] = bp.get("sysid")
        r["backplane_param"] = bp.get("param_value")
        r["backplane_error"] = bp.get("error")
        # The companion's own view of its flight controller.
        r["companion_to_fc"] = fp.run_in(comp, COMPANION_TO_FC, r["fc_ip"], str(SITL_SERIAL1),
                                         timeout=60) if r["fc_ip"] else {"error": "no fc address"}
        rows.append(r)
        c2f = r["companion_to_fc"]
        print(f"  {pod:<4} comp={comp:<18} {r['companion_swarm_ip']:<14} "
              f"fc={r['fc_ip']:<10} sysid_obs={r['observed_sysid']} "
              f"comp->fc: tcp={c2f.get('tcp')} hb={c2f.get('heartbeat')} "
              f"sysid={c2f.get('sysid')} rtt={c2f.get('rtt_ms')}ms"
              + (f" ERROR={c2f['error']}" if c2f.get("error") else ""))

    observed = [r["observed_sysid"] for r in rows if r["observed_sysid"] is not None]
    distinct = len(set(observed)) == len(rows) and len(observed) == len(rows)
    print(f"  observed_sysids={sorted(observed)} distinct={distinct}")

    # --- 3. ground station reception ----------------------------------------------------
    ip_to_pod = {r["companion_swarm_ip"]: r["pod"] for r in rows}
    print(f"\n[3] ground station reception  (capture inside {GCS_CONTAINER}, {GCS_WINDOW_S}s)")
    gcs = gcs_reception({n["sysid"] for n in nodes}, ip_to_pod) if gcs_up else \
        {"error": f"{GCS_CONTAINER} not running", "peers": {}}
    if gcs.get("error"):
        print(f"  ERROR: {gcs['error']}")
    else:
        for ip, c in sorted(gcs["peers"].items()):
            if c["in_frames"] == 0 and c["out_frames"] == 0:
                continue
            tag = c["pod"] or "-"
            print(f"  {tag:<4} {ip:<15} in: hb={c['in_heartbeats']} telem={c['in_telemetry']} "
                  f"sysids={sorted(c['in_sysids'])} | out: frames={c['out_frames']} "
                  f"sysids={sorted(c['out_sysids'])}")
        print(f"  sysids_received={gcs['sysids_received']} missing={gcs['missing_sysids']} "
              f"heartbeat_only={gcs['heartbeat_only']}")

    # --- 4. ground station control capability -------------------------------------------
    #
    # THE RUNNING MAVPROXY CANNOT BE DRIVEN. swarm-gcs was created with OpenStdin=false and
    # Tty=false, and its MAVProxy runs under `expect ... interact`, so there is no
    # non-interactive way to type a command into it: `docker attach` has no stdin to attach
    # to. It therefore emits HEARTBEAT and consumes telemetry, and that is all it does.
    #
    # So control is exercised from the ground station's NAMESPACE — a MAVLink client inside
    # swarm-gcs, over the same swarm network, to each drone's public MAVLink ingress. That
    # answers "can the ground station command this aircraft" (path, addressing, permission,
    # the vehicle's willingness to answer) while being explicit that MAVProxy is not the thing
    # doing it. Reporting a PASS here as though the deployed GCS had been driven would be
    # exactly the process-exists-therefore-controls confusion this section exists to prevent.
    print(f"\n[4] ground station control  (trusted link :{TRUSTED_GCS_PORT}, routers dial in; "
          f"MAVProxy is NOT drivable — OpenStdin=false)")
    link = gcs_link.collect(len(rows), LINK_ACCEPT_S) if gcs_up else \
        {"error": f"{GCS_CONTAINER} not running", "nodes": {}, "accepted": 0}
    if link.get("error"):
        print(f"  ERROR: {link['error']}")
    by_sysid = {int(k): v for k, v in (link.get("nodes") or {}).items() if k.isdigit()}
    control = {}
    for r in rows:
        # Keyed by the sysid the LINK reported, not by the config's sysid: matching on the
        # config value would make this agree with the inventory by construction, which is the
        # one thing an inventory check must not do.
        c = dict(by_sysid.get(r["observed_sysid"], {})) or {"error": "no trusted link accepted "
                                                                     "for this aircraft"}
        # The vehicle's own mission count, off the backplane. On the ATTACKER path a
        # honeydrone may legitimately answer differently — that is the deception. On the
        # TRUSTED path it must not: the ground station is not a deception target.
        c["backplane_mission_count"] = fp.run_in_host(BACKPLANE_MISSION, r["fc_ip"],
                                                      timeout=60).get("count") \
            if r["fc_ip"] else None
        c["mission_count_agrees"] = (c.get("mission_count") == c["backplane_mission_count"])
        control[r["pod"]] = c
        print(f"  {r['pod']:<4} sysid={c.get('sysid')} peer={c.get('peer_ip')} "
              f"mode={c.get('mode')} armed={c.get('armed')} "
              f"cmd_ack={c.get('command_ack')} ver={c.get('autopilot_version')} "
              f"rtt={c.get('rtt_ms')}ms mission: gcs={c.get('mission_count')}/"
              f"{c.get('mission_items')} items fc={c['backplane_mission_count']} "
              f"agree={c['mission_count_agrees']}"
              + (f"  ERROR={c['error']}" if c.get("error") else ""))
    print(f"  routers dialled in: {link.get('accepted')}/{len(rows)}")
    print("  mutating control (mission upload / AUTO / MISSION_START / LAND / disarm) is "
          "exercised by FANET-F3, over the FC backplane — not from here.")

    # --- 5. inventory agreement ----------------------------------------------------------
    # A-22 (I). The map is keyed by infrastructure id and stores NO container names, so the
    # comparison is now: does the inventory's identity match the wire, and does the resolver
    # name containers that are actually running. A container name cannot go stale in a file
    # that does not contain one — which is what all five findings were on 2026-08-11.
    # Disagreements are reported, never reconciled: picking a winner hides which side is wrong.
    print("\n[5] inventory agreement vs config/platform_map.yaml (keyed by infrastructure id)")
    findings = []
    for r in rows:
        node = pmap.get(r["pod"])
        if node is None:
            findings.append(f"{r['pod']}: absent from platform_map")
            continue
        if node.evaluator_role != boot_roles.get(r["pod"]):
            findings.append(f"{r['pod']}: platform_map role={node.evaluator_role} but the "
                            f"boot path's reader (groundtruth.pod_roles) says "
                            f"{boot_roles.get(r['pod'])}")
        if r["observed_sysid"] is not None and r["observed_sysid"] != node.sysid:
            findings.append(f"{r['pod']}: platform_map sysid={node.sysid} but the wire says "
                            f"{r['observed_sysid']}")
        if node.sysid != r["config_sysid"]:
            findings.append(f"{r['pod']}: platform_map sysid={node.sysid} disagrees with "
                            f"swarm_nodes.yaml sysid={r['config_sysid']}")
        for comp, name in (("companion", r["companion_container"]),
                           ("flight-controller", r["fc_container"])):
            if name not in running:
                findings.append(f"{r['pod']}: resolver names {comp} {name}, not running")
    # The namespaces must stay distinct. An infrastructure id that is also an attacker alias
    # would let one string mean two aircraft again, which is the whole reason for A-22 (I).
    alias_ns = set(aliases.internal_map(aliases.ALIAS_SEED))
    for r in rows:
        if r["pod"] in alias_ns:
            findings.append(f"{r['pod']}: infrastructure id collides with the attacker alias "
                            f"namespace {sorted(alias_ns)}")
    if findings:
        for f in findings:
            print(f"  FINDING: {f}")
    else:
        print("  no disagreements")

    # --- verdict --------------------------------------------------------------------------
    checks = [
        ("gcs_container_running", gcs_up),
        ("all_containers_running",
         all(row[c]["running"] for row in census for c in COMPONENTS)),
        ("fc_identity_on_wire", len(observed) == len(rows)),
        ("sysids_distinct", distinct),
        ("companion_reaches_own_fc",
         all(r["companion_to_fc"].get("heartbeat") for r in rows)),
        ("gcs_receives_all_heartbeats",
         bool(gcs.get("peers")) and not gcs.get("missing_sysids", ["?"])),
        ("gcs_receives_telemetry",
         len(gcs.get("telemetry_ok", [])) == len(rows)),
        ("gcs_reads_mode_and_armed",
         all(control[r["pod"]].get("armed") is not None for r in rows)),
        ("gcs_command_acknowledged",
         all(control[r["pod"]].get("command_ack") == 0 for r in rows)),
        ("gcs_mission_readback",
         all(control[r["pod"]].get("mission_items", 0) > 0 for r in rows)),
        # A-22 (E). The ground station is not a deception target. On the attacker's port hd1
        # answers 9 for an aircraft holding 8; on the trusted link every node must agree with
        # its own flight controller. This check is the reason the ports were split.
        ("gcs_link_not_deceived",
         all(control[r["pod"]].get("mission_count_agrees") for r in rows)),
        ("gcs_link_count_self_consistent",
         all(control[r["pod"]].get("mission_count") == control[r["pod"]].get("mission_items")
             for r in rows)),
        ("inventory_agrees", not findings),
    ]
    v = fp.verdict(checks)
    ev = fp.write_evidence(f"fanet-f1-{st}", {
        "ts": ts, "unit": "FANET-F1", "pods": pods, "containers": census,
        "nodes": rows, "gcs": gcs, "gcs_control": control, "findings": findings,
        "checks": dict(checks), "verdict": v,
        "gcs_control_note":
            "MAVProxy in swarm-gcs cannot be driven non-interactively (OpenStdin=false, "
            "Tty=false, running under expect/interact). The control results above come from "
            "a MAVLink client run inside the swarm-gcs namespace, not from MAVProxy.",
        "alias_seed": aliases.ALIAS_SEED})

    print(f"\nVERIFY target=fanet-f1 ts={ts}")
    for name, ok in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print(f"EVIDENCE={ev.relative_to(fp.REPO)}"
          + (f" + {gcs['pcap']}" if gcs.get("pcap") else ""))
    print(f"RESULT=FANET-F1:{v}")
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
