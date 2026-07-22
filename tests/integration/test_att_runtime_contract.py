"""N2-1 — ATT Runtime Node: source + behaviour contract (N2A-01..N2A-20).

Hermetic (no live DVD, no pods): ATT logical identity, "not a UAV pod", explicit target registry,
strict typed action validation, append-only observations without ground-truth labels, real ATT
impairment-pair mapping, and the absence of any belief/LLM/RAG/deception code. A loopback test
drives the executor through the real N1-3 impairment proxy (probe round-trip + partition timeout).

Run: python3 -m unittest tests.integration.test_att_runtime_contract
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import socket
import tempfile
import threading
import time
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
ATT_PATH = REPO / "attacker/att_runtime.py"
TARGETS_PATH = REPO / "attacker/att_targets.json"
MAPPING_PATH = REPO / "dvd/runtime/impairment_mapping.json"
PROXY_PATH = REPO / "dvd/runtime/impairment_proxy.py"
ATT_SRC = ATT_PATH.read_text()


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ATT = _load(ATT_PATH, "att_runtime")
EVAL = _load(REPO / "attacker/att_eval.py", "att_eval")
PROXY = _load(PROXY_PATH, "impairment_proxy")
TARGETS = json.loads(TARGETS_PATH.read_text())
MAPPING = json.loads(MAPPING_PATH.read_text())
REGISTRY = ATT.TargetRegistry(TARGETS)  # parse-only; binds no sockets


def _code_only(src):
    """Strip the module docstring + full-line comments so token scans see CODE, not prose."""
    i = src.find('"""')
    if i != -1:
        j = src.find('"""', i + 3)
        src = src[:i] + src[j + 3:]
    lines = [ln for ln in src.splitlines() if not ln.lstrip().startswith("#")]
    return "\n".join(lines).lower()


ATT_CODE = _code_only(ATT_SRC)


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _loopback_targets(listen, sink):
    return {"targets": [{"logical_target_id": "MD1", "allowed_protocol": "udp",
                         "allowed_destination": "127.0.0.1", "allowed_port": listen,
                         "impairment_pair": "ATT:MD1", "sink_host": "127.0.0.1",
                         "sink_port": sink, "timeout_min_ms": 100, "timeout_max_ms": 5000}]}


def _write(doc):
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(doc, tf)
    tf.close()
    return tf.name


def _loopback_runtime(max_actions=5):
    listen, sink = _free_port(), _free_port()
    return ATT.build_runtime(_write(_loopback_targets(listen, sink)), None, max_actions)


class Identity(unittest.TestCase):
    def test_N2A_01_logical_identity(self):
        self.assertEqual("ATT", ATT.ATT_NODE_ID)
        self.assertEqual("10.20.0.200", ATT.ATT_FANET_IP)
        self.assertFalse(ATT.ATT_FORWARDING_ENABLED)
        self.assertIsNone(ATT.ATT_MAVLINK_SYSID)

    def test_N2A_02_not_a_uav_pod(self):
        rt = _loopback_runtime()
        try:
            self.assertFalse(rt.health()["is_uav_pod"])
        finally:
            rt.close()
        for tok in ("sim_vehicle", "ardupilot", "mavproxy", "flight-controller",
                    "flight_controller", "stage1", "sitl"):
            self.assertNotIn(tok, ATT_CODE, "ATT must not embed UAV-pod components: %s" % tok)


class TargetRegistry(unittest.TestCase):
    def test_N2A_03_targets_explicit(self):
        ids = {t["logical_target_id"] for t in TARGETS["targets"]}
        self.assertEqual({"MD1", "HD1"}, ids)

    def test_N2A_04_unknown_target_rejected(self):
        with self.assertRaises(ValueError):
            ATT.validate_request({"action": "probe_endpoint", "target_id": "MD9",
                                  "request_id": "r", "timeout_ms": 500}, REGISTRY)

    def test_N2A_05_arbitrary_port_ignored(self):
        # a request cannot inject a destination/port; the executor uses only the registry
        cfg, _ = ATT.validate_request(
            {"action": "query_telemetry", "target_id": "MD1", "request_id": "r",
             "timeout_ms": 500, "port": 9999, "destination": "9.9.9.9", "url": "http://x"},
            REGISTRY)
        self.assertEqual(15013, cfg["allowed_port"])
        self.assertEqual("10.31.1.1", cfg["allowed_destination"])

    def test_N2A_06_non_udp_protocol_rejected(self):
        reg = ATT.TargetRegistry({"targets": [{"logical_target_id": "X", "allowed_protocol": "tcp",
                                  "allowed_destination": "127.0.0.1", "allowed_port": 1,
                                  "impairment_pair": "ATT:X", "sink_host": "127.0.0.1",
                                  "sink_port": 2, "timeout_min_ms": 1, "timeout_max_ms": 9}]})
        with self.assertRaises(ValueError):
            ATT.validate_request({"action": "probe_endpoint", "target_id": "X",
                                  "request_id": "r", "timeout_ms": 5}, reg)


