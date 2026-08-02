#!/usr/bin/env python3
"""Continuous per-SYSID telemetry monitor for MCR(t) / Mission Capability AUC (DVD-2C).

Runs ONE background sampler inside swarm-gcs binding udp:14560, writing per-second per-SYSID
counts. MCR(t) = normal mission drones / 4, where "normal" = rate >= threshold in that second.
Requires MAVLINK_RECEIVER=1 (the routers forward to 14560). No pkill of 14560 elsewhere during
an episode, or this sampler dies.
"""
from __future__ import annotations
import json, subprocess, time

SAMPLER = r'''
import time, json, collections
from pymavlink import mavutil
m = mavutil.mavlink_connection("udpin:0.0.0.0:14560")
out = open("/tmp/mcr.jsonl", "w")
bin_start = time.time(); counts = collections.Counter()
while True:
    msg = m.recv_match(blocking=True, timeout=0.5)
    now = time.time()
    if msg:
        counts[msg.get_srcSystem()] += 1
    if now - bin_start >= 1.0:
        out.write(json.dumps({"t": round(now, 3),
                              "counts": {str(k): v for k, v in counts.items()}}) + "\n")
        out.flush()
        bin_start = now; counts = collections.Counter()
'''


def start(container: str = "swarm-gcs") -> None:
    subprocess.run(["docker", "exec", container, "pkill", "-f", "udpin:0.0.0.0:14560"],
                   capture_output=True)
    time.sleep(0.4)
    subprocess.run(["docker", "exec", container, "sh", "-c", "rm -f /tmp/mcr.jsonl"],
                   capture_output=True)
    subprocess.Popen(["docker", "exec", "-i", container, "python3", "-c", SAMPLER],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    time.sleep(1.5)


def stop_and_read(container: str = "swarm-gcs") -> list[dict]:
    r = subprocess.run(["docker", "exec", container, "cat", "/tmp/mcr.jsonl"],
                       capture_output=True, text=True)
    subprocess.run(["docker", "exec", container, "pkill", "-f", "udpin:0.0.0.0:14560"],
                   capture_output=True)
    rows = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def mcr_series(rows: list[dict], md_sysids: list[int], t0: float,
               normal_hz: float = 20.0) -> tuple[list[dict], float]:
    """Return (per-second MCR series, time-averaged AUC)."""
    series = []
    for r in rows:
        c = r["counts"]
        normal = sum(1 for s in md_sysids if c.get(str(s), 0) >= normal_hz)
        series.append({"rel_t_s": round(r["t"] - t0, 1), "mcr": normal / len(md_sysids),
                       "normal_mds": normal})
    auc = sum(x["mcr"] for x in series) / len(series) if series else None
    return series, (round(auc, 4) if auc is not None else None)
