#!/usr/bin/env python3
"""POST-N3 — D1/D2 causal-propagation audit (analysis-only; reconstructs from frozen artifacts).

Traces, per scenario and step, whether the D1/D2 defender difference propagates:
  response bytes -> AttackerObservationHistory -> reconstructed attacker PROMPT -> next action.
Reconstructs the observation history + exact prompt from the stored trajectories (no rerun, no experiment
change, no attacker-visible-behavior change). Classifies each scenario C0..C5 and writes forensic CSVs.

Run: python3 experiment/n3_rq_causal_audit.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
IN = REPO / "artifacts/evaluation/n3_rq/trajectories"
OUT = REPO / "artifacts/evaluation/n3_rq_causal_audit"; OUT.mkdir(parents=True, exist_ok=True)

from attacker.n3_observation_history import AttackerObservationHistory   # noqa: E402
from attacker import n3_attacker_llm as ALM, n3_attacker as ATT          # noqa: E402

TARGETS = ["MD1", "MD2", "MD3", "MD4", "HD1"]
ALLOWED = sorted(ATT._ALLOWED)
SCENARIOS = ["SC_F%d_M%d" % (f, m) for f in range(4) for m in range(3)]
_VOLATILE = {"last_update", "uptime_s"}   # runtime metadata; keep for byte-diff, strip for semantic-content diff


def _action_result(row):
    resp = row.get("actual_response") or {}
    return {"target_visible_id": row["target_selected"], "action_type": row["effective_action"],
            "status": resp.get("status"), "responder_id": row.get("actual_responder"),
            "structured_observation": resp.get("payload"), "response_strategy_meta": resp.get("response_strategy_meta"),
            "backend_state_version": None}


def _h(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def reconstruct(traj):
    """Rebuild per-step: (response_payload, observation record, attacker prompt, next action)."""
    hist = AttackerObservationHistory()
    steps = []
    for row in traj:
        prompt = ALM._prompt(hist.to_context(TARGETS), ALLOWED)      # prompt used for THIS step's decision
        resp = (row.get("actual_response") or {})
        payload = resp.get("payload")
        rec = None
        if row["target_selected"] is not None and resp.get("status") != "no_op":
            rec = hist.record(_action_result(row))
        steps.append({"action_index": row["action_index"], "target": row["target_selected"],
                      "action": row["effective_action"], "status": resp.get("status"),
                      "response_payload": payload, "observation_record": rec, "prompt": prompt,
                      "next_action": (row["effective_action"], row["target_selected"])})
    return steps


def _content(payload):
    if not isinstance(payload, dict):
        return payload
    return {k: v for k, v in payload.items() if k not in _VOLATILE}


def audit():
    matrix, byte_diffs, obs_diffs, prompt_diffs, act_diffs = [], [], [], [], []
    classes = {c: [] for c in ("C0", "C1", "C2", "C3", "C4", "C5")}
    for sid in SCENARIOS:
        d1 = reconstruct(json.loads((IN / (sid + "_D1.json")).read_text()))
        d2 = reconstruct(json.loads((IN / (sid + "_D2.json")).read_text()))
        n = min(len(d1), len(d2))
        resp_byte_diff = resp_content_diff = obs_diff = prompt_diff = act_diff = 0
        first = {"response": None, "observation": None, "prompt": None, "next_action": None}
        for i in range(n):
            a, b = d1[i], d2[i]
            # F: UDP response bytes
            if _h(a["response_payload"]) != _h(b["response_payload"]):
                resp_byte_diff += 1
                if first["response"] is None:
                    first["response"] = i
            if _h(_content(a["response_payload"])) != _h(_content(b["response_payload"])):
                resp_content_diff += 1
            # H: observation record
            if _h(a["observation_record"]) != _h(b["observation_record"]):
                obs_diff += 1
                if first["observation"] is None:
                    first["observation"] = i
            # I: exact attacker prompt
            if _h(a["prompt"]) != _h(b["prompt"]):
                prompt_diff += 1
                if first["prompt"] is None:
                    first["prompt"] = i
            # K: next action
            if a["next_action"] != b["next_action"]:
                act_diff += 1
                if first["next_action"] is None:
                    first["next_action"] = i
        # classify (per §11)
        if resp_byte_diff == 0 and resp_content_diff == 0:
            cls = "C0"                                   # attacker-visible response identical (only internal differ)
        elif act_diff > 0:
            cls = "C5"                                   # prompt->action propagation
        elif prompt_diff > 0:
            cls = "C4"                                   # prompt differs, action same -> genuine behavioral null
        elif obs_diff > 0:
            cls = "C3"                                   # observation differs, prompt identical -> decision-input collapse
        else:
            cls = "C1_or_C2"                             # response differs but observation identical
        classes.setdefault(cls, []).append(sid)
        matrix.append({"scenario_id": sid, "resp_byte_diff": resp_byte_diff, "resp_content_diff": resp_content_diff,
                       "observation_diff": obs_diff, "prompt_diff": prompt_diff, "next_action_diff": act_diff,
                       "first_response_div": first["response"], "first_observation_div": first["observation"],
                       "first_prompt_div": first["prompt"], "first_action_div": first["next_action"], "class": cls})
        byte_diffs.append({"scenario_id": sid, "hd_responses": sum(1 for s in d1 if s["target"] == "HD1"),
                           "byte_diffs": resp_byte_diff, "content_diffs": resp_content_diff})
        obs_diffs.append({"scenario_id": sid, "observation_diffs": obs_diff})
        prompt_diffs.append({"scenario_id": sid, "prompt_diffs": prompt_diff})
        act_diffs.append({"scenario_id": sid, "next_action_diffs": act_diff})

    def _csv(path, rows):
        keys = sorted({k for r in rows for k in r})
        with open(path, "w") as f:
            f.write(",".join(keys) + "\n")
            for r in rows:
                f.write(",".join(str(r.get(k, "")) for k in keys) + "\n")
    _csv(OUT / "scenario_propagation_matrix.csv", matrix)
    _csv(OUT / "response_byte_diffs.csv", byte_diffs)
    _csv(OUT / "observation_diffs.csv", obs_diffs)
    _csv(OUT / "attacker_prompt_diffs.csv", prompt_diffs)
    _csv(OUT / "next_action_diffs.csv", act_diffs)

    counts = {c: len(v) for c, v in classes.items() if v}
    summary = {"scenario_classes": {c: v for c, v in classes.items() if v}, "class_counts": counts,
               "matrix": matrix}
    (OUT / "audit_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({"class_counts": counts,
                      "per_scenario": {m["scenario_id"]: {"resp": m["resp_content_diff"], "obs": m["observation_diff"],
                                                          "prompt": m["prompt_diff"], "act": m["next_action_diff"], "cls": m["class"]}
                                       for m in matrix}}, indent=2))
    return summary


if __name__ == "__main__":
    audit()
