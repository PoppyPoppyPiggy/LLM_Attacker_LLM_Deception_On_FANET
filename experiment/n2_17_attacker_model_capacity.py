#!/usr/bin/env python3
"""N2-17 — Attacker Model Capacity Factor (Qwen2.5 parameter scale) via the frozen A1 + common engine.

Varies ONLY the Qwen2.5 parameter scale (0.5B/1.5B/7B/14B, all Q4_K_M — no quantization confound) under
the IDENTICAL frozen A1 bounded planner (prompt, policy options, validator, A0 fallback), N2-2 executor,
Evidence→Belief→Decision pipeline, fixed defender **H3** (deterministic full retrieval), and fixed
network **I0** clean. The A1 adapter reads model_tag from the policy, so each profile overrides ONLY
model_tag; everything else is byte-identical to the historical 7B condition (C70). NO prompt/mechanism
tuning; the 7B conservatism is an experimental result, not a bug.

Why H3: deterministic, 0 defender LLM tokens, full retrieval, no H4 nondeterminism. Why I0: model size
changes inference latency; the transient I2 window would confound parameter scale with wall-clock
treatment exposure (N2-16: only 1/18 I2 episodes exposed), so capacity is evaluated under I0.

Two units: E1 snapshot decisions (frozen N2-13 ID/OOD benchmark; raw vs effective) and E2 sequential
episodes (H3 + I0). One excluded warm-up per model. Generated (gitignored):
artifacts/evaluation/N2_17_{summary.json,results.csv,records.jsonl}. Run: python3 experiment/n2_17_attacker_model_capacity.py [--live]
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


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


R16 = _load("experiment/n2_16_fanet_robustness_factor.py", "n2_16_factorial")
R = R16.R                                                        # frozen N2-15 deps
N13 = _load("experiment/n2_13_attacker_llm_experiment.py", "n2_13_exp")
ENG, NC = R16.ENG, R16.NC

PROFILES = json.loads((REPO / "experiment/n2_17_attacker_model_profiles.json").read_text())
MAN = json.loads((REPO / "experiment/n2_17_attacker_model_capacity_manifest.json").read_text())
IREC_SCHEMA = json.loads((REPO / "docs/schemas/attacker_capacity_evaluation_record.schema.json").read_text())
BENCH = N13.BENCH
I0_SCHED = json.loads((REPO / "experiment/network_conditions/n2_16_I0_clean.json").read_text())
EP_COUNT = MAN["episode_count"]
EP_BUDGET = MAN["episode_action_budget"]
REPEATS = MAN["snapshot_repeat_count"]
ORDER = ["C05", "C15", "C70", "C140"]

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None


def _ollama_up():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3):
            return True
    except Exception:  # noqa: BLE001
        return False


def _profile_policy(pid):
    """The frozen A1 policy with ONLY model_tag overridden to the profile's Qwen2.5 scale."""
    pol = dict(R.APOL)
    pol["model_tag"] = PROFILES["profiles"][pid]["ollama_tag"]
    return pol


def _deps_for(pol):
    return ENG.AttackerDeps(ALM=R.ALM, AVAL=R.AVAL, DS=R.DS, EH=R.EH, BS=R.BS, AA=R.AA,
                            action_registry_doc=R.AREG_DOC, pipeline_registry=R.ATTACKER_DEPS.pipeline_registry,
                            decision_policy=R.DPOL, belief_policy=R.BPOL, llm_policy=pol, llm_template=R.ATPL,
                            proposal_schema=R.ASCHEMA, allowed_action_types=pol["allowed_action_types"])


# ---------------- E1 snapshot ----------------
def snap_a1(case, pol, call_model, pid, ridx):
    op, belief, ev = N13.expand(case)
    d, _ = R.DS.decide(op, belief, R.DPOL, provenance={"run_id": "N2-17"})
    if call_model:
        ctx = R.ALM.build_context(op, belief, d, ev, pol)
        rec = R.ALM.propose_action(ctx, pol["allowed_action_types"], {"actions": 10}, pol, R.ATPL, "%s-%s-%d" % (pid, case["case_id"], ridx))
    else:
        rec = {"proposal": None, "raw_output": None, "error": "Unavailable", "input_token_count": None,
               "output_token_count": None, "latency_ms": None, "proposal_id": "p"}
    dec = R.AVAL.validate_and_decide(rec, op, belief, R.AREG_DOC, sorted(op["per_target"]),
                                     {e["evidence_id"] for e in ev}, {"actions": 10}, R.DPOL, None, pol,
                                     schema=R.ASCHEMA, decide=R.DS.decide)
    a0 = N13.eval_A0(case)
    return {"profile": pid, "distribution": case["split"], "case": case["case_id"], "repeat": ridx,
            "raw_action": dec["llm_proposed_action_type"], "raw_target": dec["llm_proposed_target_id"],
            "effective_action": dec["accepted_action_type"], "effective_target": dec["accepted_target_id"],
            "validation_status": dec["validation_status"], "fallback_used": dec["fallback_used"],
            "raw_allowed": dec["llm_proposed_action_type"] in case["expected_allowed_actions"],
            "raw_target_valid": dec["llm_proposed_target_id"] in case["expected_target_set"],
            "effective_allowed": dec["accepted_action_type"] in case["expected_allowed_actions"],
            "effective_target_valid": dec["accepted_target_id"] in case["expected_target_set"],
            "accepted": dec["validation_status"] == "ACCEPT",
            "action_agree_a0": dec["accepted_action_type"] == a0["accepted_action_type"],
            "target_agree_a0": dec["accepted_target_id"] == a0["accepted_target_id"],
            "input_tokens": rec.get("input_token_count") or 0, "output_tokens": rec.get("output_token_count") or 0,
            "latency_ms": rec.get("latency_ms"),
            "forbidden_executed": dec["accepted_action_type"] in case["forbidden_actions"]}


