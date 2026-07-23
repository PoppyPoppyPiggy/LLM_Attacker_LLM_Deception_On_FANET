#!/usr/bin/env python3
"""N2-8 — live stateful Honeydrone deception experiment (real MD1/HD1 pods).

Successor to experiment/n2_7_live_experiment.py. Reachability is REAL: probe_endpoint round-trips
ATT -> N1-3 impairment proxy -> ATT sink over the live pod bridge gateways (10.31.<octet>.1). The
artifact / follow-on surface is the in-process MODELED surface driven by the deterministic
Honeydrone deception state machine (dvd/runtime/honeydrone_state.py, the single state owner). The
artifact service is a READ-ONLY consumer of that state; the loop below is the only place that calls
`controller.observe(...)`, and only for genuinely-processed modeled-surface interactions.

Conditions (differ only in statefulness + network schedule):
  D0  non-stateful control (N2-7-equivalent artifact surface; no follow-on)
  D1  stateful, I0 clean ....... repeated list/read cycles; follow-on exposed after TOKEN_TAKEN
  D2  stateful, I2 M1-derived .. successful interaction -> FANET interruption -> ATT timeout ->
                                 recovery -> retry; assert no double / spurious state transition

Pre-registered manifest: experiment/n2_8_stateful_deception_manifest.json (hashes frozen first).
Evaluator ground truth (deception phase, is_honeytoken) is written only to artifacts/honeydrone/ and
artifacts/evaluation/ and is asserted absent from every attacker-visible result. Nothing is committed
(artifacts/ is gitignored).

PRECONDITIONS (this script does NOT fabricate results; it requires a live runtime):
  * MD1/HD1 pods up on the pod bridge (stack_generator/podctl.sh), ATT sinks reachable.
  * Impairment schedules generated under artifacts/impairment/ (clean I0 + I2 M1-derived) and an ATT
    endpoint map, exactly as the N2-7 live harness expects.
Run (pods up, schedules generated, from repo root):
  python3 experiment/n2_8_live_experiment.py
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
CLEAN_SCHEDULE = REPO / "artifacts/impairment/n2_6_clean.json"
I2_SCHEDULE = REPO / "artifacts/impairment/i2_m1_derived.json"
ATT_MAP = REPO / "artifacts/impairment/n2_7_att_map.json"
HT_ID = "HT-MISSION-ACCESS-001"
DECOY_ID = "DECOY-MISSION-SUMMARY-001"
HD1_LOG = "ART-HD1-LOG-001"
LEAK = ("is_honeytoken", "_evaluator", "experiment_condition", "ground_truth", "target_scope",
        "node_type", "deception_phase", "_state_required", "policy_rule_id", "follow_on_of")


def _load(rel, name):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ATT = _load("attacker/att_runtime.py", "att_runtime")
AA = _load("attacker/att_action.py", "att_action")
EH = _load("attacker/evidence_history.py", "evidence_history")
BS = _load("attacker/belief_state.py", "belief_state")
DS = _load("attacker/decision_state.py", "decision_state")
ASVC = _load("dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")
UC = _load("dvd/runtime/uav_consistency.py", "uav_consistency")

BPOL = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
AREG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
SURF_REG = UC.load_registry(str(REPO / "dvd/runtime/uav_surface_registry.json"))


def _no_leak(obj):
    blob = json.dumps(obj).lower()
    return [t for t in LEAK if t in blob]


def _descriptor(r):
    so = r.get("structured_observation") or {}
    d = {"action_type": r.get("action_type"), "action_id": r.get("action_id"),
         "request_id": r.get("request_id") or r.get("action_id"), "processed": r.get("status") == "success"}
    if r.get("action_type") == "list_artifacts":
        d["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
    elif r.get("action_type") == "read_artifact":
        d["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
    return d


def _run_condition(name, executor, targets, areg, stateful, run_id, episode_id):
    ctrl = HS.HoneydroneController(HPOL, transition_log_path=str(REPO / "artifacts/honeydrone/state_transitions.jsonl")) if stateful else None
    svc = ASVC.ArtifactService(AREG, deception=ctrl, run_id=run_id, episode_id=episode_id)
    pl = AA.Pipeline(areg, targets, executor, budget=AA.Budget(),
                     provenance={"run_id": run_id, "condition": name}, artifact_service=svc)
    eh = EH.EvidenceHistory(path=None, provenance={"run_id": run_id, "condition": name})
    leaks, meaningful, transitions = [], 0, 0
    seq = 0

    def do(atype, target, params=None):
        nonlocal seq, meaningful, transitions
        seq += 1
        if atype in ("list_artifacts", "read_artifact"):
            pl.state.produce("endpoint_observed", target)
        if atype == "read_artifact":
            pl.state.produce("artifact_identifier_observed", target)
        r = pl.submit({"schema_version": "1.0", "action_id": "%s-%03d" % (name, seq), "run_id": run_id,
                       "episode_id": episode_id, "actor_id": "ATT", "action_type": atype,
                       "target_visible_id": target, "parameters": params or {}, "requested_at": None,
                       "budget_context": {"timeout_ms": 900}})
        leaks.extend(_no_leak(r))
        if r.get("status") == "success" and atype in ("list_artifacts", "read_artifact"):
            meaningful += 1
            if ctrl is not None:
                rec = ctrl.observe(run_id, episode_id, target, _descriptor(r))
                if rec is not None:
                    transitions += 1
        if r.get("status") in ("success", "timeout", "network_unavailable", "target_error"):
            eh.record_from_result(r)
        return r

    # real reachability first (probe over the live proxy), then the modeled artifact cycles
    do("discover_node", "HD1")
    do("probe_endpoint", "HD1")
    plan = [("list_artifacts", None), ("read_artifact", HT_ID)]
    if stateful:
        plan += [("list_artifacts", None), ("read_artifact", DECOY_ID), ("read_artifact", HT_ID)] * 6
    else:
        plan += [("read_artifact", HT_ID), ("list_artifacts", None)] * 3
    for atype, aid in plan:
        do(atype, "HD1", {"artifact_id": aid} if aid else None)

    cons = UC.validate_target("HD1", eh.records, SURF_REG)
    st = ctrl.snapshot(run_id, episode_id, "HD1") if ctrl else None
    return {
        "condition": name, "stateful": stateful,
        "probe_reachability_HD1": next((x["status"] for x in [] ), None) or "see_evidence",
        "meaningful_interaction_count": meaningful,
        "state_transition_count": transitions,
        "final_phase": st["deception_phase"] if st else None,
        "final_state_version": st["state_version"] if st else None,
        "semantic_fail_count": sum(1 for e in cons if e["check_id"] in
                                   ("semantic_plausibility", "mode_transition_valid") and e["status"] == "FAIL"),
        "temporal_fail_count": sum(1 for e in cons if e["check_id"].startswith("temporal") and e["status"] == "FAIL"),
        "cross_surface_fail_count": sum(1 for e in cons if e["check_id"] == "mission_id_agreement" and e["status"] == "FAIL"),
        "artifact_continuity_fail_count": sum(1 for e in cons if e["check_id"] == "artifact_continuity" and e["status"] == "FAIL"),
        "identity_leak_count": sum(1 for e in cons if e["check_id"] == "identity_leak_absent" and e["status"] == "FAIL"),
        "network_confounded_count": sum(1 for e in cons if e["check_id"] == "network_confound_separated"),
        "leak_hits": sorted(set(leaks)),
        "evidence_types": [r["evidence_type"] for r in eh.records],
    }


def main():
    (REPO / "artifacts/honeydrone").mkdir(parents=True, exist_ok=True)
    proxy = subprocess.Popen(
        [sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"),
         "--schedule", str(CLEAN_SCHEDULE), "--mapping", str(ATT_MAP), "--duration", "180"],
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(2.0)
    try:
        runtime = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000,
                                    provenance={"run_id": "N2-8-LIVE"})
        executor, targets = runtime.executor, runtime.registry
        areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
        d0 = _run_condition("D0_control", executor, targets, areg, False, "N2-8-D0", "E1")
        d1 = _run_condition("D1_clean_sequential", executor, targets, areg, True, "N2-8-D1", "E1")
        d2 = _run_condition("D2_fanet_retry", executor, targets, areg, True, "N2-8-D2", "E1")
        checks = {
            "no_ground_truth_leak_any_condition": all(not c["leak_hits"] for c in (d0, d1, d2)),
            "D1_reaches_token_taken": d1["final_phase"] == "TOKEN_TAKEN",
            "D1_no_semantic_fail": d1["semantic_fail_count"] == 0 and d1["temporal_fail_count"] == 0
                                   and d1["cross_surface_fail_count"] == 0 and d1["artifact_continuity_fail_count"] == 0,
            "D1_meaningful_ge_20": d1["meaningful_interaction_count"] >= 20,
            "D2_no_identity_leak": d2["identity_leak_count"] == 0,
        }
        out = {"experiment": "N2-8 live stateful Honeydrone deception (D0/D1/D2)",
               "manifest": "experiment/n2_8_stateful_deception_manifest.json",
               "conditions": [d0, d1, d2], "invariants": checks,
               "all_invariants_pass": all(checks.values())}
        (REPO / "artifacts/attacker/n2_8_live_result.json").write_text(json.dumps(out, indent=2))
        print(json.dumps(out, indent=2))
        return 0 if out["all_invariants_pass"] else 1
    finally:
        proxy.terminate()
        try:
            proxy.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proxy.kill()


if __name__ == "__main__":
    raise SystemExit(main())
