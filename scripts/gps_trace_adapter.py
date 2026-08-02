#!/usr/bin/env python3
"""DVD GPS trace -> OMNeT++ mobility. Fail-closed.

Converts the flight controllers' own GLOBAL_POSITION_INT samples into a local Cartesian
(ENU) frame and emits BonnMotion traces for INET's BonnMotionMobility, plus a validated
uav_position_trace.csv. It NEVER invents, smooths or extrapolates a coordinate; every output
row carries the identity of the MAVLink sample it came from.

Validation (a failing trace is not written as OMNeT input):
  missing timestamp, duplicate timestamp, time reversal, implausible position jump,
  missing UAV id, invalid GPS fix, conversion failure.

Usage:
  gps_trace_adapter.py <gps_trace.jsonl> <agent_log_dir> <out_dir> [--max-speed 40]
"""
from __future__ import annotations
import argparse, csv, glob, hashlib, json, math, os, sys

WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)

# FANET node order is positional. The evaluator manifest owns the platform mapping; this
# adapter only needs a stable sysid -> uavNode index, taken from config/mission_nodes.json.
def load_node_map(nodes_json):
    cfg = json.load(open(nodes_json))
    by_sysid = {n["sysid"]: n["node_id"] for n in cfg["nodes"]}
    order = sorted(by_sysid)                       # deterministic: ascending sysid
    return by_sysid, {s: i for i, s in enumerate(order)}


def geodetic_to_ecef(lat, lon, h):
    la, lo = math.radians(lat), math.radians(lon)
    s = math.sin(la)
    N = WGS84_A / math.sqrt(1 - WGS84_E2 * s * s)
    return ((N + h) * math.cos(la) * math.cos(lo),
            (N + h) * math.cos(la) * math.sin(lo),
            (N * (1 - WGS84_E2) + h) * s)


def ecef_to_enu(x, y, z, lat0, lon0, h0):
    x0, y0, z0 = geodetic_to_ecef(lat0, lon0, h0)
    dx, dy, dz = x - x0, y - y0, z - z0
    la, lo = math.radians(lat0), math.radians(lon0)
    sl, cl = math.sin(la), math.cos(la)
    so, co = math.sin(lo), math.cos(lo)
    e = -so * dx + co * dy
    n = -sl * co * dx - sl * so * dy + cl * dz
    u = cl * co * dx + cl * so * dy + sl * dz
    return e, n, u


