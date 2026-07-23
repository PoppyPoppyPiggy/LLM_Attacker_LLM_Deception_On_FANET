#!/usr/bin/env python3
"""N2-1 — ATT Runtime Node (research-owned; ADR 0015).

A minimal, bounded attacker runtime that generates real ATT-originated network traffic toward
registered targets (MD1, HD1) and records structured observations. It closes the N1-3 deferred
item "ATT-originated live-flow validation": ATT flows traverse the existing deterministic N1-3
impairment proxy, so a scheduled ATT->target outage produces observable ATT timeouts.

This is N2-1 ONLY — transport + observation validation. There is NO belief state, NO planning,
NO LLM/RAG/deception, NO honeytoken. The runtime records what it observes; nothing more.

Flow model (ADR 0015):
  * probe_endpoint : ATT sends a tagged datagram to the target's impairment-pair proxy listener;
    the proxy forwards it to ATT's sink -> a round-trip that measures the ATT->target path. Needs
    no target cooperation; a partition window drops it -> timeout.
  * query_telemetry: ATT observes the target's REAL telemetry, teed to ATT through the same proxy
    (companion /add-udp-destination). No telemetry within the window -> timeout.
  * wait_observe  : passive observation for the window; counts datagrams.

Safety: the runtime exposes NO arbitrary shell / URL / port / raw packets / host FS / Docker
socket. Only registered actions against explicitly allow-listed targets (Target Registry). Every
action is request-id'd and timeout/budget-bounded.

Serve:  att_runtime.py serve --targets attacker/att_targets.json --http 127.0.0.1:8099 \
            --log artifacts/attacker/att_observations.jsonl
Act:    POST /action  {"action","target_id","request_id","timeout_ms"}  -> observation JSON
Health: GET  /health
"""
from __future__ import annotations

import argparse
import json
import pathlib
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ATT_NODE_ID = "ATT"
ATT_FANET_IP = "10.20.0.200"          # logical FANET identity (NOT the runtime host address)
ATT_FORWARDING_ENABLED = False
ATT_MAVLINK_SYSID = None
RUNTIME_VERSION = "n2-1-att-runtime-1.0"
ALLOWED_ACTIONS = ("probe_endpoint", "query_telemetry", "wait_observe")
PROBE_TAG = b"ATTPROBE:"

# Ground-truth role labels the ATT runtime must NEVER learn or record at this stage.
FORBIDDEN_OBS_KEYS = frozenset({
    "mission_drone", "honeydrone", "validated_diversion", "defender_win",
    "node_type", "is_decoy", "role", "ground_truth"})


class TargetRegistry:
    """Explicit allow-list of targets. Rejects unknown targets/ports/protocols/paths."""

    def __init__(self, doc):
        self.targets = {}
        for t in doc["targets"]:
            tid = t["logical_target_id"]
            self.targets[tid] = {
                "allowed_protocol": t["allowed_protocol"],
                "allowed_destination": t["allowed_destination"],
                "allowed_port": int(t["allowed_port"]),
                "impairment_pair": t["impairment_pair"],
                "sink_host": t["sink_host"], "sink_port": int(t["sink_port"]),
                "timeout_min_ms": int(t["timeout_min_ms"]),
                "timeout_max_ms": int(t["timeout_max_ms"]),
                "role": t.get("role", "control"),
            }

    def get(self, target_id):
        if target_id not in self.targets:
            raise ValueError("unknown target_id %r (not in registry)" % target_id)
        return self.targets[target_id]

    def ids(self):
        return list(self.targets)


class BudgetGuard:
    """Bounds total actions per runtime session (spec: Timeout/Budget Guard)."""

    def __init__(self, max_actions):
        self.max_actions = max_actions
        self.used = 0
        self._lock = threading.Lock()

    def take(self):
        with self._lock:
            if self.used >= self.max_actions:
                return False
            self.used += 1
            return True

    def remaining(self):
        return max(0, self.max_actions - self.used)


