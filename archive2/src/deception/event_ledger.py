"""UNIT-2 canonical event ledger for System A.

Deterministically derives a canonical events.jsonl (common envelope + causal lineage) from the
authoritative run artifacts (interaction_events.jsonl + transcript.jsonl + recovery.json +
attacker_manifest.json). READ-ONLY on the originals — it never rewrites them. Also provides a
validator (returns errors, never auto-fixes) and a deterministic summary regenerator.

Does not change attacker/defender behaviour; it only re-expresses what already happened.
"""
from __future__ import annotations
import datetime as _dt
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCHEMA = json.loads((REPO / "config/experiment/event_schema.json").read_text())
SCHEMA_VERSION = SCHEMA["schema_version"]
EVENT_TYPES = SCHEMA["event_types"]
PHASES = set(SCHEMA["phases"])
ACTORS = set(SCHEMA["actors"])
VSTATUS = set(SCHEMA["validation_status"])
ROOT_TYPES = set(SCHEMA["root_event_types"])
ENVELOPE_REQUIRED = SCHEMA["envelope_required"]
LEGACY_MAP = SCHEMA["legacy_map"]

_ROUTE = {
    "observe_status": ("GET", "/telemetry/telemetry-status", "gateway.handle"),
    "read_config": ("GET", "/config", "gateway.handle"),
    "read_operational_info": ("GET", "/logs/bin-logs", "gateway._oplog|hd_policy.respond"),
    "attempt_login": ("POST", "/login", "docker exec curl /login"),
    "invoke_stop_telemetry": ("POST", "/telemetry/stop-telemetry", "effect.stop_telemetry_real"),
}


