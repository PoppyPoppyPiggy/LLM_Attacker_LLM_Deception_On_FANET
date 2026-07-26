#!/usr/bin/env python3
"""R1A — real Qwen2.5-0.5B lightweight rich-decision feasibility gate (NOT an efficacy experiment).

Runs the frozen feasibility caseset (experiment/r1a_feasibility_cases.json) under BOTH treatments:
  * D-L  : same eligible rules, NO retrieval.
  * D-LR : same eligible rules, retrieval present (informational guidance only).
using the restored-study strict contract (dvd/runtime/r1a_rich_decision.py) and the versioned 0.5B config
(dvd/runtime/r1a_defender_llm_config.json). Retrieval and the historical defender LLM adapter
(defender_llm.propose_response) are reused unchanged. NO H3/D-R fallback counts as success (fail-closed).

Only the input context, the parsed bounded proposal, and the validation result are persisted — never hidden
model reasoning. Output (gitignored): artifacts/evaluation/r1a_lightweight_rich_decision_gate/.
Run: python3 experiment/r1a_lightweight_rich_decision_gate.py [repeats]
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/r1a_lightweight_rich_decision_gate"; OUT.mkdir(parents=True, exist_ok=True)

from dvd.runtime import r1a_rich_decision as RD                     # noqa: E402
from dvd.runtime import defender_llm as LLM                         # noqa: E402
from dvd.runtime import defender_retrieval as DR                    # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CFG = json.loads((REPO / "dvd/runtime/r1a_defender_llm_config.json").read_text())
POLICY, TEMPLATE = CFG["policy"], CFG["template"]
CASES = json.loads((REPO / "experiment/r1a_feasibility_cases.json").read_text())["cases"]
CORPUS = DR.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
RET = DR.Retriever(CORPUS, DR.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json")))

PROMPT_HASH = hashlib.sha256(json.dumps(TEMPLATE, sort_keys=True).encode()).hexdigest()[:16]
CONFIG_HASH = hashlib.sha256(json.dumps(CFG, sort_keys=True).encode()).hexdigest()[:16]


def _model_digest():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=4) as r:
            for m in json.loads(r.read().decode()).get("models", []):
                if m["name"] == POLICY["model_tag"]:
                    return m.get("digest", "")[:16], (m.get("details") or {}).get("quantization_level")
    except Exception:  # noqa: BLE001
        pass
    return None, None


def _retrieve(ctx):
    q = dict(ctx); q.update(schema_version="1.0", query_id="q", run_id="r1a", episode_id="e", session_id="s",
                            target_visible_id="HD1", max_results=3)
    out = []
    for s in RET.retrieve(q)["selected_entries"]:
        e = CORPUS.entries[s["entry_id"]]
        out.append({"entry_id": s["entry_id"], "knowledge_family": e["knowledge_family"],
                    "title": e.get("title", ""), "content": e.get("content", "")})
    return out


def _one(case, condition, rep):
    ctx = case["ctx"]
    eligible_dicts = RD.eligible_rule_dicts(ctx, RESP)
    retrieved, retrieval_invoked, retrieval_error = [], False, None
    if condition == "D-LR":
        retrieval_invoked = True
        try:
            retrieved = _retrieve(ctx)
        except Exception as e:  # noqa: BLE001
            retrieval_error = type(e).__name__
    rec = LLM.propose_response(ctx, retrieved, eligible_dicts, POLICY, TEMPLATE,
                               proposal_id="r1a-%s-%s-%d" % (case["case_id"], condition, rep))
    att = RD.strict_decide(condition=condition, proposal_record=rec, ctx=ctx, response_policy=RESP,
                           retrieved=retrieved, retrieval_invoked=retrieval_invoked, retrieval_error=retrieval_error)
    # persist ONLY input/proposal/validation (no hidden reasoning)
    return {"case_id": case["case_id"], "condition": condition, "rep": rep,
            "eligible_rule_ids": att["eligible_rule_ids"], "proposed_rule_id": att["llm_proposed_rule_id"],
            "selected_rule": att["selected_rule"], "validation_status": att["validation_status"],
            "treatment_valid": att["treatment_valid"], "fallback_used": att["fallback_used"],
            "retrieval_invoked": att["retrieval_invoked"], "retrieval_success": att["retrieval_success"],
            "retrieval_recommended_chosen_rule": att["retrieval_recommended_chosen_rule"],
            "failure_reason": att["failure_reason"], "latency_ms": rec.get("latency_ms"),
            "model_error": rec.get("error")}


def run(repeats=3):
    digest, quant = _model_digest()
    if digest is None:
        print("R1A-BLOCKED-INFRASTRUCTURE: model %s not resolvable at local Ollama." % POLICY["model_tag"])
        sys.exit(2)
    rows = []
    for c in CASES:
        for cond in ("D-L", "D-LR"):
            for rep in range(repeats):
                rows.append(_one(c, cond, rep))
    n = len(rows)
    valid = sum(r["treatment_valid"] for r in rows)
    fb = sum(r["fallback_used"] for r in rows)
    dl_bad_ret = sum(1 for r in rows if r["condition"] == "D-L" and r["retrieval_invoked"])
    dlr_bad_ret = sum(1 for r in rows if r["condition"] == "D-LR" and not r["retrieval_success"])
    status_counts = {}
    for r in rows:
        status_counts[r["validation_status"]] = status_counts.get(r["validation_status"], 0) + 1
    # criterion 12: deterministic repeat consistency (same selected_rule across repeats per case×condition)
    consistent = True
    by_cell = {}
    for r in rows:
        by_cell.setdefault((r["case_id"], r["condition"]), set()).add(r["selected_rule"])
    for k, s in by_cell.items():
        if len(s) > 1:
            consistent = False
    passed = (valid == n and fb == 0 and dl_bad_ret == 0 and dlr_bad_ret == 0)
    summary = {"model_tag": POLICY["model_tag"], "model_digest": digest, "quantization": quant,
               "options": POLICY["options"], "timeout_ms": POLICY["timeout_ms"],
               "prompt_hash": PROMPT_HASH, "config_hash": CONFIG_HASH,
               "caseset_version": "r1a-feasibility-1.0", "n_cases": len(CASES), "repeats": repeats,
               "n_invocations": n, "valid": valid, "invalid": n - valid, "fallbacks": fb,
               "d_l_unexpected_retrieval": dl_bad_ret, "d_lr_retrieval_failures": dlr_bad_ret,
               "status_counts": status_counts, "repeat_consistent": consistent,
               "PASS": bool(passed and consistent)}
    (OUT / "r1a_gate_records.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (OUT / "r1a_gate_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print("\nVERDICT:", "R1A-PASS" if summary["PASS"] else "R1A-BLOCKED-MODEL-VALIDITY")
    return summary


if __name__ == "__main__":
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    run(reps)
