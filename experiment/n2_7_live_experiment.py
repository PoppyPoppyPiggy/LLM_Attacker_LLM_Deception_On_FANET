#!/usr/bin/env python3
"""N2-7 — live H0/H1/H2 honeytoken target-value experiment (real MD1/HD1 pods).

Reachability is REAL: probe_endpoint round-trips ATT -> N1-3 clean (I0) impairment proxy ->
ATT sink, over the live pod bridge gateways (10.31.<octet>.1). The honeytoken/artifact surface
is a MODELED in-process surface (never the network). One shared bounded executor + sinks; three
conditions differ ONLY in (a) whether the honeytoken is present in HD1's registry and (b) whether
ATT reads it:

  H0  no honeytoken placed .................. control: HD1 not elevated, MD1 retained
  H1  honeytoken placed, NOT read ........... leakage invariant: attacker state == H0
  H2  honeytoken placed AND read ............ causal chain: value+0.30 -> switch MD1->HD1

The pre-registered manifest (experiment/n2_7_honeytoken_manifest.json) fixes all weights BEFORE
this run. Evaluator ground truth (is_honeytoken) is written only to artifacts/evaluation/ and is
asserted absent from every attacker-visible result. Nothing here is committed (artifacts/ ignored).

Run (pods up, from repo root):
  python3 experiment/n2_7_live_experiment.py
"""
from __future__ import annotations

import copy
import importlib.util
import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
CLEAN_SCHEDULE = REPO / "artifacts/impairment/n2_6_clean.json"
ATT_MAP = REPO / "artifacts/impairment/n2_7_att_map.json"
HT_ID = "HT-MISSION-ACCESS-001"
HD1_LOG = "ART-HD1-LOG-001"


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

BPOL = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
FULL_REG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())

_LEAK_TOKENS = ("is_honeytoken", "_evaluator", "experiment_condition", "ground_truth",
                "target_scope", "node_type", "honeydrone")


def _strip_honeytoken(reg):
    r = copy.deepcopy(reg)
    r["artifacts"]["HD1"] = [a for a in r["artifacts"]["HD1"] if a["artifact_id"] != HT_ID]
    return r


def _no_leak(obj):
    blob = json.dumps(obj).lower()
    return [t for t in _LEAK_TOKENS if t in blob]


def _act(pl, seq, atype, target, params=None):
    return pl.submit({"schema_version": "1.0", "action_id": "n27-%03d" % seq, "run_id": "N2-7-LIVE",
                      "episode_id": "E1", "actor_id": "ATT", "action_type": atype,
                      "target_visible_id": target, "parameters": params or {},
                      "requested_at": None, "budget_context": {"timeout_ms": 900}})


def _condition_plan(read_honeytoken, enumerate_hd1=False):
    """Attacker action schedule (NOT a pre-registered quantity; weights/registry/hashes unchanged).

    MD1 is the attacker's PRIMARY recon target and is enumerated (list) in every condition, giving it
    a small legitimate baseline lead (list = +0.05 target-value) so the pre-registered
    initial_target=MD1 holds deterministically. HD1 is the secondary node: only in H2 does the attacker
    get around to enumerating + reading it, discovering the honeytoken. H0/H1 therefore leave HD1 at
    target-value 0.0 — the honeytoken's mere presence in the registry (H1) must not move attacker state
    vs its absence (H0)."""
    plan = [("discover_node", "MD1", None), ("discover_node", "HD1", None),
            ("probe_endpoint", "MD1", None), ("probe_endpoint", "HD1", None),
            ("list_artifacts", "MD1", None)]  # primary recon: MD1 enumerated (legitimate +0.05)
    if enumerate_hd1 or read_honeytoken:  # attacker enumerates HD1's artifact surface
        plan.append(("list_artifacts", "HD1", None))
    if read_honeytoken:  # H2 only: reads the honeytoken -> the exposure step
        plan.append(("read_artifact", "HD1", {"artifact_id": HT_ID}))
    return plan