class ActionValidation(unittest.TestCase):
    def test_N2A_07_no_arbitrary_shell(self):
        for tok in ("subprocess", "os.system", "os.popen", "eval(", "exec(", "shell=true",
                    "/var/run/docker.sock"):
            self.assertNotIn(tok, ATT_CODE, "ATT must not expose shells/host escape: %s" % tok)

    def test_N2A_08_action_schema_typed(self):
        for bad in ({"target_id": "MD1", "request_id": "r", "timeout_ms": 500},           # no action
                    {"action": "rm_rf", "target_id": "MD1", "request_id": "r", "timeout_ms": 5},
                    {"action": "probe_endpoint", "target_id": "MD1", "request_id": "r"}):   # no timeout
            with self.assertRaises(ValueError):
                ATT.validate_request(bad, REGISTRY)

    def test_N2A_09_request_id_required(self):
        with self.assertRaises(ValueError):
            ATT.validate_request({"action": "probe_endpoint", "target_id": "MD1",
                                  "timeout_ms": 500}, REGISTRY)
        with self.assertRaises(ValueError):
            ATT.validate_request({"action": "probe_endpoint", "target_id": "MD1",
                                  "request_id": "", "timeout_ms": 500}, REGISTRY)

    def test_N2A_10_timeout_bounds_enforced(self):
        for tmo in (50, 99, 5001, 60000):
            with self.assertRaises(ValueError):
                ATT.validate_request({"action": "probe_endpoint", "target_id": "MD1",
                                      "request_id": "r", "timeout_ms": tmo}, REGISTRY)


class Observations(unittest.TestCase):
    def test_N2A_11_append_only(self):
        with tempfile.TemporaryDirectory() as td:
            log = pathlib.Path(td) / "obs.jsonl"
            rec = ATT.ObservationRecorder(str(log))
            rec.record({"request_id": "a", "result": "success"})
            rec.record({"request_id": "b", "result": "timeout"})
            lines = log.read_text().splitlines()
            self.assertEqual(2, len(lines))
            self.assertEqual("a", json.loads(lines[0])["request_id"])
            self.assertEqual(2, rec.count)

    def test_N2A_12_exclude_ground_truth(self):
        rec = ATT.ObservationRecorder(None)
        with self.assertRaises(ValueError):
            rec.record({"request_id": "a", "result": "success", "honeydrone": True})
        with self.assertRaises(ValueError):
            rec.record({"request_id": "a", "node_type": "mission_drone"})
        # the fixed observation key set carries none of the forbidden ground-truth labels
        clean = {"request_id", "action", "target_id", "logical_pair", "result", "latency_ms",
                 "bytes_sent", "bytes_received", "timeout", "reason", "att_node_id"}
        self.assertFalse(clean & ATT.FORBIDDEN_OBS_KEYS)


class MappingIntegration(unittest.TestCase):
    def test_N2A_13_att_md1_mapping_real(self):
        md1 = next(t for t in TARGETS["targets"] if t["logical_target_id"] == "MD1")
        pair = MAPPING["pairs"]["ATT:MD1"]
        self.assertEqual(md1["allowed_destination"], pair["listen_host"])
        self.assertEqual(md1["allowed_port"], pair["listen_port"])
        self.assertEqual(md1["sink_host"], pair["upstream_host"])
        self.assertEqual(md1["sink_port"], pair["upstream_port"])
        self.assertTrue(pair["live_source"])

    def test_N2A_14_att_hd1_mapping_real(self):
        hd1 = next(t for t in TARGETS["targets"] if t["logical_target_id"] == "HD1")
        pair = MAPPING["pairs"]["ATT:HD1"]
        self.assertEqual(hd1["allowed_destination"], pair["listen_host"])
        self.assertEqual(hd1["sink_port"], pair["upstream_port"])
        self.assertTrue(pair["live_source"])

    def test_N2A_15_pair_listeners_unique(self):
        seen = set()
        for name, ep in MAPPING["pairs"].items():
            key = (ep["listen_host"], ep["listen_port"])
            self.assertNotIn(key, seen, "duplicate listener for %s" % name)
            seen.add(key)

    def test_N2A_16_direct_mode_preserved(self):
        # the ATT sink (direct-tee target) is distinct from the proxy listener, so telemetry can be
        # teed directly to ATT (no proxy) — impairment is not implicit in the ATT path.
        for t in TARGETS["targets"]:
            self.assertNotEqual((t["sink_host"], t["sink_port"]),
                                (t["allowed_destination"], t["allowed_port"]))

    def test_N2A_17_impairment_mode_explicit(self):
        # the ATT runtime itself applies NO impairment; impairment exists only when the N1-3 proxy
        # is explicitly run with a schedule.
        for tok in ("loss_probability", "netem", "tc qdisc", "packeterror", "qdisc"):
            self.assertNotIn(tok, ATT_CODE, "ATT must not implement impairment itself: %s" % tok)

    def test_N2A_18_att_pair_cannot_cross_map(self):
        m = json.loads(json.dumps(MAPPING))
        m["pairs"]["ATT:MD1"]["upstream_host"] = "10.31.5.1"   # MD1 pair -> HD1 subnet
        errs = PROXY.validate_mapping(m)
        self.assertTrue(any("ATT:MD1" in e and "crosses pod octet" in e for e in errs))


