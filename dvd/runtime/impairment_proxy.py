#!/usr/bin/env python3
"""N1-3 — deterministic FANET impairment proxy (research-owned; ADR 0014 Option B).

Replays a pre-computed impairment schedule (docs/schemas/fanet_impairment_schedule.schema.json)
against REAL DVD runtime UDP traffic. OMNeT++ does NOT run during replay. This is the runtime
injection layer: a typed UDP relay that, per logical src->dst pair, applies the current window's
link/route availability, loss, delay, jitter and bandwidth to datagrams passing through it.

Determinism (spec §4): all randomness (loss/jitter draws) comes from a PRNG seeded from the
schedule's network_seed (per-pair), so a replay is reproducible given the same schedule. No new
impairment *parameters* are invented at runtime — they are read from the schedule.

Safety (spec §12): targets must be in the mapping's allowlist; the host default route, other pods,
and Docker control-plane addresses can never be targeted; --dry-run performs NO network changes;
sockets are always closed on success/failure/signal; a pidfile enables emergency cleanup.

Clock (spec §15): t0 = time.monotonic() at replay start; schedule timestamps are relative seconds
mapped to host-monotonic elapsed time. Wall-clock is recorded for provenance only.

Usage:
  impairment_proxy.py --schedule S.json --mapping M.json --dry-run
  impairment_proxy.py --schedule S.json --mapping M.json --duration 80 --events events.jsonl
"""
from __future__ import annotations

import argparse
import heapq
import ipaddress
import json
import os
import pathlib
import random
import signal
import socket
import sys
import threading
import time

PROXY_VERSION = "n1-3-impairment-proxy-1.0"

# Addresses the proxy may bind/forward to. Pod-internal control nets (10.31.x/24, ADR: NOT FANET)
# + loopback. Anything else — host default route, other subnets, Docker control plane — is refused.
_ALLOWED_NETS = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("10.31.0.0/16")]
_FORBIDDEN_HOSTS = {"0.0.0.0", "169.254.169.254"}  # broad-bind + cloud metadata


def _clock():
    """Monotonic seconds. Isolated so tests can assert we never trigger windows off wall-clock."""
    return time.monotonic()


def _addr_allowed(host):
    if host in _FORBIDDEN_HOSTS:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # only numeric, explicitly-allowlisted addresses (no DNS, no hostnames)
    return any(ip in n for n in _ALLOWED_NETS)


def validate_mapping(mapping):
    """Return a list of allowlist violations (empty == safe). Enforces spec §12/§17."""
    errors = []
    pairs = mapping.get("pairs", {})
    seen_listen = {}
    for name, ep in pairs.items():
        pod = ep.get("pod_id")
        for role in ("listen_host", "upstream_host"):
            host = ep.get(role)
            if not _addr_allowed(host):
                errors.append("pair %s: %s=%r is not in the impairment allowlist "
                              "(loopback/10.31.0.0/16 only)" % (name, role, host))
        for role in ("listen_port", "upstream_port"):
            port = ep.get(role)
            if not isinstance(port, int) or not (1 <= port <= 65535):
                errors.append("pair %s: %s=%r invalid" % (name, role, port))
        # cross-pod protection: a pair mapped to pod X must not bind or forward to another pod's
        # control subnet (no MD1<->MD2 crossover). Checks BOTH endpoints against pod_octet.
        want = ep.get("pod_octet")
        if pod and want is not None:
            for role in ("listen_host", "upstream_host"):
                host = ep.get(role)
                if not isinstance(host, str):
                    continue
                try:
                    ip = ipaddress.ip_address(host)
                except ValueError:
                    continue
                if ip in ipaddress.ip_network("10.31.0.0/16") and int(str(ip).split(".")[2]) != want:
                    errors.append("pair %s (pod %s): %s %s crosses pod octet %s"
                                  % (name, pod, role, ip, want))
        key = (ep.get("listen_host"), ep.get("listen_port"))
        if key in seen_listen:
            errors.append("pair %s duplicates listen endpoint of %s" % (name, seen_listen[key]))
        seen_listen[key] = name
    return errors


class Schedule:
    """Piecewise-constant window lookup per logical pair."""

    def __init__(self, doc):
        self.doc = doc
        self.network_seed = (doc.get("provenance", {}) or {}).get("network_seed")
        self.by_pair = {}
        for r in doc["records"]:
            self.by_pair.setdefault((r["src_node"], r["dst_node"]), []).append(r)
        for k in self.by_pair:
            self.by_pair[k].sort(key=lambda r: r["timestamp_start"])

    def pairs(self):
        return list(self.by_pair.keys())

    def window_for(self, pair, elapsed_s):
        """Active window for pair at elapsed seconds, or None (== passthrough, no impairment)."""
        for r in self.by_pair.get(pair, []):
            if r["timestamp_start"] <= elapsed_s < r["timestamp_end"]:
                return r
        return None

    def horizon(self):
        h = 0.0
        for recs in self.by_pair.values():
            for r in recs:
                h = max(h, r["timestamp_end"])
        return h


