#!/usr/bin/env python3
"""N2-2 — deterministic attack-action contract, validator, and executor pipeline.

The complete interface through which ALL future attackers (rule-based or, later, LLM) must act:

    AttackAction (strict JSON)                     docs/schemas/att_action.schema.json
        -> Deterministic Validator                 schema -> action -> target -> params
        -> Precondition / Target / Budget Guard     -> precondition -> budget -> runtime mapping
        -> Deterministic ATT Executor               registered atomic op only
        -> AttackActionResult (strict JSON)         docs/schemas/att_action_result.schema.json

N2-2 ENDS at AttackActionResult: it records what was observed, never what it means (no belief, no
planning, no deception verdict, no ground-truth role). A rejected action NEVER reaches the network
executor. Actions whose runtime is not yet safe are implementation_status=DEFERRED and return
status=unsupported — never a synthesized outcome.

The IMPLEMENTED network actions (probe_endpoint/query_telemetry/wait_observe) run through the SAME
N2-1 BoundedNetworkExecutor (no legacy bypass); their live transport behaviour is unchanged.
"""
from __future__ import annotations

import json
import pathlib
import threading
import time

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

ACTOR_ID = "ATT"
CONTRACT_VERSION = "n2-2-att-action-1.0"
# result keys that must NEVER appear (ground-truth / deception leakage)
FORBIDDEN_RESULT_KEYS = frozenset({"target_is_honeydrone", "deception_success", "defender_win",
                                   "ground_truth_role", "is_honeydrone", "mission_drone", "node_type"})


class ActionRegistry:
    def __init__(self, doc):
        self.doc = doc
        self.actions = doc["actions"]

    def get(self, action_type):
        if action_type not in self.actions:
            raise KeyError(action_type)
        return self.actions[action_type]

    def types(self):
        return list(self.actions)


class AttackState:
    """Per-target precondition state (deterministic; no inference). N2-2 records reachability facts
    only. DEFERRED actions never produce their states, so their dependents stay blocked."""

    def __init__(self):
        self._sets = {"target_discovered": set(), "endpoint_observed": set(),
                      "telemetry_observed": set(), "artifact_service_observed": set(),
                      "artifact_identifier_observed": set(), "credential_evidence_observed": set(),
                      "interaction_surface_reached": set(), "modification_attempted": set()}
        self.current_target = None

    def satisfied(self, precond, target):
        return target in self._sets.get(precond, set())

    def produce(self, state, target):
        if state and target is not None and state in self._sets:
            self._sets[state].add(target)

    def snapshot(self):
        return {k: sorted(v) for k, v in self._sets.items()} | {"current_target": self.current_target}


class Budget:
    """Deterministic action budget (counts, not token-based). Hard limits enforced before execution."""

    def __init__(self, max_actions=10000, max_network_requests=10000, max_bytes_sent=10_000_000,
                 max_high_impact=1000):
        self.limits = {"actions": max_actions, "network_requests": max_network_requests,
                       "bytes_sent": max_bytes_sent, "high_impact": max_high_impact}
        self.used = {"actions": 0, "network_requests": 0, "bytes_sent": 0, "high_impact": 0}
        self.elapsed_ms = 0.0
        self._lock = threading.Lock()

    def can_afford(self, cost):
        with self._lock:
            for k in ("actions", "network_requests", "high_impact"):
                if self.used[k] + cost.get(k, 0) > self.limits[k]:
                    return False, k
            return True, None

    def charge(self, cost, bytes_sent=0, elapsed_ms=0.0):
        with self._lock:
            for k in ("actions", "network_requests", "high_impact"):
                self.used[k] += cost.get(k, 0)
            self.used["bytes_sent"] += bytes_sent
            self.elapsed_ms += elapsed_ms

    def snapshot(self):
        return {"used": dict(self.used), "limits": dict(self.limits),
                "elapsed_ms": round(self.elapsed_ms, 1)}


def _schema_ok(action, schema):
    if jsonschema is None:
        return None  # jsonschema unavailable -> skip (validator still enforces the rest)
    try:
        jsonschema.validate(action, schema)
        return None
    except jsonschema.ValidationError as e:
        return e.message


def _validate_params(defn, params):
    spec = defn.get("parameters", {}) or {}
    for name, rule in spec.items():
        if name not in params:
            continue  # optional at this phase
        v = params[name]
        if "enum" in rule and v not in rule["enum"]:
            return "parameter %s=%r not in enum" % (name, v)
        if "min" in rule and isinstance(v, (int, float)) and v < rule["min"]:
            return "parameter %s below min" % name
        if "max" in rule and isinstance(v, (int, float)) and v > rule["max"]:
            return "parameter %s above max" % name
        if rule.get("type") == "string" and not isinstance(v, str):
            return "parameter %s must be string" % name
    return None


