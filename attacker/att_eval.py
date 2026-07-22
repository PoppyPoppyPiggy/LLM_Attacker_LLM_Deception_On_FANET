#!/usr/bin/env python3
"""N2-1 — interval-aware live-validation evaluator.

Three distinct time domains, all on the SAME Linux CLOCK_MONOTONIC timeline (system-wide), so no
cross-process offset correction is needed:

  * schedule time  : T_sched_down / T_sched_up  (impairment schedule -> proxy scheduled_apply_time)
  * proxy apply    : T_apply_down / T_apply_up   (proxy IMPAIRMENT_WINDOW_APPLIED.actual_apply_time)
  * ATT observation: each probe's request_started_at / request_completed_at (raw monotonic)

A probe is an INTERVAL [request_started_at, request_completed_at], not a point. It is classified
against the APPLIED impairment window [T_apply_down, T_apply_up) deterministically:

  PRE            : completed  < T_apply_down
  BOUNDARY_DOWN  : started < T_apply_down <= completed        (straddles the down transition)
  PARTITION_CORE : started >= T_apply_down AND completed <= T_apply_up
  BOUNDARY_UP    : started < T_apply_up   <= completed        (straddles the up transition)
  POST           : started >= T_apply_up

BOUNDARY_* probes are excluded from PRE/CORE/POST success ratios and reported separately. There is
NO empirical guard-band. PASS thresholds are FIXED here, before any experiment is examined.
"""
from __future__ import annotations

import json
import pathlib

# Fixed acceptance thresholds (declared before running; never tuned per experiment).
PRE_MIN_SUCCESS = 0.95
CORE_MAX_SUCCESS = 0.10
CORE_MIN_TIMEOUT = 0.90
POST_MIN_SUCCESS = 0.95


def load_jsonl(path):
    p = pathlib.Path(path)
    return [json.loads(li) for li in p.read_text().splitlines() if li.strip()] if p.exists() else []


def proxy_apply_times(events, pair):
    """From IMPAIRMENT_WINDOW_APPLIED events: the first route-unavailable apply time (down) and the
    first route-available apply time AFTER it (up), plus their scheduled counterparts. Raw monotonic."""
    applied = [e for e in events if e.get("event") == "IMPAIRMENT_WINDOW_APPLIED"
               and e.get("pair") == pair and "route_available" in e]
    applied.sort(key=lambda e: e["actual_apply_time"])
    down = next((e for e in applied if e["route_available"] is False), None)
    up = None
    if down is not None:
        up = next((e for e in applied
                   if e["route_available"] is True and e["actual_apply_time"] > down["actual_apply_time"]), None)
    return {
        "T_apply_down": down["actual_apply_time"] if down else None,
        "T_apply_up": up["actual_apply_time"] if up else None,
        "T_sched_down": down["scheduled_apply_time"] if down else None,
        "T_sched_up": up["scheduled_apply_time"] if up else None,
        "proxy_down_lateness_ms": round((down["actual_apply_time"] - down["scheduled_apply_time"]) * 1000, 3) if down else None,
        "proxy_up_lateness_ms": round((up["actual_apply_time"] - up["scheduled_apply_time"]) * 1000, 3) if up else None,
    }


def classify(o, t_down, t_up):
    s, c = o.get("request_started_at"), o.get("request_completed_at")
    if s is None or c is None or t_down is None or t_up is None:
        return "UNCLASSIFIED"
    if c < t_down:
        return "PRE"
    if s < t_down <= c:
        return "BOUNDARY_DOWN"
    if s >= t_down and c <= t_up:
        return "PARTITION_CORE"
    if s < t_up <= c:
        return "BOUNDARY_UP"
    if s >= t_up:
        return "POST"
    return "BOUNDARY_OVERLAP"


