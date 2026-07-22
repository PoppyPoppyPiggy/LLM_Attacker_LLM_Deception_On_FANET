#!/usr/bin/env python3
"""N1-3 — impairment-replay measurement harness (mechanism validation on LOOPBACK).

Drives a real impairment schedule through the impairment proxy on loopback and measures the
observed effect: PDR, mean one-way delay, jitter, and timing lateness — the V1/V2/V4 measurable
outcomes (spec §18). This validates the injection MECHANISM end-to-end without the DVD pods; the
pod-integrated runs (V3/V5) require the mapping pointed at real pod-local relay endpoints and the
chosen flow routed through the proxy listen port.

Sender and sink run in one process, so send/receive timestamps share one monotonic clock and the
measured one-way delay is meaningful. Nothing but loopback sockets is touched.

Usage:
  impairment_selftest.py --schedule S.json --pair GCS:MD1 --count 200 --rate-hz 20
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import socket
import struct
import threading
import time

_HERE = pathlib.Path(__file__).resolve().parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _HERE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PROXY = _load("impairment_proxy")


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run(schedule_path, pair, count, rate_hz, events_path=None):
    schedule = json.loads(pathlib.Path(schedule_path).read_text())
    lport, uport = _free_port(), _free_port()
    mapping = {"pairs": {pair: {"pod_id": "selftest", "listen_host": "127.0.0.1",
                                "listen_port": lport, "upstream_host": "127.0.0.1",
                                "upstream_port": uport}}}
    violations = PROXY.validate_mapping(mapping)
    if violations:
        raise SystemExit("mapping rejected: %s" % violations)

    sink = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sink.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sink.bind(("127.0.0.1", uport))
    sink.settimeout(0.5)

    received = {}  # seq -> recv_monotonic
    stop = threading.Event()

    def sink_loop():
        while not stop.is_set():
            try:
                data, _ = sink.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            if len(data) >= 12:
                seq, send_ns = struct.unpack("!Iq", data[:12])
                received[seq] = time.monotonic_ns()
                del send_ns

    sink_thr = threading.Thread(target=sink_loop, daemon=True)
    sink_thr.start()

    horizon = PROXY.Schedule(schedule).horizon()
    duration = max(horizon, count / rate_hz) + 1.0
    fh = open(events_path, "w") if events_path else None
    proxy_thr = threading.Thread(target=PROXY.run_live,
                                 args=(schedule, mapping, duration, fh, None), daemon=True)
    proxy_thr.start()
    time.sleep(0.2)  # let the proxy bind

    cli = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sent = {}
    interval = 1.0 / rate_hz
    t0 = time.monotonic()
    for seq in range(count):
        send_ns = time.monotonic_ns()
        cli.sendto(struct.pack("!Iq", seq, send_ns) + b"probe", ("127.0.0.1", lport))
        sent[seq] = send_ns
        nxt = t0 + (seq + 1) * interval
        slack = nxt - time.monotonic()
        if slack > 0:
            time.sleep(slack)
    time.sleep(0.6)  # drain in-flight (delay windows)
    stop.set()
    proxy_thr.join(timeout=5.0)
    sink_thr.join(timeout=2.0)
    cli.close()
    sink.close()
    if fh:
        fh.close()

    delays_ms = [(received[s] - sent[s]) / 1e6 for s in sent if s in received]
    n_recv = len(delays_ms)
    mean_delay = sum(delays_ms) / n_recv if n_recv else None
    jitter = (max(delays_ms) - min(delays_ms)) if n_recv else None
    return {
        "schedule": schedule_path, "pair": pair,
        "packets_sent": count, "packets_received": n_recv,
        "observed_pdr": round(n_recv / count, 4) if count else None,
        "mean_one_way_delay_ms": round(mean_delay, 3) if mean_delay is not None else None,
        "delay_spread_ms": round(jitter, 3) if jitter is not None else None,
        "schedule_horizon_s": horizon, "note": "loopback mechanism validation (not DVD pods)",
    }


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--schedule", required=True)
    p.add_argument("--pair", required=True, help="SRC:DST present in the schedule")
    p.add_argument("--count", type=int, default=200)
    p.add_argument("--rate-hz", type=float, default=20.0)
    p.add_argument("--events", default=None)
    a = p.parse_args(argv)
    print(json.dumps(run(a.schedule, a.pair, a.count, a.rate_hz, a.events)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