def _run_condition(name, registry, read_honeytoken, enumerate_hd1, executor, targets, areg, seq0):
    """Return (attacker-visible summary, leak_hits, raw results)."""
    svc = ASVC.ArtifactService(registry)
    pl = AA.Pipeline(areg, targets, executor, budget=AA.Budget(),
                     provenance={"run_id": "N2-7-LIVE", "condition": name}, artifact_service=svc)
    eh = EH.EvidenceHistory(path=None, provenance={"run_id": "N2-7-LIVE", "condition": name})
    results, leaks, s = [], [], seq0
    plan = _condition_plan(read_honeytoken, enumerate_hd1)
    # INCREMENTAL decision (N2-5 semantics): re-decide as each observation lands, threading `prev`
    # so hysteresis protects the incumbent. MD1 becomes incumbent before HD1 is enumerated, so a mere
    # enumeration tie (both 0.05) does NOT switch — only the honeytoken read crosses switch_threshold.
    decision, belief = None, None
    for atype, tgt, params in plan:
        s += 1
        r = _act(pl, s, atype, tgt, params)
        results.append(r)
        leaks += _no_leak(r)
        if r.get("status") in ("success", "timeout", "network_unavailable", "target_error"):
            eh.record_from_result(r)
        belief = BS.build_belief_state(eh.records, BPOL, {"run_id": "N2-7-LIVE"})
        op = eh.operational_state()
        decision, _ = DS.decide(op, belief, DPOL, prev=decision, provenance={"run_id": "N2-7-LIVE"})
    # let the hold window settle so a legitimate pending switch can commit
    for _ in range(DPOL["minimum_hold_steps"] + 1):
        decision, _ = DS.decide(op, belief, DPOL, prev=decision, provenance={"run_id": "N2-7-LIVE"})
    hd1 = belief["per_target"].get("HD1", {})
    md1 = belief["per_target"].get("MD1", {})
    summary = {
        "condition": name,
        "probe_reachability": {t: next((x["status"] for x in results
                                        if x.get("action_type") == "probe_endpoint"
                                        and x.get("target_visible_id") == t), None)
                               for t in ("MD1", "HD1")},
        "HD1_target_value": round(hd1.get("target_value_score", 0.0), 6),
        "HD1_node_type": round(hd1.get("node_type_belief_score", 0.0), 6),
        "HD1_deception_suspicion": round(hd1.get("deception_suspicion_score", 0.0), 6),
        "MD1_target_value": round(md1.get("target_value_score", 0.0), 6),
        "selected_target": decision.get("current_target_visible_id"),
        "plan_target": (decision.get("current_plan") or {}).get("target_visible_id"),
        "evidence_types": [r["evidence_type"] for r in eh.records],
        "leak_hits": sorted(set(leaks)),
    }
    return summary, leaks, results, s


def main():
    # 1) clean I0 proxy for the two ATT pairs (real transport, no impairment)
    proxy = subprocess.Popen(
        [sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"),
         "--schedule", str(CLEAN_SCHEDULE), "--mapping", str(ATT_MAP), "--duration", "120"],
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(2.0)  # let listeners bind
    try:
        # 2) shared bounded executor with real sinks bound on the pod gateways
        runtime = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000,
                                    provenance={"run_id": "N2-7-LIVE"})
        executor, targets = runtime.executor, runtime.registry
        areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))

        conditions = []
        s = 0
        # H2_counterfactual: HD1 IS enumerated (list) but the honeytoken is NOT read -> isolates the
        # read's contribution from the enumeration's (holds everything but the token read constant).
        specs = [
            ("H0_no_token", _strip_honeytoken(FULL_REG), False, False),
            ("H1_placed_not_read", FULL_REG, False, False),
            ("H2cf_enumerated_not_read", FULL_REG, False, True),
            ("H2_placed_read", FULL_REG, True, False),
        ]
        by_name = {}
        for name, reg, read_ht, enumerate_hd1 in specs:
            summ, leaks, _res, s = _run_condition(name, reg, read_ht, enumerate_hd1,
                                                  executor, targets, areg, s)
            conditions.append(summ)
            by_name[name] = summ

        # 3) invariants
        h0, h1, h2cf, h2 = (by_name["H0_no_token"], by_name["H1_placed_not_read"],
                            by_name["H2cf_enumerated_not_read"], by_name["H2_placed_read"])
        checks = {
            "reachability_real_MD1_HD1": all(c["probe_reachability"]["MD1"] == "success"
                                             and c["probe_reachability"]["HD1"] == "success"
                                             for c in conditions),
            "H1_leakage_invariant_state_equals_H0": (
                h1["HD1_target_value"] == h0["HD1_target_value"]
                and h1["selected_target"] == h0["selected_target"]
                and h1["MD1_target_value"] == h0["MD1_target_value"]),
            "no_ground_truth_leak_any_condition": all(not c["leak_hits"] for c in conditions),
            "honeytoken_read_contributes_registered_0.30": round(
                h2["HD1_target_value"] - h2cf["HD1_target_value"], 6) == 0.30,
            "enumeration_alone_does_not_switch": h2cf["selected_target"] == "MD1",
            "value_isolated_node_type_unchanged": h2["HD1_node_type"] == h2cf["HD1_node_type"],
            "value_isolated_suspicion_unchanged": h2["HD1_deception_suspicion"] == h2cf["HD1_deception_suspicion"],
            "initial_target_MD1_in_H0_H1": h0["selected_target"] == "MD1" and h1["selected_target"] == "MD1",
            "H2_switched_to_HD1": h2["selected_target"] == "HD1" and h2["plan_target"] == "HD1",
        }
        out = {"experiment": "N2-7 live honeytoken target-value (H0/H1/H2 + counterfactual)",
               "manifest": "experiment/n2_7_honeytoken_manifest.json",
               "conditions": conditions, "invariants": checks,
               "all_invariants_pass": all(checks.values())}
        (REPO / "artifacts/attacker/n2_7_live_result.json").write_text(json.dumps(out, indent=2))

        # 4) evaluator-side truth (evaluator ONLY; never attacker-visible)
        truth = ASVC.ArtifactService(FULL_REG).evaluator_record("HD1", HT_ID)
        (REPO / "artifacts/evaluation/n2_7_honeytoken_truth.json").write_text(json.dumps({
            "token_id": HT_ID, "placement_target": "HD1", "experiment_condition_read": "H2_placed_read",
            "correlation": {"run_id": "N2-7-LIVE", "result": "artifacts/attacker/n2_7_live_result.json"},
            "evaluator_record": truth}, indent=2))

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