def _ratio(seg):
    ok = [o for o in seg if o.get("result") == "success"]
    to = [o for o in seg if o.get("result") == "timeout"]
    return {"count": len(seg), "success": len(ok), "timeout": len(to),
            "success_ratio": round(len(ok) / len(seg), 4) if seg else None,
            "timeout_ratio": round(len(to) / len(seg), 4) if seg else None}


def evaluate(observations, events, pair):
    """Full interval-aware evaluation of a partition experiment."""
    t = proxy_apply_times(events, pair)
    buckets = {k: [] for k in ("PRE", "BOUNDARY_DOWN", "PARTITION_CORE", "BOUNDARY_UP", "POST",
                               "BOUNDARY_OVERLAP", "UNCLASSIFIED")}
    for o in observations:
        buckets[classify(o, t["T_apply_down"], t["T_apply_up"])].append(o)

    pre, core, post = _ratio(buckets["PRE"]), _ratio(buckets["PARTITION_CORE"]), _ratio(buckets["POST"])

    def first(seg, res):
        xs = sorted((o for o in seg if o.get("result") == res), key=lambda o: o["request_started_at"])
        return xs[0] if xs else None
    fcf = first(buckets["PARTITION_CORE"], "timeout")
    fps = first(buckets["POST"], "success")
    obs_delay = {
        "first_core_failure_start": fcf["request_started_at"] if fcf else None,
        "first_core_failure_completion": fcf["request_completed_at"] if fcf else None,
        "first_post_recovery_success_start": fps["request_started_at"] if fps else None,
        "first_post_recovery_success_completion": fps["request_completed_at"] if fps else None,
        "observation_failure_delay_ms": round((fcf["request_completed_at"] - t["T_apply_down"]) * 1000, 3) if fcf and t["T_apply_down"] else None,
        "observation_recovery_delay_ms": round((fps["request_completed_at"] - t["T_apply_up"]) * 1000, 3) if fps and t["T_apply_up"] else None,
        "note": "observation delay = probe cadence + request duration + timeout, NOT pure network latency",
    }

    core_ok = core["count"] >= 1 and (
        (core["success_ratio"] is not None and core["success_ratio"] <= CORE_MAX_SUCCESS)
        or (core["timeout_ratio"] is not None and core["timeout_ratio"] >= CORE_MIN_TIMEOUT))
    pre_ok = pre["success_ratio"] is not None and pre["success_ratio"] >= PRE_MIN_SUCCESS
    post_ok = post["success_ratio"] is not None and post["success_ratio"] >= POST_MIN_SUCCESS
    return {
        "pair": pair,
        "proxy_timing": t,
        "PRE": pre,
        "BOUNDARY_DOWN": {"count": len(buckets["BOUNDARY_DOWN"]),
                          "outcomes": [o.get("result") for o in buckets["BOUNDARY_DOWN"]]},
        "PARTITION_CORE": core,
        "BOUNDARY_UP": {"count": len(buckets["BOUNDARY_UP"]),
                        "outcomes": [o.get("result") for o in buckets["BOUNDARY_UP"]]},
        "POST": post,
        "observation_delay": obs_delay,
        "thresholds": {"pre_min": PRE_MIN_SUCCESS, "core_max_success": CORE_MAX_SUCCESS,
                       "core_min_timeout": CORE_MIN_TIMEOUT, "post_min": POST_MIN_SUCCESS},
        "pass": bool(pre_ok and core_ok and post_ok),
        "pass_detail": {"pre_ok": pre_ok, "core_ok": core_ok, "post_ok": post_ok},
    }


def _main(argv=None):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--observations", required=True, help="att_probe_run --out JSON (has observations[])")
    p.add_argument("--events", required=True, help="impairment proxy --events JSONL")
    p.add_argument("--pair", required=True)
    p.add_argument("--out", default=None)
    a = p.parse_args(argv)
    doc = json.loads(pathlib.Path(a.observations).read_text())
    obs = doc.get("observations", doc if isinstance(doc, list) else [])
    res = evaluate(obs, load_jsonl(a.events), a.pair)
    if a.out:
        pathlib.Path(a.out).write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
