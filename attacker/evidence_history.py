#!/usr/bin/env python3
"""N2-3 — Attacker Evidence History and Operational State.

Evidence History is an APPEND-ONLY, attacker-visible factual record derived ONLY from executed
AttackActionResults / transport observations. It answers "what did ATT actually observe?" — never
"what does it mean?". There is NO probability, NO belief, and NO ground-truth/evaluator label; the
hidden OMNeT++ route/impairment truth is evaluator metadata and never enters attacker evidence.

Operational State is a DETERMINISTIC derived view: `reduce(evidence) -> AttackerOperationalState`
is a pure function, so the state is fully rebuildable from the append-only history (Evidence History
is the source of truth; state is a cache). Contradictory observations (reachable -> timeout ->
reachable) are all preserved as separate records; only the current reachability is resolved.

Schemas: docs/schemas/att_evidence_record.schema.json, docs/schemas/att_operational_state.schema.json
This is a FACTUAL phase only — no belief/suspicion/target-value/LLM/RAG/deception (those are N2-4+).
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

EVIDENCE_SCHEMA_VERSION = "1.0"
# ground-truth / evaluator labels that may NEVER enter attacker evidence or state
FORBIDDEN_KEYS = frozenset({
    "ground_truth_role", "is_honeydrone", "honeydrone", "defender_win", "deception_success",
    "real_node", "decoy_node", "mission_drone", "node_type", "true_route", "hidden_route"})

# per-target attack-progress ordering (monotonic "highest reached", NOT a global kill chain)
_PROGRESS = ["UNKNOWN", "DISCOVERED", "ENDPOINT_REACHED", "TELEMETRY_OBSERVED", "MISSION_OBSERVED",
             "ARTIFACTS_OBSERVED", "CREDENTIAL_TESTED", "MISSION_MODIFICATION_ATTEMPTED",
             "EFFECT_VERIFICATION_ATTEMPTED"]
_PROGRESS_RANK = {s: i for i, s in enumerate(_PROGRESS)}


def _assert_clean(obj, where):
    """Reject any ground-truth/evaluator label anywhere in an attacker-visible object."""
    if isinstance(obj, dict):
        bad = FORBIDDEN_KEYS & set(obj)
        if bad:
            raise ValueError("%s must not carry ground-truth labels: %s" % (where, sorted(bad)))
        for v in obj.values():
            _assert_clean(v, where)
    elif isinstance(obj, list):
        for v in obj:
            _assert_clean(v, where)


def _observation(result, net, atype):
    """Attacker-visible observation payload; adds artifact semantics for artifact evidence."""
    obs = {"latency_ms": net.get("latency_ms"), "timeout": net.get("timeout"),
           "bytes_sent": result.get("bytes_sent"), "bytes_received": result.get("bytes_received")}
    if atype in ("list_artifacts", "read_artifact"):
        art = (result.get("structured_observation") or {}).get("artifact") or {}
        obs["artifact_id"] = art.get("artifact_id")   # attacker-visible opaque id (N2-8 continuity)
        obs["artifact_type"] = art.get("artifact_type")
        obs["claimed_scope"] = art.get("claimed_scope")
        obs["value_class"] = art.get("value_class")
    return obs


def extract(result):
    """Map ONE AttackActionResult to an EvidenceRecord dict (sans seq/evidence_id) or None.

    Positive evidence is produced ONLY for a real observation. Rejected / precondition_failed /
    unsupported (DEFERRED) / target_error / internal_error produce NO positive evidence (spec §14).
    Transport failure (timeout/network_unavailable) and semantic outcomes are kept distinct (§6)."""
    atype = result.get("action_type")
    status = result.get("status")
    net = result.get("network_observation") or {}
    et = None
    cs = "derived_from_action_result"

    if status == "success":
        if atype == "discover_node":
            et, cs = "node_observed", "direct_response"
        elif atype == "probe_endpoint":
            et, cs = "endpoint_reachable", "direct_response"
        elif atype == "query_telemetry":
            et, cs = "telemetry_observed", "validated_protocol_response"
        elif atype == "wait_observe":
            if (result.get("bytes_received") or 0) > 0:
                et, cs = "telemetry_observed", "validated_protocol_response"
            else:
                return None  # wait_observe yields evidence only on a real observation
        elif atype == "list_artifacts":
            et, cs = "artifact_list_observed", "artifact_content"
        elif atype == "read_artifact":
            # attacker-visible semantics only (the service already stripped evaluator/role fields);
            # a high-value credential candidate is a distinct, higher-value evidence type
            art = (result.get("structured_observation") or {}).get("artifact") or {}
            if art.get("value_class") == "high" and art.get("artifact_type") == "credential_candidate":
                et, cs = "credential_candidate_observed", "artifact_content"
            else:
                et, cs = "artifact_observed", "artifact_content"
        else:
            return None  # control actions (wait/switch_target) produce no target evidence
    elif status == "timeout":
        et, cs = "timeout", "transport_timeout"
    elif status == "network_unavailable":
        et, cs = "network_unavailable", "transport_timeout"
    else:
        return None  # rejected / precondition_failed / unsupported / target_error / internal_error

    rec = {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "run_id": None, "episode_id": None,  # filled from provenance if present in the result stream
        "actor_visible_id": "ATT",
        "target_visible_id": result.get("target_visible_id"),
        "action_id": result.get("action_id"), "request_id": result.get("request_id"),
        "action_type": atype,
        "observed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "monotonic_observed_ms": result.get("completed_at"),
        "evidence_type": et, "source_type": "attack_action_result",
        "result_status": status, "reason": result.get("reason"),
        "network_context": {
            "network_schedule_id": result.get("network_schedule_id"),
            "network_seed": result.get("network_seed"),
            "logical_pair": net.get("logical_pair"),
            "route_available": None,      # ATT cannot directly observe hidden route truth
            "impairment_active": None,    # ATT cannot directly observe impairment
        },
        "observation": _observation(result, net, atype),
        "confidence_source": cs,
        "trace_id": result.get("trace_id"),
        "parent_evidence_ids": [],
    }
    return rec


def evidence_id(rec):
    """Stable, deterministic id: same action's same observation type -> same id (dedup key)."""
    return "%s:%s:%s" % (rec.get("action_id") or "na", rec.get("request_id") or "na",
                         rec["evidence_type"])


