#!/usr/bin/env python3
"""Minimum FANET environment replay: DVD GPS mobility + IEEE 802.11 ad hoc + AODV.

Generates the OMNeT fragment (BonnMotion mobility from the validated GPS trace, plus one
single-fire UdpBasicApp per measured mission message), runs the configured seeds, and
computes only the metrics the minimum environment allows: PDR, delay (mean/median/p95) and a
descriptive connectivity summary.

No model comparison, no parameter sweep, no tuning. Nothing here sets a radio parameter; they
all live in simulators/omnetpp/fanet/fanet_env.ini.

Usage: fanet_env_replay.py <run_dir> <env_out_dir> [--seeds 7,11,23] [--limit 0]
"""
from __future__ import annotations
import argparse, collections, csv, glob, hashlib, itertools, json, math, os, re, subprocess, sys

REPO = "/home/user/honeydrone"
FANET = f"{REPO}/simulators/omnetpp/fanet"
OPP, INET = "/home/user/omnetpp-6.0.3", "/home/user/inet4.5"

# Effective free-space range of the configured link, derived analytically from the ini values
# (NOT tuned, and NOT a measured quantity): Pt = 2 mW = 3.01 dBm, Ieee80211ScalarRadio default
# sensitivity -85 dBm, 2.412 GHz -> lambda 0.1243 m. Budget 88.01 dB over FreeSpacePathLoss
# gives d = lambda/(4*pi) * 10^(88.01/20). Used ONLY for the descriptive connectivity summary.
TX_DBM, SENS_DBM, FREQ_HZ = 3.01, -85.0, 2.412e9


def free_space_range_m():
    lam = 299792458.0 / FREQ_HZ
    return lam / (4 * math.pi) * 10 ** ((TX_DBM - SENS_DBM) / 20.0)


