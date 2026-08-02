#!/usr/bin/env python3
"""N1-2 — convert a REAL DVD/ArduPilot trajectory (trajectory_recorder JSONL) into an
OMNeT++/INET replay mobility trace + a normalized design-stage mobility trace.

Trajectory authority is ArduPilot: this only transforms recorded GLOBAL_POSITION_INT into
the FANET ENU frame. It NEVER modifies flight state. WGS84->ENU uses proper ECEF with the
first fix as the local-tangent origin; the result is cross-checked against ArduPilot's own
LOCAL_POSITION_NED (independent EKF local frame) and the max discrepancy is reported — if the
geodetic transform is wrong this surfaces it instead of silently shipping bad positions.

The node's static FANET formation position (from node_positions.csv) is added so the moving
node starts AT its formation slot and the recorded displacement carries it through the mesh.
Output for INET is BonnMotion 3D format (one whitespace line: t x y z t x y z ...), consumed
by BonnMotionMobility with linear interpolation between samples (INET's own default).

Usage:
  dvd_trace_to_mobility.py <recorder.jsonl> <node_id> <positions.csv> <out_dir> \
      [--t0 REAL_S] [--t-scale S] [--sim-offset SIM_S]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import pathlib
import sys

_A = 6378137.0                      # WGS84 semi-major axis (m)
_F = 1.0 / 298.257223563
_E2 = _F * (2 - _F)


def _geodetic_to_ecef(lat_deg, lon_deg, h):
    lat, lon = math.radians(lat_deg), math.radians(lon_deg)
    s = math.sin(lat)
    n = _A / math.sqrt(1 - _E2 * s * s)
    return ((n + h) * math.cos(lat) * math.cos(lon),
            (n + h) * math.cos(lat) * math.sin(lon),
            (n * (1 - _E2) + h) * s)


def _ecef_to_enu(x, y, z, lat0_deg, lon0_deg, x0, y0, z0):
    lat0, lon0 = math.radians(lat0_deg), math.radians(lon0_deg)
    dx, dy, dz = x - x0, y - y0, z - z0
    sl, cl = math.sin(lon0), math.cos(lon0)
    sp, cp = math.sin(lat0), math.cos(lat0)
    east = -sl * dx + cl * dy
    north = -sp * cl * dx - sp * sl * dy + cp * dz
    up = cp * cl * dx + cp * sl * dy + sp * dz
    return east, north, up


def convert(recorder_jsonl, node_id, positions_csv, out_dir,
            t0_real=0.0, t_scale=1.0, sim_offset=0.0):
    rows = [json.loads(li) for li in pathlib.Path(recorder_jsonl).read_text().splitlines() if li.strip()]
    fixes = [r for r in rows if r.get("latitude_deg") is not None]
    if not fixes:
        raise SystemExit("no GLOBAL_POSITION_INT fixes in %s" % recorder_jsonl)

    with pathlib.Path(positions_csv).open() as _pf:
        pos = {r["node_id"]: r for r in csv.DictReader(_pf)}
    if node_id not in pos:
        raise SystemExit("node %s not in %s" % (node_id, positions_csv))
    fx0, fy0 = float(pos[node_id]["x"]), float(pos[node_id]["y"])
    fz0 = float(pos[node_id]["z"])

    o = fixes[0]
    x0, y0, z0 = _geodetic_to_ecef(o["latitude_deg"], o["longitude_deg"], o["absolute_altitude_m"])
    lat0, lon0 = o["latitude_deg"], o["longitude_deg"]

    samples, normalized = [], []
    max_xy_err = 0.0
    n_checked = 0
    for r in fixes:
        t_real = r["monotonic_elapsed_ms"] / 1000.0
        if t_real < t0_real:
            continue
        x, y, z = _geodetic_to_ecef(r["latitude_deg"], r["longitude_deg"], r["absolute_altitude_m"])
        east, north, up = _ecef_to_enu(x, y, z, lat0, lon0, x0, y0, z0)
        # cross-check against ArduPilot's own LOCAL_POSITION_NED, when present
        if r.get("local_north_m") is not None:
            ex = abs(east - r["local_east_m"]) + abs(north - r["local_north_m"])
            max_xy_err = max(max_xy_err, ex)
            n_checked += 1
        t_sim = round(sim_offset + (t_real - t0_real) * t_scale, 3)
        # FANET-frame absolute position: formation slot + recorded horizontal displacement.
        # z held at the formation plane (planar T3 abstraction; real vertical is a ~constant hover).
        fx, fy, fz = round(fx0 + east, 3), round(fy0 + north, 3), fz0
        samples.append((t_sim, fx, fy, fz))
        normalized.append({"trace_type": "mobility_trace", "node_id": node_id,
                           "sim_time_s": t_sim, "x": fx, "y": fy, "z": fz,
                           "enu_east_m": round(east, 3), "enu_north_m": round(north, 3),
                           "enu_up_m": round(up, 3), "source": "dvd_ardupilot_replay"})

    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    bonn = out / ("%s_mobility.bonnmotion" % node_id.lower())
    bonn.write_text(" ".join("%g %g %g %g" % s for s in samples) + "\n")
    with (out / "dvd_mobility_trace.jsonl").open("w") as fh:
        for rec in normalized:
            fh.write(json.dumps(rec) + "\n")
    manifest = {"node_id": node_id, "recorder_source": str(recorder_jsonl),
                "origin_lat": lat0, "origin_lon": lon0, "origin_alt_m": o["absolute_altitude_m"],
                "formation_slot_xyz": [fx0, fy0, fz0], "n_samples": len(samples),
                "sim_time_span_s": [samples[0][0], samples[-1][0]] if samples else None,
                "enu_vs_local_ned_max_abs_err_m": round(max_xy_err, 3),
                "enu_vs_local_ned_checked_samples": n_checked,
                "trajectory_authority": "ardupilot_sitl", "coupling": "offline_trace_replay"}
    (out / "dvd_mobility_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("recorder_jsonl")
    p.add_argument("node_id")
    p.add_argument("positions_csv")
    p.add_argument("out_dir")
    p.add_argument("--t0", type=float, default=0.0, dest="t0_real")
    p.add_argument("--t-scale", type=float, default=1.0)
    p.add_argument("--sim-offset", type=float, default=0.0)
    a = p.parse_args(argv)
    m = convert(a.recorder_jsonl, a.node_id, a.positions_csv, a.out_dir,
                a.t0_real, a.t_scale, a.sim_offset)
    json.dump(m, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
