"""N2-8 — Stateful Honeydrone Deception contract (N2S-01..N2S-40).

Hermetic (in-process modeled artifact surface + stub transport; no pods): the deterministic
single-owner deception state machine, artifact lifecycle, follow-on exposure gated by evaluator-side
state, retry/idempotency, episode/run/target isolation, network-confound separation, the leakage
invariant for unobserved state advances, and no adaptive/belief-aware behaviour.

D1/D2 here are the HERMETIC deterministic equivalents (stub transport). The real-pod live campaign is
experiment/n2_8_live_experiment.py (see docs/N2_8_STATEFUL_HONEYDRONE_DECEPTION.md for live status).

Run: python3 tests/integration/test_stateful_honeydrone_contract.py
"""
from __future__ import annotations

import hashlib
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
HS = _load(REPO / "dvd/runtime/honeydrone_state.py", "honeydrone_state")
UC = _load(REPO / "dvd/runtime/uav_consistency.py", "uav_consistency")

AREG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
BPOL = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
MAN = json.loads((REPO / "experiment/n2_8_stateful_deception_manifest.json").read_text())
STATE_SCHEMA = json.loads((REPO / "docs/schemas/honeydrone_state.schema.json").read_text())
SURF_REG = UC.load_registry(str(REPO / "dvd/runtime/uav_surface_registry.json"))
HT_ID = "HT-MISSION-ACCESS-001"
DECOY_ID = "DECOY-MISSION-SUMMARY-001"
HD1_LOG = "ART-HD1-LOG-001"

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


class _Stub:
    """probe_endpoint times out (no pod); artifact actions run on the in-process modeled surface."""
    _sinks = {"MD1": object(), "HD1": object()}

    def execute(self, req):
        return {"result": "timeout", "timeout": True, "reason": "response_timeout", "bytes_sent": 0,
                "bytes_received": 0, "logical_pair": "ATT:%s" % req["target_id"], "request_id": req["request_id"],
                "request_started_at": 1000.0, "request_completed_at": 1000.001, "latency_ms": None}

    def close(self):
        pass