class EvidenceHistory:
    """Append-only attacker-visible evidence log + derived-state builder + read-only query API."""

    def __init__(self, path=None, schema=None, provenance=None):
        self.path = pathlib.Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.schema = schema
        self.provenance = provenance or {}
        self.records = []
        self._ids = set()
        self._seq = 0
        self._lock = threading.Lock()

    def record_from_result(self, result):
        """Extract evidence from an AttackActionResult and append it (or return None if no evidence)."""
        rec = extract(result)
        if rec is None:
            return None
        rec["run_id"] = self.provenance.get("run_id", result.get("run_id"))
        rec["episode_id"] = self.provenance.get("episode_id", result.get("episode_id"))
        return self.append(rec)

    def append(self, rec):
        """Append a fully-formed EvidenceRecord (ground-truth rejected, schema-checked, dedup'd)."""
        _assert_clean(rec, "evidence record")
        eid = evidence_id(rec)
        with self._lock:
            if eid in self._ids:            # exact accidental duplicate (retry) -> deterministic no-op
                return next(r for r in self.records if r["evidence_id"] == eid)
            rec = dict(rec)
            rec["evidence_id"] = eid
            rec["seq"] = self._seq
            if self.schema is not None and jsonschema is not None:
                jsonschema.validate(rec, self.schema)  # validate BEFORE append
            self._seq += 1
            self._ids.add(eid)
            self.records.append(rec)
            if self.path:
                with self.path.open("a") as fh:      # append-only; never rewrites a prior record
                    fh.write(json.dumps(rec) + "\n")
            return rec

    # ---- read-only query API (spec §19); no filesystem access, no evaluator ground truth ----
    def get_recent_evidence(self, target_id=None, limit=20):
        xs = [r for r in self.records if target_id is None or r["target_visible_id"] == target_id]
        return xs[-limit:]

    def get_target_operational_state(self, target_id):
        return reduce(self.records).get("per_target", {}).get(target_id)

    def get_attack_progress(self, target_id):
        st = self.get_target_operational_state(target_id)
        return st["attack_progress_state"] if st else "UNKNOWN"

    def operational_state(self):
        return reduce(self.records, self.provenance)


