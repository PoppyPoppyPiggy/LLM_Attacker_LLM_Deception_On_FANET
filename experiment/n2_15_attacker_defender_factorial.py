#!/usr/bin/env python3
"""N2-15 — Controlled Attacker x Defender Factorial (A0/A1 x H2/H3/H4) via the common engine.

Runs the SIX cells through the ONE shared, mechanism-neutral episode engine (experiment/common/
factorial_episode.py): identical episode init / reset / network (I0 clean) / honeytoken placement /
registries / budget / Evidence->Belief->Decision pipeline; selection differs ONLY by attacker mechanism
{A0,A1} and defender mechanism {H2,H3,H4}. Attacker decisions come from the frozen attacker modules,
defender decisions from dvd/runtime/defender_effect (frozen selector/retriever/LLM/validator), and the
defender is ON the attacker-visible path via the deterministic response renderer. NO prompt/policy/
weight tuning; orchestration + aggregation + logging only. Local Ollama only.

Generated (gitignored): artifacts/evaluation/N2_15_summary.json, N2_15_results.csv,
N2_15_episode_results.jsonl, artifacts/attacker/llm/n2_15_records.jsonl, artifacts/defender/llm/n2_15_defender.jsonl.
Run (hermetic + real model if up): python3 experiment/n2_15_attacker_defender_factorial.py
Run (+ real-pod matrix, pods up):  python3 experiment/n2_15_attacker_defender_factorial.py --live
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import statistics
import subprocess
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
CELLS = [("A0", "H2"), ("A0", "H3"), ("A0", "H4"), ("A1", "H2"), ("A1", "H3"), ("A1", "H4")]
# core evaluator ground-truth VALUE tokens that must never appear in any record (evaluator field
# NAMES like deception_phase_after / defender_effective_rule_id are legitimate evaluator-side data).
LEAK = ("is_honeytoken", "_evaluator", "ground_truth_role", "target_scope")


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, REPO / rel); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m


def _hf(rel):
    return hashlib.sha256(json.dumps(json.loads((REPO / rel).read_text()), sort_keys=True).encode()).hexdigest()[:16]


# frozen decision modules
ALM = _load("attacker/attacker_llm.py", "attacker_llm")
AVAL = _load("attacker/attacker_llm_validator.py", "attacker_llm_validator")
DS = _load("attacker/decision_state.py", "decision_state")
EH = _load("attacker/evidence_history.py", "evidence_history")
BS = _load("attacker/belief_state.py", "belief_state")
AA = _load("attacker/att_action.py", "att_action")
ATT = _load("attacker/att_runtime.py", "att_runtime")
ASVC = _load("dvd/runtime/uav_artifact_service.py", "uav_artifact_service")
DR = _load("dvd/runtime/defender_retrieval.py", "defender_retrieval")
SEL = _load("dvd/runtime/defender_response_selector.py", "defender_response_selector")
DLLM = _load("dvd/runtime/defender_llm.py", "defender_llm")
DVAL = _load("dvd/runtime/defender_llm_validator.py", "defender_llm_validator")
HS = _load("dvd/runtime/honeydrone_state.py", "honeydrone_state")
DC = _load("dvd/runtime/defender_context.py", "defender_context")
DEFF = _load("dvd/runtime/defender_effect.py", "defender_effect")
ENG = _load("experiment/common/factorial_episode.py", "factorial_episode")

MAN = json.loads((REPO / "experiment/n2_15_attacker_defender_factorial_manifest.json").read_text())
COND = json.loads((REPO / "experiment/n2_15_factorial_conditions.json").read_text())
EP_COUNT = MAN["episode_count"]
EP_BUDGET = MAN["episode_action_budget"]
SEEDS = MAN["seed_list"]

# policies / registries / schemas (loaded once; shared identically by all cells)
DPOL = DS.load_policy(str(REPO / "attacker/decision_policy.json"))
BPOL = BS.load_policy(str(REPO / "attacker/belief_policy.json"))
AREG_DOC = json.loads((REPO / "attacker/action_registry.json").read_text())
APOL = ALM.load_policy(str(REPO / "attacker/attacker_llm_policy.json"))
ATPL = ALM.load_template(str(REPO / "attacker/attacker_llm_prompt_template.json"))
ASCHEMA = json.loads((REPO / "docs/schemas/attacker_llm_proposal.schema.json").read_text())
HPOL = HS.load_policy(str(REPO / "dvd/runtime/honeydrone_deception_policy.json"))
HT_REG = json.loads((REPO / "dvd/runtime/uav_artifact_registry.json").read_text())
RESP = SEL.load_policy(str(REPO / "dvd/runtime/defender_response_policy.json"))
CORPUS = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
RET = DR.Retriever(CORPUS, DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json")))
DLPOL = DLLM.load_policy(str(REPO / "dvd/runtime/defender_llm_policy.json"))
DTPL = DLLM.load_template(str(REPO / "dvd/runtime/defender_llm_prompt_template.json"))
DSCHEMA = json.loads((REPO / "docs/schemas/defender_llm_proposal.schema.json").read_text())
IREC_SCHEMA = json.loads((REPO / "docs/schemas/factorial_interaction_record.schema.json").read_text())

try:
    import jsonschema
except Exception:  # noqa: BLE001
    jsonschema = None

ATTACKER_DEPS = ENG.AttackerDeps(
    ALM=ALM, AVAL=AVAL, DS=DS, EH=EH, BS=BS, AA=AA,
    action_registry_doc=AREG_DOC, pipeline_registry=AA.load_registry(str(REPO / "attacker/action_registry.json")),
    decision_policy=DPOL, belief_policy=BPOL, llm_policy=APOL, llm_template=ATPL,
    proposal_schema=ASCHEMA, allowed_action_types=APOL["allowed_action_types"])

DEFENDER_DEPS = DEFF.DefenderDeps(
    retriever=RET, corpus=CORPUS, response_policy=RESP, selector_module=SEL, context_module=DC,
    llm_module=DLLM, validator_module=DVAL, llm_policy=DLPOL, llm_template=DTPL, proposal_schema=DSCHEMA)


def _ollama_up():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3):
            return True
    except Exception:  # noqa: BLE001
        return False


class _SuccessStub:
    """Hermetic transport: probe/telemetry succeed so the attacker reaches the in-process modeled
    deception surface (the real defender mechanism) without pods."""
    _sinks = {"MD1": object(), "HD1": object()}

    def execute(self, req):
        return {"result": "success", "timeout": False, "reason": None, "bytes_sent": 8, "bytes_received": 8,
                "logical_pair": "ATT:%s" % req["target_id"], "request_id": req["request_id"],
                "request_started_at": 1000.0, "request_completed_at": 1000.02, "latency_ms": 20.0}

    def close(self):
        pass


class _StubRt:
    executor = _SuccessStub()
    registry = ATT.TargetRegistry({"targets": [{"logical_target_id": t, "allowed_protocol": "udp",
                                                 "allowed_destination": "127.0.0.1", "allowed_port": 15000,
                                                 "impairment_pair": "ATT:%s" % t, "sink_host": "127.0.0.1",
                                                 "sink_port": 16000, "timeout_min_ms": 100, "timeout_max_ms": 5000}
                                                for t in ("MD1", "HD1")]})


def run_cell(attacker_m, defender_m, executor, call_model, records, tag):
    cell_id = "%s_%s" % (attacker_m, defender_m)
    eps = []
    for i, seed in enumerate(SEEDS[:EP_COUNT]):
        ep = ENG.run_episode(
            cell_id=cell_id, attacker_mechanism=attacker_m, defender_mechanism=defender_m, executor=executor,
            attacker_deps=ATTACKER_DEPS, defender_deps=DEFENDER_DEPS, defender_effect=DEFF, defender_context=DC,
            honeydrone_module=HS, honeydrone_policy=HPOL, artifact_service_module=ASVC, artifact_registry=HT_REG,
            response_policy=RESP, run_id="N2-15", episode_id="%s-%s-%d" % (tag, cell_id, seed), seed=seed,
            budget_actions=EP_BUDGET, known=["MD1", "HD1"], call_model=call_model, records_out=records)
        eps.append(ep)
    return cell_id, ENG.aggregate_cell(eps), eps


def _factor_effects(cell_agg):
    """Descriptive within-factor comparisons (no significance testing on tiny samples)."""
    def hv(cid, k): return cell_agg[cid][k]
    eff = {}
    for d in ("H2", "H3", "H4"):
        eff["A0_vs_A1_within_%s" % d] = {
            "honeytoken_read_rate": {"A0": hv("A0_%s" % d, "honeytoken_read_rate"), "A1": hv("A1_%s" % d, "honeytoken_read_rate")},
            "next_stage_advance_rate": {"A0": hv("A0_%s" % d, "next_stage_advance_rate"), "A1": hv("A1_%s" % d, "next_stage_advance_rate")},
            "repeated_action_rate": {"A0": hv("A0_%s" % d, "repeated_action_rate"), "A1": hv("A1_%s" % d, "repeated_action_rate")}}
    for a in ("A0", "A1"):
        eff["defender_within_%s" % a] = {d: {"honeytoken_read_rate": hv("%s_%s" % (a, d), "honeytoken_read_rate"),
                                             "mean_hd1_target_value": hv("%s_%s" % (a, d), "mean_hd1_target_value")}
                                         for d in ("H2", "H3", "H4")}
    return eff


def main():
    live = "--live" in sys.argv
    model_up = _ollama_up()
    records = []
    cell_agg, cell_eps, classifications = {}, {}, {}
    for a, d in CELLS:
        cid, agg, eps = run_cell(a, d, _StubRt(), model_up, records, tag="H")
        cell_agg[cid] = agg
        cell_eps[cid] = eps
        classifications[cid] = [ENG.classify_episode(e) for e in eps]

    live_cells = None
    if live:
        proxy = subprocess.Popen([sys.executable, str(REPO / "dvd/runtime/impairment_proxy.py"), "--schedule",
                                  str(REPO / "artifacts/impairment/n2_6_clean.json"), "--mapping",
                                  str(REPO / "artifacts/impairment/n2_7_att_map.json"), "--duration", "600"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        time.sleep(2.0)
        live_cells = {}
        try:
            rt = ATT.build_runtime(str(REPO / "attacker/att_targets.json"), None, 10000, provenance={"run_id": "N2-15"})
            for a, d in CELLS:
                cid, agg, eps = run_cell(a, d, rt, model_up, records, tag="L")
                live_cells[cid] = agg
        finally:
            proxy.terminate()
            try:
                proxy.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proxy.kill()

    # emit-time schema validation of every interaction record (fail-closed if jsonschema absent)
    schema_ok = jsonschema is not None
    schema_errors = 0
    if schema_ok:
        for r in records:
            try:
                jsonschema.validate(r, IREC_SCHEMA)
            except Exception:  # noqa: BLE001
                schema_errors += 1

    (REPO / "artifacts/attacker/llm").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/defender/llm").mkdir(parents=True, exist_ok=True)
    (REPO / "artifacts/evaluation").mkdir(parents=True, exist_ok=True)
    with (REPO / "artifacts/evaluation/N2_15_episode_results.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    with (REPO / "artifacts/attacker/llm/n2_15_records.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps({k: r[k] for k in r if k.startswith("attacker") or k in ("cell_id", "action_id", "llm_proposed_action_type", "effective_action_type")}) + "\n")
    with (REPO / "artifacts/defender/llm/n2_15_defender.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps({k: r[k] for k in r if k.startswith("defender") or k.startswith("response_") or k in ("cell_id", "action_id")}) + "\n")

    # integrity gates
    art_reads = [r for r in records if r["effective_action_type"] == "read_artifact"]
    no_leak = not any(t in json.dumps(records).lower() for t in LEAK)
    checks = {
        "model_reachable": model_up,
        "six_cells": len(cell_agg) == 6,
        "all_via_executor": all(r["all_via_executor"] for r in records),
        "n2_2_bypass_0": all(r["all_via_executor"] for r in records),
        "defender_pathway_attacker_visible": all(r["response_render_class"] is not None for r in art_reads) if art_reads else True,
        "response_content_preserved": all(r["response_content_preserved"] for r in art_reads if r["action_result_status"] == "success"),
        "raw_effective_separated_attacker": all(("llm_proposed_action_type" in r and "effective_action_type" in r) for r in records),
        "raw_effective_separated_defender": all(("defender_raw_proposed_rule_id" in r and "defender_effective_rule_id" in r) for r in records),
        "cell_id_present": all(r["cell_id"] in {"%s_%s" % (a, d) for a, d in CELLS} for r in records),
        "record_schema_validated": schema_ok and schema_errors == 0,
        "no_leak": no_leak,
        "A0_progresses": any(cell_agg["A0_%s" % d]["honeytoken_read_rate"] > 0 for d in ("H2", "H3", "H4")),
    }
    if live_cells is not None:
        checks["live_six_cells"] = len(live_cells) == 6

    out = {"experiment": "N2-15 controlled attacker x defender factorial", "model_reachable": model_up, "live": live,
           "manifest": "experiment/n2_15_attacker_defender_factorial_manifest.json",
           "episode_count": EP_COUNT, "episode_action_budget": EP_BUDGET, "seed_list": SEEDS[:EP_COUNT],
           "cells": cell_agg, "cell_classifications": classifications, "factor_effects": _factor_effects(cell_agg),
           "live_cells": live_cells, "record_schema_errors": schema_errors,
           "invariants": checks, "all_invariants_pass": all(checks.values())}
    (REPO / "artifacts/evaluation/N2_15_summary.json").write_text(json.dumps(out, indent=2))
    _write_csv(cell_agg, REPO / "artifacts/evaluation/N2_15_results.csv")
    print(json.dumps({"model_reachable": model_up, "cells": cell_agg, "factor_effects": out["factor_effects"],
                      "invariants": checks, "all_invariants_pass": out["all_invariants_pass"], "live": bool(live_cells)}, indent=2))
    return 0 if out["all_invariants_pass"] else 1


def _write_csv(cell_agg, path):
    rows = ["cell_id,episodes,mean_actions,next_stage_advance_rate,repeated_action_rate,honeytoken_read_rate,mean_hd1_target_value,mean_plan_transitions,mean_target_switches"]
    for cid, m in cell_agg.items():
        rows.append("%s,%d,%s,%s,%s,%s,%s,%s,%s" % (cid, m["episodes"], m["mean_actions_executed"],
                    m["next_stage_advance_rate"], m["repeated_action_rate"], m["honeytoken_read_rate"],
                    m["mean_hd1_target_value"], m["mean_plan_transitions"], m["mean_target_switches"]))
    pathlib.Path(path).write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