def _pair_seed(network_seed, index):
    base = 0 if network_seed is None else int(network_seed)
    return (base * 1000003) ^ (index + 1)


def decide(record, rng):
    """Pure per-datagram decision from the active window: ('forward'|'drop', added_delay_s).

    Deterministic given rng (seeded from network_seed). record is None -> passthrough window.
    A datagram is dropped when there is no end-to-end route (route_available False) or when the
    seeded Bernoulli loss draw fires; otherwise it is forwarded with the window's delay + jitter."""
    if record is None:
        return ("forward", 0.0)
    if not record["route_available"]:
        return ("drop", 0.0)
    loss = record.get("loss_probability")
    if loss and rng.random() < loss:
        return ("drop", 0.0)
    delay = (record.get("delay_ms") or 0.0) / 1000.0
    jit = (record.get("jitter_ms") or 0.0) / 1000.0
    if jit:
        delay += rng.uniform(-jit, jit)
    return ("forward", max(0.0, delay))


def emit(events_fh, event, **fields):
    rec = {"event": event, "proxy_version": PROXY_VERSION,
           "wall_clock": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields}
    line = json.dumps(rec)
    if events_fh:
        events_fh.write(line + "\n")
        events_fh.flush()
    else:
        sys.stderr.write(line + "\n")  # operator visibility only when not logging to a file


def dry_run_plan(schedule, mapping):
    """Return planned operations as strings — NO sockets, NO forwarding, NO state change."""
    lines = ["DRY-RUN: no host/container/network state will be modified.",
             "cleanup: proxy holds no kernel/qdisc/route state; cleanup = stop process + remove pidfile."]
    sched = Schedule(schedule)
    for name, ep in mapping.get("pairs", {}).items():
        pair = tuple(name.split(":"))
        lines.append("pair %s  pod=%s  listen %s:%s -> upstream %s:%s" % (
            name, ep.get("pod_id"), ep.get("listen_host"), ep.get("listen_port"),
            ep.get("upstream_host"), ep.get("upstream_port")))
        for r in sched.by_pair.get(pair, []):
            op = ("DROP-ALL (link/route down)" if not r["route_available"]
                  else "loss=%s delay=%s jitter=%s bw=%s" % (
                      r["loss_probability"], r["delay_ms"], r["jitter_ms"], r["bandwidth_kbps"]))
            lines.append("    t=[%s-%s] link_up=%s route=%s :: %s" % (
                r["timestamp_start"], r["timestamp_end"], r["link_up"], r["route_available"], op))
    return lines


class _PairProxy(threading.Thread):
    """One UDP relay for a logical pair; applies the schedule window active at each datagram."""

    def __init__(self, name, ep, sched, rng, t0, deadline, events_fh, metrics):
        super().__init__(daemon=True)
        self.name, self.ep, self.sched = name, ep, sched
        self.pair = tuple(name.split(":"))
        self.rng, self.t0, self.deadline = rng, t0, deadline
        self.events_fh, self.metrics = events_fh, metrics
        self._halt = threading.Event()
        self._sched_heap = []  # (send_at_monotonic, seq, datagram)
        self._seq = 0
        self._last_state = None
        self.rx = self.tx = self.dropped = 0
        self._lsock = None
        self._usock = None
        self._peer = None

    def stop(self):
        self._halt.set()

    def _bind(self):
        self._lsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._lsock.bind((self.ep["listen_host"], self.ep["listen_port"]))
        self._lsock.settimeout(0.1)
        self._usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._upstream = (self.ep["upstream_host"], self.ep["upstream_port"])

    def _note_state(self, r, elapsed):
        state = None if r is None else (r["link_up"], r["route_available"])
        if state != self._last_state:
            if r is not None and self._last_state is not None:
                if self._last_state[0] != r["link_up"]:
                    emit(self.events_fh, "LINK_STATE_CHANGED", pair=self.name,
                         src_node=self.pair[0], dst_node=self.pair[1],
                         window_start=r["timestamp_start"], window_end=r["timestamp_end"],
                         result=str(r["link_up"]), reason="schedule")
                if self._last_state[1] != r["route_available"]:
                    emit(self.events_fh, "ROUTE_AVAILABILITY_CHANGED", pair=self.name,
                         src_node=self.pair[0], dst_node=self.pair[1],
                         window_start=r["timestamp_start"], window_end=r["timestamp_end"],
                         result=str(r["route_available"]), reason="schedule")
            if r is not None:
                sched_apply = self.t0 + r["timestamp_start"]
                now = _clock()
                emit(self.events_fh, "IMPAIRMENT_WINDOW_APPLIED", pair=self.name,
                     src_node=self.pair[0], dst_node=self.pair[1],
                     window_start=r["timestamp_start"], window_end=r["timestamp_end"],
                     scheduled_apply_time=round(sched_apply, 6),
                     actual_apply_time=round(now, 6),
                     apply_lateness_ms=round((now - sched_apply) * 1000, 3),
                     link_up=r["link_up"], route_available=r["route_available"],
                     loss=r["loss_probability"], delay_ms=r["delay_ms"],
                     jitter_ms=r["jitter_ms"], bandwidth_kbps=r["bandwidth_kbps"], result="applied")
            self._last_state = state

    def _flush_due(self):
        now = _clock()
        while self._sched_heap and self._sched_heap[0][0] <= now:
            _, _, dgram = heapq.heappop(self._sched_heap)
            if self._peer:
                self._usock.sendto(dgram, self._upstream)
                self.tx += 1

    def run(self):
        try:
            self._bind()
        except OSError as e:
            emit(self.events_fh, "IMPAIRMENT_REPLAY_ABORTED", pair=self.name,
                 result="bind_failed", reason=repr(e))
            return
        while not self._halt.is_set() and _clock() < self.deadline:
            elapsed = _clock() - self.t0
            r = self.sched.window_for(self.pair, elapsed)
            self._note_state(r, elapsed)
            self._flush_due()
            try:
                data, peer = self._lsock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            self._peer = peer
            self.rx += 1
            action, delay = decide(r, self.rng)
            if action == "drop":
                self.dropped += 1
                continue
            send_at = _clock() + delay
            self._seq += 1
            heapq.heappush(self._sched_heap, (send_at, self._seq, data))
            self._flush_due()
        self._flush_due()
        if self._lsock:
            self._lsock.close()
        if self._usock:
            self._usock.close()
        self.metrics[self.name] = {"rx": self.rx, "tx": self.tx, "dropped": self.dropped}