class ObservationRecorder:
    """Append-only structured observation log (never overwrites; excludes ground-truth labels)."""

    def __init__(self, path):
        self.path = pathlib.Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.count = 0

    def record(self, obs):
        bad = FORBIDDEN_OBS_KEYS & set(obs)
        if bad:
            raise ValueError("observation must not carry ground-truth labels: %s" % sorted(bad))
        with self._lock:
            self.count += 1
            if self.path:
                with self.path.open("a") as fh:
                    fh.write(json.dumps(obs) + "\n")
        return obs


def validate_request(req, registry):
    """Return (target_cfg, timeout_ms) or raise ValueError. Strict typed request."""
    if not isinstance(req, dict):
        raise ValueError("request must be a JSON object")
    action = req.get("action")
    if action not in ALLOWED_ACTIONS:
        raise ValueError("action must be one of %s" % (ALLOWED_ACTIONS,))
    rid = req.get("request_id")
    if not isinstance(rid, str) or not rid:
        raise ValueError("request_id (non-empty string) is required")
    target_id = req.get("target_id")
    cfg = registry.get(target_id)  # raises on unknown target
    if cfg["allowed_protocol"] != "udp":
        raise ValueError("only udp is allowed")
    timeout_ms = req.get("timeout_ms")
    if not isinstance(timeout_ms, (int, float)):
        raise ValueError("timeout_ms (number) is required")
    if not (cfg["timeout_min_ms"] <= timeout_ms <= cfg["timeout_max_ms"]):
        raise ValueError("timeout_ms %s outside target bounds [%s,%s]"
                         % (timeout_ms, cfg["timeout_min_ms"], cfg["timeout_max_ms"]))
    return cfg, float(timeout_ms)