class RuntimeLifecycle(unittest.TestCase):
    def test_N2A_19_cleanup_available(self):
        listen, sink = _free_port(), _free_port()
        rt = ATT.build_runtime(_write(_loopback_targets(listen, sink)), None, 5)
        self.assertEqual("ok", rt.health()["status"])
        rt.close()
        # after close the sink port is free to rebind
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", sink))
        s.close()

    def test_N2A_20_no_belief_llm_rag_deception(self):
        # scan CODE only (docstring strings that NAME these to disclaim them are excluded).
        # tokens that are legitimate defensive constants (is_decoy/role in FORBIDDEN_OBS_KEYS)
        # are intentionally not scanned here — N2A-12 covers those.
        for tok in ("belief", "target_value", "suspicion", "plan_revision", "attack_progress",
                    "llm", "anthropic", "openai", "embedding", "honeytoken", "deception"):
            self.assertNotIn(tok, ATT_CODE, "N2-1 must not implement %s" % tok)


class LoopbackThroughProxy(unittest.TestCase):
    """Drive the ATT executor through the real N1-3 impairment proxy on loopback."""

    def _proxy(self, listen, sink, records, dur):
        mapping = {"pairs": {"ATT:MD1": {"pod_id": "MD1", "listen_host": "127.0.0.1",
                                         "listen_port": listen, "upstream_host": "127.0.0.1",
                                         "upstream_port": sink}}}
        self.assertEqual([], PROXY.validate_mapping(mapping))
        sched = {"schema_version": "1.0", "schedule_id": "s", "variant": "I4",
                 "provenance": {"network_seed": 0}, "records": records}
        th = threading.Thread(target=PROXY.run_live, args=(sched, mapping, dur, None, None),
                              daemon=True)
        th.start()
        time.sleep(0.25)
        return th

    def test_probe_success_clean_and_timeout_partition(self):
        listen, sink = _free_port(), _free_port()
        tpath = _write(_loopback_targets(listen, sink))

        self._proxy(listen, sink, [], 4)  # clean passthrough
        rt = ATT.build_runtime(tpath, None, 20, {"run_id": "R", "network_seed": 0})
        o = rt.act({"action": "probe_endpoint", "target_id": "MD1",
                    "request_id": "req-001", "timeout_ms": 1000})
        self.assertEqual("success", o["result"])
        self.assertGreater(o["bytes_sent"], 0)
        self.assertGreater(o["bytes_received"], 0)
        self.assertEqual("ATT:MD1", o["logical_pair"])
        self.assertFalse(o["timeout"])
        rt.close()

        part = [{"src_node": "ATT", "dst_node": "MD1", "timestamp_start": 0.0,
                 "timestamp_end": 8.0, "link_up": False, "route_available": False,
                 "loss_probability": 1.0, "delay_ms": None, "jitter_ms": None,
                 "bandwidth_kbps": None}]
        listen2, sink2 = _free_port(), _free_port()
        tpath2 = _write(_loopback_targets(listen2, sink2))
        self._proxy(listen2, sink2, part, 3)
        rt2 = ATT.build_runtime(tpath2, None, 20, {"run_id": "R"})
        o2 = rt2.act({"action": "probe_endpoint", "target_id": "MD1",
                      "request_id": "req-002", "timeout_ms": 700})
        self.assertEqual("timeout", o2["result"])
        self.assertTrue(o2["timeout"])
        self.assertEqual("response_timeout", o2["reason"])
        rt2.close()