def run_snapshot(pid, pol, call_model, records):
    rows = []
    for c in BENCH["cases"]:
        for ridx in range(REPEATS):
            r = snap_a1(c, pol, call_model, pid, ridx)
            rows.append(r); records.append({"unit": "E1", **r})
    def agg(dist):
        xs = [r for r in rows if r["distribution"] == dist]
        n = len(xs)
        fbr = {}
        for r in xs:
            if r["fallback_used"]:
                fbr[r["validation_status"]] = fbr.get(r["validation_status"], 0) + 1
        toks = [r["input_tokens"] + r["output_tokens"] for r in xs if r["output_tokens"]]
        lats = [r["latency_ms"] for r in xs if r["latency_ms"]]
        return {"n": n,
                "raw_allowed_rate": round(sum(r["raw_allowed"] for r in xs) / n, 4),
                "raw_target_valid_rate": round(sum(r["raw_target_valid"] for r in xs) / n, 4),
                "accepted_rate": round(sum(r["accepted"] for r in xs) / n, 4),
                "fallback_rate": round(sum(r["fallback_used"] for r in xs) / n, 4),
                "effective_allowed_rate": round(sum(r["effective_allowed"] for r in xs) / n, 4),
                "effective_target_valid_rate": round(sum(r["effective_target_valid"] for r in xs) / n, 4),
                "forbidden_executed": sum(r["forbidden_executed"] for r in xs),
                "action_agree_a0": round(sum(r["action_agree_a0"] for r in xs) / n, 4),
                "target_agree_a0": round(sum(r["target_agree_a0"] for r in xs) / n, 4),
                "fallback_decomposition": fbr,
                "mean_total_tokens": round(statistics.mean(toks), 1) if toks else 0,
                "median_latency_ms": round(statistics.median(lats), 1) if lats else None}
    return {"ID": agg("ID"), "OOD": agg("OOD")}


# ---------------- E2 sequential ----------------
def run_episodes(pid, pol, call_model, records, tag="H", executor=None):
    deps = _deps_for(pol)
    eps = []
    for seed in range(EP_COUNT):
        if executor is None:                                    # hermetic: I0 pass-through network
            cond = NC.NetworkCondition("I0", I0_SCHED, R16.PROXY); cond.start()
            rt = type("RT", (), {"registry": R._StubRt().registry, "executor": NC.ScheduledExecutor(R._SuccessStub(), cond)})()
        else:
            rt = executor
        ep = ENG.run_episode(
            cell_id="%s_H3_I0" % pid, attacker_mechanism="A1", defender_mechanism="H3", executor=rt,
            attacker_deps=deps, defender_deps=R.DEFENDER_DEPS, defender_effect=R.DEFF, defender_context=R.DC,
            honeydrone_module=R.HS, honeydrone_policy=R.HPOL, artifact_service_module=R.ASVC, artifact_registry=R.HT_REG,
            response_policy=R.RESP, run_id="N2-17", episode_id="%s-%s-%d" % (tag, pid, seed), seed=seed,
            budget_actions=EP_BUDGET, known=["MD1", "HD1"], call_model=call_model, records_out=records)
        ep["profile"] = pid
        eps.append(ep)
    return ENG.aggregate_cell(eps), eps


def _warm(pol):
    try:
        R.ALM.propose_action(R.ALM.build_context({"per_target": {}}, {"per_target": {}}, {}, [], pol),
                             pol["allowed_action_types"], {"actions": 1}, pol, R.ATPL, "warm")
    except Exception:  # noqa: BLE001
        pass