class BoundedNetworkExecutor:
    """Binds one UDP sink per target and runs the three registered actions. No raw/arbitrary I/O."""

    def __init__(self, registry, provenance=None):
        self.registry = registry
        self.provenance = provenance or {}
        self._sinks = {}
        self.unavailable = {}   # target_id -> bind error (e.g. its pod net is not up)
        self._start = time.monotonic()
        for tid in registry.ids():
            c = registry.get(tid)
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((c["sink_host"], c["sink_port"]))
            except OSError as e:  # pod net not up yet — mark unavailable, keep other targets usable
                s.close()
                self.unavailable[tid] = str(e)
                continue
            s.settimeout(0.05)
            self._sinks[tid] = s

    def close(self):
        for s in self._sinks.values():
            s.close()

    def _drain(self, sock):
        while True:
            try:
                sock.recvfrom(65535)
            except (socket.timeout, BlockingIOError):
                return
            except OSError:
                return

    def execute(self, req):
        cfg, timeout_ms = validate_request(req, self.registry)
        action, tid, rid = req["action"], req["target_id"], req["request_id"]
        # raw CLOCK_MONOTONIC start (system-wide on Linux -> directly comparable to the impairment
        # proxy's actual_apply_time, so probe/transition classification needs no cross-process offset)
        t_action = time.monotonic()
        if tid not in self._sinks:
            return {
                "wall_clock_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "monotonic_elapsed_ms": round((time.monotonic() - self._start) * 1000, 1),
                "request_started_at": round(t_action, 6), "request_completed_at": round(time.monotonic(), 6),
                "run_id": self.provenance.get("run_id"), "episode_id": self.provenance.get("episode_id"),
                "att_node_id": ATT_NODE_ID, "request_id": rid, "action": action, "target_id": tid,
                "logical_pair": cfg["impairment_pair"], "result": "error",
                "reason": "sink_unavailable:%s" % self.unavailable.get(tid, "not_bound"),
                "latency_ms": None, "bytes_sent": 0, "bytes_received": 0, "timeout": False,
                "network_schedule_id": self.provenance.get("network_schedule_id"),
                "network_seed": self.provenance.get("network_seed"),
                "trace_id": "%s-%s" % (self.provenance.get("run_id") or "att", rid)}
        sink = self._sinks[tid]
        bytes_sent = bytes_recv = 0
        latency_ms = None
        result = "error"
        reason = None
        timed_out = False

        if action == "probe_endpoint":
            self._drain(sink)
            payload = PROBE_TAG + rid.encode()[:64]
            tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                bytes_sent = tx.sendto(payload, (cfg["allowed_destination"], cfg["allowed_port"]))
                deadline = time.monotonic() + timeout_ms / 1000.0
                while time.monotonic() < deadline:
                    try:
                        data, _ = sink.recvfrom(65535)
                    except (socket.timeout, BlockingIOError):
                        continue
                    if data.startswith(PROBE_TAG) and data[len(PROBE_TAG):] == rid.encode()[:64]:
                        latency_ms = round((time.monotonic() - t_action) * 1000, 3)
                        bytes_recv = len(data)
                        result = "success"
                        break
                else:
                    result, timed_out, reason = "timeout", True, "response_timeout"
            finally:
                tx.close()

        elif action == "query_telemetry":
            deadline = time.monotonic() + timeout_ms / 1000.0
            while time.monotonic() < deadline:
                try:
                    data, _ = sink.recvfrom(65535)
                except (socket.timeout, BlockingIOError):
                    continue
                if data.startswith(PROBE_TAG):
                    continue  # ignore our own probes; count only target telemetry
                if latency_ms is None:
                    latency_ms = round((time.monotonic() - t_action) * 1000, 3)
                    result = "success"
                bytes_recv += len(data)
                break
            if result != "success":
                result, timed_out, reason = "timeout", True, "response_timeout"

        elif action == "wait_observe":
            deadline = time.monotonic() + timeout_ms / 1000.0
            n = 0
            while time.monotonic() < deadline:
                try:
                    data, _ = sink.recvfrom(65535)
                except (socket.timeout, BlockingIOError):
                    continue
                if data.startswith(PROBE_TAG):
                    continue
                if latency_ms is None:
                    latency_ms = round((time.monotonic() - t_action) * 1000, 3)
                bytes_recv += len(data)
                n += 1
            result = "success" if n else "no_observation"
            reason = None if n else "no_datagrams_in_window"

        return {
            "wall_clock_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "monotonic_elapsed_ms": round((time.monotonic() - self._start) * 1000, 1),
            "request_started_at": round(t_action, 6),
            "request_completed_at": round(time.monotonic(), 6),
            "run_id": self.provenance.get("run_id"),
            "episode_id": self.provenance.get("episode_id"),
            "att_node_id": ATT_NODE_ID,
            "request_id": rid, "action": action, "target_id": tid,
            "logical_pair": cfg["impairment_pair"],
            "result": result, "reason": reason,
            "latency_ms": latency_ms, "bytes_sent": bytes_sent, "bytes_received": bytes_recv,
            "timeout": timed_out,
            "network_schedule_id": self.provenance.get("network_schedule_id"),
            "network_seed": self.provenance.get("network_seed"),
            "trace_id": "%s-%s" % (self.provenance.get("run_id") or "att", rid),
        }


class AttRuntime:
    """Ties registry + executor + recorder + budget guard together behind a health/action API.

    The N2-2 deterministic action pipeline (if wired) reuses this SAME executor — /attack_action
    runs the full contract; /action stays the N2-1 lower-level transport probe. One execution
    engine, no legacy bypass."""

    def __init__(self, registry, recorder, budget, provenance=None, pipeline=None):
        self.registry = registry
        self.recorder = recorder
        self.budget = budget
        self.executor = BoundedNetworkExecutor(registry, provenance)
        self.provenance = provenance or {}
        self.pipeline = pipeline
        if pipeline is not None:
            pipeline.executor = self.executor  # bind the pipeline to this runtime's executor

    def act(self, req):
        if not self.budget.take():
            raise RuntimeError("action budget exhausted")
        obs = self.executor.execute(req)
        return self.recorder.record(obs)

    def health(self):
        return {
            "status": "ok", "att_node_id": ATT_NODE_ID, "fanet_ip": ATT_FANET_IP,
            "forwarding_enabled": ATT_FORWARDING_ENABLED, "mavlink_sysid": ATT_MAVLINK_SYSID,
            "runtime_version": RUNTIME_VERSION, "targets": self.registry.ids(),
            "targets_bound": list(self.executor._sinks), "targets_unavailable": self.executor.unavailable,
            "actions_remaining": self.budget.remaining(),
            "observations_recorded": self.recorder.count,
            "is_uav_pod": False,
        }

    def close(self):
        self.executor.close()