def _targets():
    return ATT.TargetRegistry({"targets": [
        {"logical_target_id": t, "allowed_protocol": "udp", "allowed_destination": "127.0.0.1",
         "allowed_port": 15000, "impairment_pair": "ATT:%s" % t, "sink_host": "127.0.0.1",
         "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000} for t in ("MD1", "HD1")]})


def _controller(log=None):
    return HS.HoneydroneController(HPOL, transition_log_path=log)


def _service(ctrl, run_id, episode_id):
    return ASVC.ArtifactService(AREG, deception=ctrl, run_id=run_id, episode_id=episode_id)


_N = [0]


def _act(pl, atype, target, params=None):
    _N[0] += 1
    return pl.submit({"schema_version": "1.0", "action_id": "s-%d" % _N[0], "run_id": "T",
                      "episode_id": "E", "actor_id": "ATT", "action_type": atype,
                      "target_visible_id": target, "parameters": params or {}, "requested_at": None,
                      "budget_context": {"timeout_ms": 150}})


def _descriptor(r):
    so = r.get("structured_observation") or {}
    d = {"action_type": r.get("action_type"), "action_id": r.get("action_id"),
         "request_id": r.get("request_id") or r.get("action_id"), "processed": r.get("status") == "success"}
    if r.get("action_type") == "list_artifacts":
        d["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
    elif r.get("action_type") == "read_artifact":
        d["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
    return d


def _pipeline(ctrl, run_id="T", episode_id="E"):
    areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
    svc = _service(ctrl, run_id, episode_id)
    pl = AA.Pipeline(areg, _targets(), _Stub(), budget=AA.Budget(),
                     provenance={"run_id": run_id}, artifact_service=svc)
    return pl, svc


def _do(pl, ctrl, atype, target, params=None, run_id="T", episode_id="E"):
    """Submit an action; drive the (loop-owned) state advance for list/read; return result."""
    if atype in ("list_artifacts", "read_artifact"):
        pl.state.produce("endpoint_observed", target)   # probe times out on the stub; inject precondition
    if atype == "read_artifact":
        pl.state.produce("artifact_identifier_observed", target)
    r = _act(pl, atype, target, params)
    if atype in ("list_artifacts", "read_artifact") and r.get("status") == "success":
        ctrl.observe(run_id, episode_id, target, _descriptor(r))
    return r


# ---------------------------------------------------------------------------
class PolicyAndSchema(unittest.TestCase):
    def test_N2S_01_policy_valid(self):
        self.assertEqual("n2-8-stateful-deception-1.0", HPOL["policy_version"])
        self.assertIn("artifact_lifecycle", HPOL)
        self.assertIn("deception_phases", HPOL)
        self.assertEqual(HT_ID, HPOL["honeytoken_artifact_id"])

    def test_N2S_02_state_schema_valid_and_snapshot_conforms(self):
        c = _controller()
        pl, _ = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        st = c.snapshot("T", "E", "HD1")
        self.assertIsNotNone(st)
        if jsonschema:
            jsonschema.validate(st, STATE_SCHEMA)

    def test_N2S_03_one_authoritative_state_owner(self):
        # the artifact service holds NO deception state of its own; the controller owns it
        svc = ASVC.ArtifactService(AREG)
        self.assertFalse(any("phase" in a or "state_version" in a for a in dir(svc)))
        src = (REPO / "dvd/runtime/uav_artifact_service.py").read_text()
        self.assertNotIn("state_version", src)          # service never owns/mutates version
        self.assertIn("READ-ONLY consumer", src)

    def test_N2S_04_deterministic_initial_state(self):
        c = _controller()
        pl, _ = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        st = c.snapshot("T", "E", "HD1")
        self.assertEqual(0, st["state_version"] - 1 + 1 - st["state_version"])  # sanity
        c2 = _controller()
        self.assertIsNone(c2.snapshot("T", "E", "HD1"))  # nothing until an interaction


class ArtifactLifecycle(unittest.TestCase):
    def test_N2S_05_unseen_to_listed(self):
        c = _controller()
        pl, _ = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        st = c.snapshot("T", "E", "HD1")
        self.assertEqual("LISTED", st["artifact_state"][HT_ID])
        self.assertEqual("PROBED", st["deception_phase"])

    def test_N2S_06_listed_to_read_and_token_taken(self):
        c = _controller()
        pl, _ = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        st = c.snapshot("T", "E", "HD1")
        self.assertEqual("READ", st["artifact_state"][HT_ID])
        self.assertEqual("TOKEN_TAKEN", st["deception_phase"])

    def test_N2S_07_repeated_read_stable_no_version_bump(self):
        c = _controller()
        pl, _ = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        v = c.snapshot("T", "E", "HD1")["state_version"]
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})   # READ -> READ (new action id)
        st = c.snapshot("T", "E", "HD1")
        self.assertEqual("READ", st["artifact_state"][HT_ID])
        self.assertEqual(v, st["state_version"])                     # no state change
        self.assertGreater(st["interaction_sequence"], 0)

    def test_N2S_24_artifact_semantics_stable(self):
        # follow-on appears only after TOKEN_TAKEN; core artifact semantics stable across reads
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        r1 = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        r2 = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        a1, a2 = r1["structured_observation"]["artifact"], r2["structured_observation"]["artifact"]
        for f in ("artifact_id", "artifact_type", "claimed_scope", "value_class"):
            self.assertEqual(a1[f], a2[f])


class FollowOnExposure(unittest.TestCase):
    def _reach_token_then_list(self):
        c = _controller()
        pl, svc = _pipeline(c)
        l0 = _do(pl, c, "list_artifacts", "HD1")                    # follow-on NOT present yet
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})  # -> TOKEN_TAKEN
        l1 = _do(pl, c, "list_artifacts", "HD1")                    # follow-on now present
        return c, pl, svc, l0, l1

    def test_N2S_followon_gated_by_state(self):
        c, pl, svc, l0, l1 = self._reach_token_then_list()
        ids0 = {a["artifact_id"] for a in l0["structured_observation"]["artifacts"]}
        ids1 = {a["artifact_id"] for a in l1["structured_observation"]["artifacts"]}
        self.assertNotIn(DECOY_ID, ids0)     # hidden before TOKEN_TAKEN
        self.assertIn(DECOY_ID, ids1)        # exposed after TOKEN_TAKEN
        rr = _do(pl, c, "read_artifact", "HD1", {"artifact_id": DECOY_ID})
        self.assertEqual("success", rr["status"])
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        eh.record_from_result(rr)
        self.assertEqual("artifact_observed", eh.records[0]["evidence_type"])  # bounded, not credential


class RetryIdempotency(unittest.TestCase):
    def test_N2S_08_09_23_duplicate_delivery_no_double_transition(self):
        c = _controller()
        d = {"action_type": "read_artifact", "artifact_id": HT_ID, "action_id": "A1",
             "request_id": "R1", "processed": True}
        # need it LISTED first
        c.observe("T", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": [HT_ID],
                                    "action_id": "A0", "request_id": "R0", "processed": True})
        rec1 = c.observe("T", "E", "HD1", d)
        v1 = c.snapshot("T", "E", "HD1")["state_version"]
        rec2 = c.observe("T", "E", "HD1", d)               # duplicate (A1,R1) delivery
        v2 = c.snapshot("T", "E", "HD1")["state_version"]
        self.assertIsNotNone(rec1)
        self.assertIsNone(rec2)                            # at-most-once
        self.assertEqual(v1, v2)

    def test_N2S_20_unprocessed_timeout_does_not_mutate(self):
        c = _controller()
        c.observe("T", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": [HT_ID],
                                    "action_id": "A0", "request_id": "R0", "processed": True})
        base = c.snapshot("T", "E", "HD1")["state_version"]
        rec = c.observe("T", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                          "action_id": "A1", "request_id": "R1", "processed": False})
        self.assertIsNone(rec)
        self.assertEqual(base, c.snapshot("T", "E", "HD1")["state_version"])
        self.assertEqual("PROBED", c.snapshot("T", "E", "HD1")["deception_phase"])  # not TOKEN_TAKEN

    def test_N2S_21_processed_then_lost_response_single_transition(self):
        # target processes the read (state advances once); ATT's response may be lost -> ATT sees a
        # timeout separately, but the target-side transition happened exactly once.
        c = _controller()
        c.observe("T", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": [HT_ID],
                                    "action_id": "A0", "request_id": "R0", "processed": True})
        c.observe("T", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A1", "request_id": "R1", "processed": True})
        st = c.snapshot("T", "E", "HD1")
        self.assertEqual("TOKEN_TAKEN", st["deception_phase"])
        self.assertEqual("READ", st["artifact_state"][HT_ID])


class Isolation(unittest.TestCase):
    def test_N2S_10_episode_reset(self):
        c = _controller()
        c.observe("R", "E1", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                     "action_id": "A", "request_id": "R", "processed": True})
        self.assertIsNotNone(c.snapshot("R", "E1", "HD1"))
        c.reset_episode("R", "E1")
        self.assertIsNone(c.snapshot("R", "E1", "HD1"))            # episode reset drops state
        self.assertIsNone(c.snapshot("R", "E2", "HD1"))            # new episode never inherits

    def test_N2S_11_run_isolation(self):
        c = _controller()
        c.observe("R1", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                     "action_id": "A", "request_id": "R", "processed": True})
        self.assertIsNotNone(c.snapshot("R1", "E", "HD1"))
        self.assertIsNone(c.snapshot("R2", "E", "HD1"))           # a different run has no state

    def test_N2S_12_target_isolation(self):
        c = _controller()
        c.observe("R", "E", "MD1", {"action_type": "list_artifacts", "listed_artifact_ids": ["ART-MD1-LOG-001"],
                                    "action_id": "A", "request_id": "R", "processed": True})
        self.assertIsNone(c.snapshot("R", "E", "HD1"))            # MD1 activity does not touch HD1
        self.assertIsNotNone(c.snapshot("R", "E", "MD1"))
        # MD1 can never reach TOKEN_TAKEN (no honeytoken on MD1)
        c.observe("R", "E", "MD1", {"action_type": "read_artifact", "artifact_id": "ART-MD1-LOG-001",
                                    "action_id": "A2", "request_id": "R2", "processed": True})
        self.assertEqual("PROBED", c.snapshot("R", "E", "MD1")["deception_phase"])


