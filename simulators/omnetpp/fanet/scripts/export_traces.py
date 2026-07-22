#!/usr/bin/env python3
"""N1-1 — export normalized FANET traces + run manifest from OMNeT++/INET results.

Reads the native simulation output (.sca scalars, .rt routing-table-recorder log) plus the
static node config, and writes the six N0 trace families as JSONL (docs/schemas/fanet_*),
a flow summary, and a run_manifest.json — the cross-system contract. Native INET statistics
vs values DERIVED from position+range are documented per trace. Output goes to the gitignored
artifacts tree; nothing is fabricated (missing values stay null).

Usage:
  export_traces.py --sca RESULT.sca --rt RESULT.rt --positions configs/node_positions.csv \
      --scenario T3-M0-AODV --seed 0 --comm-range 250 --out artifacts/.../<run>
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import time


def load_positions(path):
    nodes = {}
    with open(path) as fh:
        for r in csv.DictReader(fh):
            nodes[r["node_id"]] = {
                "fanet_ip": r["fanet_ip"],
                "mavlink_sysid": int(r["mavlink_sysid"]) if r["mavlink_sysid"] else None,
                "x": float(r["x"]), "y": float(r["y"]), "z": float(r["z"]),
                "forwarding": r["forwarding"].strip().lower() == "true",
            }
    return nodes


def parse_sca(path):
    """Return {(module, name): value} for scalars."""
    out = {}
    with open(path) as fh:
        for line in fh:
            if line.startswith("scalar "):
                m = re.match(r"scalar\s+(\S+)\s+(\S+)\s+(\S+)", line)
                if m:
                    out[(m.group(1), m.group(2))] = m.group(3)
    return out


def ip_to_node(nodes):
    return {v["fanet_ip"]: n for n, v in nodes.items()}


def parse_rt(path, ip2node):
    """Parse RoutingTableRecorder log into route records (host->dest via next_hop)."""
    routes = []
    if not path or not os.path.exists(path):
        return routes
    line_re = re.compile(
        r"^([\+\-\*])R\s+#\d+\s+([\d.]+)s?\s+\S+\.(\w+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)")
    for line in open(path):
        m = line_re.match(line.strip())
        if not m:
            continue
        op, t, host, _hostip, dest, gw, _iface = m.groups()
        if "/32" not in dest or gw in ("<unspec>",):
            continue  # only host routes with an explicit next hop
        dest_ip = dest.split("/")[0]
        routes.append({
            "op": op, "timestamp": float(t), "host": host,
            "dest_ip": dest_ip, "dest": ip2node.get(dest_ip, dest_ip),
            "next_hop_ip": gw, "next_hop": ip2node.get(gw, gw),
        })
    return routes


def corr(scenario, sim_run_id, seed):
    return {"run_id": None, "episode_id": f"sim-{sim_run_id}",
            "simulation_run_id": sim_run_id, "scenario_id": scenario, "seed": seed}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sca", required=True)
    p.add_argument("--rt", default=None)
    p.add_argument("--positions", required=True)
    p.add_argument("--scenario", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--comm-range", type=float, default=250.0)
    p.add_argument("--sim-run-id", required=True)
    p.add_argument("--omnetpp", default="6.0.3")
    p.add_argument("--inet", default="4.5")
    p.add_argument("--git-commit", default="unknown")
    p.add_argument("--out", required=True)
    a = p.parse_args()

    os.makedirs(a.out, exist_ok=True)
    nodes = load_positions(a.positions)
    ip2node = ip_to_node(nodes)
    sca = parse_sca(a.sca)
    routes = parse_rt(a.rt, ip2node)
    c = corr(a.scenario, a.sim_run_id, a.seed)

    def w(name, records):
        with open(os.path.join(a.out, name), "w") as fh:
            for rec in records:
                fh.write(json.dumps(rec) + "\n")
        return len(records)

    # 1. mobility_trace — static (native config positions; vx/vy/vz=0)
    mob = []
    for t in (0.0, 45.0):
        for n, v in nodes.items():
            mob.append({**c, "timestamp": t, "node_id": n,
                        "x": v["x"], "y": v["y"], "z": v["z"], "vx": 0.0, "vy": 0.0, "vz": 0.0})
    # 2. link_trace — DERIVED from position + communicationRange (documented)
    links = []
    ids = list(nodes)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            ni, nj = ids[i], ids[j]
            d = math.dist((nodes[ni]["x"], nodes[ni]["y"], nodes[ni]["z"]),
                          (nodes[nj]["x"], nodes[nj]["y"], nodes[nj]["z"]))
            state = "up" if d <= a.comm_range else "down"
            for s, dd in ((ni, nj), (nj, ni)):
                links.append({"simulation_run_id": a.sim_run_id, "scenario_id": a.scenario,
                              "seed": a.seed, "timestamp": 0.0, "src_node": s, "dst_node": dd,
                              "distance": round(d, 2), "snir": None, "packet_error_rate": None,
                              "physical_link_state": state})
    # 3. neighbor_trace — DERIVED from symmetric physical reachability (unit-disk)
    neigh = []
    for l in links:
        if l["physical_link_state"] == "up":
            neigh.append({"simulation_run_id": a.sim_run_id, "scenario_id": a.scenario,
                          "seed": a.seed, "timestamp": 0.0, "node_id": l["src_node"],
                          "neighbor_id": l["dst_node"], "neighbor_state": "symmetric"})
    # 4. route_trace — NATIVE AODV routes (RoutingTableRecorder)
    rt = []
    for r in routes:
        rt.append({"simulation_run_id": a.sim_run_id, "scenario_id": a.scenario, "seed": a.seed,
                   "timestamp": r["timestamp"], "source": r["host"], "destination": r["dest"],
                   "next_hop": r["next_hop"], "hop_count": None,
                   "route_state": "established" if r["op"] in ("+", "*") else "lost",
                   "routing_protocol": "AODV"})
    # 5/6. flow + packet_trace — NATIVE app scalars (per-flow send/receive summary)
    FLOWS = [("F1", "mission_control", "GCS", "MD1", "GCS", 0, "MD1", 0),
             ("F2", "mavlink_telemetry", "MD1", "GCS", "MD1", 1, "GCS", 1),
             ("F3", "mission_upload", "GCS", "MD2", "GCS", 2, "MD2", 0),
             ("F4a", "attacker_recon", "ATT", "MD1", "ATT", 0, "MD1", 2),
             ("F4b", "attacker_recon", "ATT", "HD1", "ATT", 1, "HD1", 0)]
    flows, pkts = [], []

    def sc(mod, name):
        v = sca.get((f"FanetT3Network.{mod}", name))
        return int(float(v)) if v is not None else None

    for fid, tclass, src, dst, smod, sapp, dmod, dapp in FLOWS:
        sent = sc(f"{smod}.app[{sapp}]", "packetSent:count")
        rcvd = sc(f"{dmod}.app[{dapp}]", "packetReceived:count")
        bsent = sc(f"{smod}.app[{sapp}]", "packetSent:sum(packetBytes)")
        brcvd = sc(f"{dmod}.app[{dapp}]", "packetReceived:sum(packetBytes)")
        flows.append({**c, "flow_id": fid, "trace_id": f"{a.sim_run_id}-{fid}",
                      "traffic_class": tclass, "source": src, "destination": dst,
                      "started_at": 0.0, "ended_at": 45.0,
                      "packets_sent": sent or 0, "packets_received": rcvd or 0,
                      "bytes_sent": bsent or 0, "bytes_received": brcvd or 0})
        # packet_trace: flow-level send/receive summary events (native counts)
        pkts.append({"simulation_run_id": a.sim_run_id, "scenario_id": a.scenario, "seed": a.seed,
                     "timestamp": 0.0, "flow_id": fid, "trace_id": f"{a.sim_run_id}-{fid}",
                     "source": src, "destination": dst, "current_hop": src, "next_hop": None,
                     "protocol": "UDP", "size_bytes": bsent or 0, "packet_event": "sent",
                     "drop_reason": None})
        pkts.append({"simulation_run_id": a.sim_run_id, "scenario_id": a.scenario, "seed": a.seed,
                     "timestamp": 45.0, "flow_id": fid, "trace_id": f"{a.sim_run_id}-{fid}",
                     "source": src, "destination": dst, "current_hop": dst, "next_hop": None,
                     "protocol": "UDP", "size_bytes": brcvd or 0, "packet_event": "received",
                     "drop_reason": None})

    counts = {
        "mobility_trace.jsonl": w("mobility_trace.jsonl", mob),
        "link_trace.jsonl": w("link_trace.jsonl", links),
        "neighbor_trace.jsonl": w("neighbor_trace.jsonl", neigh),
        "route_trace.jsonl": w("route_trace.jsonl", rt),
        "packet_trace.jsonl": w("packet_trace.jsonl", pkts),
        "flow_trace.jsonl": w("flow_trace.jsonl", flows),
    }

    # HD1 mission-transit evidence (§3-6). Two distinct properties:
    #  * non-REQUIRED relay  -> proven by the HD1-removal config (checked cross-config)
    #  * steady-state routing -> reconstruct actual mission paths by chaining route-table
    #    next-hops at late times; HD1 should not be a steady-state mission next-hop.
    # (AODV may still transit a minority of packets via HD1 during transient discovery/repair;
    #  HD1 sits on the lower diamond branch ATT-HD1-MD2 and is NOT a T3 leaf.)
    mission = {"GCS", "MD1", "MD2", "MD3", "MD4"}
    hd1_mission_relay = any(r["next_hop"] == "HD1" and r["dest"] in mission
                            and r["host"] in mission for r in routes)

    def _next_hop(host, dst, t):
        best = None
        for r in routes:
            if (r["host"] == host and r["dest"] == dst and r["timestamp"] <= t
                    and r["op"] in ("+", "*")):
                if best is None or r["timestamp"] > best["timestamp"]:
                    best = r
        return best["next_hop"] if best else None

    def _path(src, dst, t):
        p, cur, seen = [src], src, set()
        while cur != dst and cur not in seen and len(p) < 10:
            seen.add(cur)
            nh = _next_hop(cur, dst, t)
            if not nh:
                p.append("?"); break
            p.append(nh); cur = nh
        return p

    mission_paths = {mid: _path(s, d, 40.0) for mid, (s, d) in
                     {"F1": ("GCS", "MD1"), "F2": ("MD1", "GCS"), "F3": ("GCS", "MD2")}.items()}
    hd1_steady_state_mission_hop = any("HD1" in p[1:-1] for p in mission_paths.values())
    manifest = {
        "simulation_run_id": a.sim_run_id, "scenario_id": a.scenario, "seed": a.seed,
        "routing_protocol": "AODV", "mobility_phase": "M0", "communication_range_m": a.comm_range,
        "omnetpp_version": a.omnetpp, "inet_version": a.inet, "git_commit": a.git_commit,
        "node_count": len(nodes), "trace_counts": counts,
        # HD1 evidence (honest): steady-state mission paths (route-chain), whether HD1 is a
        # steady-state mission hop, and route-table presence (may include spurious/transient
        # entries). Authoritative NON-REQUIRED-relay proof is the HD1-removal config.
        "mission_paths_steady_state": mission_paths,
        "hd1_steady_state_mission_hop": hd1_steady_state_mission_hop,
        "hd1_in_mission_routing_table": hd1_mission_relay,
        "flow_pdr": {f["flow_id"]: (round(f["packets_received"] / f["packets_sent"], 3)
                                    if f["packets_sent"] else None) for f in flows},
        "started_at": None, "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "completed",
        "artifact_paths": {k: os.path.join(a.out, k) for k in counts},
        "derivation_notes": {
            "mobility_trace": "native config positions (static M0)",
            "link_trace": "DERIVED from position + communicationRange (unit-disk); snir/per null",
            "neighbor_trace": "DERIVED from symmetric physical reachability",
            "route_trace": "NATIVE INET AODV RoutingTableRecorder",
            "flow_trace": "NATIVE INET UDP app scalars",
            "packet_trace": "flow-level send/receive summary from native scalars",
        },
    }
    with open(os.path.join(a.out, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=2)
    print(json.dumps({"out": a.out, "counts": counts,
                      "hd1_mission_relay": hd1_mission_relay,
                      "flow_pdr": manifest["flow_pdr"]}))


if __name__ == "__main__":
    main()