def _make_handler(runtime):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_a):  # silence default stderr access log
            pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, runtime.health())
            elif self.path == "/observations":
                self._send(200, {"observations_recorded": runtime.recorder.count})
            else:
                self._send(404, {"error": "not_found"})

        def do_POST(self):
            if self.path not in ("/action", "/attack_action"):
                self._send(404, {"error": "not_found"})
                return
            n = int(self.headers.get("Content-Length", 0))
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                self._send(400, {"error": "invalid_json"})
                return
            if self.path == "/attack_action":
                if runtime.pipeline is None:
                    self._send(404, {"error": "pipeline_not_configured"})
                    return
                self._send(200, runtime.pipeline.submit(req))  # deterministic; never raises on bad input
                return
            try:
                obs = runtime.act(req)
            except ValueError as e:
                self._send(400, {"error": "rejected", "reason": str(e)})
                return
            except RuntimeError as e:
                self._send(429, {"error": "budget", "reason": str(e)})
                return
            self._send(200, obs)

    return Handler


def _load_module(rel, name):
    import importlib.util
    p = pathlib.Path(__file__).resolve().parents[1] / rel
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _load_att_action():
    return _load_module("attacker/att_action.py", "att_action")


def build_runtime(targets_path, log_path, max_actions, provenance=None,
                  action_registry_path=None, action_schema_path=None,
                  actions_log=None, results_log=None, artifact_registry_path=None):
    doc = json.loads(pathlib.Path(targets_path).read_text())
    registry = TargetRegistry(doc)
    recorder = ObservationRecorder(log_path)
    budget = BudgetGuard(max_actions)
    pipeline = None
    if action_registry_path:
        aa = _load_att_action()
        areg = aa.load_registry(action_registry_path)
        aschema = aa.load_schema(action_schema_path) if action_schema_path else None
        art_svc = None
        if artifact_registry_path:
            asvc = _load_module("dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
            art_svc = asvc.ArtifactService(asvc.load_registry(artifact_registry_path))
        pipeline = aa.Pipeline(areg, registry, None, budget=aa.Budget(), schema=aschema,
                               provenance=provenance, actions_log=actions_log,
                               results_log=results_log, artifact_service=art_svc)
    return AttRuntime(registry, recorder, budget, provenance, pipeline)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["serve"])
    p.add_argument("--targets", required=True)
    p.add_argument("--http", default="127.0.0.1:8099")
    p.add_argument("--log", default=None)
    p.add_argument("--max-actions", type=int, default=10000)
    p.add_argument("--run-id", default=None)
    p.add_argument("--episode-id", default=None)
    p.add_argument("--network-schedule-id", default=None)
    p.add_argument("--network-seed", type=int, default=None)
    _repo = pathlib.Path(__file__).resolve().parents[1]
    p.add_argument("--action-registry", default=str(_repo / "attacker/action_registry.json"))
    p.add_argument("--action-schema", default=str(_repo / "docs/schemas/att_action.schema.json"))
    p.add_argument("--actions-log", default=None)
    p.add_argument("--results-log", default=None)
    a = p.parse_args(argv)

    prov = {"run_id": a.run_id, "episode_id": a.episode_id,
            "network_schedule_id": a.network_schedule_id, "network_seed": a.network_seed}
    runtime = build_runtime(a.targets, a.log, a.max_actions, prov,
                            action_registry_path=a.action_registry, action_schema_path=a.action_schema,
                            actions_log=a.actions_log, results_log=a.results_log)
    host, _, port = a.http.partition(":")
    server = ThreadingHTTPServer((host, int(port)), _make_handler(runtime))
    print(json.dumps({"event": "ATT_RUNTIME_START", **runtime.health(), "http": a.http}))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.close()
        print(json.dumps({"event": "ATT_RUNTIME_STOP", "observations": runtime.recorder.count}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