def sha256(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def node_index_map(nodes_json=f"{REPO}/config/mission_nodes.json"):
    cfg = json.load(open(nodes_json))
    order = sorted(cfg["nodes"], key=lambda n: n["sysid"])
    return {n["node_id"]: i for i, n in enumerate(order)}


def sched_port(dst_i, src_i, typ, types):
    return 6000 + dst_i * 100 + src_i * 10 + types.index(typ)


def gen_fragment(sched_rows, val, out_ini, appmap_path, idx_of):
    types = ["heartbeat", "mission_phase", "position_summary", "neighbor_status"]
    lines = ["# AUTO-GENERATED: DVD GPS mobility + measured mission-message replay",
             "# positions come from the flight controllers; this file defines no coordinate"]

    # mobility: one BonnMotion file per node, constraint area from the trace extent
    xs, ys, zs = [], [], []
    for r in csv.DictReader(open(f"{os.path.dirname(appmap_path)}/uav_position_trace.csv")) \
            if False else []:
        pass
    ox, oy = val["bonnmotion_offset_x_m"], val["bonnmotion_offset_y_m"]
    for node, rel in sorted(val["bonnmotion_files"].items()):
        toks = open(f"{REPO}/{rel}").read().split()
        xs += [float(t) for t in toks[1::4]]
        ys += [float(t) for t in toks[2::4]]
        zs += [float(t) for t in toks[3::4]]
        i = int(re.search(r"\[(\d+)\]", node).group(1))
        lines.append(f'*.uavNode[{i}].mobility.traceFile = "{REPO}/{rel}"')
    pad = 100.0
    lines += [f"**.mobility.constraintAreaMinX = 0m",
              f"**.mobility.constraintAreaMinY = 0m",
              f"**.mobility.constraintAreaMinZ = 0m",
              f"**.mobility.constraintAreaMaxX = {max(xs)+pad:.0f}m",
              f"**.mobility.constraintAreaMaxY = {max(ys)+pad:.0f}m",
              f"**.mobility.constraintAreaMaxZ = {max(zs)+pad:.0f}m"]

    # applications: one single-fire UdpBasicApp per measured message, shared sink per flow
    send_by = collections.defaultdict(list)
    flows = set()
    for r in sched_rows:
        send_by[idx_of[r["source_node"]]].append(r)
        flows.add((idx_of[r["destination_node"]], idx_of[r["source_node"]], r["message_type"]))
    sinks_by = collections.defaultdict(list)
    for f in sorted(flows):
        sinks_by[f[0]].append(f)
    appmap = {}
    for i in range(5):
        apps = []
        for (d, s, t) in sinks_by.get(i, []):
            p = sched_port(d, s, t, types)
            appmap.setdefault(str(i), {})[str(len(apps))] = {"role": "sink", "src": s,
                                                             "type": t, "port": p}
            apps.append(("UdpSink", {"localPort": p}))
        for r in send_by.get(i, []):
            st = float(r["send_time_ms"]) / 1000.0
            p = sched_port(idx_of[r["destination_node"]], i, r["message_type"], types)
            apps.append(("UdpBasicApp", {
                "destAddresses": f"uavNode[{idx_of[r['destination_node']]}]",
                "destPort": p, "messageLength": f"{int(r['payload_size_bytes'])}B",
                "sendInterval": "100000s", "startTime": f"{max(0.0, st):.6f}s",
                "stopTime": f"{max(0.0, st) + 0.0005:.6f}s"}))
        lines.append(f"*.uavNode[{i}].numApps = {len(apps)}")
        for ai, (typ, params) in enumerate(apps):
            lines.append(f'*.uavNode[{i}].app[{ai}].typename = "{typ}"')
            for k, v in params.items():
                lines.append(f'*.uavNode[{i}].app[{ai}].{k} = ' +
                             (f'"{v}"' if k == "destAddresses" else str(v)))
    lines.append("**.app[*].endToEndDelay:vector.result-recording-modes = all")
    open(out_ini, "w").write("\n".join(lines) + "\n")
    json.dump({"appmap": appmap}, open(appmap_path, "w"))
    return len(sched_rows), len(flows), (max(xs) + pad, max(ys) + pad, max(zs) + pad)


def connectivity(val, t_ms_list, rng_m):
    """Descriptive only: component count / reachable-pair ratio sampled over the window."""
    per = {}
    for node, rel in val["bonnmotion_files"].items():
        i = int(re.search(r"\[(\d+)\]", node).group(1))
        toks = open(f"{REPO}/{rel}").read().split()
        per[i] = [(float(toks[k]), float(toks[k + 1]), float(toks[k + 2]), float(toks[k + 3]))
                  for k in range(0, len(toks), 4)]

    def pos_at(i, t_s):
        seq = per[i]
        if t_s <= seq[0][0]:
            return seq[0][1:]
        if t_s >= seq[-1][0]:
            return seq[-1][1:]
        for k in range(len(seq) - 1):
            if seq[k][0] <= t_s <= seq[k + 1][0]:
                a, b = seq[k], seq[k + 1]
                f = (t_s - a[0]) / max(1e-9, b[0] - a[0])
                return tuple(a[1 + j] + f * (b[1 + j] - a[1 + j]) for j in range(3))
        return seq[-1][1:]

    comps, ratios, edge_sets, direct, multi = [], [], [], [], []
    for t_s in t_ms_list:
        P = {i: pos_at(i, t_s) for i in per}
        adj = {i: set() for i in per}
        for a, b in itertools.combinations(sorted(per), 2):
            if math.dist(P[a], P[b]) <= rng_m:
                adj[a].add(b); adj[b].add(a)
        seen, c = set(), 0
        for n in per:
            if n in seen:
                continue
            c += 1; st = [n]
            while st:
                x = st.pop(); seen.add(x); st += [y for y in adj[x] if y not in seen]
        reach = 0; d1 = 0; dm = 0
        for s in per:
            dist = {s: 0}; q = [s]
            while q:
                x = q.pop(0)
                for y in adj[x]:
                    if y not in dist:
                        dist[y] = dist[x] + 1; q.append(y)
            for t in per:
                if t == s:
                    continue
                if t in dist:
                    reach += 1
                    if dist[t] == 1: d1 += 1
                    else: dm += 1
        comps.append(c); ratios.append(reach / 20.0); direct.append(d1); multi.append(dm)
        edge_sets.append(frozenset(frozenset((a, b)) for a in adj for b in adj[a]))
    changes = sum(1 for a, b in zip(edge_sets, edge_sets[1:]) if a != b)
    return {"component_count_min": min(comps), "component_count_max": max(comps),
            "component_count_mode": collections.Counter(comps).most_common(1)[0][0],
            "reachable_pair_ratio_min": round(min(ratios), 4),
            "reachable_pair_ratio_mean": round(sum(ratios) / len(ratios), 4),
            "direct_pairs_mean": round(sum(direct) / len(direct), 2),
            "multihop_pairs_mean": round(sum(multi) / len(multi), 2),
            "topology_change_count": changes,
            "range_m_used": round(rng_m, 1), "samples": len(t_ms_list)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir"); ap.add_argument("env_out")
    ap.add_argument("--seeds", default="7,11,23")
    ap.add_argument("--limit", type=float, default=0.0, help="0 = derive from the schedule")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",")]
    W = "/tmp/fanet_env"; os.makedirs(f"{W}/results", exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = f"{OPP}/bin:" + env.get("PATH", "")
    env["LD_LIBRARY_PATH"] = f"{OPP}/lib:{INET}/src:" + env.get("LD_LIBRARY_PATH", "")
    env["OMNETPP_ROOT"] = OPP
    env["OMNETPP_IMAGE_PATH"] = f"{OPP}/images;{INET}/images"

    sched_path = f"{a.run_dir}/omnet_mission_schedule.csv"
    val = json.load(open(f"{a.env_out}/position_trace_validation.json"))
    if not val["validation_pass"]:
        sys.exit("GPS_TRACE_INVALID: refusing to replay")
    sched = list(csv.DictReader(open(sched_path)))
    idx_of = node_index_map()

    n, nflows, area = gen_fragment(sched, val, f"{W}/env.ini", f"{a.env_out}/appmap.json", idx_of)
    last_send = max(float(r["send_time_ms"]) for r in sched) / 1000.0
    limit = a.limit or math.ceil(last_send + 12.0)
    rng = free_space_range_m()
    print(f"[env] {n} messages, {nflows} sink flows, area={area[0]:.0f}x{area[1]:.0f}x{area[2]:.0f} m, "
          f"sim-time-limit={limit}s, derived free-space range={rng:.0f} m")

    rows = []
    for seed in seeds:
        ini = f"{W}/run_s{seed}.ini"
        open(ini, "w").write(f"[Config FANET-ENV]\nsim-time-limit = {limit}s\n"
                             + open(f"{W}/env.ini").read())
        for o in glob.glob(f"{W}/results/FANET-ENV-*"):
            os.remove(o)
        log = f"{W}/log_s{seed}.txt"
        with open(log, "w") as lf:
            subprocess.run(["opp_run", "-l", f"{INET}/src/libINET.so",
                            "-n", f"ned:{INET}/src", "-u", "Cmdenv", "-c", "FANET-ENV",
                            "-r", "0", f"--seed-set={seed}", f"--result-dir={W}/results",
                            "fanet_env.ini", ini],
                           cwd=FANET, stdout=lf, stderr=subprocess.STDOUT, env=env, timeout=3600)
        txt = open(log).read()
        if "Error" in txt or "<!> Error" in txt:
            print("  [error]", [l for l in txt.splitlines() if "rror" in l][:3])
        rx = sum(int(m.split()[-2]) for m in
                 re.findall(r'app\[\d+\]: received \d+ packets', txt))
        vec = sorted(glob.glob(f"{W}/results/FANET-ENV-*.vec"), key=os.path.getmtime)
        delays = []
        if vec:
            vc = f"{W}/vec_s{seed}.csv"
            subprocess.run(["opp_scavetool", "export", "-T", "v", "-f",
                            'name=~"endToEndDelay:vector"', "-F", "CSV-R", "-o", vc, vec[-1]],
                           cwd=FANET, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            for row in csv.DictReader(open(vc)):
                if "endToEndDelay" in (row.get("name") or ""):
                    delays += [float(x) * 1000 for x in (row.get("vecvalue") or "").split()]
        d = sorted(delays)
        trunc = "100% completed" in txt and rx < n
        rows.append({
            "run_id": os.path.basename(a.run_dir), "seed": seed,
            "offered_packets": n, "received_packets": rx,
            "PDR": round(rx / n, 4) if n else "",
            "mean_delay_ms": round(sum(d) / len(d), 3) if d else "",
            "median_delay_ms": round(d[len(d) // 2], 3) if d else "",
            "p95_delay_ms": round(d[int(round(0.95 * (len(d) - 1)))], 3) if d else "",
            "simulation_truncation": "verified_none" if not trunc else "possible",
            "run_valid": bool(vec) and rx > 0,
        })
        print(f"  seed {seed}: PDR={rows[-1]['PDR']} rx={rx}/{n} "
              f"mean={rows[-1]['mean_delay_ms']}ms median={rows[-1]['median_delay_ms']}ms "
              f"p95={rows[-1]['p95_delay_ms']}ms")

    ts = [float(r["send_time_ms"]) / 1000.0 for r in sched]
    grid = [min(ts) + i * (max(ts) - min(ts)) / 40.0 for i in range(41)]
    conn = connectivity(val, grid, rng)
    for r in rows:
        r["connected_component_count"] = conn["component_count_mode"]
        r["reachable_pair_ratio"] = conn["reachable_pair_ratio_mean"]
    with open(f"{a.env_out}/fanet_seed_results.csv", "w", newline="") as f:
        cols = ["run_id", "seed", "offered_packets", "received_packets", "PDR",
                "mean_delay_ms", "median_delay_ms", "p95_delay_ms",
                "connected_component_count", "reachable_pair_ratio",
                "simulation_truncation", "run_valid"]
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in cols})
    json.dump(conn, open(f"{a.env_out}/connectivity_summary.json", "w"), indent=2)
    print(f"[env] connectivity: components={conn['component_count_min']}..{conn['component_count_max']} "
          f"reachable_pair_ratio={conn['reachable_pair_ratio_mean']} "
          f"direct={conn['direct_pairs_mean']} multihop={conn['multihop_pairs_mean']} "
          f"topology_changes={conn['topology_change_count']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
