#!/usr/bin/env python3
"""N1-3 — pod-integrated impairment measurement (scheduled vs observed).

Reads an impairment-proxy event log (impairment_proxy.py --events ...) produced while the proxy
sat inline on a REAL DVD companion->GCS MAVLink flow, and reports the observed effect:

  * per pair: real datagrams received (rx), forwarded (tx), dropped, observed delivery PDR (tx/rx)
  * per link/route state transition: scheduled time vs actual time vs lateness_ms
  * max apply lateness (spec §15/§18)

Because the proxy is INLINE, tx is exactly the real telemetry that reached the GCS, and dropped is
exactly what the schedule suppressed — so this measures impairment on real DVD traffic without any
GCS instrumentation. Cross-check the isolation claim with `--other-pair` (a control pair that must
stay ~unimpaired). Emits nothing fabricated: absent counters -> null.

Usage:
  impairment_report.py --events artifacts/impairment/events_V3.jsonl [--schedule S.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib


def load_events(path):
    return [json.loads(li) for li in pathlib.Path(path).read_text().splitlines() if li.strip()]


def report(events):
    t0 = None
    metrics = {}
    transitions = []
    max_lateness = None
    applied = []
    for e in events:
        ev = e.get("event")
        if ev == "IMPAIRMENT_REPLAY_START":
            t0 = e.get("t0_monotonic")
        elif ev in ("IMPAIRMENT_CLEANUP_RESULT", "IMPAIRMENT_REPLAY_END"):
            if isinstance(e.get("metrics"), dict):
                metrics = e["metrics"]
        elif ev in ("LINK_STATE_CHANGED", "ROUTE_AVAILABILITY_CHANGED"):
            transitions.append({"pair": e.get("pair"), "kind": ev, "to_state": e.get("result"),
                                "scheduled_s": e.get("window_start"),
                                "wall_clock": e.get("wall_clock")})
        elif ev == "IMPAIRMENT_WINDOW_APPLIED":
            lateness = e.get("apply_lateness_ms")
            applied.append({"pair": e.get("pair"), "window_start": e.get("window_start"),
                            "scheduled_apply_time": e.get("scheduled_apply_time"),
                            "actual_apply_time": e.get("actual_apply_time"),
                            "apply_lateness_ms": lateness})
            if lateness is not None:
                max_lateness = lateness if max_lateness is None else max(max_lateness, lateness)

    pairs = {}
    for pair, m in metrics.items():
        rx, tx = m.get("rx"), m.get("tx")
        pairs[pair] = {"rx": rx, "tx": tx, "dropped": m.get("dropped"),
                       "observed_delivery_pdr": (round(tx / rx, 4) if rx else None)}
    return {"t0_monotonic": t0, "pairs": pairs, "state_transitions": transitions,
            "windows_applied": applied, "max_apply_lateness_ms": max_lateness}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--events", required=True)
    p.add_argument("--schedule", default=None)
    p.add_argument("--other-pair", default=None,
                   help="a control pair that must remain ~unimpaired (isolation check)")
    a = p.parse_args(argv)
    rep = report(load_events(a.events))
    if a.schedule:
        rep["schedule_id"] = json.loads(pathlib.Path(a.schedule).read_text()).get("schedule_id")
    if a.other_pair and a.other_pair in rep["pairs"]:
        rep["control_pair_pdr"] = rep["pairs"][a.other_pair]["observed_delivery_pdr"]
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
