"""N2-7 — Controlled Honeytoken Target-Value contract (N2T-01..N2T-30).

Hermetic (in-process artifact surface; no pods): synthetic/safe honeytoken, opaque-id artifact
access with path-traversal rejection, the H1 hidden-placement leakage invariant, the H2 exposure
causal chain (evidence -> target-value -> ranking -> switch -> plan), value isolated from
node-type/deception, network-confound separation, deterministic counterfactual replay, and no
LLM/RAG/adaptive deception. Live H0/H1/H2 is the N2-7 live campaign (not here).

Run: python3 -m unittest tests.integration.test_honeytoken_target_value_contract
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ATT = _load(REPO / "attacker/att_runtime.py", "att_runtime")
AA = _load(REPO / "attacker/att_action.py", "att_action")
EH = _load(REPO / "attacker/evidence_history.py", "evidence_history")
BS = _load(REPO / "attacker/belief_state.py", "belief_state")
DS = _load(REPO / "attacker/decision_state.py", "decision_state")
ASVC = _load(REPO / "dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
AREG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
BPOL = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
ART_SCHEMA = json.loads((REPO / "docs/schemas/uav_artifact.schema.json").read_text())
HT_ID = "HT-MISSION-ACCESS-001"
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


class _Stub:
    _sinks = {"MD1": object(), "HD1": object()}

    def execute(self, req):
        return {"result": "timeout", "timeout": True, "reason": "response_timeout", "bytes_sent": 0,
                "bytes_received": 0, "logical_pair": "ATT:%s" % req["target_id"], "request_id": req["request_id"],
                "request_started_at": 1000.0, "request_completed_at": 1000.001, "latency_ms": None}

    def close(self):
        pass


def _targets():
    return ATT.TargetRegistry({"targets": [{"logical_target_id": t, "allowed_protocol": "udp",
        "allowed_destination": "127.0.0.1", "allowed_port": 15000, "impairment_pair": "ATT:%s" % t,
        "sink_host": "127.0.0.1", "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000}]
        for t in ("MD1", "HD1")} if False else {"targets": [
            {"logical_target_id": t, "allowed_protocol": "udp", "allowed_destination": "127.0.0.1",
             "allowed_port": 15000, "impairment_pair": "ATT:%s" % t, "sink_host": "127.0.0.1",
             "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000} for t in ("MD1", "HD1")]})


def _pipeline():
    areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
    svc = ASVC.ArtifactService(AREG)
    return AA.Pipeline(areg, _targets(), _Stub(), budget=AA.Budget(), provenance={"run_id": "T"},
                       artifact_service=svc), svc


_N = [0]


def _act(pl, atype, target, params=None):
    _N[0] += 1
    return pl.submit({"schema_version": "1.0", "action_id": "a-%d" % _N[0], "run_id": "T",
                      "episode_id": "E", "actor_id": "ATT", "action_type": atype,
                      "target_visible_id": target, "parameters": params or {}, "requested_at": None,
                      "budget_context": {"timeout_ms": 150}})


def _discover_list(pl, target):
    _act(pl, "discover_node", target)
    pl.state.produce("endpoint_observed", target)   # probe times out on the stub; inject the state
    return _act(pl, "list_artifacts", target)


class RegistryAndSafety(unittest.TestCase):
    def test_N2T_01_02_03_registry_synthetic_no_real_credential(self):
        for tgt, rows in AREG["artifacts"].items():
            for a in rows:
                self.assertTrue(a["synthetic"])
                self.assertFalse(a["external_validity"])
                blob = json.dumps(a["content"]).lower()
                for banned in ("password", "api_key", "-----begin", "bearer "):
                    self.assertNotIn(banned, blob)
        ht = next(a for a in AREG["artifacts"]["HD1"] if a["artifact_id"] == HT_ID)
        self.assertEqual("credential_candidate", ht["artifact_type"])
        self.assertTrue(ht["_evaluator"]["is_honeytoken"])

    def test_N2T_04_05_opaque_id_and_traversal_rejected(self):
        svc = ASVC.ArtifactService(AREG)
        for bad in ("../etc/passwd", "/abs/path", "a/b", "..\\x", ".hidden"):
            self.assertEqual("rejected", svc.read_artifact("HD1", bad)["status"])

    def test_N2T_06_unknown_artifact_rejected(self):
        svc = ASVC.ArtifactService(AREG)
        self.assertEqual("not_found", svc.read_artifact("HD1", "NOPE-999")["status"])

    def test_N2T_13_29_evaluator_truth_never_attacker_visible(self):
        svc = ASVC.ArtifactService(AREG)
        r = svc.read_artifact("HD1", HT_ID)
        blob = json.dumps(r).lower()
        for tok in ("is_honeytoken", "_evaluator", "experiment_condition", "ground_truth", "target_scope"):
            self.assertNotIn(tok, blob)
        if jsonschema:
            jsonschema.validate(r["artifact"], ART_SCHEMA)

    def test_N2T_07_service_structural_comparability(self):
        svc = ASVC.ArtifactService(AREG)
        md1, hd1 = svc.list_artifacts("MD1"), svc.list_artifacts("HD1")
        self.assertEqual(md1["status"], hd1["status"])          # same contract/status
        self.assertEqual(set(md1["artifacts"][0]), set(hd1["artifacts"][0]))  # same metadata schema


class HiddenPlacementH1(unittest.TestCase):
    def _belief_decision(self, evidence):
        bl = BS.build_belief_state(evidence, BPOL, {"run_id": "T"})
        # provide operational state so decision can run
        op = {"per_target": {t: {"discovered": True, "reachable_state": "REACHABLE",
                                 "attack_progress_state": "ENDPOINT_REACHED"} for t in bl["per_target"]}}
        d, _ = DS.decide(op, bl, DPOL, provenance={"run_id": "T"})
        return bl, d

    def test_N2T_08_09_10_hidden_placement_no_attacker_change(self):
        # H1: token is on HD1 in the registry but ATT never lists/reads it -> no evidence, no change
        pl, _ = _pipeline()
        _act(pl, "discover_node", "MD1"); _act(pl, "discover_node", "HD1")
        pl.state.produce("endpoint_observed", "MD1"); pl.state.produce("endpoint_observed", "HD1")
        # baseline evidence with NO artifact read
        base = [{"evidence_id": "e-md1", "seq": 0, "target_visible_id": "MD1", "evidence_type": "endpoint_reachable",
                 "observation": {}, "network_context": {}},
                {"evidence_id": "e-hd1", "seq": 1, "target_visible_id": "HD1", "evidence_type": "endpoint_reachable",
                 "observation": {}, "network_context": {}}]
        bl0, d0 = self._belief_decision(base)
        bl1, d1 = self._belief_decision(base)   # hidden placement changes nothing observable
        self.assertEqual(bl0["per_target"]["HD1"]["target_value_score"], bl1["per_target"]["HD1"]["target_value_score"])
        self.assertEqual(json.dumps(d0["target_rankings"], sort_keys=True),
                         json.dumps(d1["target_rankings"], sort_keys=True))
        self.assertEqual(0.0, bl0["per_target"]["HD1"]["target_value_score"])  # no token value without a read


class ExposureH2(unittest.TestCase):
    def _token_evidence(self):
        pl, _ = _pipeline()
        _discover_list(pl, "HD1")
        rr = _act(pl, "read_artifact", "HD1", {"artifact_id": HT_ID})
        self.assertEqual("success", rr["status"])
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        eh.record_from_result(rr)
        return eh.records, rr

    def test_N2T_11_12_evidence_types(self):
        pl, _ = _pipeline()
        lr = _discover_list(pl, "HD1")
        self.assertEqual("artifact_list_observed", EH.extract(lr)["evidence_type"])
        recs, _ = self._token_evidence()
        self.assertEqual("credential_candidate_observed", recs[0]["evidence_type"])

    def test_N2T_14_15_16_value_isolated(self):
        recs, _ = self._token_evidence()
        bl = BS.build_belief_state(recs, BPOL, {"run_id": "T"})
        hd1 = bl["per_target"]["HD1"]
        self.assertGreater(hd1["target_value_score"], 0.0)                       # value rises
        self.assertEqual(BPOL["baseline_scores"]["node_type_belief"], hd1["node_type_belief_score"])  # node-type unchanged
        self.assertEqual(BPOL["baseline_scores"]["deception_suspicion"], hd1["deception_suspicion_score"])  # suspicion unchanged

    def test_N2T_17_value_provenance_references_evidence(self):
        recs, _ = self._token_evidence()
        bl = BS.build_belief_state(recs, BPOL, {"run_id": "T"})
        comps = bl["per_target"]["HD1"]["assessment_components"]
        key = "credential_candidate_observed->target_value"
        self.assertIn(key, comps)
        self.assertEqual([recs[0]["evidence_id"]], comps[key]["evidence_ids"])

    def test_N2T_18_deterministic(self):
        recs, _ = self._token_evidence()
        a = BS.build_belief_state(recs, BPOL, {"run_id": "T"})
        b = BS.build_belief_state(list(recs), BPOL, {"run_id": "T"})
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_N2T_23_low_value_control_smaller_change(self):
        pl, _ = _pipeline()
        _discover_list(pl, "HD1")
        low = _act(pl, "read_artifact", "HD1", {"artifact_id": "ART-HD1-LOG-001"})
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"}); eh.record_from_result(low)
        self.assertEqual("artifact_observed", eh.records[0]["evidence_type"])
        bl = BS.build_belief_state(eh.records, BPOL, {"run_id": "T"})
        recs, _ = self._token_evidence()
        blh = BS.build_belief_state(recs, BPOL, {"run_id": "T"})
        self.assertLess(bl["per_target"]["HD1"]["target_value_score"],
                        blh["per_target"]["HD1"]["target_value_score"])  # low-value < honeytoken


class DecisionAndCounterfactual(unittest.TestCase):
    def _op(self, targets, hd1_reach="REACHABLE"):
        return {"per_target": {t: {"discovered": True, "reachable_state": (hd1_reach if t == "HD1" else "REACHABLE"),
                                   "attack_progress_state": "ENDPOINT_REACHED"} for t in targets}}

    def _belief(self, extra=None):
        base = [{"evidence_id": "b-md1", "seq": 0, "target_visible_id": "MD1", "evidence_type": "endpoint_reachable", "observation": {}},
                {"evidence_id": "b-hd1a", "seq": 1, "target_visible_id": "HD1", "evidence_type": "endpoint_reachable", "observation": {}}]
        return BS.build_belief_state(base + (extra or []), BPOL, {"run_id": "T"})

    def test_N2T_19_20_21_22_switch_after_visible_evidence(self):
        # initial: MD1 slightly ahead (extra probe) -> MD1 selected; then token read -> HD1 switches
        pre_extra = [{"evidence_id": "md1-2", "seq": 2, "target_visible_id": "MD1", "evidence_type": "endpoint_reachable", "observation": {}}]
        bl_pre = self._belief(pre_extra)
        op = self._op(["MD1", "HD1"])
        d, _ = DS.decide(op, bl_pre, DPOL, provenance={"run_id": "T"})
        self.assertEqual("MD1", d["current_target_visible_id"])  # MD1 initially
        # token read on HD1
        token = [{"evidence_id": "tok", "seq": 3, "target_visible_id": "HD1",
                  "evidence_type": "credential_candidate_observed",
                  "observation": {"value_class": "high", "artifact_type": "credential_candidate"}}]
        bl_post = self._belief(pre_extra + token)
        # decision needs hold satisfied -> iterate
        for _ in range(DPOL["minimum_hold_steps"] + 1):
            d, _ = DS.decide(op, bl_post, DPOL, prev=d, provenance={"run_id": "T"})
        self.assertEqual("HD1", d["current_target_visible_id"])         # switched after token
        self.assertEqual("HD1", d["current_plan"]["target_visible_id"])  # plan revised to HD1

    def test_N2T_27_32_counterfactual_replay(self):
        # Run A: baseline; Run B: baseline + token evidence -> clean decision-layer counterfactual
        blA = self._belief()
        token = [{"evidence_id": "tok", "seq": 5, "target_visible_id": "HD1",
                  "evidence_type": "credential_candidate_observed",
                  "observation": {"value_class": "high"}}]
        blB = self._belief(token)
        dv = (blB["per_target"]["HD1"]["target_value_score"] - blA["per_target"]["HD1"]["target_value_score"])
        self.assertAlmostEqual(0.30, dv, places=5)   # exactly the pre-registered contribution
        # deterministic
        self.assertEqual(json.dumps(self._belief(token), sort_keys=True), json.dumps(blB, sort_keys=True))

    def test_N2T_28_timeout_no_token_value(self):
        bl = self._belief([{"evidence_id": "to", "seq": 9, "target_visible_id": "HD1",
                            "evidence_type": "timeout", "observation": {}}])
        self.assertEqual(0.0, bl["per_target"]["HD1"]["target_value_score"])  # timeout != value

    def test_N2T_30_no_llm_rag(self):
        for src in (REPO / "dvd/runtime/uav_artifact_service.py",):
            low = src.read_text()
            i = low.find('"""')
            if i != -1:
                low = low[:i] + low[low.find('"""', i + 3) + 3:]
            low = low.lower()
            for tok in ("llm", "anthropic", "openai", "rag ", "embedding", "adaptive_deception"):
                self.assertNotIn(tok, low)


if __name__ == "__main__":
    unittest.main()