class EvaluatorClassification(unittest.TestCase):
    """Interval-aware classification of probe [start,completed] against [T_apply_down,T_apply_up)."""

    DOWN, UP = 1000.0, 1015.0  # raw-monotonic-style apply times

    def _o(self, s, c, r="success"):
        return {"request_started_at": s, "request_completed_at": c, "result": r}

    def test_N2C_pre(self):
        self.assertEqual("PRE", EVAL.classify(self._o(998.0, 998.3), self.DOWN, self.UP))

    def test_N2C_boundary_down(self):
        # starts before down, completes after down (e.g. a probe timing out across the transition)
        self.assertEqual("BOUNDARY_DOWN", EVAL.classify(self._o(999.7, 1000.5), self.DOWN, self.UP))

    def test_N2C_partition_core(self):
        self.assertEqual("PARTITION_CORE", EVAL.classify(self._o(1005.0, 1005.3), self.DOWN, self.UP))

    def test_N2C_boundary_up(self):
        self.assertEqual("BOUNDARY_UP", EVAL.classify(self._o(1014.8, 1015.4), self.DOWN, self.UP))

    def test_N2C_post(self):
        self.assertEqual("POST", EVAL.classify(self._o(1016.0, 1016.3), self.DOWN, self.UP))

    def test_boundary_excluded_from_core_ratios(self):
        obs = ([self._o(990 + i, 990 + i + 0.2) for i in range(5)]                      # PRE success
               + [self._o(999.7, 1000.6, "timeout")]                                    # BOUNDARY_DOWN
               + [self._o(1000 + i, 1000 + i + 0.2, "timeout") for i in range(1, 14)]   # CORE timeout
               + [self._o(1014.8, 1015.5, "success")]                                   # BOUNDARY_UP
               + [self._o(1016 + i, 1016 + i + 0.2) for i in range(5)])                 # POST success
        res = EVAL.evaluate(obs, [], "ATT:MD1")  # no events -> times None; use direct classify instead
        # with no proxy events, times are None -> everything UNCLASSIFIED; verify via explicit times
        buckets = {}
        for o in obs:
            buckets.setdefault(EVAL.classify(o, self.DOWN, self.UP), []).append(o)
        self.assertEqual(1, len(buckets["BOUNDARY_DOWN"]))
        self.assertEqual(1, len(buckets["BOUNDARY_UP"]))
        self.assertEqual(13, len(buckets["PARTITION_CORE"]))
        self.assertTrue(all(o["result"] == "timeout" for o in buckets["PARTITION_CORE"]))
        self.assertEqual(res["PARTITION_CORE"]["count"], 0)  # empty because events absent (documented)

    def test_proxy_lateness_from_events_not_observations(self):
        events = [
            {"event": "IMPAIRMENT_WINDOW_APPLIED", "pair": "ATT:MD1", "route_available": False,
             "scheduled_apply_time": 1000.0, "actual_apply_time": 1000.05},
            {"event": "IMPAIRMENT_WINDOW_APPLIED", "pair": "ATT:MD1", "route_available": True,
             "scheduled_apply_time": 1015.0, "actual_apply_time": 1015.06},
        ]
        t = EVAL.proxy_apply_times(events, "ATT:MD1")
        self.assertAlmostEqual(50.0, t["proxy_down_lateness_ms"], places=1)
        self.assertAlmostEqual(60.0, t["proxy_up_lateness_ms"], places=1)

    def test_negative_observation_time_cannot_imply_negative_network_lateness(self):
        # a probe completing before T_apply_down is PRE (never core); proxy lateness is independent
        # of observations and stays event-derived, so no ATT timestamp can produce network lateness.
        events = [{"event": "IMPAIRMENT_WINDOW_APPLIED", "pair": "ATT:MD1", "route_available": False,
                   "scheduled_apply_time": 1000.0, "actual_apply_time": 1000.0},
                  {"event": "IMPAIRMENT_WINDOW_APPLIED", "pair": "ATT:MD1", "route_available": True,
                   "scheduled_apply_time": 1015.0, "actual_apply_time": 1015.0}]
        early = [self._o(999.0, 999.5, "timeout")]  # completes BEFORE the down transition
        res = EVAL.evaluate(early, events, "ATT:MD1")
        self.assertEqual("PRE", EVAL.classify(early[0], 1000.0, 1015.0))
        self.assertEqual(0, res["PARTITION_CORE"]["count"])            # not counted as a core failure
        self.assertEqual(0.0, res["proxy_timing"]["proxy_down_lateness_ms"])  # from events, on time


if __name__ == "__main__":
    unittest.main()