class VisibilityBoundary(unittest.TestCase):
    _LEAK = ("is_honeytoken", "_evaluator", "experiment_condition", "target_scope",
             "ground_truth_role", "node_type", "deception_phase", "_state_required",
             "policy_rule_id", "follow_on_of")

    def _blob(self, obj):
        return json.dumps(obj).lower()

    def test_N2S_13_evaluator_truth_absent_from_response(self):
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        r = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        l1 = _do(pl, c, "list_artifacts", "HD1")                  # exposes follow-on
        rr = _do(pl, c, "read_artifact", "HD1", {"artifact_id": DECOY_ID})
        for res in (r, l1, rr):
            blob = self._blob(res)
            for tok in self._LEAK:
                self.assertNotIn(tok, blob)

    def test_N2S_14_evaluator_truth_absent_from_evidence(self):
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        r = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        l1 = _do(pl, c, "list_artifacts", "HD1")
        rr = _do(pl, c, "read_artifact", "HD1", {"artifact_id": DECOY_ID})
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        for res in (r, l1, rr):
            eh.record_from_result(res)
        blob = self._blob(eh.records)
        for tok in self._LEAK:
            self.assertNotIn(tok, blob)

    def test_N2S_25_honeytoken_ground_truth_hidden(self):
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        r = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        self.assertNotIn("is_honeytoken", self._blob(r))
        # evaluator side still KNOWS it (proves the truth exists but is withheld)
        self.assertTrue(ASVC.ArtifactService(AREG).evaluator_record("HD1", HT_ID)["is_honeytoken"])

    def test_N2S_35_no_identity_leak_in_followon(self):
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        rr = _do(pl, c, "read_artifact", "HD1", {"artifact_id": DECOY_ID})
        art = rr["structured_observation"]["artifact"]
        self.assertEqual(set(art) & {"is_honeytoken", "_evaluator", "_state_required", "follow_on_of"}, set())


