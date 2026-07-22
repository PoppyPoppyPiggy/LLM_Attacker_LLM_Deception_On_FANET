"""N1-3 — Deterministic FANET Impairment Replay: source + behaviour contract (N1I-01..N1I-20).

Hermetic (no live DVD, no OMNeT++, no Docker): the schedule generator is deterministic and
provenance-complete, the validator enforces the derivation invariants (§6-§8), the runtime proxy
is dry-runnable / allowlisted / monotonic / seed-deterministic, cleanup holds no host state, and
no live-OMNeT++ / attacker / deception code is present. A short loopback replay exercises the
actual UDP forward + drop path. See docs/N1_3_FANET_IMPAIRMENT_REPLAY.md, ADR 0014.

Run: python3 -m unittest tests.integration.test_fanet_impairment_contract
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import random
import socket
import tempfile
import threading
import time
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
FANET = REPO / "simulators/omnetpp/fanet"
GEN_PATH = FANET / "scripts/generate_impairment_schedule.py"
VAL_PATH = FANET / "scripts/validate_impairment_schedule.py"
PROXY_PATH = REPO / "dvd/runtime/impairment_proxy.py"
CLEAN_PATH = REPO / "dvd/runtime/impairment_cleanup.py"
MAPPING_PATH = REPO / "dvd/runtime/impairment_mapping.json"
SCHEMA_PATH = REPO / "docs/schemas/fanet_impairment_schedule.schema.json"
GITIGNORE = (REPO / ".gitignore").read_text()

PROXY_SRC = PROXY_PATH.read_text()
GEN_SRC = GEN_PATH.read_text()
VAL_SRC = VAL_PATH.read_text()
CLEAN_SRC = CLEAN_PATH.read_text()
N1_3_SOURCES = PROXY_SRC + GEN_SRC + VAL_SRC + CLEAN_SRC


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GEN = _load(GEN_PATH, "generate_impairment_schedule")
VAL = _load(VAL_PATH, "validate_impairment_schedule")
PROXY = _load(PROXY_PATH, "impairment_proxy")
CLEAN = _load(CLEAN_PATH, "impairment_cleanup")
SCHEMA = json.loads(SCHEMA_PATH.read_text())
PAIRS = [("GCS", "MD1"), ("GCS", "MD2"), ("ATT", "MD1"), ("ATT", "HD1")]


def _write_run_dir(d, moving=True):
    """Synthesize a minimal normalized OMNeT++ run: GCS-MD1 goes multi-hop; ATT-MD1 partitions."""
    d = pathlib.Path(d)
    links, routes = [], []
    for t in (0.0, 5.0, 10.0, 15.0, 20.0):
        # GCS-MD1 and ATT-MD1 are multi-hop only (via MD4) — no direct link — so the ATT-MD4
        # break at t=10..15 partitions ATT->MD1 end-to-end.
        for a, b in [("GCS", "MD2"), ("MD2", "GCS"), ("ATT", "HD1"), ("HD1", "ATT"),
                     ("GCS", "MD4"), ("MD4", "GCS"), ("MD4", "MD1"), ("MD1", "MD4"),
                     ("ATT", "MD4"), ("MD4", "ATT")]:
            # ATT-MD4 breaks at t=10..15 so ATT->MD1 (via MD4) loses its route in that window
            up = not (a in ("ATT", "MD4") and b in ("ATT", "MD4") and 10.0 <= t < 15.0)
            links.append({"simulation_run_id": "sim-x", "scenario_id": "T3-M1-AODV-DVD",
                          "seed": 0, "timestamp": t, "src_node": a, "dst_node": b,
                          "distance": 100.0, "snir": None, "packet_error_rate": None,
                          "physical_link_state": "up" if up else "down"})
    manifest = {"simulation_run_id": "sim-x", "scenario_id": "T3-M1-AODV-DVD", "seed": 0,
                "routing_protocol": "AODV", "mobility_phase": "M1" if moving else "M0",
                "moving_node": "MD3" if moving else None,
                "moving_node_trajectory_source": "generated/md3_mobility.bonnmotion" if moving else None,
                "communication_range_m": 250.0, "omnetpp_version": "6.0.3", "inet_version": "4.5",
                "git_commit": "deadbeef"}
    (d / "link_trace.jsonl").write_text("\n".join(json.dumps(r) for r in links) + "\n")
    (d / "route_trace.jsonl").write_text("\n".join(json.dumps(r) for r in routes) + "\n")
    (d / "run_manifest.json").write_text(json.dumps(manifest))
    return d


def _gen(variant, run_dir, **kw):
    return GEN.build(variant, str(run_dir) if run_dir else None, PAIRS, 500,
                     "%s-test" % variant, kw or None)


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class ScheduleGeneration(unittest.TestCase):
    def test_N1I_01_schema_valid(self):
        with tempfile.TemporaryDirectory() as td:
            rd = _write_run_dir(td)
            for v in ("I0", "I1", "I2", "I3"):
                sched = _gen(v, rd)
                self.assertEqual([], VAL.validate(sched, SCHEMA), "%s should validate" % v)

    def test_N1I_03_deterministic_generation(self):
        with tempfile.TemporaryDirectory() as td:
            rd = _write_run_dir(td)
            self.assertEqual(json.dumps(_gen("I2", rd), sort_keys=True),
                             json.dumps(_gen("I2", rd), sort_keys=True))

    def test_N1I_16_source_simulation_hash_recorded(self):
        with tempfile.TemporaryDirectory() as td:
            rd = _write_run_dir(td)
            prov = _gen("I2", rd)["provenance"]
            self.assertEqual("sim-x", prov["simulation_run_id"])
            self.assertTrue(prov["configuration_hash"])
            self.assertTrue(prov["trajectory_metadata_hash"])
            self.assertEqual("6.0.3", prov["toolchain"]["omnetpp_version"])

    def test_route_transition_surfaces_from_source(self):
        # ATT->MD1 must lose its route (loss=1.0) during the ATT-MD4 break window [10,15).
        with tempfile.TemporaryDirectory() as td:
            rd = _write_run_dir(td)
            recs = [r for r in _gen("I2", rd)["records"]
                    if (r["src_node"], r["dst_node"]) == ("ATT", "MD1")]
            downs = [r for r in recs if not r["route_available"]]
            self.assertTrue(downs, "expected a route-unavailable window for ATT->MD1")
            self.assertTrue(all(r["loss_probability"] == 1.0 for r in downs))
            self.assertTrue(any(9.0 <= r["timestamp_start"] <= 15.0 for r in downs))


class ScheduleValidation(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.rd = _write_run_dir(self.td.name)
        self.sched = _gen("I2", self.rd)

    def tearDown(self):
        self.td.cleanup()

    def test_N1I_02_provenance_required(self):
        s = json.loads(json.dumps(self.sched))
        s["provenance"]["configuration_hash"] = None
        self.assertTrue(any("configuration_hash" in e for e in VAL.validate(s, SCHEMA)))

    def test_N1I_03_no_overlap_per_pair(self):
        s = json.loads(json.dumps(self.sched))
        a = dict(s["records"][0]); a.update(src_node="GCS", dst_node="MD1",
                                             timestamp_start=1.0, timestamp_end=9.0)
        b = dict(a); b.update(timestamp_start=5.0, timestamp_end=12.0)
        s["records"] = [a, b]
        self.assertTrue(any("overlap" in e for e in VAL.validate(s, SCHEMA)))

    def test_N1I_04_probabilities_bounded(self):
        s = json.loads(json.dumps(self.sched))
        s["records"][0]["loss_probability"] = 1.5
        self.assertTrue(VAL.validate(s, SCHEMA))  # schema max=1 OR invariant

    def test_N1I_05_units_explicit_in_schema(self):
        props = SCHEMA["$defs"]["window"]["properties"]
        self.assertIn("ms", props["delay_ms"]["description"])
        self.assertIn("kbit", props["bandwidth_kbps"]["description"])

    def test_N1I_06_missing_not_silently_zeroed(self):
        s = json.loads(json.dumps(self.sched))
        up = next(r for r in s["records"] if r["route_available"])
        up["delay_ms"] = 0.0  # a derived up+routed window must keep null, not 0
        self.assertTrue(any("missing measurement" in e for e in VAL.validate(s, SCHEMA)))

    def test_derived_up_routed_magnitudes_are_null(self):
        for r in self.sched["records"]:
            if r["route_available"]:
                self.assertIsNone(r["delay_ms"])
                self.assertIsNone(r["loss_probability"])
                self.assertIsNone(r["bandwidth_kbps"])

    def test_route_unavailable_is_total_loss(self):
        for r in self.sched["records"]:
            if not r["route_available"]:
                self.assertEqual(1.0, r["loss_probability"])


class SyntheticI4(unittest.TestCase):
    def test_i4_is_labelled_synthetic_and_has_partition(self):
        s = _gen("I4", None)
        self.assertEqual("synthetic_validation", s["derivation_method"])
        self.assertIn("derived_validation_scenario", s["provenance_note"])
        self.assertEqual([], VAL.validate(s, SCHEMA))
        part = [r for r in s["records"] if not r["route_available"]]
        self.assertTrue(part, "I4 must contain a partition window")
        self.assertTrue(all(r["derivation_method"] == "synthetic_validation" for r in s["records"]))

    def test_N1I_18_I0_is_empty_control(self):
        s = _gen("I0", None)
        self.assertEqual([], s["records"])
        self.assertEqual("none", s["derivation_method"])


class RuntimeSafety(unittest.TestCase):
    def setUp(self):
        self.mapping = json.loads(MAPPING_PATH.read_text())

    def test_N1I_08_default_mapping_allowlisted(self):
        self.assertEqual([], PROXY.validate_mapping(self.mapping))

    def test_N1I_09_host_default_route_rejected(self):
        m = json.loads(json.dumps(self.mapping))
        m["pairs"]["GCS:MD1"]["upstream_host"] = "192.168.1.1"
        self.assertTrue(PROXY.validate_mapping(m))

    def test_N1I_10_docker_network_rejected(self):
        m = json.loads(json.dumps(self.mapping))
        m["pairs"]["GCS:MD1"]["listen_host"] = "172.18.0.2"
        self.assertTrue(PROXY.validate_mapping(m))

    def test_N1I_09b_broad_bind_rejected(self):
        m = json.loads(json.dumps(self.mapping))
        m["pairs"]["GCS:MD1"]["listen_host"] = "0.0.0.0"
        self.assertTrue(PROXY.validate_mapping(m))

    def test_N1I_15_md1_cannot_reference_md2_interface(self):
        m = json.loads(json.dumps(self.mapping))
        m["pairs"]["GCS:MD1"].update(listen_host="10.31.2.4", pod_octet=1)  # pod MD1 octet=1, addr=2
        errs = PROXY.validate_mapping(m)
        self.assertTrue(any("crosses pod octet" in e for e in errs))

    def test_N1I_07_dry_run_no_modification(self):
        port = _free_port()
        m = {"pairs": {"A:B": {"pod_id": "MD1", "listen_host": "127.0.0.1", "listen_port": port,
                               "upstream_host": "127.0.0.1", "upstream_port": _free_port()}}}
        sched = _gen("I4", None)
        lines = PROXY.dry_run_plan(sched, m)
        self.assertTrue(any("DRY-RUN" in ln for ln in lines))
        # nothing was bound: the port is still free
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", port))  # must not raise
        s.close()

    def test_N1I_11_cleanup_always_in_plan(self):
        lines = PROXY.dry_run_plan(_gen("I4", None), json.loads(MAPPING_PATH.read_text()))
        self.assertTrue(any("cleanup" in ln.lower() for ln in lines))

    def test_N1I_12_monotonic_timing(self):
        self.assertIn("time.monotonic", PROXY_SRC)
        self.assertIn("elapsed", PROXY_SRC)
        # windows are triggered off elapsed monotonic time, never wall-clock
        self.assertNotIn("time.time()", PROXY_SRC)

    def test_N1I_13_lateness_measured(self):
        self.assertIn("apply_lateness_ms", PROXY_SRC)
        self.assertIn("scheduled_apply_time", PROXY_SRC)
        self.assertIn("actual_apply_time", PROXY_SRC)


class RuntimeDeterminismAndForwarding(unittest.TestCase):
    def test_decide_seed_deterministic(self):
        rec = {"route_available": True, "link_up": True, "loss_probability": 0.5,
               "delay_ms": None, "jitter_ms": None}
        r1, r2 = random.Random(PROXY._pair_seed(7, 0)), random.Random(PROXY._pair_seed(7, 0))
        d1 = [PROXY.decide(rec, r1) for _ in range(50)]
        d2 = [PROXY.decide(rec, r2) for _ in range(50)]
        self.assertEqual(d1, d2)
        self.assertIn("drop", [x[0] for x in d1])  # 0.5 loss must drop some

    def test_decide_route_down_always_drops(self):
        rec = {"route_available": False, "link_up": False, "loss_probability": 1.0,
               "delay_ms": None, "jitter_ms": None}
        for _ in range(20):
            self.assertEqual("drop", PROXY.decide(rec, random.Random(1))[0])

    def test_N1I_14_loopback_replay_forwards_and_drops(self):
        lport, uport = _free_port(), _free_port()
        recv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        recv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        recv.bind(("127.0.0.1", uport))
        recv.settimeout(0.4)
        sched = {"schema_version": "1.0", "schedule_id": "lb", "variant": "I4",
                 "provenance": {"simulation_run_id": "sim-x", "scenario_id": "s", "network_seed": 3,
                                "configuration_hash": "h", "trajectory_metadata_hash": None,
                                "toolchain": {"generator_version": "t"}},
                 "aggregation_interval_ms": 500, "derivation_method": "synthetic_validation",
                 "derivation_version": "1.0", "pairs": [["A", "B"]],
                 "records": [
                     {"schedule_id": "lb", "simulation_run_id": "sim-x", "scenario_id": "s",
                      "network_seed": 3, "timestamp_start": 0.0, "timestamp_end": 0.6,
                      "src_node": "A", "dst_node": "B", "link_up": True, "route_available": True,
                      "delay_ms": None, "jitter_ms": None, "loss_probability": None,
                      "bandwidth_kbps": None, "source_link_state": "up",
                      "source_route_state": "established",
                      "derivation_method": "synthetic_validation", "derivation_version": "1.0"},
                     {"schedule_id": "lb", "simulation_run_id": "sim-x", "scenario_id": "s",
                      "network_seed": 3, "timestamp_start": 0.6, "timestamp_end": 1.6,
                      "src_node": "A", "dst_node": "B", "link_up": False, "route_available": False,
                      "delay_ms": None, "jitter_ms": None, "loss_probability": 1.0,
                      "bandwidth_kbps": None, "source_link_state": "down",
                      "source_route_state": "lost",
                      "derivation_method": "synthetic_validation", "derivation_version": "1.0"}]}
        self.assertEqual([], VAL.validate(sched, SCHEMA))
        mapping = {"pairs": {"A:B": {"pod_id": "MD1", "listen_host": "127.0.0.1",
                                     "listen_port": lport, "upstream_host": "127.0.0.1",
                                     "upstream_port": uport}}}
        self.assertEqual([], PROXY.validate_mapping(mapping))

        with tempfile.TemporaryDirectory() as td:
            events = pathlib.Path(td) / "events.jsonl"
            with open(events, "w") as fh:
                th = threading.Thread(target=PROXY.run_live,
                                      args=(sched, mapping, 1.5, fh, None), daemon=True)
                th.start()
                time.sleep(0.25)
                cli = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                cli.sendto(b"pass", ("127.0.0.1", lport))  # passthrough window
                got_pass = True
                try:
                    recv.recvfrom(65535)
                except socket.timeout:
                    got_pass = False
                time.sleep(0.6)  # now in the route-down window
                cli.sendto(b"drop", ("127.0.0.1", lport))
                dropped = False
                try:
                    recv.recvfrom(65535)
                except socket.timeout:
                    dropped = True
                th.join(timeout=3.0)
                cli.close()
            recv.close()
            evs = [json.loads(li) for li in events.read_text().splitlines() if li.strip()]
        names = [e["event"] for e in evs]
        self.assertTrue(got_pass, "datagram in the passthrough window should be forwarded")
        self.assertTrue(dropped, "datagram in the route-down window should be dropped")
        self.assertIn("IMPAIRMENT_REPLAY_START", names)
        self.assertIn("IMPAIRMENT_REPLAY_END", names)
        self.assertIn("IMPAIRMENT_CLEANUP_RESULT", names)


class CleanupTool(unittest.TestCase):
    def test_cleanup_removes_stale_pidfile(self):
        with tempfile.TemporaryDirectory() as td:
            pf = pathlib.Path(td) / "proxy.pid"
            pf.write_text("999999")  # a pid that is not running
            out = CLEAN.cleanup_pidfile(str(pf))
            self.assertEqual("not_running", out["result"])
            self.assertFalse(pf.exists())

    def test_cleanup_never_shells_out(self):
        # cleanup only signals a pid + removes a pidfile; it must never shell out to tc/ip/iptables.
        self.assertNotIn("import subprocess", CLEAN_SRC)
        self.assertNotIn("os.system", CLEAN_SRC)
        self.assertNotIn("os.popen", CLEAN_SRC)


class Boundaries(unittest.TestCase):
    def test_N1I_17_generated_schedules_gitignored(self):
        self.assertIn("artifacts/impairment/", GITIGNORE)

    def test_N1I_18_no_live_omnetpp_cosim(self):
        low = N1_3_SOURCES.lower()
        for tok in ("realtimescheduler", "tap/tun", "tapdevice", "mininet", "co-simulation",
                    "cosimulation", "network-in-the-loop"):
            self.assertNotIn(tok, low, "N1-3 must not implement live OMNeT++ integration: %s" % tok)

    def test_N1I_19_no_attacker_or_deception(self):
        low = N1_3_SOURCES.lower()
        for tok in ("honeytoken", "decoy", "attacker_belief", "deception_rag", "llm", "world model"):
            self.assertNotIn(tok, low, "N1-3 must not implement attacker/deception: %s" % tok)

    def test_N1I_20_previous_n1_contracts_present(self):
        for name in ("test_omnetpp_fanet_static_contract.py",
                     "test_dvd_gps_omnetpp_mobility_contract.py",
                     "test_fanet_model_contract.py"):
            self.assertTrue((REPO / "tests/integration" / name).exists(), name)


REPORT = _load(REPO / "dvd/runtime/impairment_report.py", "impairment_report")
COMPOSE = (REPO / "stack_generator/pod.compose.yaml").read_text()
POD_ENVS = list((REPO / "stack_generator/pods").glob("*.env"))


class PodIntegration(unittest.TestCase):
    """N1-3 integration wiring: real pod endpoints, backward-compatible override, isolation."""

    def setUp(self):
        self.mapping = json.loads(MAPPING_PATH.read_text())

    def test_mapping_listener_uniqueness(self):
        seen = set()
        for name, ep in self.mapping["pairs"].items():
            key = (ep["listen_host"], ep["listen_port"])
            self.assertNotIn(key, seen, "duplicate listener %s for %s" % (key, name))
            seen.add(key)

    def test_real_mapping_is_allowlisted(self):
        self.assertEqual([], PROXY.validate_mapping(self.mapping))

    def test_no_md1_md2_crossover(self):
        # every pair's endpoints must stay within its own pod octet
        for name, ep in self.mapping["pairs"].items():
            for role in ("listen_host", "upstream_host"):
                self.assertTrue(ep[role].startswith("10.31.%d." % ep["pod_octet"]),
                                "%s %s escapes pod octet %d" % (name, role, ep["pod_octet"]))
        # a forged MD1 pair forwarding to MD2's GCS must be rejected
        m = json.loads(json.dumps(self.mapping))
        m["pairs"]["GCS:MD1"]["upstream_host"] = "10.31.2.4"
        errs = PROXY.validate_mapping(m)
        self.assertTrue(any("upstream_host" in e and "crosses pod octet" in e for e in errs))

    def test_default_direct_path_preserved(self):
        # impairment disabled (var unset) -> frozen direct GCS endpoint
        self.assertIn("DVD_GCS_ENDPOINT=${POD_IMPAIRMENT_GCS_ENDPOINT:-${GCS_IP}:14550}", COMPOSE)

    def test_impairment_enabled_only_by_explicit_config(self):
        # the override defaults to empty via `:-`; no pod env sets it by default
        self.assertIn(":-${GCS_IP}:14550}", COMPOSE)
        for env in POD_ENVS:
            self.assertNotIn("POD_IMPAIRMENT_GCS_ENDPOINT", env.read_text(),
                             "%s must not enable impairment by default" % env.name)

    def test_no_control_plane_endpoint_targeted(self):
        # real mapping: no host default route / docker bridge / management address
        for name, ep in self.mapping["pairs"].items():
            for role in ("listen_host", "upstream_host"):
                self.assertTrue(PROXY._addr_allowed(ep[role]), "%s %s not allowlisted" % (name, role))
        for bad in ("172.17.0.1", "192.168.0.1", "0.0.0.0", "169.254.169.254"):
            m = json.loads(json.dumps(self.mapping))
            m["pairs"]["GCS:MD1"]["upstream_host"] = bad
            self.assertTrue(PROXY.validate_mapping(m), "%s should be rejected" % bad)

    def test_cleanup_restores_direct_operation(self):
        # restoring direct operation = clearing the override; the compose default then resolves to
        # the frozen direct GCS endpoint, and cleanup itself never persists an endpoint change.
        self.assertIn("${POD_IMPAIRMENT_GCS_ENDPOINT:-${GCS_IP}:14550}", COMPOSE)
        self.assertNotIn("DVD_GCS_ENDPOINT", CLEAN_SRC)

    def test_att_pairs_have_live_source_from_n2_1(self):
        # N2-1 provides the ATT runtime as the live source for the ATT pairs (was false in N1-3).
        self.assertTrue(self.mapping["pairs"]["ATT:MD1"]["live_source"])
        self.assertTrue(self.mapping["pairs"]["ATT:HD1"]["live_source"])
        self.assertTrue(self.mapping["pairs"]["GCS:MD1"]["live_source"])

    def test_report_computes_observed_pdr(self):
        events = [
            {"event": "IMPAIRMENT_REPLAY_START", "t0_monotonic": 100.0},
            {"event": "ROUTE_AVAILABILITY_CHANGED", "pair": "GCS:MD1", "result": "False",
             "window_start": 3.0, "wall_clock": "z"},
            {"event": "IMPAIRMENT_WINDOW_APPLIED", "pair": "GCS:MD1", "window_start": 3.0,
             "scheduled_apply_time": 103.0, "actual_apply_time": 103.01, "apply_lateness_ms": 10.0},
            {"event": "IMPAIRMENT_REPLAY_END",
             "metrics": {"GCS:MD1": {"rx": 100, "tx": 75, "dropped": 25},
                         "GCS:MD2": {"rx": 100, "tx": 100, "dropped": 0}}},
        ]
        rep = REPORT.report(events)
        self.assertEqual(0.75, rep["pairs"]["GCS:MD1"]["observed_delivery_pdr"])
        self.assertEqual(1.0, rep["pairs"]["GCS:MD2"]["observed_delivery_pdr"])
        self.assertEqual(10.0, rep["max_apply_lateness_ms"])
        self.assertEqual(1, len(rep["state_transitions"]))


if __name__ == "__main__":
    unittest.main()
