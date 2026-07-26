#!/usr/bin/env python3
"""R1A.1 — real Qwen2.5-0.5B structured choice-index feasibility gate (NOT an efficacy experiment).

Same 13 frozen cases (experiment/r1a_feasibility_cases.json) × {D-L, D-LR} × 3 repeats = 78 real 0.5B
decisions, using the structured choice-index contract (dvd/runtime/r1a1_structured_choice.py) + versioned
0.5B config (dvd/runtime/r1a1_defender_llm_config.json). The model outputs an integer index into the SAME
context-eligible rule list; deterministic code maps index->rule. NO fuzzy repair, NO fallback, NO retry.
Persists only input/structured-choice/validation (no hidden reasoning). Output (gitignored):
artifacts/evaluation/r1a1_structured_choice_gate/. Run: python3 experiment/r1a1_structured_choice_gate.py [repeats]
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/r1a1_structured_choice_gate"; OUT.mkdir(parents=True, exist_ok=True)

from dvd.runtime import r1a1_structured_choice as SC                 # noqa: E402
from dvd.runtime import r1a_rich_decision as RD                      # noqa: E402
from dvd.runtime import defender_retrieval as DR                     # noqa: E402

RESP = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
CFG = json.loads((REPO / "dvd/runtime/r1a1_defender_llm_config.json").read_text())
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
    q = dict(ctx); q.update(schema_version="1.0", query_id="q", run_id="r1a1", episode_id="e", session_id="s",
                            target_visible_id="HD1", max_results=3)
    out = []
    for s in RET.retrieve(q)["selected_entries"]:
        e = CORPUS.entries[s["entry_id"]]
        out.append({"entry_id": s["entry_id"], "knowledge_family": e["knowledge_family"],
                    "title": e.get("title", ""), "content": e.get("content", "")})
    return out


def _one(case, condition, rep):
    ctx = case["ctx"]
    eligible = RD.eligible_rules(ctx, RESP)
    retrieved, retrieval_invoked, retrieval_error = [], False, None
    if condition == "D-LR":
        retrieval_invoked = True
        try:
            retrieved = _retrieve(ctx)
        except Exception as e:  # noqa: BLE001
            retrieval_error = type(e).__name__
    rec = SC.propose_choice(ctx, eligible, retrieved, POLICY, TEMPLATE,
                            proposal_id="r1a1-%s-%s-%d" % (case["case_id"], condition, rep))
    att = SC.decide_index(condition=condition, record=rec, ctx=ctx, response_policy=RESP, retrieved=retrieved,
                          retrieval_invoked=retrieval_invoked, retrieval_error=retrieval_error)
    return {"case_id": case["case_id"], "condition": condition, "rep": rep,
            "eligible_rule_ids": att["eligible_rule_ids"], "choice_index": att["choice_index"],
            "selected_rule": att["selected_rule"], "validation_status": att["validation_status"],
            "treatment_valid": att["treatment_valid"], "fallback_used": att["fallback_used"],
            "retrieval_invoked": att["retrieval_invoked"], "retrieval_success": att["retrieval_success"],
            "failure_reason": att["failure_reason"], "latency_ms": rec.get("latency_ms"),
            "model_error": rec.get("error")}


def run(repeats=3):
    digest, quant = _model_digest()
    if digest is None:
        print("R1A.1-BLOCKED-INFRASTRUCTURE: model %s not resolvable at local Ollama." % POLICY["model_tag"])
        sys.exit(2)
    rows = [_one(c, cond, rep) for c in CASES for cond in ("D-L", "D-LR") for rep in range(repeats)]
    import collections
    n = len(rows)
    valid = sum(r["treatment_valid"] for r in rows)
    fb = sum(r["fallback_used"] for r in rows)
    dl_bad = sum(1 for r in rows if r["condition"] == "D-L" and r["retrieval_invoked"])
    dlr_bad = sum(1 for r in rows if r["condition"] == "D-LR" and not r["retrieval_success"])
    status_counts = dict(collections.Counter(r["validation_status"] for r in rows))
    by_cell = {}
    for r in rows:
        by_cell.setdefault((r["case_id"], r["condition"]), set()).add(r["selected_rule"])
    # DIAGNOSTIC ONLY (R1A.1 sec 18/19): whether the SAME eligible rule was chosen across repeats. This is a
    # choice-stability observation, NOT a pass criterion. Criterion 12 ("repeated invocation does not violate
    # the contract") = every repeat is contract-valid, which is captured by `valid == n` below.
    repeat_choice_identical = all(len(s) == 1 for s in by_cell.values())
    by_cond = {c: {"valid": sum(r["treatment_valid"] for r in rows if r["condition"] == c),
                   "n": sum(1 for r in rows if r["condition"] == c),
                   "rule_dist": dict(collections.Counter(r["selected_rule"] for r in rows if r["condition"] == c))}
               for c in ("D-L", "D-LR")}
    # PASS per R1A.1 sec 17: contract validity only (no rule-identity determinism requirement).
    passed = (valid == n and fb == 0 and dl_bad == 0 and dlr_bad == 0)
    summary = {"model_tag": POLICY["model_tag"], "model_digest": digest, "quantization": quant,
               "options": POLICY["options"], "decision_contract": "choice_index",
               "prompt_hash": PROMPT_HASH, "config_hash": CONFIG_HASH, "config_version": CFG["config_version"],
               "n_cases": len(CASES), "repeats": repeats, "n_invocations": n, "valid": valid, "invalid": n - valid,
               "fallbacks": fb, "d_l_unexpected_retrieval": dl_bad, "d_lr_retrieval_failures": dlr_bad,
               "status_counts": status_counts, "repeat_choice_identical_diagnostic": repeat_choice_identical,
               "by_condition": by_cond, "PASS": bool(passed)}
    (OUT / "r1a1_gate_records.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (OUT / "r1a1_gate_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print("\nVERDICT:", "R1A.1-PASS-STRUCTURED-0.5B" if summary["PASS"] else "R1A.1-BLOCKED")
    return summary


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