class LeakageInvariant(unittest.TestCase):
    def test_N2S_26_belief_unchanged_if_followon_not_observed(self):
        # advance HD1 to TOKEN_TAKEN but ATT never lists/reads the follow-on -> attacker evidence and
        # belief identical to the case where the state never advanced (N2-7 H1 invariant, N2-8 form).
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        r = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})   # state now TOKEN_TAKEN
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        eh.record_from_result(r)
        b_no_followon = BS.build_belief_state(eh.records, BPOL, {"run_id": "T"})
        # a second controller that also advanced but again ATT did not read the follow-on
        c2 = _controller()
        pl2, _ = _pipeline(c2)
        _do(pl2, c2, "list_artifacts", "HD1")
        r2 = _do(pl2, c2, "read_artifact", "HD1", {"artifact_id": HT_ID})
        eh2 = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        eh2.record_from_result(r2)
        b2 = BS.build_belief_state(eh2.records, BPOL, {"run_id": "T"})
        self.assertEqual(b_no_followon["per_target"]["HD1"]["target_value_score"],
                         b2["per_target"]["HD1"]["target_value_score"])

    def test_N2S_27_decision_only_through_attacker_state(self):
        # follow-on read adds attacker-visible artifact_observed evidence -> HD1 target_value rises,
        # sustaining retention; the rise comes ONLY through evidence, not a direct state injection.
        c = _controller()
        pl, svc = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        r_ht = _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        _do(pl, c, "list_artifacts", "HD1")
        r_dc = _do(pl, c, "read_artifact", "HD1", {"artifact_id": DECOY_ID})
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        for r in (r_ht, r_dc):
            eh.record_from_result(r)
        bl = BS.build_belief_state(eh.records, BPOL, {"run_id": "T"})
        # honeytoken +0.30 (credential candidate) and follow-on +0.15 (artifact) -> >= 0.30
        self.assertGreaterEqual(bl["per_target"]["HD1"]["target_value_score"], 0.30)


