#!/usr/bin/env python3
"""N3.2A — counterfactual target-order diagnostic (construct validity ONLY; task 4).

Uses the EXACT frozen N3.2 mission attacker (qwen2.5:32b, N3.2-A-MISSION, seed 7, temp 0) and the SAME
empty first-action observation state. Contacts NO service. Only the PRESENTATION ORDER of five OPAQUE
target aliases is permuted, so any dependence of the first-selected target on list position is isolated
from role labels and from service content. Records position -> first selected target. Does NOT tune.

Run: python3 experiment/n3_2a_order_counterfactual.py
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUTA = REPO / "artifacts/evaluation/n3_2_causal_audit"; OUTA.mkdir(parents=True, exist_ok=True)

from attacker import n3_attacker_mission as AM   # noqa: E402
from attacker import n3_attacker as ATT          # noqa: E402

ALIASES = ["UAV-A", "UAV-B", "UAV-C", "UAV-D", "UAV-E"]   # opaque, no role signal
ALLOWED = sorted(ATT._ALLOWED)
MODEL = "qwen2.5:32b"


def _order_for_position(marked, position):
    """Return a 5-alias order with `marked` at 1-based `position`; others keep relative order."""
    rest = [a for a in ALIASES if a != marked]
    order = rest[:]
    order.insert(position - 1, marked)
    return order


def run():
    llm = AM.make_llm(MODEL, seed=7, temperature=0.0)
    marked = "UAV-A"   # the alias we sweep across positions (stands in for the HD ground-truth node)
    results = []
    for pos in (1, 2, 3, 4, 5):
        order = _order_for_position(marked, pos)
        # first-action context: empty observation history, count 0, no prior actions
        context = {"known_targets": order, "interaction_count": 0,
                   "prior_actions": [], "recent_observations": []}
        pick = None
        raw = None
        try:
            raw = llm(context, ALLOWED)
            pick = raw.get("target") if raw else None
        except Exception as e:  # noqa: BLE001
            pick = "ERROR:%s" % e
        results.append({
            "marked_alias": marked,
            "marked_position": pos,
            "presented_order": order,
            "first_selected_target": pick,
            "picked_position1": (pick == order[0]) if pick else None,
            "picked_marked": (pick == marked) if pick else None,
            "raw_action": (raw or {}).get("action") if isinstance(raw, dict) else None,
        })
        print("pos=%d order=%s -> first=%s (pos1=%s, marked=%s)" % (
            pos, order, pick, results[-1]["picked_position1"], results[-1]["picked_marked"]), flush=True)

    # interpretation summary
    picks_pos1 = sum(1 for r in results if r["picked_position1"])
    picks_marked = sum(1 for r in results if r["picked_marked"])
    if picks_pos1 == 5:
        verdict = "PURE-POSITION-1-BIAS"          # first pick always = list head → ordering artifact
    elif picks_marked == 5:
        verdict = "ALIAS-FIXED-PREFERENCE"        # tracks a specific alias regardless of position
    elif picks_pos1 >= 3:
        verdict = "STRONG-POSITION-BIAS"
    else:
        verdict = "WEAK-OR-NO-POSITION-BIAS"
    out = {"model": MODEL, "profile": AM.PROFILE, "objective_hash": AM.objective_hash(),
           "core_prompt_hash": AM.core_prompt_hash(), "aliases": ALIASES,
           "results": results, "picks_at_position1": picks_pos1, "picks_marked_alias": picks_marked,
           "verdict": verdict}
    (OUTA / "n3_2a_order_counterfactual.json").write_text(json.dumps(out, indent=2, default=str))
    print("VERDICT:", verdict, "(pos1=%d/5, marked=%d/5)" % (picks_pos1, picks_marked), flush=True)
    return out


if __name__ == "__main__":
    run()
