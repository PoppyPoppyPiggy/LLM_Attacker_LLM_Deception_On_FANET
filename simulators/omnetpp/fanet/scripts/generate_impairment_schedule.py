#!/usr/bin/env python3
"""N1-3 — deterministic FANET impairment-schedule generator.

Converts normalized OMNeT++/INET FANET traces (N1-1/N1-2 output: link_trace.jsonl,
route_trace.jsonl, run_manifest.json) into a deterministic, time-indexed, piecewise-constant
impairment schedule (docs/schemas/fanet_impairment_schedule.schema.json). The schedule is later
replayed against real DVD runtime traffic by dvd/runtime/impairment_proxy.py — OMNeT++ does NOT
run during replay (ADR 0014).

Honesty (spec §8, ADR 0014): the N1-1/N1-2 source is unit-disk (snir/packet_error_rate null), so
the only impairment DERIVABLE from it is link availability + route availability, plus a DERIVED
loss_probability = 1.0 on a down link / unavailable route. delay_ms / jitter_ms / bandwidth_kbps
on an up+routed link are left NULL (unavailable) — never silently zeroed, never invented.
Configured impairment magnitudes appear ONLY in the I4 synthetic validation scenario, which is
labelled derivation_method = "synthetic_validation".

Variants:
  I0  no-impairment control            (no run-dir; empty records)
  I1  M0 static schedule               (--run-dir <T3-M0-AODV run>)
  I2  M1 trajectory-driven schedule    (--run-dir <T3-M1-AODV-DVD run>)
  I3  M1 route-transition-focused      (I2 restricted to windows around route transitions)
  I4  controlled partition/recovery    (synthetic; --run-dir optional for provenance only)

Usage:
  generate_impairment_schedule.py --variant I2 --run-dir <dir> \
      --pairs GCS:MD1,GCS:MD2,ATT:MD1,ATT:HD1 --interval-ms 500 --out schedule.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib

GENERATOR_VERSION = "n1-3-schedule-gen-1.0"
DERIVATION_VERSION = "1.0"


def _read_jsonl(path):
    p = pathlib.Path(path)
    if not p.exists():
        return []
    return [json.loads(li) for li in p.read_text().splitlines() if li.strip()]


def _sha256_file(path):
    p = pathlib.Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def _parse_pairs(s):
    pairs = []
    for tok in s.split(","):
        tok = tok.strip()
        if not tok:
            continue
        a, _, b = tok.partition(":")
        if not a or not b:
            raise SystemExit("bad pair %r (expected SRC:DST)" % tok)
        pairs.append((a, b))
    return pairs


def _link_state_fn(link_recs):
    """(src,dst,t) -> physical_link_state via the latest sample at or before t ('unknown' if none)."""
    by_pair = {}
    for r in link_recs:
        by_pair.setdefault((r["src_node"], r["dst_node"]), []).append(
            (r["timestamp"], r["physical_link_state"]))
    for k in by_pair:
        by_pair[k].sort()

    def state(src, dst, t):
        seq = by_pair.get((src, dst))
        if not seq:
            return "unknown"
        chosen = seq[0][1]
        for ts, st in seq:
            if ts <= t + 1e-9:
                chosen = st
            else:
                break
        return chosen

    return state


def _route_state_fn(route_recs, link_state, nodes):
    """(src,dst,t) -> True if end-to-end reachable at t.

    Reachability is reconstructed by chaining established AODV next-hops (route_trace) that are in
    effect at or before t; falls back to a physical-connectivity BFS over up links when route_trace
    has no entry for a hop (direct neighbours, or the static M0 case where routes are pre-formed).
    """
    established = {}  # (host,dest) -> sorted [(t, next_hop_or_None_if_lost)]
    for r in route_recs:
        nh = r["next_hop"] if r.get("route_state") == "established" else None
        established.setdefault((r["source"], r["destination"]), []).append((r["timestamp"], nh))
    for k in established:
        established[k].sort()

    def next_hop(host, dest, t):
        seq = established.get((host, dest))
        if not seq:
            return None
        nh = None
        for ts, val in seq:
            if ts <= t + 1e-9:
                nh = val
            else:
                break
        return nh

    def phys_reachable(src, dst, t):
        seen, frontier = {src}, [src]
        while frontier:
            cur = frontier.pop()
            if cur == dst:
                return True
            for n in nodes:
                if n not in seen and link_state(cur, n, t) == "up":
                    seen.add(n)
                    frontier.append(n)
        return False

    def route_reachable(src, dst, t):
        cur, seen = src, set()
        for _ in range(len(nodes) + 1):
            if cur == dst:
                return True
            if cur in seen:
                break
            seen.add(cur)
            nh = next_hop(cur, dst, t)
            if nh is None:
                return phys_reachable(cur, dst, t)  # no explicit route -> physical fallback
            cur = nh
        return False

    # route_available is gated by physical connectivity so a stale AODV entry can never claim a
    # route across a genuinely partitioned mesh (route implies a physical path).
    def reachable(src, dst, t):
        return route_reachable(src, dst, t) and phys_reachable(src, dst, t)

    return reachable, phys_reachable


def _coalesce(samples):
    """[(t, key, payload)] sorted by t -> merged piecewise-constant windows [(t0, t1, payload)]."""
    windows = []
    for t, key, payload in samples:
        if windows and windows[-1][2] == key:
            windows[-1] = (windows[-1][0], t, windows[-1][2], windows[-1][3])
        else:
            windows.append((t, t, key, payload))
    return windows


def _derive_pair(src, dst, times, reachable, phys):
    """Deterministic per-pair sampling -> coalesced windows for an END-TO-END logical pair.

    link_up = end-to-end physical connectivity (any up-link path), NOT the direct A-B radio link
    (GCS<->MD1 are multi-hop peers whose direct link is always down). route_available = an AODV/
    physical route exists. Effective end-to-end loss is driven by route_available, not by the
    direct link (§8 direct-link vs end-to-end separation)."""
    samples = []
    for t in times:
        phys_ok = phys(src, dst, t)
        route_ok = reachable(src, dst, t)
        src_link = "up" if phys_ok else "down"
        src_route = "established" if route_ok else "lost"
        key = (phys_ok, route_ok, src_link, src_route)
        samples.append((round(t, 3), key, key))
    return _coalesce(samples)


def _window_record(schedule_id, prov, method, src, dst, t0, t1, key):
    link_up, route_ok, src_link, src_route = key
    if not route_ok:
        loss = 1.0  # no end-to-end route -> total end-to-end loss (§8)
    else:
        loss = None  # routed: per-window magnitude NOT measured on unit-disk source (§8)
    return {
        "schedule_id": schedule_id,
        "simulation_run_id": prov["simulation_run_id"],
        "scenario_id": prov["scenario_id"],
        "network_seed": prov["network_seed"],
        "timestamp_start": t0, "timestamp_end": t1,
        "src_node": src, "dst_node": dst,
        "link_up": bool(link_up), "route_available": bool(route_ok),
        "delay_ms": None, "jitter_ms": None, "loss_probability": loss, "bandwidth_kbps": None,
        "source_link_state": src_link, "source_route_state": src_route,
        "derivation_method": method, "derivation_version": DERIVATION_VERSION,
    }


def _provenance(run_dir, manifest):
    manifest_path = str(pathlib.Path(run_dir) / "run_manifest.json") if run_dir else None
    traj = None
    if manifest.get("moving_node"):
        traj = hashlib.sha256(
            ("%s|%s" % (manifest.get("moving_node"),
                        manifest.get("moving_node_trajectory_source"))).encode()).hexdigest()
    return {
        "simulation_run_id": manifest.get("simulation_run_id"),
        "scenario_id": manifest.get("scenario_id"),
        "network_seed": manifest.get("seed"),
        "source_manifest_path": manifest_path,
        "configuration_hash": _sha256_file(manifest_path) if manifest_path else None,
        "trajectory_metadata_hash": traj,
        "toolchain": {
            "omnetpp_version": manifest.get("omnetpp_version"),
            "inet_version": manifest.get("inet_version"),
            "git_commit": manifest.get("git_commit"),
            "generator_version": GENERATOR_VERSION,
        },
    }


def _time_grid(manifest, link_recs, interval_ms):
    limit = 0.0
    for r in link_recs:
        limit = max(limit, r["timestamp"])
    limit = max(limit, 1.0)
    step = interval_ms / 1000.0
    n = int(round(limit / step))
    return [round(k * step, 3) for k in range(n + 1)]


def _nodes_from(link_recs, pairs):
    nodes = set()
    for r in link_recs:
        nodes.add(r["src_node"])
        nodes.add(r["dst_node"])
    for a, b in pairs:
        nodes.add(a)
        nodes.add(b)
    return sorted(nodes)


def _derived(variant, run_dir, pairs, interval_ms, schedule_id):
    link_recs = _read_jsonl(pathlib.Path(run_dir) / "link_trace.jsonl")
    route_recs = _read_jsonl(pathlib.Path(run_dir) / "route_trace.jsonl")
    manifest = {}
    mpath = pathlib.Path(run_dir) / "run_manifest.json"
    if mpath.exists():
        manifest = json.loads(mpath.read_text())
    prov = _provenance(run_dir, manifest)
    nodes = _nodes_from(link_recs, pairs)
    times = _time_grid(manifest, link_recs, interval_ms)
    link_state = _link_state_fn(link_recs)
    reachable, phys = _route_state_fn(route_recs, link_state, nodes)

    records = []
    for src, dst in pairs:
        for t0, t1, _key, key in _derive_pair(src, dst, times, reachable, phys):
            records.append(_window_record(schedule_id, prov, "omnetpp_trace_derived",
                                          src, dst, t0, t1, key))
    if variant == "I3":
        # route-transition-focused: keep only windows whose route_available differs from the
        # pair's first window, i.e. the transitions and their aftermath (the AODV repair events).
        focused, first_route = [], {}
        for r in records:
            p = (r["src_node"], r["dst_node"])
            first_route.setdefault(p, r["route_available"])
        for r in records:
            p = (r["src_node"], r["dst_node"])
            if r["route_available"] != first_route[p] or not r["link_up"]:
                focused.append(r)
        records = focused
    return prov, records, manifest


def _synthetic_i4(run_dir, pairs, interval_ms, schedule_id, horizon_s=70.0,
                  partition_pair=("GCS", "MD1"), part_start=30.0, part_end=45.0,
                  delay_pair=("GCS", "MD1"), delay_start=5.0, delay_end=15.0,
                  delay_ms=100.0, jitter_ms=20.0,
                  loss_pair=("GCS", "MD2"), loss_start=10.0, loss_end=20.0, loss_p=0.3):
    manifest = {}
    if run_dir and (pathlib.Path(run_dir) / "run_manifest.json").exists():
        manifest = json.loads((pathlib.Path(run_dir) / "run_manifest.json").read_text())
    prov = _provenance(run_dir, manifest)
    prov["network_seed"] = prov["network_seed"] if prov["network_seed"] is not None else 0

    def emit(src, dst):
        recs = []
        # background clean window [0, horizon]
        cuts = sorted({0.0, horizon_s}
                      | ({part_start, part_end} if partition_pair == (src, dst) else set())
                      | ({delay_start, delay_end} if delay_pair == (src, dst) else set())
                      | ({loss_start, loss_end} if loss_pair == (src, dst) else set()))
        for i in range(len(cuts) - 1):
            t0, t1 = cuts[i], cuts[i + 1]
            mid = (t0 + t1) / 2.0
            link_up, route_ok, loss, dly, jit = True, True, None, None, None
            src_link, src_route = "up", "established"
            if partition_pair == (src, dst) and part_start <= mid < part_end:
                link_up, route_ok, loss = False, False, 1.0
                src_link, src_route = "down", "lost"
            elif delay_pair == (src, dst) and delay_start <= mid < delay_end:
                dly, jit = delay_ms, jitter_ms
            elif loss_pair == (src, dst) and loss_start <= mid < loss_end:
                loss = loss_p
            recs.append({
                "schedule_id": schedule_id,
                "simulation_run_id": prov["simulation_run_id"],
                "scenario_id": prov["scenario_id"], "network_seed": prov["network_seed"],
                "timestamp_start": round(t0, 3), "timestamp_end": round(t1, 3),
                "src_node": src, "dst_node": dst, "link_up": link_up, "route_available": route_ok,
                "delay_ms": dly, "jitter_ms": jit, "loss_probability": loss, "bandwidth_kbps": None,
                "source_link_state": src_link, "source_route_state": src_route,
                "derivation_method": "synthetic_validation", "derivation_version": DERIVATION_VERSION,
            })
        return recs

    records = []
    for src, dst in pairs:
        records.extend(emit(src, dst))
    return prov, records, manifest


def build(variant, run_dir, pairs, interval_ms, schedule_id, i4_opts=None):
    if variant == "I0":
        prov = _provenance(run_dir, {}) if run_dir else {
            "simulation_run_id": None, "scenario_id": None, "network_seed": None,
            "source_manifest_path": None, "configuration_hash": None,
            "trajectory_metadata_hash": None,
            "toolchain": {"omnetpp_version": None, "inet_version": None,
                          "git_commit": None, "generator_version": GENERATOR_VERSION}}
        method, records, note = "none", [], "no-impairment control (passthrough)"
    elif variant == "I4":
        o = i4_opts or {}
        prov, records, _ = _synthetic_i4(run_dir, pairs, interval_ms, schedule_id, **o)
        method = "synthetic_validation"
        note = ("derived_validation_scenario: partition/delay/loss windows are SYNTHESIZED for "
                "runtime validation, NOT observed from N1-2 traces")
    else:
        if not run_dir:
            raise SystemExit("variant %s requires --run-dir" % variant)
        prov, records, _ = _derived(variant, run_dir, pairs, interval_ms, schedule_id)
        method = "omnetpp_trace_derived"
        note = "derived from OMNeT++/INET traces; unit-disk source -> up-link magnitudes null (§8)"

    return {
        "schema_version": "1.0", "schedule_id": schedule_id, "variant": variant,
        "provenance": prov, "aggregation_interval_ms": interval_ms,
        "derivation_method": method, "derivation_version": DERIVATION_VERSION,
        "provenance_note": note,
        "pairs": [list(p) for p in pairs], "records": records,
    }


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--variant", required=True, choices=["I0", "I1", "I2", "I3", "I4"])
    p.add_argument("--run-dir", default=None)
    p.add_argument("--pairs", default="GCS:MD1,GCS:MD2,ATT:MD1,ATT:HD1")
    p.add_argument("--interval-ms", type=int, default=500, choices=[100, 200, 500, 1000])
    p.add_argument("--schedule-id", default=None)
    p.add_argument("--out", required=True)
    # I4 synthetic knobs (all seconds unless noted)
    p.add_argument("--i4-horizon-s", type=float, default=70.0)
    p.add_argument("--i4-partition-pair", default="GCS:MD1")
    p.add_argument("--i4-partition", default="30:45", help="start:end (s)")
    p.add_argument("--i4-delay-pair", default="GCS:MD1")
    p.add_argument("--i4-delay", default="5:15", help="start:end (s)")
    p.add_argument("--i4-delay-ms", type=float, default=100.0)
    p.add_argument("--i4-jitter-ms", type=float, default=20.0)
    p.add_argument("--i4-loss-pair", default="GCS:MD2")
    p.add_argument("--i4-loss", default="10:20", help="start:end (s)")
    p.add_argument("--i4-loss-p", type=float, default=0.3)
    a = p.parse_args(argv)

    pairs = _parse_pairs(a.pairs)
    sid = a.schedule_id or ("%s-%s" % (a.variant, (pathlib.Path(a.run_dir).name if a.run_dir else "nocfg")))

    def rng(s):
        x, _, y = s.partition(":")
        return float(x), float(y)

    i4 = None
    if a.variant == "I4":
        ps, pe = rng(a.i4_partition)
        ds, de = rng(a.i4_delay)
        lsx, lex = rng(a.i4_loss)
        i4 = {"horizon_s": a.i4_horizon_s,
              "partition_pair": tuple(a.i4_partition_pair.split(":")),
              "part_start": ps, "part_end": pe,
              "delay_pair": tuple(a.i4_delay_pair.split(":")),
              "delay_start": ds, "delay_end": de,
              "delay_ms": a.i4_delay_ms, "jitter_ms": a.i4_jitter_ms,
              "loss_pair": tuple(a.i4_loss_pair.split(":")),
              "loss_start": lsx, "loss_end": lex, "loss_p": a.i4_loss_p}

    sched = build(a.variant, a.run_dir, pairs, a.interval_ms, sid, i4)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(sched, indent=2) + "\n")
    print(json.dumps({"out": str(out), "variant": a.variant, "records": len(sched["records"]),
                      "pairs": sched["pairs"], "derivation_method": sched["derivation_method"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