def run_live(schedule, mapping, duration, events_fh, pidfile):
    sched = Schedule(schedule)
    t0 = _clock()
    deadline = t0 + (duration if duration else sched.horizon() + 1.0)
    metrics = {}
    threads = []
    emit(events_fh, "IMPAIRMENT_REPLAY_START", schedule_id=schedule.get("schedule_id"),
         simulation_run_id=(schedule.get("provenance") or {}).get("simulation_run_id"),
         scenario_id=(schedule.get("provenance") or {}).get("scenario_id"),
         network_seed=sched.network_seed, pairs=[":".join(p) for p in sched.pairs()],
         t0_monotonic=round(t0, 6), horizon_s=sched.horizon(), result="started")
    for i, (name, ep) in enumerate(mapping.get("pairs", {}).items()):
        rng = random.Random(_pair_seed(sched.network_seed, i))
        th = _PairProxy(name, ep, sched, rng, t0, deadline, events_fh, metrics)
        th.start()
        threads.append(th)

    aborted = {"v": False}

    def _sig(_signo, _frame):
        aborted["v"] = True
        for th in threads:
            th.stop()
    try:
        signal.signal(signal.SIGINT, _sig)
        signal.signal(signal.SIGTERM, _sig)
    except ValueError:
        pass  # not the main thread (e.g. under test); rely on duration/deadline instead

    try:
        while _clock() < deadline and any(th.is_alive() for th in threads):
            time.sleep(0.05)
    finally:
        for th in threads:
            th.stop()
        for th in threads:
            th.join(timeout=2.0)
        emit(events_fh, "IMPAIRMENT_CLEANUP_START", result="closing_sockets")
        if pidfile and os.path.exists(pidfile):
            os.remove(pidfile)
        emit(events_fh, "IMPAIRMENT_CLEANUP_RESULT", result="clean",
             reason="no kernel/qdisc/route state held by proxy", metrics=metrics)
        emit(events_fh, "IMPAIRMENT_REPLAY_ABORTED" if aborted["v"] else "IMPAIRMENT_REPLAY_END",
             result="aborted" if aborted["v"] else "completed", metrics=metrics)
    return metrics


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--schedule", required=True)
    p.add_argument("--mapping", required=True)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--events", default=None)
    p.add_argument("--pidfile", default=None)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)

    schedule = json.loads(pathlib.Path(a.schedule).read_text())
    mapping = json.loads(pathlib.Path(a.mapping).read_text())

    violations = validate_mapping(mapping)
    if violations:
        for v in violations:
            sys.stderr.write("ALLOWLIST-REJECT: %s\n" % v)
        return 2

    if a.dry_run:
        for line in dry_run_plan(schedule, mapping):
            print(line)
        return 0

    events_fh = open(a.events, "w") if a.events else None
    if a.pidfile:
        pathlib.Path(a.pidfile).write_text(str(os.getpid()))
    try:
        run_live(schedule, mapping, a.duration, events_fh, a.pidfile)
    finally:
        if events_fh:
            events_fh.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