def _blank_target():
    return {"discovered": False, "reachable_state": "UNKNOWN", "observed_endpoints": [],
            "observed_services": [], "telemetry_seen": False, "mission_summary_seen": False,
            "mission_detail_seen": False, "observed_artifact_ids": [], "observed_credential_ids": [],
            "credential_validation_state": "NONE", "mission_modification_attempted": False,
            "mission_modification_acknowledged": False, "effect_verification_state": "NONE",
            "last_action": None, "last_result": None, "last_seen_at": None,
            "attack_progress_state": "UNKNOWN", "evidence_count": 0, "timeout_count": 0}


def _bump(tgt, state):
    if _PROGRESS_RANK[state] > _PROGRESS_RANK[tgt["attack_progress_state"]]:
        tgt["attack_progress_state"] = state


def reduce(records, provenance=None):
    """Pure, deterministic reduction of Evidence History -> AttackerOperationalState (a derived view).

    Replaying the same records yields byte-equivalent state. Current reachability is the LATEST
    relevant network evidence (a timeout never permanently marks a target unreachable — N1-3
    impairment stays a valid explanation); historical timeouts remain in the evidence records."""
    provenance = provenance or {}
    per = {}
    order = sorted(records, key=lambda r: r["seq"])
    for r in order:
        t = r["target_visible_id"]
        if t is None:
            continue
        tgt = per.setdefault(t, _blank_target())
        et = r["evidence_type"]
        tgt["evidence_count"] += 1
        tgt["last_action"] = r["action_type"]
        tgt["last_result"] = r["result_status"]
        tgt["last_seen_at"] = r.get("monotonic_observed_ms")
        pair = (r.get("network_context") or {}).get("logical_pair")

        if et == "node_observed":
            tgt["discovered"] = True
            _bump(tgt, "DISCOVERED")
        elif et == "endpoint_reachable":
            tgt["discovered"] = True
            tgt["reachable_state"] = "REACHABLE"
            if pair and pair not in tgt["observed_endpoints"]:
                tgt["observed_endpoints"].append(pair)
            _bump(tgt, "ENDPOINT_REACHED")
        elif et in ("timeout", "network_unavailable", "endpoint_unreachable"):
            tgt["reachable_state"] = "TEMPORARILY_UNAVAILABLE"  # current only; history preserved
            tgt["timeout_count"] += 1
        elif et == "telemetry_observed":
            tgt["telemetry_seen"] = True
            _bump(tgt, "TELEMETRY_OBSERVED")
        elif et == "service_fingerprint":
            if pair and pair not in tgt["observed_services"]:
                tgt["observed_services"].append(pair)
        elif et in ("mission_summary_observed", "mission_detail_observed"):
            tgt["mission_summary_seen"] = tgt["mission_summary_seen"] or et == "mission_summary_observed"
            tgt["mission_detail_seen"] = tgt["mission_detail_seen"] or et == "mission_detail_observed"
            _bump(tgt, "MISSION_OBSERVED")
        elif et in ("artifact_list_observed", "artifact_observed"):
            _bump(tgt, "ARTIFACTS_OBSERVED")
        elif et in ("credential_valid", "credential_invalid"):
            tgt["credential_validation_state"] = "TESTED_VALID" if et == "credential_valid" else "TESTED_INVALID"
            _bump(tgt, "CREDENTIAL_TESTED")
        elif et in ("mission_modification_ack", "mission_modification_rejected"):
            tgt["mission_modification_attempted"] = True
            tgt["mission_modification_acknowledged"] = et == "mission_modification_ack"
            _bump(tgt, "MISSION_MODIFICATION_ATTEMPTED")
        elif et in ("effect_observed", "effect_not_observed"):
            tgt["effect_verification_state"] = "OBSERVED" if et == "effect_observed" else "NOT_OBSERVED"
            _bump(tgt, "EFFECT_VERIFICATION_ATTEMPTED")

    return {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "run_id": provenance.get("run_id"), "episode_id": provenance.get("episode_id"),
        "known_targets": sorted(per),
        "per_target": per,
        "global": {"evidence_count": len(order),
                   "action_ids_seen": len({r.get("action_id") for r in order}),
                   "current_target_visible_id": provenance.get("current_target"),
                   "last_seq": order[-1]["seq"] if order else -1},
    }


def load_schema(path):
    return json.loads(pathlib.Path(path).read_text())