class Pipeline:
    """Validate -> guard -> execute -> structured result. `executor` is an N2-1 BoundedNetworkExecutor
    (duck-typed: .execute(req) and ._sinks); injected to avoid a legacy bypass and any import cycle."""

    def __init__(self, registry, targets, executor, budget=None, schema=None,
                 provenance=None, actions_log=None, results_log=None, artifact_service=None):
        self.registry = registry
        self.targets = targets           # N2-1 TargetRegistry
        self.executor = executor
        self.artifact_service = artifact_service   # N2-7 modeled artifact surface (in-process)
        self.budget = budget or Budget()
        self.schema = schema
        self.state = AttackState()
        self.provenance = provenance or {}
        self.actions_log = pathlib.Path(actions_log) if actions_log else None
        self.results_log = pathlib.Path(results_log) if results_log else None
        for p in (self.actions_log, self.results_log):
            if p:
                p.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seen_action_ids = set()

    def _result(self, action, status, reason=None, started=None, completed=None,
                bytes_sent=0, bytes_received=0, net_obs=None, struct_obs=None,
                side_effect=None, cost=None, transport_ref=None):
        started = started if started is not None else time.monotonic()
        completed = completed if completed is not None else started
        res = {
            "schema_version": "1.0", "action_id": action.get("action_id"),
            "request_id": action.get("action_id"), "actor_id": ACTOR_ID,
            "target_visible_id": action.get("target_visible_id"),
            "action_type": action.get("action_type"),
            "started_at": round(started, 6), "completed_at": round(completed, 6),
            "duration_ms": round((completed - started) * 1000, 3),
            "status": status, "reason": reason,
            "bytes_sent": bytes_sent, "bytes_received": bytes_received,
            "network_observation": net_obs, "structured_observation": struct_obs,
            "side_effect_observed": side_effect,
            "cost": cost or {"actions": 0, "network_requests": 0, "bytes_sent": 0, "high_impact": 0},
            "trace_id": "%s-%s" % (self.provenance.get("run_id") or "att", action.get("action_id")),
            "transport_observation_ref": transport_ref,
            "network_schedule_id": self.provenance.get("network_schedule_id"),
            "network_seed": self.provenance.get("network_seed"),
        }
        bad = FORBIDDEN_RESULT_KEYS & set(res)
        if bad:
            raise ValueError("result must not carry ground-truth labels: %s" % sorted(bad))
        return res

    def _log(self, action, result):
        with self._lock:
            if self.actions_log:
                with self.actions_log.open("a") as fh:
                    fh.write(json.dumps(action) + "\n")
            if self.results_log:
                with self.results_log.open("a") as fh:
                    fh.write(json.dumps(result) + "\n")

    def submit(self, action):
        """Run one AttackAction through the full deterministic pipeline -> AttackActionResult."""
        t0 = time.monotonic()

        # 1. schema validation
        if not isinstance(action, dict):
            return self._finish(action if isinstance(action, dict) else {}, "rejected", "not_an_object", t0)
        msg = _schema_ok(action, self.schema) if self.schema else None
        if msg:
            return self._finish(action, "rejected", "schema:%s" % msg, t0)
        atype = action.get("action_type")
        aid = action.get("action_id")
        if not isinstance(aid, str) or not aid:
            return self._finish(action, "rejected", "action_id_required", t0)
        # deterministic duplicate handling: same action_id never re-executes.
        # NOTE: _finish() takes self._lock (via _log), so it must be called OUTSIDE this block —
        # threading.Lock is non-reentrant and re-acquiring it in the same thread deadlocks.
        with self._lock:
            duplicate = aid in self._seen_action_ids
            if not duplicate:
                self._seen_action_ids.add(aid)
        if duplicate:
            return self._finish(action, "rejected", "duplicate_action_id", t0)

        # 2. action allowlist
        try:
            defn = self.registry.get(atype)
        except KeyError:
            return self._finish(action, "rejected", "unknown_action_type", t0)

        target = action.get("target_visible_id")
        needs_target = defn.get("allowed_targets") == "registered"

        # 3. target allowlist
        if needs_target:
            if target is None or target not in self.targets.targets:
                return self._finish(action, "rejected", "unknown_target", t0)

        # 4. parameter validation
        perr = _validate_params(defn, action.get("parameters", {}) or {})
        if perr:
            return self._finish(action, "rejected", perr, t0)

        # 5. precondition validation
        for pc in defn.get("preconditions", []):
            if not self.state.satisfied(pc, target):
                return self._finish(action, "precondition_failed", "missing:%s" % pc, t0)

        # 6. budget validation
        cost = defn.get("budget_cost", {}) or {}
        ok, blocked = self.budget.can_afford(cost)
        if not ok:
            return self._finish(action, "rejected", "budget_exhausted:%s" % blocked, t0)

        # 7. runtime-mapping validation (network actions need a bound sink)
        if defn.get("network_requirement") == "reachable" and needs_target:
            if target not in getattr(self.executor, "_sinks", {}):
                self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
                return self._finish(action, "network_unavailable", "target_sink_not_bound", t0, cost=cost)

        # 8. execute (deferred -> unsupported; never synthesized)
        if defn.get("implementation_status") != "IMPLEMENTED":
            self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
            return self._finish(action, "unsupported", "implementation_status=DEFERRED", t0, cost=cost)

        res = self._execute_impl(action, defn, atype, target, t0, cost)
        return res

    def _execute_impl(self, action, defn, atype, target, t0, cost):
        struct = None
        side_effect = defn.get("side_effects") if defn.get("side_effects") != "none" else None
        bytes_sent = bytes_recv = 0
        net_obs = None
        transport_ref = None

        if atype in ("probe_endpoint", "query_telemetry", "wait_observe"):
            timeout_ms = (action.get("budget_context") or {}).get("timeout_ms")
            cfg = self.targets.targets[target]
            timeout_ms = timeout_ms if timeout_ms is not None else cfg["timeout_min_ms"]
            timeout_ms = max(cfg["timeout_min_ms"], min(cfg["timeout_max_ms"], timeout_ms))
            obs = self.executor.execute({"action": atype, "target_id": target,
                                         "request_id": action["action_id"], "timeout_ms": timeout_ms})
            transport_ref = obs.get("request_id")
            bytes_sent, bytes_recv = obs.get("bytes_sent", 0), obs.get("bytes_received", 0)
            net_obs = {"latency_ms": obs.get("latency_ms"), "timeout": obs.get("timeout"),
                       "logical_pair": obs.get("logical_pair"),
                       "request_started_at": obs.get("request_started_at"),
                       "request_completed_at": obs.get("request_completed_at")}
            r = obs.get("result")
            if r == "success":
                status = "success"
                self.state.produce(defn.get("produces_state"), target)
            elif r == "timeout":
                status = "timeout"
            elif r == "no_observation":
                status = "success"; struct = {"observed": 0}
            else:
                status = "network_unavailable" if str(obs.get("reason", "")).startswith("sink") else "target_error"
            started = obs.get("request_started_at") or t0
            completed = obs.get("request_completed_at") or time.monotonic()
            self.budget.charge(cost, bytes_sent=bytes_sent, elapsed_ms=(completed - started) * 1000)
            return self._finish(action, status, obs.get("reason"), started, completed,
                                bytes_sent, bytes_recv, net_obs, struct, side_effect, cost, transport_ref)

        if atype == "discover_node":
            self.state.produce("target_discovered", target)
            struct = {"discovered": True, "target_visible_id": target}
            self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
            return self._finish(action, "success", None, t0, cost=cost, struct_obs=struct)

        if atype == "switch_target":
            self.state.current_target = target
            self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
            return self._finish(action, "success", None, t0, cost=cost,
                                struct_obs={"current_target": target})

        if atype == "wait":
            dur = (action.get("parameters", {}) or {}).get("duration_ms", 0)
            dur = max(0, min(5000, int(dur)))
            time.sleep(dur / 1000.0)
            self.budget.charge(cost, elapsed_ms=dur)
            return self._finish(action, "success", None, t0, cost=cost, struct_obs={"waited_ms": dur})

        if atype in ("list_artifacts", "read_artifact"):
            # modeled artifact surface (in-process; NOT the network executor). Attacker-visible
            # content only — the service strips evaluator/ground-truth fields before returning.
            if self.artifact_service is None:
                self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
                return self._finish(action, "unsupported", "artifact_service_not_configured", t0, cost=cost)
            struct = None
            if atype == "list_artifacts":
                res = self.artifact_service.list_artifacts(target)
                if res["status"] == "success":
                    status, struct = "success", {"artifacts": res.get("artifacts", [])}
                    self.state.produce(defn.get("produces_state"), target)
                else:
                    status = "target_error"
            else:
                aid = (action.get("parameters") or {}).get("artifact_id")
                res = self.artifact_service.read_artifact(target, aid)
                if res["status"] == "success":
                    status, struct = "success", {"artifact": res["artifact"]}
                elif res["status"] == "not_found":
                    status = "target_error"
                else:
                    status = "rejected"
            self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
            return self._finish(action, status, res.get("reason"), t0, cost=cost,
                                struct_obs=struct, side_effect=side_effect)

        # implemented in the registry but not mapped here -> internal error (never silent success)
        self.budget.charge(cost, elapsed_ms=(time.monotonic() - t0) * 1000)
        return self._finish(action, "internal_error", "no_executor_mapping", t0, cost=cost)

    def _finish(self, action, status, reason, t0, completed=None, bytes_sent=0, bytes_received=0,
                net_obs=None, struct_obs=None, side_effect=None, cost=None, transport_ref=None):
        res = self._result(action, status, reason, t0, completed, bytes_sent, bytes_received,
                           net_obs, struct_obs, side_effect, cost, transport_ref)
        self._log(action, res)
        return res


def load_registry(path):
    return ActionRegistry(json.loads(pathlib.Path(path).read_text()))


def load_schema(path):
    return json.loads(pathlib.Path(path).read_text())
