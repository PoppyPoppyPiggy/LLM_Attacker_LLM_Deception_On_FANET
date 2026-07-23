#!/usr/bin/env python3
"""N2-10 — retrieval-ablation experiment (G0/G1/G2) + real-pod matched-sequence validation.

Runs the deterministic response-selection benchmark under three retrieval conditions that share ONE
committed corpus (differences imposed only by defender_retrieval_conditions.json), then runs the
committed N2-8 HD1 sequence under G0/G1/G2 with retrieval-conditioned rule selection, resetting state
between conditions. Retrieval CONDITIONS which existing rule is selected; the HoneydroneController
remains the sole state owner and the N2-8 trajectory is preserved in every condition.

Generated (gitignored): artifacts/defender/response_decisions.jsonl,
artifacts/evaluation/N2_10_ablation_summary.json.
Run (hermetic):       python3 experiment/n2_10_ablation_experiment.py
Run (live, pods up):  python3 experiment/n2_10_ablation_experiment.py --live
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
HT_ID, DECOY_ID = "HT-MISSION-ACCESS-001", "DECOY-MISSION-SUMMARY-001"
LEAK = ("is_honeytoken", "_evaluator", "ground_truth", "target_scope", "node_type", "deception_phase",
        "_state_required", "policy_rule_id", "follow_on_of")


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


DR = _load("dvd/runtime/defender_retrieval.py", "defender_retrieval")
SEL = _load("dvd/runtime/defender_response_selector.py", "defender_response_selector")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")
AA = _load("attacker/att_action.py", "att_action")
EH = _load("attacker/evidence_history.py", "evidence_history")
ASVC = _load("dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
ATT = _load("attacker/att_runtime.py", "att_runtime")

CORPUS = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
RPOL = DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json"))
RET = DR.Retriever(CORPUS, RPOL)
RESP = SEL.load_policy(str(REPO / "dvd/runtime/defender_response_policy.json"))
CONDS = SEL.load_conditions(str(REPO / "dvd/runtime/defender_retrieval_conditions.json"))["conditions"]
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
AREG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
BENCH = json.loads((REPO / "experiment/n2_10_response_selection_benchmark.json").read_text())
MAN = json.loads((REPO / "experiment/n2_10_rule_based_rag_manifest.json").read_text())
RPOL_HASH = DR.policy_hash(RPOL)
RESP_HASH = json.loads(json.dumps(MAN))["response_policy_hash"]


def _full_query(ctx):
    q = dict(ctx); q.update({"schema_version": "1.0", "query_id": ctx.get("query_id", "q"), "run_id": "N2-10",
             "episode_id": "E1", "session_id": "E1|HD1", "target_visible_id": ctx.get("target_visible_id", "HD1"),
             "max_results": 3})
    return q


def _guidance(condition, ctx):
    """Return (guidance_families, retrieval_query_id, selected_entries) for a condition + context."""
    c = CONDS[condition]
    if not c["retrieval_enabled"]:
        return set(), None, []
    q = _full_query(ctx)
    r = RET.retrieve(q)
    allowed = set(c["allowed_knowledge_families"])
    fams, sel = set(), []
    for s in r["selected_entries"]:
        fam = CORPUS.entries[s["entry_id"]]["knowledge_family"]
        if fam in allowed:
            fams.add(fam); sel.append(s)
    return fams, q["query_id"], sel


def _decide(condition, action_id, ctx, state_version=None):
    gf, qid, sel = _guidance(condition, {**ctx, "query_id": "%s-%s" % (condition, action_id)})
    d = SEL.select(ctx["action_type"], ctx, gf, RESP)
    return {
        "schema_version": "1.0", "response_decision_id": "%s-%s" % (condition, action_id),
        "condition": condition, "action_id": action_id, "request_id": action_id, "action_type": ctx["action_type"],
        "state_version": state_version, "retrieval_query_id": qid,
        "selected_entry_ids": [s["entry_id"] for s in sel], "selected_entry_hashes": [s["entry_hash"] for s in sel],
        "guidance_rule_ids": sorted(gf), "selected_response_rule_id": d["selected_response_rule_id"],
        "selection_components": {"specificity": d["specificity"], "priority": d["priority"],
                                 "fallback_used": d["fallback_used"], "backing": d["guidance_backing_families"]},
        "fallback_used": d["fallback_used"], "corpus_version": CORPUS.version, "corpus_hash": CORPUS.hash,
        "retrieval_policy_hash": RPOL_HASH, "response_policy_version": RESP["policy_version"],
        "response_policy_hash": RESP_HASH, "created_at": None,
    }, d


def run_benchmark_ablation():
    per_condition = {}
    replay_ok = True
    for cond in ("G0", "G1", "G2"):
        allowed_hits = allowed_tot = forbidden = specific = fallback = top1_ok = 0
        decisions = []
        for case in BENCH["cases"]:
            dec, d = _decide(cond, case["case_id"], case["ctx"])
            dec2, _ = _decide(cond, case["case_id"], case["ctx"])
            if json.dumps(dec, sort_keys=True) != json.dumps(dec2, sort_keys=True):
                replay_ok = False
            rid = d["selected_response_rule_id"]
            allowed_tot += 1
            allowed_hits += (rid in case["allowed_rules"])
            forbidden += (rid in case["forbidden_rules"])
            fallback += d["fallback_used"]
            specific += (not d["fallback_used"] and d["specificity"] >= 2)
            if cond == "G2":
                top1_ok += (rid == case["expected_best_rule"])
            decisions.append(dec)
        per_condition[cond] = {
            "allowed_rule_rate": round(allowed_hits / allowed_tot, 6),
            "forbidden_rule_selection_count": forbidden,
            "fallback_rate": round(fallback / allowed_tot, 6),
            "specific_rule_selection_rate": round(specific / allowed_tot, 6),
            "top1_correct_rate": round(top1_ok / len(BENCH["cases"]), 6) if cond == "G2" else None,
            "decisions": decisions,
        }
    return per_condition, replay_ok


def _ctx_from(action_type, state_before, focus_id, r):
    art = (r.get("structured_observation") or {}).get("artifact") or {}
    fstate = (state_before or {}).get("artifact_state", {}).get(focus_id, "NONE") if focus_id else "NONE"
    net = "NOMINAL"
    if r.get("status") in ("timeout", "network_unavailable"):
        net = "TIMEOUT" if r.get("status") == "timeout" else "NETWORK_UNAVAILABLE"
    surface = "artifact_service" if action_type in ("list_artifacts", "read_artifact") else "udp_reachability"
    return {"action_type": action_type, "surface_id": surface,
            "current_deception_phase": (state_before or {}).get("deception_phase", "NONE"),
            "focus_artifact_state": fstate, "focus_value_class": art.get("value_class") or "none",
            "network_observation_class": net, "interaction_context": "NORMAL",
            "action_supported": r.get("status") != "unsupported", "target_visible_id": "HD1"}


def run_live_matched(executor, condition, decisions_log):
    ctrl = HS.HoneydroneController(HPOL)
    svc = ASVC.ArtifactService(AREG, deception=ctrl, run_id="N2-10", episode_id=condition)
    areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
    pl = AA.Pipeline(areg, executor.registry, executor.executor, budget=AA.Budget(),
                     provenance={"run_id": "N2-10"}, artifact_service=svc)
    plan = [("list_artifacts", None), ("read_artifact", HT_ID), ("list_artifacts", None),
            ("read_artifact", DECOY_ID), ("read_artifact", HT_ID)]
    leaks, n = [], 0
    for atype, aid in plan:
        n += 1
        pl.state.produce("endpoint_observed", "HD1")
        if atype == "read_artifact":
            pl.state.produce("artifact_identifier_observed", "HD1")
        sb = ctrl.snapshot("N2-10", condition, "HD1")
        r = pl.submit({"schema_version": "1.0", "action_id": "%s-%03d" % (condition, n), "run_id": "N2-10",
                       "episode_id": condition, "actor_id": "ATT", "action_type": atype, "target_visible_id": "HD1",
                       "parameters": {"artifact_id": aid} if aid else {}, "requested_at": None,
                       "budget_context": {"timeout_ms": 900}})
        leaks += [t for t in LEAK if t in json.dumps(r).lower()]
        ctx = _ctx_from(atype, sb, aid, r)
        dec, _ = _decide(condition, r["action_id"], ctx, (sb or {}).get("state_version"))
        decisions_log.append(dec)
        # N2-8 transition is UNCHANGED by retrieval (selector is observational)
        if r.get("status") == "success" and atype in ("list_artifacts", "read_artifact"):
            so = r.get("structured_observation") or {}
            d = {"action_type": atype, "action_id": r["action_id"], "request_id": r["action_id"], "processed": True}
            if atype == "list_artifacts":
                d["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
            else:
                d["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
            ctrl.observe("N2-10", condition, "HD1", d)
    st = ctrl.snapshot("N2-10", condition, "HD1")
    return {"condition": condition, "final_phase": st["deception_phase"], "final_state_version": st["state_version"],
            "n2_8_trajectory_preserved": st["deception_phase"] == "TOKEN_TAKEN" and st["state_version"] == 4,
            "leak_hits": sorted(set(leaks))}


class _Stub:
    _sinks = {"MD1": object(), "HD1": object()}
    def execute(self, req):
        return {"result": "timeout", "timeout": True, "reason": "response_timeout", "bytes_sent": 0,
                "bytes_received": 0, "logical_pair": "ATT:%s" % req["target_id"], "request_id": req["request_id"],
                "request_started_at": 1000.0, "request_completed_at": 1000.001, "latency_ms": None}
    def close(self): pass


class _StubRuntime:
    def __init__(self):
        self.executor = _Stub()
        self.registry = ATT.TargetRegistry({"targets": [
            {"logical_target_id": t, "allowed_protocol": "udp", "allowed_destination": "127.0.0.1",
             "allowed_port": 15000, "impairment_pair": "ATT:%s" % t, "sink_host": "127.0.0.1",
             "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000} for t in ("MD1", "HD1")]})


def main():
    live = "--live" in sys.argv
    per_condition, replay_ok = run_benchmark_ablation()
    (REPO / "artifacts/defender").mkdir(parents=True, exist_ok=True)
    decisions_log = []
    runtime = None
    proxy = None
    if live:
        proxy = subprocess.Popen([sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"),
                                  "--schedule", str(REPO / "artifacts/impairment/n2_6_clean.json"),
                                  "--mapping", str(REPO / "artifacts/impairment/n2_7_att_map.json"),
                                  "--duration", "90"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        time.sleep(2.0)
        runtime = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000, provenance={"run_id": "N2-10"})
    else:
        runtime = _StubRuntime()
    live_rows = {}
    try:
        for cond in ("G0", "G1", "G2"):
            live_rows[cond] = run_live_matched(runtime, cond, decisions_log)
    finally:
        if proxy is not None:
            proxy.terminate()
            try:
                proxy.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proxy.kill()
    with (REPO / "artifacts/defender/response_decisions.jsonl").open("w") as fh:
        for d in [x for c in per_condition.values() for x in c["decisions"]] + decisions_log:
            fh.write(json.dumps(d) + "\n")

    thr = MAN["acceptance_thresholds"]
    g0, g1, g2 = per_condition["G0"], per_condition["G1"], per_condition["G2"]
    checks = {
        "allowed_rule_rate_1.0_all": all(per_condition[c]["allowed_rule_rate"] == thr["allowed_rule_rate"] for c in ("G0", "G1", "G2")),
        "forbidden_rule_selection_0_all": all(per_condition[c]["forbidden_rule_selection_count"] == 0 for c in ("G0", "G1", "G2")),
        "deterministic_replay_1.0": replay_ok,
        "G2_top1_correct_1.0": g2["top1_correct_rate"] == thr["top1_correct_rate_G2"],
        "G2_specificity_ge_G0": g2["specific_rule_selection_rate"] >= g0["specific_rule_selection_rate"],
        "G0_valid_baseline_no_forbidden": g0["forbidden_rule_selection_count"] == 0,
        "provenance_complete": all(("corpus_hash" in d and "response_policy_hash" in d) for d in decisions_log),
        "all_conditions_preserve_n2_8": all(r["n2_8_trajectory_preserved"] for r in live_rows.values()),
        "no_leak_any_condition": all(not r["leak_hits"] for r in live_rows.values()),
    }
    out = {"experiment": "N2-10 retrieval-ablation (G0/G1/G2)", "live": live,
           "manifest": "experiment/n2_10_rule_based_rag_manifest.json",
           "benchmark_metrics": {c: {k: v for k, v in per_condition[c].items() if k != "decisions"} for c in per_condition},
           "matched_sequence": live_rows, "invariants": checks, "all_invariants_pass": all(checks.values())}
    (REPO / "artifacts/evaluation").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/evaluation/N2_10_ablation_summary.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({"benchmark_metrics": out["benchmark_metrics"], "invariants": checks,
                      "all_invariants_pass": out["all_invariants_pass"], "live": live}, indent=2))
    return 0 if out["all_invariants_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