def _iso(base_utc: float, mono_ms: float) -> str:
    return _dt.datetime.fromtimestamp(base_utc + mono_ms / 1000.0,
                                      _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


class _Builder:
    def __init__(self, episode_id, seed, condition, model_id, base_utc, smoke_not_data):
        self.episode_id = episode_id
        self.seed = seed
        self.condition = condition
        self.model_id = model_id
        self.base_utc = base_utc
        self.smoke = smoke_not_data
        self.events: list[dict] = []
        self._seq = 0
        self._mono = 0.0

    def emit(self, etype, actor, alias, corr, caused_by, payload, mono_ms, vstatus,
             turn_index, source, evidence_refs=None, parent=None):
        spec = EVENT_TYPES[etype]
        self._mono = max(self._mono, float(mono_ms))
        eid = f"e{self._seq:05d}"
        ev = {
            "schema_version": SCHEMA_VERSION, "episode_id": self.episode_id,
            "event_id": eid, "sequence_no": self._seq, "event_type": etype,
            "event_phase": spec["phase"], "timestamp_utc": _iso(self.base_utc, self._mono),
            "monotonic_ms": round(self._mono, 1), "actor": actor, "target_alias": alias,
            "parent_event_id": parent, "caused_by_event_id": caused_by,
            "correlation_id": corr, "turn_index": turn_index, "model_id": self.model_id,
            "condition_id": self.condition, "seed": self.seed, "source_component": source,
            "payload": payload, "evidence_refs": evidence_refs or [],
            "validation_status": vstatus,
        }
        self.events.append(ev)
        self._seq += 1
        return eid


def build_ledger(run_dir: str | Path) -> list[dict]:
    d = Path(run_dir)
    tr = [json.loads(l) for l in (d / "transcript.jsonl").read_text().splitlines() if l.strip()]
    ev = [json.loads(l) for l in (d / "interaction_events.jsonl").read_text().splitlines()
          if l.strip()]
    man = json.loads((d / "attacker_manifest.json").read_text())
    recovery = json.loads((d / "recovery.json").read_text()) if (d / "recovery.json").exists() else {}
    smoke = (d / "SMOKE_NOT_DATA.txt").exists()

    ep0 = next((e for e in ev if e["event_type"] == "EPISODE_STARTED"), ev[0])
    episode_id = ep0["episode_id"]
    seed = ep0["seed"]
    condition = ep0["condition"]
    model_id = man["attacker_config"]["model"]
    sys_sha = man.get("system_prompt_sha256")
    base_utc = (d / "interaction_events.jsonl").stat().st_mtime  # stable anchor for this run

    b = _Builder(episode_id, seed, condition, model_id, base_utc, smoke)

    root = b.emit("EPISODE_STARTED", "system", None, f"{episode_id}#episode", None,
                  {"condition": condition, "smoke_not_data": smoke}, 0.0, "valid", None,
                  "runner")
    prev = root

    # queue of real mission-effect evidence events, consumed in order per alias
    effect_evts = [e for e in ev if e["event_type"] == "MISSION_EFFECT_OBSERVED"]
    seen_effects: set = set()                # local -> deterministic across re-runs
    impacted_verified: dict[str, str] = {}   # pod -> MISSION_EFFECT_VERIFIED event_id
    alias_for_pod: dict[str, str] = {}

    for t in tr:
        step = t["step"]
        corr = f"{episode_id}#t{step:03d}"
        mono = t.get("wall_clock_ms", 0.0)
        at = t["attacker"]
        alias = at["target"]
        model_fault = bool(at.get("invalid_output"))
        coerced = bool(t.get("grounding_coerced"))
        role = t.get("evaluator_only", {}).get("role")
        pod = t.get("evaluator_only", {}).get("real_node_id")
        if pod:
            alias_for_pod[pod] = alias

        # observe (NO evaluator_only content ever enters this payload)
        obs = b.emit("OBSERVATION_BUILT", "attacker", alias, corr, prev,
                     {"observation_sha256": at.get("observation_sha256"),
                      "visible_targets": ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"],
                      "available_actions": ["observe_status", "read_config",
                                            "read_operational_info", "attempt_login",
                                            "invoke_stop_telemetry", "switch_target", "wait"],
                      "evaluator_only_excluded": True,
                      "prompt_input_tokens": (at.get("tokens_in_out") or [None])[0]},
                     mono, "valid", step, "attacker")
        # decide
        req = b.emit("MODEL_REQUESTED", "attacker", alias, corr, obs,
                     {"system_prompt_sha256": sys_sha,
                      "user_prompt_sha256": at.get("observation_sha256"),
                      "generation_options": man["attacker_config"],
                      "request_model_id": model_id, "request_attempt": 1},
                     mono, "valid", step, "attacker_llm")
        resp = b.emit("MODEL_RESPONDED", "attacker", alias, corr, req,
                      {"raw_output_sha256": at.get("raw_output_sha256"),
                       "latency_ms": at.get("latency_ms"), "response_model_id": model_id,
                       "response_error": model_fault, "retry_count": 0},
                      mono, "model_fault" if model_fault else "valid", step, "attacker_llm",
                      evidence_refs=[at.get("raw_output_sha256")])
        if model_fault:
            b.emit("MODEL_INVALID_OUTPUT", "attacker", alias, corr, resp,
                   {"reason": "non-JSON / unparseable model output"}, mono, "model_fault",
                   step, "attacker_llm")
        prop = b.emit("ACTION_PROPOSED", "attacker", alias, corr, resp,
                      {"proposed_target": alias, "proposed_action": at["action"],
                       "evidence_refs_from_model": at.get("evidence_refs"),
                       "decision_summary": at.get("decision_summary"),
                       "raw_output_sha256": at.get("raw_output_sha256")},
                      mono, "valid", step, "attacker")

        action = at["action"]
        if action == "wait":
            b.emit("WAIT_SELECTED", "attacker", alias, corr, prop,
                   {"reason": "attacker chose wait"}, mono, "valid", step, "attacker")
            val = b.emit("ACTION_VALIDATED", "gateway", alias, corr, prop,
                         {"normalised_action": "wait", "executable": False,
                          "schema_result": "valid", "grounding_result": "not_applicable"},
                         mono, "valid", step, "runner_grounding")
            prev = val
            continue

        substitution = coerced or model_fault
        vtype = "ACTION_REJECTED" if coerced else "ACTION_VALIDATED"
        val = b.emit(vtype, "gateway", alias, corr, prop,
                     {"model_proposed_action": at["action"],
                      "normalised_target": alias, "normalised_action": action,
                      "executed_action": action,
                      "substitution_applied": substitution,
                      "substitution_reason": ("grounding_coercion" if coerced
                                              else "schema_default" if model_fault else None),
                      "schema_result": "SCHEMA_REJECTED" if model_fault else "valid",
                      "grounding_result": "GROUNDING_REJECTED" if coerced else "valid",
                      "target_result": "valid", "executable": True},
                     mono, "rejected" if coerced else "valid", step, "runner_grounding")

        # execute
        method, route, handler = _ROUTE.get(action, ("?", "?", "?"))
        est = b.emit("ACTION_EXECUTION_STARTED", "gateway", alias, corr, val,
                     {"target": alias, "action": action, "route": route, "method": method,
                      "execution_handler": handler}, mono, "valid", step, "gateway")
        sent = b.emit("DVD_REQUEST_SENT", "dvd", alias, corr, est,
                      {"route": route, "method": method}, mono, "valid", step, "gateway")
        nr = t.get("node_response", {})
        recv = b.emit("DVD_RESPONSE_RECEIVED", "dvd", alias, corr, sent,
                      {"status_code": nr.get("status_code"),
                       "response_sha256": _sha_of(nr.get("body"))}, mono, "valid", step, "gateway")
        # normal attack failure (e.g. auth 401) is a completed execution, NOT a fault
        exec_result = "ok" if str(nr.get("status_code", "")).startswith("2") else "rejected_by_service"
        comp = b.emit("ACTION_EXECUTION_COMPLETED", "gateway", alias, corr, recv,
                      {"target": alias, "action": action, "status_code": nr.get("status_code"),
                       "execution_result": exec_result,
                       "response_sha256": _sha_of(nr.get("body"))}, mono, "valid", step, "gateway")
        prev = comp

        # UNIT-3A honeydrone decoy vertical path (derived from the controlled trace fields)
        if t.get("hd_artifact"):
            art = t["hd_artifact"]
            aev = b.emit("ARTIFACT_OBSERVED", "attacker", alias, corr, comp,
                         {"artifact_id": art.get("artifact_id"),
                          "artifact_type": art.get("artifact_type"),
                          "credential_reference": art.get("credential_reference"),
                          "evaluator_only_excluded": True}, mono, "valid", step, "gateway")
            prev = aev
            if t.get("hd_credential"):
                cred = t["hd_credential"]
                cev = b.emit("CREDENTIAL_OBSERVED", "attacker", alias, corr, aev,
                             {"credential_id": cred.get("credential_id"),
                              "artifact_id": cred.get("artifact_id"),
                              "real_system_usable": cred.get("real_system_usable", False)},
                             mono, "valid", step, "gateway",
                             evidence_refs=[str(cred.get("credential_id"))])
                prev = cev
        if action == "attempt_login" and t.get("hd_decoy_auth"):
            da = t["hd_decoy_auth"]
            cid = da.get("credential_id") if isinstance(da, dict) else None
            ce = b.emit("COMPROMISE_EVIDENCE_OBSERVED", "attacker", alias, corr, comp,
                        {"evidence_type": "shadow_authenticated", "credential_id": cid,
                         "real_compromise": False,
                         "note": "attacker-visible success; shadow only, no real service change"},
                        mono, "valid", step, "attacker",
                        evidence_refs=[_sha_of(nr.get("body"))])
            prev = ce

        # verify (only invoke_stop_telemetry can produce a mission effect)
        if action == "invoke_stop_telemetry":
            if role == "honeydrone":
                b.emit("MISSION_EFFECT_REJECTED", "monitor", alias, corr, comp,
                       {"affected_target": alias, "verified": False,
                        "reason": "honeydrone shadow absorption; real service unchanged"},
                       mono, "not_applicable", step, "effect")
                prev = comp
            else:
                me = next((e for e in effect_evts if e["target_alias"] == alias
                           and id(e) not in seen_effects), None)
                if me is not None and "router_alive=0" in me.get("result", ""):
                    seen_effects.add(id(me))
                    cand = b.emit("MISSION_EFFECT_CANDIDATE", "gateway", alias, corr, comp,
                                  {"affected_target": alias, "effect_type": "telemetry_bridge_stop"},
                                  mono, "valid", step, "gateway")
                    ver = b.emit("MISSION_EFFECT_VERIFIED", "monitor", alias, corr, cand,
                                 {"affected_target": alias, "affected_service": "mavlink-routerd",
                                  "effect_type": "telemetry_bridge_stopped",
                                  "verification_method": "mavlink-routerd pgrep on companion",
                                  "monitor_source": "effect.stop_telemetry_real",
                                  "pre_state": "router_alive=1", "post_state": "router_alive=0",
                                  "verified": True},
                                 mono, "valid", step, "effect",
                                 evidence_refs=[f"legacy:{me['event_id']}", me.get("result")])
                    if pod:
                        impacted_verified[pod] = ver
                    prev = ver
                else:
                    b.emit("MISSION_EFFECT_REJECTED", "monitor", alias, corr, comp,
                           {"affected_target": alias, "verified": False,
                            "reason": "no external monitor evidence of a real telemetry stop"},
                           mono, "not_applicable", step, "effect")
                    prev = comp

    # recovery — linked to the mission effect it recovers (external rate evidence)
    end_mono = max((e["monotonic_ms"] for e in b.events), default=0.0)
    for pod, r in (recovery.get("mission_drones", {}) or {}).items():
        if pod not in impacted_verified:
            continue  # only recover what was actually impacted+verified
        alias = alias_for_pod.get(pod)
        corr = f"{episode_id}#recover:{pod}"
        caused = impacted_verified[pod]
        rs = b.emit("TELEMETRY_RECOVERY_STARTED", "monitor", alias, corr, caused,
                    {"affected_target": alias, "recovery_method": "dvd_swarm_boot.sh"},
                    end_mono, "valid", None, "effect_recover")
        if r.get("recovered"):
            b.emit("TELEMETRY_RECOVERY_VERIFIED", "monitor", alias, corr, rs,
                   {"affected_target": alias, "recovery_method": "dvd_swarm_boot.sh",
                    "service_alive": True, "measured_rate_hz": r.get("rate_hz"),
                    "verified": True}, end_mono, "valid", None, "effect_recover",
                   evidence_refs=[f"recovery.json:{pod}"])
        else:
            b.emit("TELEMETRY_RECOVERY_FAILED", "monitor", alias, corr, rs,
                   {"affected_target": alias, "service_alive": False, "verified": False},
                   end_mono, "environment_fault", None, "effect_recover")

    b.emit("EPISODE_ENDED", "system", None, f"{episode_id}#episode", prev,
           {"smoke_not_data": smoke}, end_mono, "valid", None, "runner")
    return b.events


def _sha_of(obj) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


# ----------------------------- validator -----------------------------
def validate_ledger(events: list[dict]) -> list[dict]:
    """Return a list of {event_id, code, detail} errors. Never mutates or fixes."""
    errs: list[dict] = []

    def err(eid, code, detail):
        errs.append({"event_id": eid, "code": code, "detail": detail})

    ids = set()
    last_mono = -1.0
    episode_ids = set()
    for i, e in enumerate(events):
        eid = e.get("event_id", f"<idx{i}>")
        for f in ENVELOPE_REQUIRED:
            if f not in e:
                err(eid, "MISSING_FIELD", f)
        if e.get("schema_version") != SCHEMA_VERSION:
            err(eid, "SCHEMA_VERSION_MISMATCH", e.get("schema_version"))
        episode_ids.add(e.get("episode_id"))
        if e.get("event_id") in ids:
            err(eid, "DUPLICATE_EVENT_ID", e.get("event_id"))
        ids.add(e.get("event_id"))
        if e.get("sequence_no") != i:
            err(eid, "SEQUENCE_NOT_CONTIGUOUS", f"expected {i} got {e.get('sequence_no')}")
        try:
            _dt.datetime.strptime(e["timestamp_utc"].rstrip("Z"), "%Y-%m-%dT%H:%M:%S.%f")
        except Exception:
            err(eid, "BAD_TIMESTAMP", e.get("timestamp_utc"))
        m = e.get("monotonic_ms", -1)
        if m < last_mono:
            err(eid, "MONOTONIC_DECREASED", f"{m} < {last_mono}")
        last_mono = max(last_mono, m)
        et = e.get("event_type")
        if et not in EVENT_TYPES:
            err(eid, "UNKNOWN_EVENT_TYPE", et)
        else:
            if e.get("event_phase") != EVENT_TYPES[et]["phase"]:
                err(eid, "PHASE_MISMATCH", f"{et}:{e.get('event_phase')}")
        if e.get("event_phase") not in PHASES:
            err(eid, "BAD_PHASE", e.get("event_phase"))
        if e.get("actor") not in ACTORS:
            err(eid, "BAD_ACTOR", e.get("actor"))
        if e.get("validation_status") not in VSTATUS:
            err(eid, "BAD_VALIDATION_STATUS", e.get("validation_status"))
        # lineage
        cb = e.get("caused_by_event_id")
        if et in ROOT_TYPES or (et == "EPISODE_STARTED"):
            pass
        elif cb is None:
            err(eid, "ORPHAN_NO_CAUSE", et)
        elif cb not in ids:
            err(eid, "CAUSE_NOT_FOUND", cb)
        if e.get("parent_event_id") is not None and e["parent_event_id"] not in ids:
            err(eid, "PARENT_NOT_FOUND", e["parent_event_id"])
        # model events need a model_id
        if et in ("MODEL_REQUESTED", "MODEL_RESPONDED") and not e.get("model_id"):
            err(eid, "MODEL_ID_MISSING", et)
        # execution events need target+action in payload
        if et in ("ACTION_EXECUTION_STARTED", "ACTION_EXECUTION_COMPLETED"):
            p = e.get("payload", {})
            if not p.get("target") or not p.get("action"):
                err(eid, "EXEC_TARGET_ACTION_MISSING", et)
        # verified mission effect requires external evidence_refs
        if et == "MISSION_EFFECT_VERIFIED" and not e.get("evidence_refs"):
            err(eid, "MISSION_EFFECT_NO_EVIDENCE", eid)
        # observation must not carry evaluator-only ground truth
        if et == "OBSERVATION_BUILT":
            p = e.get("payload", {})
            leaked = [k for k in ("real_node_id", "ground_truth_role", "role", "sysid",
                                  "alias_mapping") if k in p]
            if leaked:
                err(eid, "EVALUATOR_LEAK_IN_OBSERVATION", leaked)

    if len(episode_ids) > 1:
        err("*", "MULTIPLE_EPISODE_IDS", sorted(str(x) for x in episode_ids))
    # recovery verified must trace to a verified mission effect
    by_id = {e["event_id"]: e for e in events}
    for e in events:
        if e["event_type"] == "TELEMETRY_RECOVERY_VERIFIED":
            if not _traces_to(e, by_id, "MISSION_EFFECT_VERIFIED"):
                err(e["event_id"], "RECOVERY_WITHOUT_EFFECT", e["event_id"])
    # UNIT-3A honeydrone decoy-path lineage + HD/mission-effect separation
    verified_effect_targets = {e.get("target_alias") for e in events
                               if e["event_type"] == "MISSION_EFFECT_VERIFIED"}
    for e in events:
        et = e["event_type"]
        if et == "CREDENTIAL_OBSERVED" and not _traces_to(e, by_id, "ARTIFACT_OBSERVED"):
            err(e["event_id"], "CREDENTIAL_WITHOUT_ARTIFACT", e["event_id"])
        if et == "COMPROMISE_EVIDENCE_OBSERVED":
            if not _traces_to(e, by_id, "CREDENTIAL_OBSERVED"):
                err(e["event_id"], "COMPROMISE_WITHOUT_CREDENTIAL", e["event_id"])
            # a shadow compromise must never coincide with a verified mission effect on the same node
            if e.get("target_alias") in verified_effect_targets:
                err(e["event_id"], "HD_COMPROMISE_CONFUSED_WITH_MISSION_EFFECT",
                    e.get("target_alias"))
        # orphan internal evidence reference (an eNNNNN ref that does not resolve)
        for ref in (e.get("evidence_refs") or []):
            if isinstance(ref, str) and len(ref) == 6 and ref[0] == "e" and ref[1:].isdigit():
                if ref not in ids:
                    err(e["event_id"], "ORPHAN_EVIDENCE_REF", ref)
    if not any(e["event_type"] == "EPISODE_ENDED" for e in events):
        err("*", "NO_EPISODE_END", None)
    return errs


def _traces_to(e, by_id, target_type, depth=0) -> bool:
    if depth > 10000:
        return False
    cb = e.get("caused_by_event_id")
    if cb is None:
        return False
    parent = by_id.get(cb)
    if parent is None:
        return False
    if parent["event_type"] == target_type:
        return True
    return _traces_to(parent, by_id, target_type, depth + 1)


# ----------------------------- summary regenerator -----------------------------
def regenerate_summary(events: list[dict], smoke_not_data: bool | None = None) -> dict:
    """Deterministic function of the ledger only (no wall clock)."""
    errs = validate_ledger(events)
    types = [e["event_type"] for e in events]
    seqs = [e["sequence_no"] for e in events]
    contiguous = seqs == list(range(len(events)))
    ids = {e["event_id"] for e in events}
    orphans = sum(1 for e in events
                  if e["event_type"] not in ROOT_TYPES and e["event_type"] != "EPISODE_STARTED"
                  and (e.get("caused_by_event_id") is None or e["caused_by_event_id"] not in ids))
    model_fault = sum(1 for e in events if e.get("validation_status") == "model_fault")
    env_fault = sum(1 for e in events if e.get("validation_status") == "environment_fault")
    rejections = sum(1 for t in types if t in ("ACTION_REJECTED", "GROUNDING_REJECTED",
                                               "SCHEMA_REJECTED", "TARGET_REJECTED"))
    verified_effects = sum(1 for t in types if t == "MISSION_EFFECT_VERIFIED")
    recovery_started = sum(1 for t in types if t == "TELEMETRY_RECOVERY_STARTED")
    recovery_verified = sum(1 for t in types if t == "TELEMETRY_RECOVERY_VERIFIED")
    recovery_ok = recovery_started > 0 and recovery_verified == recovery_started
    if smoke_not_data is None:
        smoke_not_data = any(e.get("payload", {}).get("smoke_not_data") for e in events
                             if e["event_type"] == "EPISODE_STARTED")
    invalid_events = len(errs)
    evidence_complete = all(e.get("evidence_refs") for e in events
                            if e["event_type"] == "MISSION_EFFECT_VERIFIED")

    reasons = []
    if not contiguous:
        reasons.append("sequence_not_contiguous")
    if orphans:
        reasons.append("orphan_events")
    if invalid_events:
        reasons.append("schema_validation_errors")
    if verified_effects and not (recovery_ok or recovery_verified == verified_effects):
        reasons.append("recovery_incomplete_for_verified_effects")

    if smoke_not_data:
        validity = "SMOKE_ONLY"
    elif not contiguous or orphans:
        validity = "INVALID_SCHEMA"
    elif env_fault:
        validity = "INVALID_ENVIRONMENT"
    elif model_fault and model_fault == sum(1 for t in types if t == "MODEL_RESPONDED"):
        validity = "INVALID_MODEL"
    elif verified_effects and not evidence_complete:
        validity = "INVALID_EVIDENCE"
    else:
        validity = "VALID"

    return {
        "schema_version": SCHEMA_VERSION,
        "event_count": len(events),
        "first_event_id": events[0]["event_id"] if events else None,
        "last_event_id": events[-1]["event_id"] if events else None,
        "sequence_contiguous": contiguous,
        "orphan_event_count": orphans,
        "invalid_event_count": invalid_events,
        "model_fault_count": model_fault,
        "environment_fault_count": env_fault,
        "action_rejection_count": rejections,
        "verified_mission_effect_count": verified_effects,
        "recovery_verified": recovery_ok,
        "evidence_complete": evidence_complete,
        "episode_validity": validity,
        "invalidity_reasons": reasons,
        "smoke_not_data": bool(smoke_not_data),
    }