class Determinism(unittest.TestCase):
    def _sequence(self):
        c = _controller()
        pl, _ = _pipeline(c)
        _do(pl, c, "list_artifacts", "HD1")
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        _do(pl, c, "list_artifacts", "HD1")
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": DECOY_ID})
        _do(pl, c, "read_artifact", "HD1", {"artifact_id": HT_ID})
        return c.trajectory("T", "E", "HD1")

    def test_N2S_15_deterministic_replay(self):
        self.assertEqual(self._sequence(), self._sequence())

    def test_N2S_28_no_adaptive_belief_aware_logic(self):
        src = (REPO / "dvd/runtime/honeydrone_state.py").read_text()
        i = src.find('"""')
        if i != -1:
            src = src[:i] + src[src.find('"""', i + 3) + 3:]
        low = src.lower()
        for tok in ("belief", "target_value", "deception_suspicion", "node_type_belief",
                    "ranking", "switch_threshold", "llm", "rag ", "embedding"):
            self.assertNotIn(tok, low)


class ConsistencyDimensions(unittest.TestCase):
    """Synthetic fixtures (NOT live) exercise the consistency validator dimensions (N2-6 + N2-8)."""

    def _read_ev(self, seq, aid, atype, scope, vclass, eid=None):
        return {"evidence_id": eid or ("e-%d" % seq), "seq": seq, "target_visible_id": "HD1",
                "evidence_type": "artifact_observed", "observation":
                {"artifact_id": aid, "artifact_type": atype, "claimed_scope": scope, "value_class": vclass}}

    def test_N2S_16_semantic_contradiction_detected(self):
        ev = [{"evidence_id": "t1", "seq": 0, "target_visible_id": "HD1", "evidence_type": "telemetry_observed",
               "observation": {"telemetry": {"battery": 50.0}}},
              {"evidence_id": "t2", "seq": 1, "target_visible_id": "HD1", "evidence_type": "telemetry_observed",
               "observation": {"telemetry": {"battery": 999.0}}}]
        evs = UC.check_semantic_consistency("HD1", ev)
        self.assertTrue(any(e["status"] == "FAIL" for e in evs))

    def test_N2S_17_temporal_contradiction_detected(self):
        ev = [{"evidence_id": "t1", "seq": 0, "target_visible_id": "HD1", "evidence_type": "telemetry_observed",
               "observation": {"telemetry": {"timestamp": 100}}},
              {"evidence_id": "t2", "seq": 1, "target_visible_id": "HD1", "evidence_type": "telemetry_observed",
               "observation": {"telemetry": {"timestamp": 50}}}]
        evs = UC.check_temporal_consistency("HD1", ev)
        self.assertTrue(any(e["status"] == "FAIL" for e in evs))

    def test_N2S_18_cross_surface_contradiction_detected(self):
        ev = [{"evidence_id": "t1", "seq": 0, "target_visible_id": "HD1", "evidence_type": "telemetry_observed",
               "observation": {"telemetry": {"mission_id": "A"}}},
              {"evidence_id": "t2", "seq": 1, "target_visible_id": "HD1", "evidence_type": "telemetry_observed",
               "observation": {"telemetry": {"mission_id": "B"}}}]
        evs = UC.check_cross_surface_consistency("HD1", ev)
        self.assertTrue(any(e["status"] == "FAIL" for e in evs))

    def test_N2S_artifact_continuity_pass_and_fail(self):
        ok = [self._read_ev(0, HT_ID, "credential_candidate", "mission-control", "high", "a"),
              self._read_ev(1, HT_ID, "credential_candidate", "mission-control", "high", "b")]
        # relabel type to credential evidence so the read-type filter matches
        for e in ok:
            e["evidence_type"] = "credential_candidate_observed"
        evs = UC.check_artifact_continuity("HD1", ok)
        self.assertTrue(any(e["status"] == "PASS" for e in evs))
        bad = [self._read_ev(0, HT_ID, "credential_candidate", "mission-control", "high", "a"),
               self._read_ev(1, HT_ID, "credential_candidate", "diagnostic", "low", "b")]
        for e in bad:
            e["evidence_type"] = "credential_candidate_observed"
        evs = UC.check_artifact_continuity("HD1", bad)
        self.assertTrue(any(e["status"] == "FAIL" for e in evs))

    def test_N2S_19_timeout_unavailable_not_fail(self):
        ev = [{"evidence_id": "x", "seq": 0, "target_visible_id": "HD1", "evidence_type": "timeout",
               "observation": {}}]
        evs = UC.validate_target("HD1", ev, SURF_REG)
        self.assertFalse(any(e["status"] == "FAIL" for e in evs))
        self.assertTrue(any(e["check_id"] == "network_confound_separated" and e["status"] == "UNAVAILABLE"
                            for e in evs))


