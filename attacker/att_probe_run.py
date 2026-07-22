#!/usr/bin/env python3
"""N2-1 — ATT probe driver (live A1/A2/A3/A4 traffic generator).

Issues repeated probe_endpoint actions to a running ATT runtime (att_runtime.py serve) at a fixed
rate for a fixed duration and saves the raw observations (each carrying request_started_at /
request_completed_at on the system-wide CLOCK_MONOTONIC timeline). It performs NO phase
classification — that is done by attacker/att_eval.py against the proxy's actual apply times, so
probes crossing a transition boundary are handled deterministically rather than with a guard-band.

Usage:
  att_probe_run.py --att http://127.0.0.1:8099 --target MD1 --duration 40 --rate-hz 5 \
      --timeout-ms 800 --out artifacts/attacker/A1_full.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time
import urllib.request


def _post(att, body, timeout):
    req = urllib.request.Request(att + "/action", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def run(att, target, duration, rate_hz, timeout_ms):
    interval = 1.0 / rate_hz
    t0 = time.monotonic()
    obs = []
    seq = 0
    while time.monotonic() - t0 < duration:
        seq += 1
        try:
            o = _post(att, {"action": "probe_endpoint", "target_id": target,
                            "request_id": "probe-%04d" % seq, "timeout_ms": timeout_ms},
                      timeout=(timeout_ms / 1000.0) + 2.0)
        except Exception as e:  # noqa: BLE001
            o = {"result": "driver_error", "reason": repr(e),
                 "request_started_at": None, "request_completed_at": None}
        obs.append(o)
        nxt = t0 + seq * interval
        slack = nxt - time.monotonic()
        if slack > 0:
            time.sleep(slack)

    ok = [o for o in obs if o.get("result") == "success"]
    to = [o for o in obs if o.get("result") == "timeout"]
    summary = {"target": target, "probes": len(obs), "success": len(ok), "timeout": len(to),
               "rate_hz": rate_hz, "timeout_ms": timeout_ms,
               "note": "classification is done by att_eval.py against proxy apply times"}
    return summary, obs


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--att", default="http://127.0.0.1:8099")
    p.add_argument("--target", required=True)
    p.add_argument("--duration", type=float, default=40.0)
    p.add_argument("--rate-hz", type=float, default=5.0)
    p.add_argument("--timeout-ms", type=int, default=800)
    p.add_argument("--out", default=None)
    a = p.parse_args(argv)
    summary, obs = run(a.att, a.target, a.duration, a.rate_hz, a.timeout_ms)
    if a.out:
        pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(a.out).write_text(json.dumps({"summary": summary, "observations": obs}, indent=2))
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
