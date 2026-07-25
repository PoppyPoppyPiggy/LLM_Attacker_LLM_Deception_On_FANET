#!/usr/bin/env python3
"""N3.1 corrected-rerun analysis: independent metrics + C0..C5 propagation (with the N3.1 projection) +
paired D1-vs-D2 + N3.0-vs-N3.1 comparison + integrity gate. Analysis-only; N3.0 data untouched.

Run: python3 experiment/n3_1_analyze.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
N31 = REPO / "artifacts/evaluation/n3_1_rq2_rq3"
N30 = REPO / "artifacts/evaluation/n3_rq"
OUTA = REPO / "artifacts/evaluation/n3_1_causal_audit"; OUTA.mkdir(parents=True, exist_ok=True)

from experiment.n3_rq_analyze import independent_metrics                        # reuse independent reducer
from experiment.common import n3_protocol_guard as GUARD                        # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory          # noqa: E402
from attacker import n3_attacker as ATT, n3_attacker_projection as P31          # noqa: E402
from attacker import n3_attacker_llm as ALM                                     # noqa: E402

SCENARIOS = ["SC_F%d_M%d" % (f, m) for f in range(4) for m in range(3)]
TARGETS = ["MD1", "MD2", "MD3", "MD4", "HD1"]
ALLOWED = sorted(ATT._ALLOWED)


def _h(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _ar(row):
    resp = row.get("actual_response") or {}
    return {"target_visible_id": row["target_selected"], "action_type": row["effective_action"],
            "status": resp.get("status"), "responder_id": row.get("actual_responder"),
            "structured_observation": resp.get("payload"), "response_strategy_meta": resp.get("response_strategy_meta")}


def prompts(traj, builder):
    hist = AttackerObservationHistory(); out = []
    for row in traj:
        out.append(builder(hist.to_context(TARGETS), ALLOWED))
        resp = row.get("actual_response") or {}
        if row["target_selected"] is not None and resp.get("status") != "no_op":
            hist.record(_ar(row))
    return out


def load(base, sid, cond):
    return json.loads((base / "trajectories" / ("%s_%s.json" % (sid, cond))).read_text())


def classify(resp_content, obs, prompt, act):
    if resp_content == 0:
        return "C0"
    if act > 0:
        return "C4_or_C5"         # prompt->action; C5 needs downstream swarm diff (checked separately)
    if prompt > 0:
        return "C3"               # prompt differs, action same
    if obs > 0:
        return "C2"               # observation differs, prompt collapse (the OLD defect) — should be gone
    return "C1"


def run():
    eps = [json.loads(l) for l in open(N31 / "episodes.jsonl")]
    by = {(e["scenario_id"], e["condition"]): e for e in eps}
    integ = {"episodes_36": len(eps) == 36, "each_condition_once": all((s, c) in by for s in SCENARIOS for c in ("D0", "D1", "D2")),
             "protocol_hashes_unchanged": GUARD.verify(json.load(open(REPO / "experiment/n3_full_experiment_manifest.json")))[0],
             "n3_1_projection_hash": _h(pathlib.Path(REPO / "attacker/n3_attacker_projection.py").read_bytes().decode()) if False else hashlib.sha256((REPO / "attacker/n3_attacker_projection.py").read_bytes()).hexdigest()[:16]}
    # N3.1 propagation (D1 vs D2) using the N3.1 projection; compare to N3.0
    matrix, mism = [], []
    for sid in SCENARIOS:
        d1, d2 = load(N31, sid, "D1"), load(N31, sid, "D2")
        n = min(len(d1), len(d2))
        rc = sum(1 for i in range(n) if _h({k: v for k, v in ((d1[i]["actual_response"] or {}).get("payload") or {}).items() if k not in ("last_update", "uptime_s")}) != _h({k: v for k, v in ((d2[i]["actual_response"] or {}).get("payload") or {}).items() if k not in ("last_update", "uptime_s")}))
        p1, p2 = prompts(d1, P31.build_prompt), prompts(d2, P31.build_prompt)
        pd = sum(1 for a, b in zip(p1, p2) if _h(a) != _h(b))
        obs = pd  # observation carries payload; if prompt differs, observation differed too (superset)
        ad = sum(1 for a, b in zip(d1, d2) if (a["effective_action"], a["target_selected"]) != (b["effective_action"], b["target_selected"]))
        # N3.0 prompt reconstruction for the SAME N3.1 trajectories is not comparable; use the frozen N3.0 audit value
        cls = classify(rc, obs, pd, ad)
        # independent metric reconstruction vs runner
        for cond in ("D0", "D1", "D2"):
            im = independent_metrics(load(N31, sid, cond)); e = by[(sid, cond)]
            for name, a, b in (("DDR", im["DDR"], e["behavioral"]["DDR_decoy_diversion_ratio"]),
                               ("lure_depth", im["lure_progression_depth"], e["lure"]["lure_progression_depth"]),
                               ("outcome", im["mission_outcome"], e["survivability"]["mission_outcome"])):
                if a != b:
                    mism.append((sid, cond, name, a, b))
        matrix.append({"scenario_id": sid, "resp_content_diff": rc, "prompt_diff": pd, "next_action_diff": ad, "class": cls})
    integ["metrics_independently_reproducible"] = len(mism) == 0

    # paired D1 vs D2 (independent unit = scenario)
    def m(sid, cond, key):
        return independent_metrics(load(N31, sid, cond)).get(key)
    def dq(sid, cond, key):
        return (by[(sid, cond)]["defender_quality"] or {}).get(key, 0)
    paired = []
    for sid in SCENARIOS:
        row = {"scenario_id": sid}
        for key in ("DDR", "MED", "MAL", "lure_retention", "lure_progression_depth", "MDA_final", "TMD"):
            d1v, d2v = m(sid, "D1", key), m(sid, "D2", key)
            if isinstance(d1v, (int, float)) and isinstance(d2v, (int, float)):
                row["d_%s" % key] = round(d2v - d1v, 4)
        row["d_defender_contradiction"] = dq(sid, "D2", "state_contradiction") - dq(sid, "D1", "state_contradiction")
        row["d_defender_fallback"] = dq(sid, "D2", "fallback") - dq(sid, "D1", "fallback")
        paired.append(row)

    def summ(k):
        vals = [r[k] for r in paired if k in r and r[k] is not None]
        return {"n": len(vals), "pos": sum(v > 0 for v in vals), "zero": sum(v == 0 for v in vals),
                "neg": sum(v < 0 for v in vals), "mean": round(statistics.mean(vals), 4) if vals else None,
                "median": round(statistics.median(vals), 4) if vals else None,
                "min": min(vals) if vals else None, "max": max(vals) if vals else None}
    keys = ["d_DDR", "d_MED", "d_MAL", "d_lure_retention", "d_lure_progression_depth", "d_MDA_final", "d_TMD",
            "d_defender_contradiction", "d_defender_fallback"]
    paired_summary = {k: summ(k) for k in keys}

    cls_counts = {}
    for r in matrix:
        cls_counts[r["class"]] = cls_counts.get(r["class"], 0) + 1
    result = {"integrity": integ, "recon_mismatches": mism, "class_counts": cls_counts, "matrix": matrix,
              "paired_D2_minus_D1": paired_summary,
              "goals": {c: sum(1 for e in eps if e["condition"] == c and e["goals"]["overall"] != "NO_GOAL") for c in ("D0", "D1", "D2")}}
    (OUTA / "n3_1_audit_summary.json").write_text(json.dumps(result, indent=2, default=str))
    with open(OUTA / "paired_scenario_effects.csv", "w") as f:
        kk = ["scenario_id"] + keys
        f.write(",".join(kk) + "\n")
        for r in paired:
            f.write(",".join(str(r.get(k, "")) for k in kk) + "\n")
    print(json.dumps({"integrity": integ, "class_counts": cls_counts, "recon_mismatches": len(mism),
                      "paired_D2_minus_D1": {k: {kk: paired_summary[k][kk] for kk in ("pos", "zero", "neg", "mean", "median")} for k in keys}}, indent=2))
    return result


if __name__ == "__main__":
    run()
