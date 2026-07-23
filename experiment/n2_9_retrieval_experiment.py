#!/usr/bin/env python3
"""N2-9 — defender retrieval benchmark + retrieval-guided N2-8 equivalence (real pods when available).

1) Deterministic retrieval benchmark over the committed corpus + policy -> quality metrics
   (required-entry recall, forbidden-entry retrieval count, top-1 exact for single-rule cases,
   deterministic replay). 2) Retrieval-guided run of the committed N2-8 HD1 sequence: for each
   modeled-surface action a retrieval query is built from defender-known context, retrieved, and
   consumed into bounded guidance; the run asserts the N2-8 state trajectory is UNCHANGED (retrieval
   is observational — it never mutates state or attacker cognition) and no evaluator truth leaks.
   The live variant adds real probe reachability over the N1-3 proxy (pods up).

Generated (gitignored): artifacts/defender/retrieval_events.jsonl,
artifacts/evaluation/N2_9_retrieval_summary.json.
Run (hermetic):        python3 experiment/n2_9_retrieval_experiment.py
Run (live, pods up):   python3 experiment/n2_9_retrieval_experiment.py --live
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
CORPUS = REPO / "dvd/runtime/defender_corpus"
LEAK = ("is_honeytoken", "_evaluator", "experiment_condition", "ground_truth", "target_scope",
        "node_type", "deception_phase", "_state_required", "policy_rule_id", "follow_on_of")
HT_ID, DECOY_ID = "HT-MISSION-ACCESS-001", "DECOY-MISSION-SUMMARY-001"


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel)
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


DR = _load("dvd/runtime/defender_retrieval.py", "defender_retrieval")
DC = _load("dvd/runtime/defender_knowledge_consumer.py", "defender_knowledge_consumer")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")
AA = _load("attacker/att_action.py", "att_action")
EH = _load("attacker/evidence_history.py", "evidence_history")
ASVC = _load("dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
ATT = _load("attacker/att_runtime.py", "att_runtime")

CORPUS_OBJ = DR.load_corpus(str(CORPUS))
POLICY = DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json"))
RET = DR.Retriever(CORPUS_OBJ, POLICY)
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
AREG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
BENCH = json.loads((REPO / "experiment/n2_9_retrieval_benchmark.json").read_text())


def _q(case):
    q = dict(case["query"]); q.update({"schema_version": "1.0", "query_id": case["case_id"],
             "run_id": "N2-9", "episode_id": "E1", "session_id": "E1|HD1",
             "target_visible_id": q.get("target_visible_id", "HD1"), "max_results": BENCH["max_results"]})
    return q


def run_benchmark():
    events = []
    recall_hits = recall_total = 0
    forbidden_hits = 0
    top1_exact_ok = top1_exact_total = 0
    replay_ok = True
    for case in BENCH["cases"]:
        q = _q(case)
        r = RET.retrieve(q, created_at=None)
        r2 = RET.retrieve(dict(q), created_at=None)
        if json.dumps(r["selected_entries"], sort_keys=True) != json.dumps(r2["selected_entries"], sort_keys=True):
            replay_ok = False
        sel = [s["entry_id"] for s in r["selected_entries"]]
        for req in case["expected_required_entries"]:
            recall_total += 1
            if req in sel:
                recall_hits += 1
        for forb in case["forbidden_entries"]:
            if forb in sel:
                forbidden_hits += 1
        if len(case["expected_required_entries"]) == 1:
            top1_exact_total += 1
            if sel and sel[0] == case["expected_required_entries"][0]:
                top1_exact_ok += 1
        events.append({"case_id": case["case_id"], "selected": sel, "candidate_count": r["candidate_count"],
                       "corpus_hash": r["corpus_hash"], "retrieval_policy_hash": r["retrieval_policy_hash"]})
    metrics = {
        "required_entry_recall": round(recall_hits / recall_total, 6) if recall_total else None,
        "forbidden_entry_retrieval_count": forbidden_hits,
        "top1_exact_match_single_rule_cases": round(top1_exact_ok / top1_exact_total, 6) if top1_exact_total else None,
        "deterministic_replay_consistency": 1.0 if replay_ok else 0.0,
        "case_count": len(BENCH["cases"]),
        "avg_selected_per_query": round(sum(len(e["selected"]) for e in events) / len(events), 3),
        "max_selected": max(len(e["selected"]) for e in events),
    }
    return metrics, events


def _classify(action_type, state_before, focus_id, r):
    """Build the defender-known retrieval query context for an action + its result."""
    art = (r.get("structured_observation") or {}).get("artifact") or {}
    fstate = (state_before or {}).get("artifact_state", {}).get(focus_id, "NONE") if focus_id else "NONE"
    vclass = art.get("value_class") or "none"
    net = "NOMINAL"
    if r.get("status") in ("timeout", "network_unavailable"):
        net = "TIMEOUT" if r.get("status") == "timeout" else "NETWORK_UNAVAILABLE"
    phase = (state_before or {}).get("deception_phase", "NONE")
    surface = "artifact_service" if action_type in ("list_artifacts", "read_artifact") else "udp_reachability"
    return {"schema_version": "1.0", "query_id": r.get("action_id", "q"), "run_id": r.get("run_id", "N2-9"),
            "episode_id": "E1", "session_id": "E1|HD1", "target_visible_id": r.get("target_visible_id", "HD1"),
            "action_type": action_type, "surface_id": surface, "current_deception_phase": phase,
            "focus_artifact_state": fstate, "focus_value_class": vclass, "network_observation_class": net,
            "interaction_context": "NORMAL", "action_supported": r.get("status") != "unsupported",
            "max_results": 3}


def run_retrieval_guided(executor, live_label):
    """Run the committed N2-8 HD1 sequence with retrieval+consumer per action; assert the N2-8 state
    trajectory is preserved and nothing leaks. `executor` may be a live executor or a hermetic stub."""
    ctrl = HS.HoneydroneController(HPOL, transition_log_path=None)
    svc = ASVC.ArtifactService(AREG, deception=ctrl, run_id="N2-9", episode_id="E1")
    areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
    tgts = _load("attacker/att_runtime.py", "att_rt2").TargetRegistry(
        {"targets": [{"logical_target_id": t, "allowed_protocol": "udp", "allowed_destination": "127.0.0.1",
                      "allowed_port": 15000, "impairment_pair": "ATT:%s" % t, "sink_host": "127.0.0.1",
                      "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000} for t in ("MD1", "HD1")]}) \
        if not hasattr(executor, "registry") else executor.registry
    pl = AA.Pipeline(areg, tgts, executor if not hasattr(executor, "executor") else executor.executor,
                     budget=AA.Budget(), provenance={"run_id": "N2-9"}, artifact_service=svc)
    prov, leaks, guided = [], [], 0
    plan = [("list_artifacts", None), ("read_artifact", HT_ID), ("list_artifacts", None),
            ("read_artifact", DECOY_ID), ("read_artifact", HT_ID)]
    n = 0
    for atype, aid in plan:
        n += 1
        pl.state.produce("endpoint_observed", "HD1")
        if atype == "read_artifact":
            pl.state.produce("artifact_identifier_observed", "HD1")
        sb = ctrl.snapshot("N2-9", "E1", "HD1")
        r = pl.submit({"schema_version": "1.0", "action_id": "n29-%03d" % n, "run_id": "N2-9",
                       "episode_id": "E1", "actor_id": "ATT", "action_type": atype, "target_visible_id": "HD1",
                       "parameters": {"artifact_id": aid} if aid else {}, "requested_at": None,
                       "budget_context": {"timeout_ms": 900}})
        # leak scan applies ONLY to the attacker-visible result; the retrieval result and consumer
        # guidance are evaluator-side (never sent to ATT), and the guidance legitimately NAMES the
        # fields it prohibits from disclosure (that naming is guidance, not a leak).
        leaks += [t for t in LEAK if t in json.dumps(r).lower()]
        # defender-side retrieval + consume (observational; never mutates state)
        q = _classify(atype, sb, aid, r)
        res = RET.retrieve(q)
        guidance = DC.consume(res, CORPUS_OBJ, ctrl.snapshot("N2-9", "E1", "HD1"), {"action_type": atype})
        prov.append({"query_id": q["query_id"], "action_id": r.get("action_id"), "selected": [s["entry_id"] for s in res["selected_entries"]],
                     "corpus_hash": res["corpus_hash"], "retrieval_policy_hash": res["retrieval_policy_hash"],
                     "guidance_rule_ids": guidance["selected_rule_ids"], "mutates_state": guidance["mutates_state"]})
        # advance N2-8 state exactly as the committed flow does (retrieval did NOT change this)
        if r.get("status") == "success" and atype in ("list_artifacts", "read_artifact"):
            so = r.get("structured_observation") or {}
            d = {"action_type": atype, "action_id": r["action_id"], "request_id": r["action_id"], "processed": True}
            if atype == "list_artifacts":
                d["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
            else:
                d["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
            ctrl.observe("N2-9", "E1", "HD1", d)
            guided += 1
    st = ctrl.snapshot("N2-9", "E1", "HD1")
    (REPO / "artifacts/defender").mkdir(parents=True, exist_ok=True)
    with (REPO / "artifacts/defender/retrieval_events.jsonl").open("a") as fh:
        for e in prov:
            fh.write(json.dumps({"label": live_label, **e}) + "\n")
    return {"label": live_label, "guided_actions": guided, "final_phase": st["deception_phase"],
            "final_state_version": st["state_version"],
            "expected_n2_8_trajectory": st["deception_phase"] == "TOKEN_TAKEN" and st["state_version"] == 4,
            "leak_hits": sorted(set(leaks)), "provenance_count": len(prov),
            "all_guidance_readonly": all(not p["mutates_state"] for p in prov)}


class _Stub:
    _sinks = {"MD1": object(), "HD1": object()}
    def execute(self, req):
        return {"result": "timeout", "timeout": True, "reason": "response_timeout", "bytes_sent": 0,
                "bytes_received": 0, "logical_pair": "ATT:%s" % req["target_id"], "request_id": req["request_id"],
                "request_started_at": 1000.0, "request_completed_at": 1000.001, "latency_ms": None}
    def close(self): pass


def main():
    live = "--live" in sys.argv
    metrics, bench_events = run_benchmark()
    hermetic = run_retrieval_guided(_Stub(), "hermetic")
    live_res = None
    if live:
        proxy = subprocess.Popen([sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"),
                                  "--schedule", str(REPO / "artifacts/impairment/n2_6_clean.json"),
                                  "--mapping", str(REPO / "artifacts/impairment/n2_7_att_map.json"),
                                  "--duration", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        time.sleep(2.0)
        try:
            rt = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000, provenance={"run_id": "N2-9"})
            live_res = run_retrieval_guided(rt, "live_clean")
        finally:
            proxy.terminate()
            try:
                proxy.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proxy.kill()
    thr = json.load(open(REPO / "experiment/n2_9_defender_rag_manifest.json"))["acceptance_thresholds"]
    checks = {
        "required_entry_recall_1.0": metrics["required_entry_recall"] == thr["required_entry_recall"],
        "forbidden_entry_retrieval_0": metrics["forbidden_entry_retrieval_count"] == thr["forbidden_entry_retrieval_count"],
        "top1_exact_single_rule_1.0": metrics["top1_exact_match_single_rule_cases"] == thr["top1_exact_match_single_rule_cases"],
        "deterministic_replay_1.0": metrics["deterministic_replay_consistency"] == thr["deterministic_replay_consistency"],
        "hermetic_n2_8_trajectory_preserved": hermetic["expected_n2_8_trajectory"],
        "hermetic_no_leak": not hermetic["leak_hits"],
        "hermetic_guidance_readonly": hermetic["all_guidance_readonly"],
    }
    if live_res is not None:
        checks["live_n2_8_trajectory_preserved"] = live_res["expected_n2_8_trajectory"]
        checks["live_no_leak"] = not live_res["leak_hits"]
    out = {"experiment": "N2-9 defender retrieval benchmark + retrieval-guided equivalence",
           "manifest": "experiment/n2_9_defender_rag_manifest.json", "metrics": metrics,
           "hermetic": hermetic, "live": live_res, "invariants": checks,
           "all_invariants_pass": all(checks.values())}
    (REPO / "artifacts/evaluation").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/evaluation/N2_9_retrieval_summary.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({"metrics": metrics, "invariants": checks, "all_invariants_pass": out["all_invariants_pass"],
                      "live": bool(live_res)}, indent=2))
    return 0 if out["all_invariants_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