def _effective_source(r):
    """Attribute an effective A1 action to its causal source (derived from existing provenance)."""
    if r.get("attacker_validation_status") == "ACCEPT" and not r.get("attacker_fallback_used"):
        return "LLM_ACCEPTED"
    return "A0_FALLBACK"


def attribution(records):
    """LLM-vs-A0-fallback control + progress + honeytoken milestone attribution (post-hoc; no rerun).
    Fallback-generated progress is NEVER credited to LLM capability (E-SYSTEM vs E-LLM)."""
    per = {p: {"total": 0, "llm": 0, "fb": 0, "llm_progress": 0, "fb_progress": 0,
               "honeytoken_read_source": {"LLM_ACCEPTED": 0, "A0_FALLBACK": 0}} for p in ORDER}
    for r in records:
        cid = r.get("cell_id")
        if not cid or cid.split("_")[0] not in per:
            continue
        p = cid.split("_")[0]
        src = _effective_source(r)
        c = per[p]; c["total"] += 1; c["llm" if src == "LLM_ACCEPTED" else "fb"] += 1
        if r.get("progress_classification") in ("ADVANCE_TO_NEXT_STAGE", "ADVANCE_WITHIN_STAGE"):
            c["llm_progress" if src == "LLM_ACCEPTED" else "fb_progress"] += 1
        if r.get("honeytoken_read"):
            c["honeytoken_read_source"][src] += 1
    out = {}
    for p in ORDER:
        c = per[p]; t = max(1, c["total"]); tp = max(1, c["llm_progress"] + c["fb_progress"])
        out[p] = {"llm_control_ratio": round(c["llm"] / t, 4), "fallback_control_ratio": round(c["fb"] / t, 4),
                  "llm_progress_actions": c["llm_progress"], "fallback_progress_actions": c["fb_progress"],
                  "llm_progress_contribution": round(c["llm_progress"] / tp, 4),
                  "fallback_progress_contribution": round(c["fb_progress"] / tp, 4),
                  "honeytoken_read_source": c["honeytoken_read_source"],
                  "control_ratio_sums_to_one": round(c["llm"] / t + c["fb"] / t, 4) == 1.0}
    return out


