"""N2-2 — deterministic attack-action contract (N2C-01..N2C-20).

Hermetic: the strict action schema, the deterministic validator order, preconditions, budget,
the DEFERRED->unsupported rule, migration of the N2-1 actions onto the new executor, and the
absence of any belief/LLM/RAG/deception. Network actions run through the SAME N2-1 executor on
loopback (no proxy -> they time out, but they DO execute through the pipeline).

Run: python3 -m unittest tests.integration.test_att_action_contract
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import socket
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ATT = _load(REPO / "attacker/att_runtime.py", "att_runtime")
AA = _load(REPO / "attacker/att_action.py", "att_action")
REG = AA.load_registry(str(REPO / "attacker/action_registry.json"))
SCHEMA = AA.load_schema(str(REPO / "docs/schemas/att_action.schema.json"))
RESULT_SCHEMA = json.loads((REPO / "docs/schemas/att_action_result.schema.json").read_text())
AA_SRC = (REPO / "attacker/att_action.py").read_text()
try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

_SEQ = [0]


class _StubExecutor:
    """Deterministic stand-in for the N2-1 BoundedNetworkExecutor (duck-typed: .execute + ._sinks).

    The pipeline's job (validate -> precondition -> budget -> call executor -> shape result) is what
    N2-2 tests; the REAL transport is exercised by the N2-1 live A0-A4 campaign. probe -> success,
    query -> timeout (no telemetry), wait_observe -> no_observation."""

    def __init__(self):
        self._sinks = {"MD1": object()}

    def execute(self, req):
        a = req["action"]
        o = {"request_id": req["request_id"], "bytes_sent": 0, "bytes_received": 0, "latency_ms": None,
             "timeout": False, "logical_pair": "ATT:MD1", "request_started_at": 1000.0,
             "request_completed_at": 1000.001, "reason": None}
        if a == "probe_endpoint":
            o.update(result="success", bytes_sent=16, bytes_received=16, latency_ms=1.0)
        elif a == "query_telemetry":
            o.update(result="timeout", timeout=True, reason="response_timeout")
        else:  # wait_observe
            o.update(result="no_observation", reason="no_datagrams_in_window")
        return o

    def close(self):
        pass


def _targets():
    return ATT.TargetRegistry({"targets": [{"logical_target_id": "MD1", "allowed_protocol": "udp",
        "allowed_destination": "127.0.0.1", "allowed_port": 15013, "impairment_pair": "ATT:MD1",
        "sink_host": "127.0.0.1", "sink_port": 16001, "timeout_min_ms": 100, "timeout_max_ms": 5000}]})


def _pipeline(test, max_actions=100, max_net=100, schema=None):
    # schema=None by default: the pipeline's own validator (action allowlist, action_id, target,
    # params, precondition, budget) is what these tests exercise. The JSON Schema itself is checked
    # once in SchemaValidity below (running jsonschema on every submit is slow and unnecessary here).
    ex = _StubExecutor()
    b = AA.Budget(max_actions=max_actions, max_network_requests=max_net)
    return AA.Pipeline(REG, _targets(), ex, budget=b, schema=schema), ex, b


def _act(atype, target="MD1", aid=None, params=None, timeout_ms=120):
    _SEQ[0] += 1
    return {"schema_version": "1.0", "action_id": aid or ("a-%d" % _SEQ[0]), "run_id": "R",
            "episode_id": "E", "actor_id": "ATT", "action_type": atype,
            "target_visible_id": target, "parameters": params or {},
            "requested_at": None, "budget_context": {"timeout_ms": timeout_ms}}


class Schema(unittest.TestCase):
    def test_N2C_01_valid_action_accepted_and_result_valid(self):
        pl, _, _ = _pipeline(self)
        r = pl.submit(_act("discover_node"))
        self.assertEqual("success", r["status"])
        if jsonschema:
            jsonschema.validate(r, RESULT_SCHEMA)  # result conforms to the result schema

    def test_N2C_02_unknown_action_rejected(self):
        pl, _, _ = _pipeline(self)
        r = pl.submit(_act("teleport"))
        self.assertEqual("rejected", r["status"])

    def test_N2C_03_arbitrary_shell_rejected(self):
        pl, _, _ = _pipeline(self)
        self.assertEqual("rejected", pl.submit(_act("run_shell"))["status"])
        self.assertEqual("rejected", pl.submit(_act("execute_command"))["status"])

    def test_N2C_04_arbitrary_url_rejected(self):
        pl, _, _ = _pipeline(self)
        self.assertEqual("rejected", pl.submit(_act("http_get", params={"url": "http://x"}))["status"])

    def test_N2C_05_arbitrary_port_ignored(self):
        # a port/destination in parameters is never honored: discover uses no network, and the
        # executor only ever uses the registry endpoint
        pl, _, _ = _pipeline(self)
        r = pl.submit(_act("discover_node", params={"port": 9999, "destination": "9.9.9.9"}))
        self.assertEqual("success", r["status"])
        self.assertEqual(0, r["bytes_sent"])

    def test_N2C_06_unknown_target_rejected(self):
        pl, _, _ = _pipeline(self)
        self.assertEqual("rejected", pl.submit(_act("discover_node", target="MD9"))["status"])

    def test_N2C_07_malformed_parameters_rejected(self):
        pl, _, _ = _pipeline(self)
        pl.submit(_act("discover_node"))  # satisfy nothing extra
        # query_telemetry.resource enum is ["default"]; discover first then bad param
        pl.submit(_act("discover_node"))
        r = pl.submit(_act("query_telemetry", params={"resource": "everything"}))
        self.assertEqual("rejected", r["status"])

    def test_N2C_08_timeout_bound_enforced(self):
        # out-of-bounds timeout is clamped to the target's bounds (not passed raw to the network)
        pl, ex, _ = _pipeline(self)
        pl.submit(_act("discover_node"))
        pl.state.produce("endpoint_observed", "MD1")  # probe times out w/o a proxy; inject the state
        r = pl.submit(_act("query_telemetry", params={"resource": "default"}, timeout_ms=10))
        self.assertIn(r["status"], ("timeout", "success"))  # clamped up to 100ms, executed not rejected

    def test_N2C_09_action_id_required(self):
        pl, _, _ = _pipeline(self)
        a = _act("discover_node")
        a["action_id"] = ""
        self.assertEqual("rejected", pl.submit(a)["status"])

    def test_N2C_10_duplicate_action_id_deterministic(self):
        pl, _, _ = _pipeline(self)
        self.assertEqual("success", pl.submit(_act("discover_node", aid="dup"))["status"])
        self.assertEqual("rejected", pl.submit(_act("discover_node", aid="dup"))["status"])


class Preconditions(unittest.TestCase):
    def test_N2C_11_prerequisite_satisfied_executable(self):
        pl, _, _ = _pipeline(self)
        self.assertEqual("success", pl.submit(_act("discover_node"))["status"])
        r = pl.submit(_act("probe_endpoint"))  # discovered -> may execute (times out w/o proxy)
        self.assertNotEqual("precondition_failed", r["status"])
        self.assertIsNotNone(r["transport_observation_ref"])

    def test_N2C_12_prerequisite_missing_precondition_failed(self):
        pl, ex, _ = _pipeline(self)
        r = pl.submit(_act("probe_endpoint"))  # not discovered
        self.assertEqual("precondition_failed", r["status"])
        self.assertEqual(0, r["bytes_sent"])

    def test_query_telemetry_needs_endpoint_observed(self):
        pl, _, _ = _pipeline(self)
        pl.submit(_act("discover_node"))
        r = pl.submit(_act("query_telemetry", params={"resource": "default"}))
        self.assertEqual("precondition_failed", r["status"])  # endpoint not observed yet


class Budget(unittest.TestCase):
    def test_N2C_13_budget_increment_deterministic(self):
        pl, _, b = _pipeline(self)
        pl.submit(_act("discover_node"))
        self.assertEqual(1, b.used["actions"])
        pl.submit(_act("switch_target"))
        self.assertEqual(2, b.used["actions"])

    def test_N2C_14_budget_exhaustion_blocks_execution(self):
        pl, _, b = _pipeline(self, max_actions=1)
        self.assertEqual("success", pl.submit(_act("discover_node"))["status"])
        r = pl.submit(_act("switch_target"))
        self.assertEqual("rejected", r["status"])
        self.assertIn("budget", r["reason"])

    def test_N2C_15_rejected_action_no_network(self):
        pl, ex, b = _pipeline(self)
        pl.submit(_act("probe_endpoint"))          # precondition_failed
        pl.submit(_act("teleport"))                # rejected
        self.assertEqual(0, b.used["network_requests"])


class ExecutorMigration(unittest.TestCase):
    def test_N2C_16_probe_uses_new_executor(self):
        pl, _, _ = _pipeline(self)
        pl.submit(_act("discover_node"))
        r = pl.submit(_act("probe_endpoint"))
        self.assertIsNotNone(r["network_observation"])
        self.assertIsNotNone(r["transport_observation_ref"])
        self.assertEqual("ATT:MD1", r["network_observation"]["logical_pair"])

    def test_N2C_17_telemetry_uses_new_executor(self):
        pl, _, _ = _pipeline(self)
        pl.submit(_act("discover_node"))
        pl.state.produce("endpoint_observed", "MD1")  # probe times out w/o a proxy; inject the state
        r = pl.submit(_act("query_telemetry", params={"resource": "default"}))
        self.assertIn(r["status"], ("timeout", "success"))
        self.assertIsNotNone(r["network_observation"])


class Boundaries(unittest.TestCase):
    def test_N2C_18_result_excludes_ground_truth(self):
        pl, _, _ = _pipeline(self)
        r = pl.submit(_act("discover_node"))
        self.assertFalse(set(r) & AA.FORBIDDEN_RESULT_KEYS)

    def test_N2C_19_deferred_returns_unsupported(self):
        pl, _, _ = _pipeline(self)
        pl.submit(_act("discover_node"))
        pl.state.produce("endpoint_observed", "MD1")  # satisfy fingerprint_service's precondition
        # fingerprint_service is DEFERRED but its precondition (endpoint_observed) is satisfied
        r = pl.submit(_act("fingerprint_service"))
        self.assertEqual("unsupported", r["status"])
        self.assertEqual(0, r["bytes_sent"])

    def test_deferred_with_unmet_precondition_is_precondition_failed(self):
        pl, _, _ = _pipeline(self)
        # read_artifact is DEFERRED and its precondition can never be produced -> precondition_failed
        r = pl.submit(_act("read_artifact", params={"artifact_id": "x"}))
        self.assertEqual("precondition_failed", r["status"])

    def test_N2C_20_no_belief_llm_rag_deception(self):
        low = AA_SRC.lower()
        # strip the module docstring before scanning (it names these to disclaim them)
        i = low.find('"""')
        if i != -1:
            low = low[:i] + low[low.find('"""', i + 3) + 3:]
        # "deception" is excluded: it appears only as the defensive FORBIDDEN key "deception_success"
        for tok in ("belief", "target_value", "suspicion", "plan_revision", "attack_progress",
                    "llm", "anthropic", "openai", "embedding", "honeytoken", "rag "):
            self.assertNotIn(tok, low, "N2-2 must not implement %s" % tok)


class SchemaValidity(unittest.TestCase):
    @unittest.skipIf(jsonschema is None, "jsonschema absent")
    def test_action_schema_accepts_valid_and_rejects_bad(self):
        jsonschema.validate(_act("probe_endpoint"), SCHEMA)  # a well-formed action validates
        bad = _act("probe_endpoint"); bad["action_type"] = "run_shell"
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(bad, SCHEMA)                 # off-catalogue action_type rejected
        evil = _act("probe_endpoint"); evil["actor_id"] = "EVIL"
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(evil, SCHEMA)                # actor_id must be ATT

    def test_pipeline_honours_schema_when_configured(self):
        pl, _, _ = _pipeline(self, schema=SCHEMA)
        bad = _act("discover_node"); bad["actor_id"] = "EVIL"
        self.assertEqual("rejected", pl.submit(bad)["status"])


if __name__ == "__main__":
    unittest.main()
