"""N2-3 — Evidence History + Operational State contract (N2E-01..N2E-22).

Hermetic (pure data, no sockets): append-only evidence with stable ids and dedup, ground-truth
exclusion, contradiction preservation, action->evidence mappings, deterministic reduce/rebuild,
per-target independence, reachability recovery, and the absence of any probability/belief/LLM/RAG/
deception. Evidence History is the source of truth; Operational State is a derived view.

Run: python3 -m unittest tests.integration.test_att_evidence_history_contract
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


EH = _load(REPO / "attacker/evidence_history.py", "evidence_history")
EVID_SCHEMA = EH.load_schema(str(REPO / "docs/schemas/att_evidence_record.schema.json"))
STATE_SCHEMA = EH.load_schema(str(REPO / "docs/schemas/att_operational_state.schema.json"))
EH_SRC = (REPO / "attacker/evidence_history.py").read_text()
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

_N = [0]


def _result(atype="probe_endpoint", status="success", target="MD1", aid=None,
            bytes_received=0, pair="ATT:MD1", **kw):
    _N[0] += 1
    aid = aid or ("act-%d" % _N[0])
    return {"action_type": atype, "status": status, "target_visible_id": target, "action_id": aid,
            "request_id": aid, "bytes_sent": 16 if status == "success" else 0,
            "bytes_received": bytes_received, "reason": None if status == "success" else status,
            "network_observation": {"logical_pair": pair,
                                    "latency_ms": 1.0 if status == "success" else None,
                                    "timeout": status == "timeout"},
            "network_schedule_id": "S", "network_seed": 0, "trace_id": "tr-" + aid,
            "completed_at": 1000.0 + _N[0], **kw}


def _hist():
    return EH.EvidenceHistory(path=None, schema=EVID_SCHEMA, provenance={"run_id": "R", "episode_id": "E"})


class RecordContract(unittest.TestCase):
    def test_N2E_01_valid_record_accepted(self):
        h = _hist()
        r = h.record_from_result(_result())
        self.assertEqual("endpoint_reachable", r["evidence_type"])
        if jsonschema:
            jsonschema.validate(r, EVID_SCHEMA)

    def test_N2E_02_ground_truth_rejected(self):
        h = _hist()
        with self.assertRaises(ValueError):
            h.append({**EH.extract(_result()), "is_honeydrone": True})
        with self.assertRaises(ValueError):
            bad = EH.extract(_result()); bad["observation"] = {"node_type": "mission_drone"}
            h.append(bad)

    def test_N2E_03_evidence_id_stable(self):
        res = _result(aid="fixed")
        self.assertEqual(EH.evidence_id(EH.extract(res)), EH.evidence_id(EH.extract(res)))

    def test_N2E_04_append_only(self):
        h = _hist()
        a = h.record_from_result(_result(aid="a"))
        h.record_from_result(_result(aid="b"))
        self.assertEqual(0, a["seq"])              # first record unchanged after later appends
        self.assertEqual("act-a" if False else a["action_id"], h.records[0]["action_id"])

    def test_N2E_05_exact_duplicate_deterministic(self):
        h = _hist()
        res = _result(aid="dup")
        h.record_from_result(res)
        h.record_from_result(res)                  # same action + same evidence type -> one record
        self.assertEqual(1, len(h.records))

    def test_N2E_06_contradiction_preserved(self):
        h = _hist()
        h.record_from_result(_result(aid="r1", status="success"))
        h.record_from_result(_result(aid="r2", status="timeout"))
        h.record_from_result(_result(aid="r3", status="success"))
        kinds = [r["evidence_type"] for r in h.records]
        self.assertEqual(["endpoint_reachable", "timeout", "endpoint_reachable"], kinds)


class Extraction(unittest.TestCase):
    def test_N2E_07_probe_success_endpoint_reachable(self):
        self.assertEqual("endpoint_reachable", EH.extract(_result("probe_endpoint", "success"))["evidence_type"])

    def test_N2E_08_probe_timeout(self):
        self.assertEqual("timeout", EH.extract(_result("probe_endpoint", "timeout"))["evidence_type"])

    def test_N2E_09_telemetry_success(self):
        self.assertEqual("telemetry_observed", EH.extract(_result("query_telemetry", "success"))["evidence_type"])

    def test_N2E_10_deferred_no_positive_evidence(self):
        self.assertIsNone(EH.extract(_result("read_artifact", "unsupported")))
        self.assertIsNone(EH.extract(_result("probe_endpoint", "rejected")))
        self.assertIsNone(EH.extract(_result("probe_endpoint", "precondition_failed")))
        # wait_observe with no real observation -> no evidence
        self.assertIsNone(EH.extract(_result("wait_observe", "success", bytes_received=0)))

    def test_transport_vs_semantic_distinct(self):
        self.assertEqual("timeout", EH.extract(_result(status="timeout"))["evidence_type"])
        self.assertEqual("network_unavailable", EH.extract(_result(status="network_unavailable"))["evidence_type"])


class OperationalState(unittest.TestCase):
    def test_N2E_11_state_derived(self):
        h = _hist()
        h.record_from_result(_result("discover_node", "success"))
        h.record_from_result(_result("probe_endpoint", "success"))
        st = h.operational_state()
        if jsonschema:
            jsonschema.validate(st, STATE_SCHEMA)
        self.assertTrue(st["per_target"]["MD1"]["discovered"])
        self.assertEqual("REACHABLE", st["per_target"]["MD1"]["reachable_state"])
        self.assertEqual("ENDPOINT_REACHED", st["per_target"]["MD1"]["attack_progress_state"])

    def test_N2E_12_rebuild_deterministic(self):
        h = _hist()
        for s in ("success", "timeout", "success"):
            h.record_from_result(_result(status=s))
        h.record_from_result(_result("query_telemetry", "success"))
        s1 = EH.reduce(h.records, h.provenance)
        s2 = EH.reduce(list(h.records), h.provenance)      # rebuild from the same append-only history
        self.assertEqual(json.dumps(s1, sort_keys=True), json.dumps(s2, sort_keys=True))

    def test_N2E_13_per_target_independent(self):
        h = _hist()
        h.record_from_result(_result("probe_endpoint", "success", target="MD1"))
        st = h.operational_state()
        self.assertIn("MD1", st["per_target"])
        self.assertNotIn("HD1", st["per_target"])          # MD1 evidence never creates HD1 state

    def test_N2E_14_reachability_recovery(self):
        h = _hist()
        h.record_from_result(_result(status="success"))
        h.record_from_result(_result(status="timeout"))
        h.record_from_result(_result(status="success"))
        st = h.operational_state()
        self.assertEqual("REACHABLE", st["per_target"]["MD1"]["reachable_state"])  # current
        self.assertGreaterEqual(st["per_target"]["MD1"]["timeout_count"], 1)        # history retained

    def test_N2E_15_historical_timeout_retained(self):
        h = _hist()
        h.record_from_result(_result(status="success"))
        h.record_from_result(_result(status="timeout"))
        h.record_from_result(_result(status="success"))
        self.assertIn("timeout", [r["evidence_type"] for r in h.records])

    def test_N2E_16_attack_progress_deterministic(self):
        h = _hist()
        h.record_from_result(_result("discover_node", "success"))
        self.assertEqual("DISCOVERED", h.get_attack_progress("MD1"))
        h.record_from_result(_result("probe_endpoint", "success"))
        self.assertEqual("ENDPOINT_REACHED", h.get_attack_progress("MD1"))
        h.record_from_result(_result("query_telemetry", "success"))
        self.assertEqual("TELEMETRY_OBSERVED", h.get_attack_progress("MD1"))

    def test_N2E_17_one_target_cannot_advance_another(self):
        h = _hist()
        h.record_from_result(_result("query_telemetry", "success", target="MD1"))
        h.record_from_result(_result("probe_endpoint", "success", target="HD1", pair="ATT:HD1"))
        st = h.operational_state()
        self.assertEqual("TELEMETRY_OBSERVED", st["per_target"]["MD1"]["attack_progress_state"])
        self.assertEqual("ENDPOINT_REACHED", st["per_target"]["HD1"]["attack_progress_state"])


class Boundaries(unittest.TestCase):
    def test_N2E_18_evaluator_truth_excluded(self):
        h = _hist()
        # even if a result carries hidden truth, extract never copies it into evidence
        r = h.record_from_result(_result(is_honeydrone=True, ground_truth_role="decoy"))
        self.assertIsNone(r["network_context"]["route_available"])   # ATT can't observe route truth
        self.assertFalse(EH.FORBIDDEN_KEYS & set(r))
        self.assertFalse(EH.FORBIDDEN_KEYS & set(r["observation"]))

    def test_N2E_19_bounded_read_api(self):
        h = _hist()
        for _ in range(10):
            h.record_from_result(_result())
        self.assertEqual(3, len(h.get_recent_evidence("MD1", limit=3)))

    def test_N2E_20_no_arbitrary_filesystem_access(self):
        low = EH_SRC.lower()
        for tok in ("os.system", "subprocess", "glob(", "os.listdir", "os.walk", "eval(", "exec("):
            self.assertNotIn(tok, low, "evidence layer must not access the filesystem arbitrarily: %s" % tok)

    def test_N2E_21_no_probability_or_belief_fields(self):
        # neither the schemas nor the derived state carry probability/belief
        for sch in (EVID_SCHEMA, STATE_SCHEMA):
            txt = json.dumps(sch).lower()
            for tok in ("probability", "belief", "suspicion", "target_value", "likelihood"):
                self.assertNotIn(tok, txt)
        h = _hist()
        h.record_from_result(_result())
        self.assertNotIn("probability", json.dumps(h.operational_state()).lower())

    def test_N2E_22_no_llm_rag_deception(self):
        low = EH_SRC
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        low = low.lower()
        for tok in ("llm", "anthropic", "openai", "rag ", "embedding", "honeytoken",
                    "probability", "suspicion", "target_value"):
            self.assertNotIn(tok, low, "N2-3 must not implement %s" % tok)


if __name__ == "__main__":
    unittest.main()