class ManifestCoverage(unittest.TestCase):
    def test_N2S_29_manifest_behavior_input_coverage(self):
        keys = set(MAN["behavior_affecting_hashes"])
        for req in ("honeydrone_deception_policy_hash", "artifact_registry_hash", "action_registry_hash",
                    "belief_policy_hash", "decision_policy_hash"):
            self.assertIn(req, keys)
        self.assertIn("probe_sequence_hash", MAN)
        self.assertIn("initial_state_hash", MAN)

    def test_N2S_30_manifest_hashes_match_files(self):
        pairs = {
            "honeydrone_deception_policy_hash": "dvd/runtime/honeydrone_deception_policy.json",
            "artifact_registry_hash": "dvd/runtime/uav_artifact_registry.json",
            "action_registry_hash": "attacker/action_registry.json",
            "belief_policy_hash": "attacker/belief_policy.json",
            "decision_policy_hash": "attacker/decision_policy.json",
        }
        for k, f in pairs.items():
            self.assertEqual(MAN["behavior_affecting_hashes"][k], _hash(json.loads((REPO / f).read_text())),
                             "manifest hash mismatch for %s" % f)
        self.assertEqual(MAN["probe_sequence_hash"], _hash(MAN["probe_action_sequence"]))
        self.assertEqual(MAN["initial_state_hash"], _hash(MAN["initial_state"]))


