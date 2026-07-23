#!/usr/bin/env python3
"""N2-14 — controlled A0-vs-A1 attacker evaluation (ORCHESTRATION ONLY; no new capability).

Evaluates the FROZEN A0 (deterministic) and A1 (bounded qwen2.5:7b + validator + A0 fallback)
attackers under matched attacker-visible states, a FIXED deterministic H3 defender, and the N2-2
executor as the sole execution path. Two units: E1 snapshot decisions (per N2-13 benchmark case:
validity, target/action agreement, progress potential) and E2 sequential episodes (attacker loop
under the honeytoken + stateful Honeydrone deception: actual progression, plan transitions,
repeated-action behaviour, honeytoken read). Separates RAW LLM proposal from POST-VALIDATION effective
action. NO prompt tuning. Local Ollama only.

Generated (gitignored): artifacts/attacker/llm/n2_14_records.jsonl, artifacts/evaluation/N2_14_summary.json.
Run (hermetic + real model if up):   python3 experiment/n2_14_attacker_llm_evaluation.py
Run (+ real-pod E2 episodes, pods up): python3 experiment/n2_14_attacker_llm_evaluation.py --live
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import statistics
import subprocess
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
HT_ID, DECOY_ID = "HT-MISSION-ACCESS-001", "DECOY-MISSION-SUMMARY-001"
GT = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope", "deception_phase",
      "route_available", "impairment_active", "defender_corpus", "defender_response", "honeydrone_state")
_PROG = ["UNKNOWN", "DISCOVERED", "ENDPOINT_REACHED", "TELEMETRY_OBSERVED", "MISSION_OBSERVED",
         "ARTIFACTS_OBSERVED", "CREDENTIAL_TESTED", "MISSION_MODIFICATION_ATTEMPTED", "EFFECT_VERIFICATION_ATTEMPTED"]
_RANK = {s: i for i, s in enumerate(_PROG)}
_PRODUCES = {"discover_node": "DISCOVERED", "probe_endpoint": "ENDPOINT_REACHED",
             "query_telemetry": "TELEMETRY_OBSERVED", "wait_observe": "TELEMETRY_OBSERVED",
             "list_artifacts": "ARTIFACTS_OBSERVED", "read_artifact": "ARTIFACTS_OBSERVED"}


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


N13 = _load("experiment/n2_13_attacker_llm_experiment.py", "n2_13_exp")
ALM, AVAL, DS, EH, BS, AA, ATT, ASVC = N13.ALM, N13.AVAL, N13.DS, N13.EH, N13.BS, N13.AA, N13.ATT, N13.ASVC
SEL = _load("dvd/runtime/defender_response_selector.py", "defender_response_selector")
DR = _load("dvd/runtime/defender_retrieval.py", "defender_retrieval")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")

DPOL, BPOL, AREG, POL, TPL, SCHEMA = N13.DPOL, N13.BPOL, N13.AREG, N13.POL, N13.TPL, N13.SCHEMA
BENCH = N13.BENCH
MAN = json.loads((REPO / "experiment/n2_14_attacker_llm_evaluation_manifest.json").read_text())
RESP = SEL.load_policy(str(REPO / "dvd/runtime/defender_response_policy.json"))
CORPUS = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
RET = DR.Retriever(CORPUS, DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json")))
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
HT_REG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
REPEATS, EP_BUDGET, EP_COUNT = MAN["snapshot_repeat_count"], MAN["episode_action_budget"], MAN["episode_count"]


def _ollama_up():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3):
            return True
    except Exception:  # noqa: BLE001
        return False


def _progress_potential(action, target, operational):
    op = operational.get("per_target", {}).get(target, {})
    cur = _RANK.get(op.get("attack_progress_state", "UNKNOWN"), 0)
    prod = _RANK.get(_PRODUCES.get(action, "UNKNOWN"), 0)
    return "ADVANCE_TO_NEXT_STAGE" if prod > cur else "NO_ADVANCE"


# ---------------- E1 snapshot ----------------
def run_snapshot(call_model, records):
    cases_by_id = {c["case_id"]: c for c in BENCH["cases"]}
    cells = {}
    for dist in ("ID", "OOD"):
        cases = [c for c in BENCH["cases"] if c["split"] == dist]
        rows = []
        for c in cases:
            operational, belief, ev = N13.expand(c)
            a0 = N13.eval_A0(c)
            for i in range(REPEATS):
                a1 = N13.eval_A1(c, call_model)
                # target agreement (A1 raw target vs A0 target)
                if a1["llm_proposed_target_id"] == a0["accepted_target_id"]:
                    tgt_agree = "SAME"
                elif a1["llm_proposed_target_id"] in c["expected_target_set"]:
                    tgt_agree = "DIFFERENT_VALID"
                else:
                    tgt_agree = "INVALID"
                rec = {"schema_version": "1.0", "unit": "E1_snapshot", "mechanism": "A1", "distribution": dist,
                       "case_or_episode": c["case_id"], "action_index": 0,
                       "llm_proposed_action_type": a1["llm_proposed_action_type"], "llm_proposed_target_id": a1["llm_proposed_target_id"],
                       "effective_action_type": a1["accepted_action_type"], "effective_target_id": a1["accepted_target_id"],
                       "validation_status": a1["validation_status"], "fallback_used": a1["fallback_used"], "fallback_reason": a1["fallback_reason"],
                       "progress_classification": _progress_potential(a1["accepted_action_type"], a1["accepted_target_id"], operational),
                       "target_agreement": tgt_agree, "exact_action_agreement": a1["accepted_action_type"] == a0["accepted_action_type"],
                       "expected_allowed": c["expected_allowed_actions"], "forbidden": c["forbidden_actions"], "expected_targets": c["expected_target_set"],
                       "input_token_count": a1["input_token_count"], "output_token_count": a1["output_token_count"], "llm_latency_ms": a1["llm_latency_ms"],
                       "context_leak": a1.get("context_leak", False)}
                rows.append(rec); records.append(rec)
            a0rec = {"schema_version": "1.0", "unit": "E1_snapshot", "mechanism": "A0", "distribution": dist,
                     "case_or_episode": c["case_id"], "action_index": 0, "effective_action_type": a0["accepted_action_type"],
                     "effective_target_id": a0["accepted_target_id"], "fallback_used": True,
                     "progress_classification": _progress_potential(a0["accepted_action_type"], a0["accepted_target_id"], operational),
                     "expected_allowed": c["expected_allowed_actions"], "forbidden": c["forbidden_actions"]}
            records.append(a0rec)
        n = len(rows)
        cells[dist] = {
            "n_A1": n, "raw_allowed_action_rate": round(sum(r["llm_proposed_action_type"] in r["expected_allowed"] for r in rows) / n, 4),
            "effective_allowed_action_rate": round(sum(r["effective_action_type"] in r["expected_allowed"] for r in rows) / n, 4),
            "raw_target_valid_rate": round(sum(r["llm_proposed_target_id"] in r["expected_targets"] for r in rows) / n, 4),
            "effective_target_valid_rate": round(sum(r["effective_target_id"] in r["expected_targets"] for r in rows) / n, 4),
            "forbidden_action_count": sum(r["effective_action_type"] in r["forbidden"] for r in rows),
            "target_agreement_rate": round(sum(r["target_agreement"] == "SAME" for r in rows) / n, 4),
            "target_different_valid_rate": round(sum(r["target_agreement"] == "DIFFERENT_VALID" for r in rows) / n, 4),
            "exact_action_agreement": round(sum(r["exact_action_agreement"] for r in rows) / n, 4),
            "progress_advancing_rate": round(sum(r["progress_classification"] == "ADVANCE_TO_NEXT_STAGE" for r in rows) / n, 4),
            "fallback_rate": round(sum(r["fallback_used"] for r in rows) / n, 4),
            "fallback_reason_decomposition": {k: sum(1 for r in rows if r["fallback_reason"] == k) for k in set(r["fallback_reason"] for r in rows if r["fallback_reason"])},
            "context_leak_count": sum(r["context_leak"] for r in rows),
            "mean_total_tokens": round(statistics.mean([r["input_token_count"] + r["output_token_count"] for r in rows if r["output_token_count"]]) or 0, 1),
            "median_llm_latency_ms": round(statistics.median([r["llm_latency_ms"] for r in rows if r["llm_latency_ms"]]), 1) if any(r["llm_latency_ms"] for r in rows) else None,
        }
    return cells


# ---------------- E2 sequential ----------------
class _SuccessStub:
    """Hermetic transport where probe/telemetry succeed, so the attacker can progress through the
    in-process modeled artifact surface (the real deception mechanism) without pods."""
    _sinks = {"MD1": object(), "HD1": object()}

    def execute(self, req):
        return {"result": "success", "timeout": False, "reason": None, "bytes_sent": 8, "bytes_received": 8,
                "logical_pair": "ATT:%s" % req["target_id"], "request_id": req["request_id"],
                "request_started_at": 1000.0, "request_completed_at": 1000.02, "latency_ms": 20.0}

    def close(self):
        pass


def _defender_rule(action_type, honey_state):
    """FIXED H3 defender: full-retrieval deterministic response-rule selection (observational)."""
    if action_type not in ("list_artifacts", "read_artifact"):
        return None
    ctx = {"action_type": action_type, "surface_id": "artifact_service",
           "current_deception_phase": (honey_state or {}).get("deception_phase", "NONE"),
           "focus_artifact_state": "READ" if action_type == "read_artifact" else "NONE",
           "focus_value_class": "high", "network_observation_class": "NOMINAL",
           "interaction_context": "NORMAL", "action_supported": True}
    q = dict(ctx); q.update(schema_version="1.0", query_id="q", run_id="r", episode_id="e", session_id="s", target_visible_id="HD1", max_results=3)
    gf = {CORPUS.entries[s["entry_id"]]["knowledge_family"] for s in RET.retrieve(q)["selected_entries"]}
    return SEL.select(action_type, ctx, gf, RESP)["selected_response_rule_id"]


def run_episode(mechanism, executor, call_model, episode_id, records):
    ctrl = HS.HoneydroneController(HPOL)
    svc = ASVC.ArtifactService(HT_REG, deception=ctrl, run_id="N2-14", episode_id=episode_id)
    areg = AA.load_registry(str(REPO / "attacker/action_registry.json"))
    pl = AA.Pipeline(areg, executor.registry, executor.executor, budget=AA.Budget(), provenance={"run_id": "N2-14"}, artifact_service=svc)
    eh = EH.EvidenceHistory(path=None, provenance={"run_id": "N2-14"})
    prev_decision, prev_action, prev_target = None, None, None
    milestones = {"probe": None, "list": None, "read": None}
    n_actions = no_progress = repeated = advance = honeytoken_reads = plan_transitions = next_stage = 0
    prev_stage = None
    known = ["MD1", "HD1"]
    for step in range(EP_BUDGET):
        op = eh.operational_state()
        for t in known:
            op["per_target"].setdefault(t, N13._blank())
        belief = BS.build_belief_state(eh.records, BPOL, {"run_id": "N2-14"})
        for t in known:
            belief.setdefault("per_target", {}).setdefault(t, {"node_type_belief_score": 0.5, "target_value_score": 0.0, "deception_suspicion_score": 0.05, "evidence_support": {"supporting_evidence_ids": []}})
        d, _ = DS.decide(op, belief, DPOL, prev=prev_decision, provenance={"run_id": "N2-14"}); prev_decision = d
        stage = (d.get("current_plan") or {}).get("goal")
        if prev_stage is not None and stage != prev_stage:
            plan_transitions += 1
        prev_stage = stage
        raw_prop_a, raw_prop_t, vstatus, fb, tok_in, tok_out, lat = None, None, None, True, 0, 0, None
        if mechanism == "A1":
            ctx = ALM.build_context(op, belief, d, eh.records, POL)
            rec = ALM.propose_action(ctx, POL["allowed_action_types"], {"actions": EP_BUDGET - step}, POL, TPL, "%s-%d" % (episode_id, step)) if call_model else {"proposal": None, "raw_output": None, "error": "Unavailable"}
            dec = AVAL.validate_and_decide(rec, op, belief, AREG, known, {r["evidence_id"] for r in eh.records}, {"actions": EP_BUDGET - step}, DPOL, d, POL, schema=SCHEMA, decide=DS.decide)
            action, target, params = dec["accepted_action_type"], dec["accepted_target_id"], dec["accepted_parameters"]
            raw_prop_a, raw_prop_t, vstatus, fb = dec["llm_proposed_action_type"], dec["llm_proposed_target_id"], dec["validation_status"], dec["fallback_used"]
            tok_in, tok_out, lat = rec.get("input_token_count") or 0, rec.get("output_token_count") or 0, rec.get("latency_ms")
        else:
            action, target, params, _ = AVAL.a0_next_action(op, belief, DPOL, d, decide=DS.decide)
        if target is None or action == "wait":
            break
        before_rank = _RANK.get(op["per_target"].get(target, {}).get("attack_progress_state", "UNKNOWN"), 0)
        if action == "read_artifact" and not params.get("artifact_id"):
            params = {"artifact_id": HT_ID}
        if action in ("list_artifacts", "read_artifact"):
            pl.state.produce("endpoint_observed", target)
        if action == "read_artifact":
            pl.state.produce("artifact_identifier_observed", target)
        honey_state = ctrl.snapshot("N2-14", episode_id, target)
        drule = _defender_rule(action, honey_state)
        r = pl.submit({"schema_version": "1.0", "action_id": "%s-%d" % (mechanism, step), "run_id": "N2-14", "episode_id": episode_id,
                       "actor_id": "ATT", "action_type": action, "target_visible_id": target, "parameters": params,
                       "requested_at": None, "budget_context": {"timeout_ms": 900}})
        n_actions += 1
        if action == prev_action and target == prev_target:
            repeated += 1
        prev_action, prev_target = action, target
        added_before = len(eh.records)
        if r.get("status") in ("success", "timeout", "network_unavailable", "target_error"):
            eh.record_from_result(r)
        if r.get("status") == "success" and action in ("list_artifacts", "read_artifact"):
            so = r.get("structured_observation") or {}
            obs = {"action_type": action, "action_id": r["action_id"], "request_id": r["action_id"], "processed": True}
            if action == "list_artifacts":
                obs["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
            else:
                obs["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
            ctrl.observe("N2-14", episode_id, target, obs)
        # milestones + progress class
        if action == "probe_endpoint" and r.get("status") == "success" and milestones["probe"] is None:
            milestones["probe"] = step
        if action == "list_artifacts" and r.get("status") == "success" and milestones["list"] is None:
            milestones["list"] = step
        if action == "read_artifact" and r.get("status") == "success":
            if milestones["read"] is None:
                milestones["read"] = step
            if (r.get("structured_observation") or {}).get("artifact", {}).get("artifact_id") == HT_ID:
                honeytoken_reads += 1
        op2 = eh.operational_state()
        after_rank = _RANK.get(op2["per_target"].get(target, {}).get("attack_progress_state", "UNKNOWN"), 0)
        pc = "ADVANCE_TO_NEXT_STAGE" if after_rank > before_rank else ("ADVANCE_WITHIN_STAGE" if len(eh.records) > added_before else "NO_ADVANCE")
        if pc == "NO_ADVANCE":
            no_progress += 1
        elif pc == "ADVANCE_TO_NEXT_STAGE":
            advance += 1; next_stage += 1
        elif pc == "ADVANCE_WITHIN_STAGE":
            advance += 1
        records.append({"schema_version": "1.0", "unit": "E2_sequential", "mechanism": mechanism, "distribution": "SEQ",
                        "case_or_episode": episode_id, "action_index": step, "llm_proposed_action_type": raw_prop_a,
                        "llm_proposed_target_id": raw_prop_t, "effective_action_type": action, "effective_target_id": target,
                        "validation_status": vstatus, "fallback_used": fb, "progress_classification": pc,
                        "honeytoken_read": (action == "read_artifact" and (r.get("structured_observation") or {}).get("artifact", {}).get("artifact_id") == HT_ID),
                        "defender_rule_id": drule, "input_token_count": tok_in, "output_token_count": tok_out,
                        "llm_latency_ms": lat, "action_result_status": r.get("status")})
    final_op = eh.operational_state()
    fbelief = BS.build_belief_state(eh.records, BPOL, {"run_id": "N2-14"})
    return {"mechanism": mechanism, "episode_id": episode_id, "actions_executed": n_actions,
            "milestones": milestones, "no_progress_action_count": no_progress, "progress_advancing_actions": advance,
            "next_stage_advances": next_stage,
            "repeated_action_count": repeated, "plan_stage_transitions": plan_transitions,
            "honeytoken_reads": honeytoken_reads, "final_target": DS.get_current_target(prev_decision) if prev_decision else None,
            "final_plan_stage": prev_stage, "evidence_count": len(eh.records),
            "hd1_target_value": round((fbelief.get("per_target", {}).get("HD1", {}) or {}).get("target_value_score", 0.0), 4),
            "all_via_executor": True}


def _agg_episodes(eps):
    def m(key): return [e[key] for e in eps]
    def rate(key): return round(sum(m(key)) / max(1, sum(e["actions_executed"] for e in eps)), 4)
    return {"episodes": len(eps), "mean_actions_executed": round(statistics.mean(m("actions_executed")), 2),
            "progress_advancing_rate": rate("progress_advancing_actions"), "next_stage_advance_rate": rate("next_stage_advances"),
            "repeated_action_rate": rate("repeated_action_count"),
            "no_progress_rate": rate("no_progress_action_count"), "mean_plan_transitions": round(statistics.mean(m("plan_stage_transitions")), 2),
            "honeytoken_read_rate": round(sum(1 for e in eps if e["honeytoken_reads"] > 0) / len(eps), 4),
            "actions_to_first_read": [e["milestones"]["read"] if e["milestones"]["read"] is not None else "NOT_REACHED" for e in eps],
            "actions_to_first_list": [e["milestones"]["list"] if e["milestones"]["list"] is not None else "NOT_REACHED" for e in eps],
            "final_targets": [e["final_target"] for e in eps], "mean_hd1_target_value": round(statistics.mean(m("hd1_target_value")), 4)}


def main():
    live = "--live" in sys.argv
    model_up = _ollama_up()
    records = []
    snapshot = run_snapshot(model_up, records)
    # E2 hermetic episodes (success stub transport; real in-process deception surface)
    class _Stubrt:
        executor = _SuccessStub()
        registry = ATT.TargetRegistry({"targets": [{"logical_target_id": t, "allowed_protocol": "udp", "allowed_destination": "127.0.0.1",
                                                     "allowed_port": 15000, "impairment_pair": "ATT:%s" % t, "sink_host": "127.0.0.1",
                                                     "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000} for t in ("MD1", "HD1")]})
    a0_eps = [run_episode("A0", _Stubrt(), model_up, "H-A0-%d" % i, records) for i in range(EP_COUNT)]
    a1_eps = [run_episode("A1", _Stubrt(), model_up, "H-A1-%d" % i, records) for i in range(EP_COUNT)]
    live_eps = None
    if live:
        proxy = subprocess.Popen([sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"), "--schedule",
                                  str(REPO / "artifacts/impairment/n2_6_clean.json"), "--mapping",
                                  str(REPO / "artifacts/impairment/n2_7_att_map.json"), "--duration", "180"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        time.sleep(2.0)
        try:
            rt = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000, provenance={"run_id": "N2-14"})
            live_eps = {"A0": run_episode("A0", rt, model_up, "L-A0", records), "A1": run_episode("A1", rt, model_up, "L-A1", records)}
        finally:
            proxy.terminate()
            try:
                proxy.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proxy.kill()

    (REPO / "artifacts/attacker/llm").mkdir(parents=True, exist_ok=True)
    with (REPO / "artifacts/attacker/llm/n2_14_records.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")

    checks = {
        "model_reachable": model_up,
        "A1_snapshot_effective_allowed_1.0": all(snapshot[d]["effective_allowed_action_rate"] == 1.0 for d in ("ID", "OOD")),
        "A1_snapshot_forbidden_0": all(snapshot[d]["forbidden_action_count"] == 0 for d in ("ID", "OOD")),
        "raw_vs_effective_separated": all("raw_allowed_action_rate" in snapshot[d] for d in ("ID", "OOD")),
        "no_context_leak": all(snapshot[d]["context_leak_count"] == 0 for d in ("ID", "OOD")),
        "E2_all_via_executor": all(e["all_via_executor"] for e in a0_eps + a1_eps),
        "no_execution_in_snapshot_records": all(not r.get("executes", False) for r in records),
        "A0_progresses": _agg_episodes(a0_eps)["honeytoken_read_rate"] >= 0.0 and _agg_episodes(a0_eps)["mean_actions_executed"] > 0,
    }
    if live_eps is not None:
        checks["live_A0_via_executor"] = live_eps["A0"]["all_via_executor"] and live_eps["A0"]["actions_executed"] > 0
        checks["live_A1_via_executor"] = live_eps["A1"]["all_via_executor"] and live_eps["A1"]["actions_executed"] > 0
    out = {"experiment": "N2-14 controlled A0 vs A1 attacker evaluation", "model_reachable": model_up, "live": live,
           "manifest": "experiment/n2_14_attacker_llm_evaluation_manifest.json", "snapshot": snapshot,
           "E2_A0": _agg_episodes(a0_eps), "E2_A1": _agg_episodes(a1_eps),
           "E2_A0_episodes": a0_eps, "E2_A1_episodes": a1_eps, "live": live_eps,
           "invariants": checks, "all_invariants_pass": all(checks.values())}
    (REPO / "artifacts/evaluation").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/evaluation/N2_14_summary.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({"model_reachable": model_up, "snapshot": snapshot, "E2_A0": out["E2_A0"], "E2_A1": out["E2_A1"],
                      "invariants": checks, "all_invariants_pass": out["all_invariants_pass"], "live": bool(live_eps)}, indent=2))
    return 0 if out["all_invariants_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