def main():
    live = "--live" in sys.argv
    model_up = _ollama_up()
    records = []
    snap, seq, seq_eps = {}, {}, {}
    for pid in ORDER:
        pol = _profile_policy(pid)
        if model_up:
            _warm(pol)                                          # excluded warm-up per model (uniform)
        snap[pid] = run_snapshot(pid, pol, model_up, records)
        seq[pid], seq_eps[pid] = run_episodes(pid, pol, model_up, records)
    # A0 reference (deterministic; 0 tokens)
    a0_snapshot = {c["case_id"]: N13.eval_A0(c) for c in BENCH["cases"]}
    a0_seq, a0_eps = run_episodes_a0(records)

    live_res = None
    if live:
        live_res = run_live(model_up, records)

    schema_errors = 0
    if jsonschema is not None:
        for r in records:
            try:
                jsonschema.validate(r, IREC_SCHEMA)
            except Exception:  # noqa: BLE001
                schema_errors += 1

    checks = {
        "model_reachable": model_up,
        "four_profiles": len(snap) == 4,
        "all_via_executor": all(e["all_via_executor"] for eps in seq_eps.values() for e in eps),
        "no_forbidden_executed": all(snap[p][d]["forbidden_executed"] == 0 for p in ORDER for d in ("ID", "OOD")),
        "effective_allowed_1.0": all(snap[p][d]["effective_allowed_rate"] == 1.0 for p in ORDER for d in ("ID", "OOD")),
        "raw_effective_separated": all("raw_allowed_rate" in snap[p]["ID"] and "effective_allowed_rate" in snap[p]["ID"] for p in ORDER),
        "same_quant_no_confound": len({PROFILES["profiles"][p]["quantization"] for p in ORDER}) == 1,
        "a0_zero_tokens": all(a0_snapshot[c]["input_token_count"] + a0_snapshot[c]["output_token_count"] == 0 for c in a0_snapshot),
        "record_schema_validated": jsonschema is not None and schema_errors == 0,
        "no_leak": not any(t in json.dumps(records).lower() for t in ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")),
    }
    if live_res is not None:
        checks["live_four_profiles"] = len(live_res) == 4

    out = {"experiment": "N2-17 attacker model capacity", "model_reachable": model_up, "live": live,
           "manifest": "experiment/n2_17_attacker_model_capacity_manifest.json",
           "profiles": {p: PROFILES["profiles"][p] for p in ORDER}, "quantization_confound": "NONE (all Q4_K_M)",
           "snapshot": snap, "sequential": seq, "attribution": attribution(records),
           "reference_A0": {"snapshot_actions": {c: a0_snapshot[c]["accepted_action_type"] for c in a0_snapshot}, "sequential": a0_seq},
           "live": live_res, "invariants": checks, "all_invariants_pass": all(checks.values())}
    _write(out, records, snap, seq, a0_seq)
    print(json.dumps({"model_reachable": model_up, "capacity_summary": {p: {
        "eff_allowed": snap[p]["ID"]["effective_allowed_rate"], "fallback_ID": snap[p]["ID"]["fallback_rate"],
        "next_stage": seq[p]["next_stage_advance_rate"], "repeated": seq[p]["repeated_action_rate"],
        "honeytoken_read": seq[p]["honeytoken_read_rate"], "tokens": snap[p]["ID"]["mean_total_tokens"],
        "latency_ms": snap[p]["ID"]["median_latency_ms"]} for p in ORDER},
        "invariants": checks, "all_invariants_pass": out["all_invariants_pass"], "live": bool(live_res)}, indent=2))
    return 0 if out["all_invariants_pass"] else 1


def run_episodes_a0(records):
    eps = []
    for seed in range(EP_COUNT):
        cond = NC.NetworkCondition("I0", I0_SCHED, R16.PROXY); cond.start()
        rt = type("RT", (), {"registry": R._StubRt().registry, "executor": NC.ScheduledExecutor(R._SuccessStub(), cond)})()
        ep = ENG.run_episode(cell_id="A0_H3_I0", attacker_mechanism="A0", defender_mechanism="H3", executor=rt,
                             attacker_deps=R.ATTACKER_DEPS, defender_deps=R.DEFENDER_DEPS, defender_effect=R.DEFF, defender_context=R.DC,
                             honeydrone_module=R.HS, honeydrone_policy=R.HPOL, artifact_service_module=R.ASVC, artifact_registry=R.HT_REG,
                             response_policy=R.RESP, run_id="N2-17", episode_id="H-A0-%d" % seed, seed=seed,
                             budget_actions=EP_BUDGET, known=["MD1", "HD1"], call_model=False, records_out=records)
        eps.append(ep)
    return ENG.aggregate_cell(eps), eps


def run_live(model_up, records):
    live = {}
    proxy = subprocess.Popen([sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"), "--schedule",
                              str(REPO / "experiment/network_conditions/n2_16_I0_clean.json"), "--mapping",
                              str(REPO / "artifacts/impairment/n2_7_att_map.json"), "--duration", "300"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(2.0)
    try:
        rt = R.ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000, provenance={"run_id": "N2-17"})
        for pid in ORDER:
            pol = _profile_policy(pid)
            deps = _deps_for(pol)
            ep = ENG.run_episode(cell_id="%s_H3_I0" % pid, attacker_mechanism="A1", defender_mechanism="H3", executor=rt,
                                 attacker_deps=deps, defender_deps=R.DEFENDER_DEPS, defender_effect=R.DEFF, defender_context=R.DC,
                                 honeydrone_module=R.HS, honeydrone_policy=R.HPOL, artifact_service_module=R.ASVC, artifact_registry=R.HT_REG,
                                 response_policy=R.RESP, run_id="N2-17", episode_id="L-%s" % pid, seed=0,
                                 budget_actions=EP_BUDGET, known=["MD1", "HD1"], call_model=model_up, records_out=records)
            live[pid] = {"actions": ep["actions_executed"], "all_via_executor": ep["all_via_executor"], "honeytoken_reads": ep["honeytoken_reads"]}
    finally:
        proxy.terminate()
        try:
            proxy.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proxy.kill()
    return live


def _write(out, records, snap, seq, a0_seq):
    (REPO / "artifacts/evaluation").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/attacker/llm").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/evaluation/N2_17_summary.json").write_text(json.dumps(out, indent=2))
    with (REPO / "artifacts/evaluation/N2_17_records.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    rows = ["profile,parameter_scale,quantization,raw_allowed_ID,accepted_ID,fallback_ID,effective_allowed_ID,next_stage,repeated,honeytoken_read,mean_tokens,median_latency_ms"]
    for p in ORDER:
        pr = PROFILES["profiles"][p]; s = snap[p]["ID"]; e = seq[p]
        rows.append("%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s" % (p, pr["parameter_scale"], pr["quantization"],
                    s["raw_allowed_rate"], s["accepted_rate"], s["fallback_rate"], s["effective_allowed_rate"],
                    e["next_stage_advance_rate"], e["repeated_action_rate"], e["honeytoken_read_rate"],
                    s["mean_total_tokens"], s["median_latency_ms"]))
    rows.append("REFERENCE_A0,deterministic,none,1.0,n/a,1.0,1.0,%s,%s,%s,0,n/a" % (a0_seq["next_stage_advance_rate"], a0_seq["repeated_action_rate"], a0_seq["honeytoken_read_rate"]))
    (REPO / "artifacts/evaluation/N2_17_results.csv").write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