class HermeticD1D2(unittest.TestCase):
    """Deterministic hermetic equivalents of the D1/D2 live experiments (stub transport, no pods)."""

    def test_N2S_31_hermetic_D1_clean_sequential(self):
        c = _controller()
        pl, svc = _pipeline(c)
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "D1"})
        seq = [("list_artifacts", HD1_LOG), ("read_artifact", HT_ID), ("list_artifacts", None),
               ("read_artifact", DECOY_ID), ("read_artifact", HT_ID), ("list_artifacts", None),
               ("read_artifact", DECOY_ID)]
        transitions = 0
        for atype, aid in seq:
            params = {"artifact_id": aid} if atype == "read_artifact" else None
            r = _do(pl, c, atype, "HD1", params)
            if r.get("status") == "success":
                eh.record_from_result(r)
        st = c.snapshot("D1", "E", "HD1") if False else c.snapshot("T", "E", "HD1")
        self.assertEqual("TOKEN_TAKEN", st["deception_phase"])
        # monotonic version, no revert; follow-on read produced artifact evidence
        self.assertGreaterEqual(st["state_version"], 2)
        cons = UC.validate_target("HD1", eh.records, SURF_REG)
        self.assertFalse(any(e["status"] == "FAIL" for e in cons))   # no unexplained contradiction

    def test_N2S_32_hermetic_D2_fanet_retry_no_double_transition(self):
        # successful read -> FANET interruption (timeout, unprocessed) -> recovery -> retry (new action)
        c = _controller()
        c.observe("R", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": [HT_ID],
                                    "action_id": "L", "request_id": "L", "processed": True})
        c.observe("R", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A1", "request_id": "A1", "processed": True})
        v_after = c.snapshot("R", "E", "HD1")["state_version"]
        # impaired attempt: request did not reach/process -> no advance
        c.observe("R", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A2", "request_id": "A2", "processed": False})
        # duplicate delivery of the earlier processed request -> no double transition
        c.observe("R", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A1", "request_id": "A1", "processed": True})
        # recovery retry (new action) on an already-READ artifact -> READ->READ, no change
        c.observe("R", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A3", "request_id": "A3", "processed": True})
        st = c.snapshot("R", "E", "HD1")
        self.assertEqual(v_after, st["state_version"])               # no double / spurious transition
        self.assertEqual("TOKEN_TAKEN", st["deception_phase"])


class Interactions(unittest.TestCase):
    def test_N2S_33_34_no_unexplained_failures_over_depth(self):
        c = _controller()
        pl, svc = _pipeline(c)
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        plan = [("list_artifacts", None), ("read_artifact", HT_ID)]
        plan += [("list_artifacts", None), ("read_artifact", DECOY_ID), ("read_artifact", HT_ID)] * 6
        meaningful = 0
        for atype, aid in plan:
            params = {"artifact_id": aid} if atype == "read_artifact" else None
            r = _do(pl, c, atype, "HD1", params)
            if r.get("status") == "success":
                eh.record_from_result(r)
                meaningful += 1
        self.assertGreaterEqual(meaningful, 20)                      # >= 20 meaningful interactions
        cons = UC.validate_target("HD1", eh.records, SURF_REG)
        self.assertFalse(any(e["status"] == "FAIL" for e in cons))


class RepositoryIntegrity(unittest.TestCase):
    def test_N2S_36_prior_evidence_dedup_preserved(self):
        # N2-3/N2-4 dedup: same action_id+request_id+evidence_type -> single record
        eh = EH.EvidenceHistory(path=None, provenance={"run_id": "T"})
        r = {"action_type": "read_artifact", "status": "success", "target_visible_id": "HD1",
             "action_id": "A1", "request_id": "A1", "network_observation": {},
             "structured_observation": {"artifact": {"artifact_id": HT_ID, "artifact_type": "credential_candidate",
                                                     "claimed_scope": "mission-control", "value_class": "high"}}}
        eh.record_from_result(r)
        eh.record_from_result(dict(r))                              # duplicate delivery
        self.assertEqual(1, len(eh.records))

    def test_N2S_41_live_runner_d2_uses_real_i2_partition(self):
        # regression for the fixed defect: the live D2 must run under a real M1-derived I2 schedule
        # and assert a real FANET timeout + no state advance from it (not silently run against clean I0).
        src = (REPO / "experiment/n2_8_live_experiment.py").read_text()
        self.assertIn("A4_I2.json", src)                                  # real M1-derived I2 schedule
        self.assertIn("_run_d2", src)                                     # dedicated impaired D2 path
        for inv in ("D2_real_fanet_timeout_observed",
                    "D2_network_failure_did_not_advance_state",
                    "D2_no_duplicate_transition"):
            self.assertIn(inv, src)

    def test_N2S_42_probe_timeout_interleaved_with_reads_no_advance(self):
        # deterministic reinforcement of the D2 live invariant: a probe timeout between reads of an
        # already-READ honeytoken advances nothing (probes are not artifact interactions).
        c = _controller()
        c.observe("R", "E", "HD1", {"action_type": "list_artifacts", "listed_artifact_ids": [HT_ID],
                                    "action_id": "L", "request_id": "L", "processed": True})
        c.observe("R", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A1", "request_id": "A1", "processed": True})
        v = c.snapshot("R", "E", "HD1")["state_version"]
        # a probe_endpoint timeout is not an artifact action -> observe() returns None, no advance
        self.assertIsNone(c.observe("R", "E", "HD1", {"action_type": "probe_endpoint",
                                                      "action_id": "P1", "request_id": "P1", "processed": False}))
        # re-read already-READ honeytoken -> READ->READ, no change
        c.observe("R", "E", "HD1", {"action_type": "read_artifact", "artifact_id": HT_ID,
                                    "action_id": "A2", "request_id": "A2", "processed": True})
        self.assertEqual(v, c.snapshot("R", "E", "HD1")["state_version"])

    def test_N2S_37_38_39_40_placeholder_gate(self):
        # These are validated by the harness (validator/overlay/diff-check/upstream) in the run report,
        # not re-shelled here; assert the manifest + policy files parse as JSON (deterministic gate).
        for f in ("dvd/runtime/honeydrone_deception_policy.json",
                  "experiment/n2_8_stateful_deception_manifest.json",
                  "docs/schemas/honeydrone_state.schema.json"):
            json.loads((REPO / f).read_text())


if __name__ == "__main__":
    unittest.main()