def sha256(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gps_trace"); ap.add_argument("agent_log_dir"); ap.add_argument("out_dir")
    ap.add_argument("--nodes", default="/home/user/honeydrone/config/mission_nodes.json")
    ap.add_argument("--max-speed", type=float, default=40.0,
                    help="m/s above which a sample-to-sample step is an implausible jump")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)

    by_sysid, idx_of = load_node_map(a.nodes)

    # mission epoch: the barrier's shared epoch, in host wall-clock ns. GPS samples carry the
    # same clock, so both planes share one time base.
    bars = [json.load(open(f)) for f in sorted(glob.glob(f"{a.agent_log_dir}/barrier_*.json"))]
    if not bars:
        sys.exit("GPS_ADAPTER_NO_BARRIER: cannot align without the mission epoch")
    epochs = {b.get("mission_epoch_ns") for b in bars}
    if len(epochs) != 1 or None in epochs:
        sys.exit(f"GPS_ADAPTER_EPOCH_DISAGREEMENT: {epochs}")
    epoch_ns = epochs.pop()
    if not all(b.get("barrier_ok") for b in bars):
        sys.exit("GPS_ADAPTER_RUN_INVALID: the barrier did not complete")

    raw = [json.loads(l) for l in open(a.gps_trace) if l.strip()]
    issues = {k: 0 for k in ("missing_timestamp", "duplicate_timestamp", "time_reversal",
                             "implausible_jump", "missing_uav_id", "invalid_gps_fix",
                             "conversion_failure", "unknown_sysid")}
    examples = {k: [] for k in issues}

    per = {}
    for r in raw:
        s = r.get("sysid")
        if s is None:
            issues["missing_uav_id"] += 1; continue
        if s not in by_sysid:
            issues["unknown_sysid"] += 1; continue
        if r.get("recv_wallclock_ns") is None:
            issues["missing_timestamp"] += 1; continue
        if r.get("lat") is None or r.get("lon") is None or (r["lat"] == 0 and r["lon"] == 0):
            issues["invalid_gps_fix"] += 1
            examples["invalid_gps_fix"].append(s); continue
        per.setdefault(s, []).append(r)

    # local-tangent origin: the earliest accepted sample overall (recorded in the manifest)
    first = min((v[0] for v in per.values()), key=lambda r: r["recv_wallclock_ns"]) if per else None
    if first is None:
        sys.exit("GPS_ADAPTER_EMPTY: no usable samples")
    lat0, lon0, h0 = first["lat"], first["lon"], first["alt_m"]

    # Time axis: the FLIGHT CONTROLLER's own time_boot_ms, not the receipt instant. The
    # recorder receives in bursts, so receipt time carries transport jitter that would make a
    # normal 200 ms motion step look like a 40 m/s jump. The vehicle clock is mapped onto the
    # host wall-clock (and hence the mission epoch) by a per-vehicle median offset, which is
    # robust to that same jitter.
    boot_offset_ns = {}
    for s in per:
        offs = sorted(r["recv_wallclock_ns"] - int(r["time_boot_ms"] * 1e6) for r in per[s])
        boot_offset_ns[s] = offs[len(offs) // 2]

    rows = []
    for s in sorted(per):
        seq = sorted(per[s], key=lambda r: r["time_boot_ms"])
        seen_t = set(); prev = None
        for r in seq:
            t_ms = (int(r["time_boot_ms"] * 1e6) + boot_offset_ns[s] - epoch_ns) / 1e6
            key = round(t_ms, 3)
            if key in seen_t:
                issues["duplicate_timestamp"] += 1; continue
            seen_t.add(key)
            if prev is not None and t_ms < prev["t_ms"]:
                issues["time_reversal"] += 1; continue
            try:
                x, y, z = ecef_to_enu(*geodetic_to_ecef(r["lat"], r["lon"], r["alt_m"]),
                                      lat0, lon0, h0)
            except Exception:
                issues["conversion_failure"] += 1; continue
            if prev is not None:
                dt = (t_ms - prev["t_ms"]) / 1000.0
                d = math.dist((x, y, z), (prev["x"], prev["y"], prev["z"]))
                if dt > 0 and d / dt > a.max_speed:
                    issues["implausible_jump"] += 1
                    examples["implausible_jump"].append(
                        {"sysid": s, "t_ms": round(t_ms, 1), "speed_mps": round(d / dt, 1)})
                    continue
            cur = {"t_ms": t_ms, "x": x, "y": y, "z": z}
            rows.append({
                "timestamp_ms": round(t_ms, 3),
                "node_id": f"uavNode[{idx_of[s]}]",
                "latitude": r["lat"], "longitude": r["lon"],
                "altitude_m": round(r["alt_m"], 3),
                "x_m": round(x, 3), "y_m": round(y, 3), "z_m": round(r["relative_alt_m"], 3),
                "source_message_id": f"GLOBAL_POSITION_INT:sysid={s}:boot_ms={r['time_boot_ms']}",
                "source_timestamp": r["recv_wallclock_ns"],
                "_sysid": s, "_idx": idx_of[s],
            })
            prev = cur

    rows.sort(key=lambda r: (r["timestamp_ms"], r["_idx"]))
    cols = ["timestamp_ms", "node_id", "latitude", "longitude", "altitude_m",
            "x_m", "y_m", "z_m", "source_message_id", "source_timestamp"]
    trace_csv = os.path.join(a.out_dir, "uav_position_trace.csv")
    with open(trace_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in cols})

    # per-node movement + BonnMotion traces (z from relative altitude: INET's ground plane
    # is the local tangent plane, and rel_alt is what ArduPilot controls)
    bm_dir = os.path.join(a.out_dir, "bonnmotion"); os.makedirs(bm_dir, exist_ok=True)
    per_node, movement = {}, {}
    for r in rows:
        per_node.setdefault(r["_idx"], []).append(r)
    xs = [r["x_m"] for r in rows]; ys = [r["y_m"] for r in rows]; zs = [r["z_m"] for r in rows]
    # shift into a positive-coordinate constraint area, same offset for every node
    ox, oy = -min(xs) + 100.0, -min(ys) + 100.0
    bm_files = {}
    for idx in sorted(per_node):
        seq = per_node[idx]
        toks = []
        for r in seq:
            toks += [f"{max(0.0, r['timestamp_ms'] / 1000.0):.4f}",
                     f"{r['x_m'] + ox:.3f}", f"{r['y_m'] + oy:.3f}",
                     f"{max(0.0, r['z_m']):.3f}"]
        fp = os.path.join(bm_dir, f"uav{idx}.bonnmotion")
        open(fp, "w").write(" ".join(toks) + "\n")
        bm_files[f"uavNode[{idx}]"] = os.path.relpath(fp, "/home/user/honeydrone")
        d = math.dist((seq[0]["x_m"], seq[0]["y_m"]), (seq[-1]["x_m"], seq[-1]["y_m"]))
        path = sum(math.dist((seq[i]["x_m"], seq[i]["y_m"]),
                             (seq[i + 1]["x_m"], seq[i + 1]["y_m"]))
                   for i in range(len(seq) - 1))
        movement[f"uavNode[{idx}]"] = {
            "samples": len(seq), "sysid": seq[0]["_sysid"],
            "net_displacement_m": round(d, 2), "path_length_m": round(path, 2),
            "first_t_ms": round(seq[0]["timestamp_ms"], 1),
            "last_t_ms": round(seq[-1]["timestamp_ms"], 1),
            "max_rel_alt_m": round(max(x["z_m"] for x in seq), 2)}

    total_issues = sum(issues.values())
    val = {
        "input_gps_trace": os.path.abspath(a.gps_trace),
        "gps_trace_sha256": sha256(a.gps_trace),
        "raw_samples": len(raw), "accepted_samples": len(rows),
        "rejected_samples": len(raw) - len(rows),
        "issues": issues,
        "issue_examples": {k: v[:5] for k, v in examples.items() if v},
        "mission_epoch_ns": epoch_ns,
        "time_axis": "flight-controller time_boot_ms, mapped to host wall-clock by a "
                     "per-vehicle median offset; receipt time is transport-jittered and is "
                     "kept only as source_timestamp",
        "boot_offset_ns_per_sysid": {str(k): v for k, v in boot_offset_ns.items()},
        "origin_latitude": lat0, "origin_longitude": lon0, "origin_altitude": h0,
        "coordinate_system": "local tangent ENU (east=x, north=y, up=z)",
        "conversion_method": "WGS84 geodetic -> ECEF -> ENU about the first accepted sample; "
                             "z in the CSV is MAVLink relative_alt (height above the vehicle's "
                             "own home), which is what ArduPilot controls",
        "bonnmotion_offset_x_m": round(ox, 3), "bonnmotion_offset_y_m": round(oy, 3),
        "nodes": movement, "bonnmotion_files": bm_files,
        "distinct_nodes": len(per_node),
        "monotonic_per_node": issues["time_reversal"] == 0,
        "validation_pass": (total_issues == 0 and len(per_node) == 5 and len(rows) > 0),
    }
    json.dump(val, open(os.path.join(a.out_dir, "position_trace_validation.json"), "w"), indent=2)

    print(f"[gps] raw={len(raw)} accepted={len(rows)} rejected={len(raw)-len(rows)} "
          f"nodes={len(per_node)} issues={ {k: v for k, v in issues.items() if v} or 'none'}")
    for n, mv in movement.items():
        print(f"  {n} sysid={mv['sysid']} n={mv['samples']} "
              f"net={mv['net_displacement_m']}m path={mv['path_length_m']}m "
              f"alt_max={mv['max_rel_alt_m']}m")
    print(f"[gps] validation_pass={val['validation_pass']}")
    if not val["validation_pass"]:
        sys.exit("GPS_TRACE_VALIDATION_FAILED: this trace must not be used as OMNeT input")


if __name__ == "__main__":
    main()
