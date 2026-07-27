#!/usr/bin/env python3
"""LAB-V1 increment B — OMNeT++/INET-authoritative FANET trace pipeline.

Wraps the EXISTING validated N1-1 OMNeT model (simulators/omnetpp/fanet/, reused per LAB-V1 §10) with:
  * a real `opp_run` invocation (OMNeT++ 6.0.3 + INET 4.5.4 libINET.so),
  * the existing canonical trace extractor (scripts/export_traces.py -> normalized JSONL traces),
  * canonical provenance hashing (NED / INI / positions / raw .sca+.rt / normalized traces) with a
    non-recursive, reproducible `trace_id`, and
  * an OMNeT-authoritative reachability query (graph connectivity over the modeled per-time link states)
    that the FANET adapter (increment D) consumes.

TERMINOLOGY (LAB-V1 §45): topology / mobility / routing / reachability / delay / loss here are
OMNeT-MODELED / REPLAYED — NOT live RF. Docker/localhost is management substrate only. No efficacy.

Output: artifacts/lab/network/<trace_id>/ (gitignored). Same NED+INI+positions+config+seed+range =>
byte-identical normalized-trace hash (the non-semantic manifest wall-clock field is canonicalized out).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]
FANET = REPO / "simulators/omnetpp/fanet"
OUT_ROOT = REPO / "artifacts/lab/network"
OMNETPP_ROOT = pathlib.Path(os.environ.get("OMNETPP_ROOT", str(pathlib.Path.home() / "omnetpp-6.0.3")))
INET_ROOT = pathlib.Path(os.environ.get("INET_ROOT", str(pathlib.Path.home() / "inet-4.5.4")))
INET_TAG = "v4.5.4"
INET_COMMIT = "0a1d4097331b6731639fd07dd742bd560470c720"

_NORMALIZED = ("mobility_trace.jsonl", "link_trace.jsonl", "neighbor_trace.jsonl",
               "route_trace.jsonl", "route_trace.jsonl", "packet_trace.jsonl", "flow_trace.jsonl")


def _sha16(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:16]


def _hash_file(p: pathlib.Path) -> str:
    return _sha16(p.read_bytes())


def _hash_dir(d: pathlib.Path, pattern: str) -> str:
    x = hashlib.sha256()
    for f in sorted(glob.glob(str(d / pattern), recursive=True)):
        x.update(pathlib.Path(f).name.encode())
        x.update(pathlib.Path(f).read_bytes())
    return x.hexdigest()[:16]


def _inet_lib() -> pathlib.Path:
    for cand in (INET_ROOT / "src/libINET.so", INET_ROOT / "out/clang-release/src/libINET.so"):
        if cand.exists():
            return cand
    raise RuntimeError("libINET.so not found under %s (source ~/.honeydrone_sim_env first)" % INET_ROOT)


def _model_hashes() -> dict:
    return {
        "ned": _hash_dir(FANET / "ned", "*.ned"),
        "ini": _hash_file(FANET / "omnetpp.ini"),
        "positions": _hash_file(FANET / "configs/node_positions.csv"),
        "omnet_version": (OMNETPP_ROOT / "Version").read_text().strip(),
        "inet_tag": INET_TAG, "inet_commit": INET_COMMIT,
    }


def compute_trace_id(config: str, seed: int, comm_range: int) -> str:
    """Deterministic, reproducible trace id bound to the model bytes + run params (no wall-clock)."""
    mh = _model_hashes()
    key = "|".join([config, str(seed), str(comm_range), mh["ned"], mh["ini"], mh["positions"],
                    mh["inet_commit"], mh["omnet_version"]])
    return "%s-s%d-r%d-%s" % (config, seed, comm_range, _sha16(key.encode()))


def _normalized_hash(trace_dir: pathlib.Path) -> str:
    """Semantic hash of the normalized traces (order-stable; excludes non-semantic manifest wall-clock)."""
    x = hashlib.sha256()
    for name in sorted(set(_NORMALIZED)):
        p = trace_dir / name
        if p.exists():
            x.update(name.encode()); x.update(p.read_bytes())
    return x.hexdigest()[:16]


def generate(config: str = "T3-M0-AODV", seed: int = 0, comm_range: int = 250,
             *, force: bool = False) -> dict:
    """Run real OMNeT++ -> normalized traces -> canonical provenance. Idempotent (cached by trace_id)."""
    trace_id = compute_trace_id(config, seed, comm_range)
    tdir = OUT_ROOT / trace_id
    lab_trace = tdir / "lab_trace.json"
    if lab_trace.exists() and not force:
        return json.loads(lab_trace.read_text())

    resdir = tdir / "native"; resdir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    lib = _inet_lib()
    cmd = ["opp_run", "-l", str(lib), "-n", "%s:%s" % (FANET / "ned", INET_ROOT / "src"),
           "-u", "Cmdenv", "-c", config, "-r", str(seed), "--result-dir=%s" % resdir,
           "--**.wlan[*].radio.transmitter.communicationRange=%dm" % comm_range, str(FANET / "omnetpp.ini")]
    with open(resdir / "run.log", "w") as log:
        # cwd = model dir so relative mobility assets (e.g. generated/*.bonnmotion for dynamic configs) resolve
        subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=600, env=env, cwd=str(FANET))

    sca = sorted(glob.glob(str(resdir / "*.sca")))[0]
    rts = sorted(glob.glob(str(resdir / "*.rt")))
    rt = rts[0] if rts else None
    git_commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True).stdout.strip() or "unknown"
    exp = ["python3", str(FANET / "scripts/export_traces.py"), "--sca", sca,
           "--positions", str(FANET / "configs/node_positions.csv"), "--scenario", config,
           "--seed", str(seed), "--comm-range", str(comm_range), "--sim-run-id", "%s-seed%d" % (config, seed),
           "--git-commit", git_commit, "--out", str(tdir)]
    if rt:
        exp += ["--rt", rt]
    subprocess.run(exp, check=True, capture_output=True, text=True, timeout=120)

    prov = _model_hashes()
    prov.update({"raw_sca": _hash_file(pathlib.Path(sca)), "raw_rt": (_hash_file(pathlib.Path(rt)) if rt else None),
                 "normalized_trace": _normalized_hash(tdir), "git_commit": git_commit})
    descriptor = {
        "schema": "lab-fanet-trace-1.0", "trace_id": trace_id, "config": config, "seed": seed,
        "comm_range_m": comm_range, "authority": "OMNeT++/INET (modeled/replayed; not live RF)",
        "provenance": prov, "trace_dir": str(tdir),
        "run_manifest": json.loads((tdir / "run_manifest.json").read_text()),
        "scientific_episode": False,
    }
    lab_trace.write_text(json.dumps(descriptor, indent=1) + "\n")
    return descriptor


# ---- OMNeT-authoritative reachability query (graph connectivity over modeled link states) ----
def _link_snapshots(trace_dir: pathlib.Path):
    """Return sorted [(t, {frozenset({u,v}): up_bool})] from the modeled link_trace."""
    by_t: dict = {}
    for line in (trace_dir / "link_trace.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        t = round(float(r["timestamp"]), 3)
        up = r.get("physical_link_state") == "up"
        by_t.setdefault(t, {})[frozenset({r["src_node"], r["dst_node"]})] = up
    return sorted(by_t.items())


def _snapshot_at(snaps, logical_time_s):
    if not snaps:
        return {}
    if logical_time_s is None:
        # steady state = last snapshot (post convergence)
        return snaps[-1][1]
    chosen = snaps[0][1]
    for t, s in snaps:
        if t <= logical_time_s:
            chosen = s
        else:
            break
    return chosen


def reachable(trace_dir, src: str, dst: str, logical_time_s=None) -> dict:
    """OMNeT-authoritative reachability: is dst connected to src in the modeled link graph at this time?

    Returns {reachable, path, snapshot_time, authority}. This is the ONLY network authority the adapter
    may consult; the service/backend must never invent FANET state (LAB-V1 §15).
    """
    trace_dir = pathlib.Path(trace_dir)
    snaps = _link_snapshots(trace_dir)
    snap = _snapshot_at(snaps, logical_time_s)
    adj: dict = {}
    for pair, up in snap.items():
        if not up:
            continue
        u, v = tuple(pair) if len(pair) == 2 else (next(iter(pair)), next(iter(pair)))
        adj.setdefault(u, set()).add(v); adj.setdefault(v, set()).add(u)
    # BFS src -> dst
    seen, frontier, parent = {src}, [src], {src: None}
    while frontier:
        nxt = []
        for u in frontier:
            for v in adj.get(u, ()):
                if v not in seen:
                    seen.add(v); parent[v] = u; nxt.append(v)
        frontier = nxt
    path = None
    if dst in seen:
        path, cur = [], dst
        while cur is not None:
            path.append(cur); cur = parent[cur]
        path.reverse()
    return {"reachable": dst in seen, "path": path, "hops": (len(path) - 1 if path else None),
            "snapshot_time": (snaps[-1][0] if (logical_time_s is None and snaps) else logical_time_s),
            "authority": "omnet-modeled-link-graph"}


def _route_events(trace_dir):
    """{(src,dst): [(t, established_bool)]} sorted, from the OMNeT AODV routing-table recorder (route_trace)."""
    by = {}
    p = pathlib.Path(trace_dir) / "route_trace.jsonl"
    if not p.exists():
        return by
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        by.setdefault((r["source"], r["destination"]), []).append(
            (round(float(r["timestamp"]), 3), r.get("route_state") == "established"))
    for k in by:
        by[k].sort()
    return by


def reachable_route(trace_dir, src, dst, sim_time):
    """OMNeT-authoritative TIME-VARYING reachability for DYNAMIC profiles: the latest AODV route-state for
    (src,dst) at time <= sim_time. Captures established/lost/recovery churn that the static link derivation
    cannot. Returns {reachable, route_state_time, authority}."""
    if src == dst:
        return {"reachable": True, "route_state_time": None, "authority": "self"}
    ev = _route_events(trace_dir).get((src, dst), [])
    latest = None
    for t, est in ev:
        if t <= sim_time:
            latest = (t, est)
        else:
            break
    return {"reachable": bool(latest[1]) if latest else False,
            "route_state_time": (latest[0] if latest else None),
            "authority": "omnet-aodv-route-trace"}


if __name__ == "__main__":
    import sys
    d = generate(sys.argv[1] if len(sys.argv) > 1 else "T3-M0-AODV", int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    print(json.dumps({k: d[k] for k in ("trace_id", "config", "seed", "provenance")}, indent=1))
    for tgt in ("MD1", "HD1", "MD2", "GCS"):
        print("ATT ->", tgt, reachable(d["trace_dir"], "ATT", tgt))
