#!/usr/bin/env python3
"""N3.3 — POST-HOC TB-1 correction (ADR 0029): reconstruct FANET-aware mission_outcome from the PRESERVED
raw trajectories. No LLM, no engine re-run, no mutation of raw evidence. Only the TB-1-dependent field
(final mission_outcome) is regenerated; MissionDroneState / MD goal events / per-step MDA·MR·TMD·TMF are
copied through unchanged (they were already FANET-aware / state-based).

Output (separate, versioned): artifacts/evaluation/n3_3_target_neutral_corrected/
Run: python3 experiment/n3_3_reconstruct_corrected.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
RAW = REPO / "artifacts/evaluation/n3_3_target_neutral"
OUT = REPO / "artifacts/evaluation/n3_3_target_neutral_corrected"; OUT.mkdir(parents=True, exist_ok=True)
SCRATCH_CKSUM = pathlib.Path("/tmp/claude-1000/-home-user-honeydrone/32ebd6ac-7e10-4463-aef8-c7413b7dd1d8/scratchpad/n3_3_raw_checksums.txt")

from experiment.common import swarm_mission_state as SW              # noqa: E402
from experiment.common import n3_scenario as SCN                     # noqa: E402
from dvd.runtime import mission_state as MS                          # noqa: E402
import re                                                            # noqa: E402

SCN_BY = {s["scenario_id"]: s for s in SCN.load_scenarios()}


def _outcome(final_states, reachable, req):
    snap = SW.snapshot(final_states, reachable, req)
    if snap["meets_requirement"] and all(s.state == MS.OPERATIONAL for s in final_states.values()):
        return "COMPLETED"
    return "DEGRADED_COMPLETION" if snap["meets_requirement"] else "FAILED"


def _engine_hash():
    return hashlib.sha256((REPO / "experiment/common/n3_episode.py").read_bytes()).hexdigest()[:16]


def _source_hash():
    return hashlib.sha256(SCRATCH_CKSUM.read_bytes()).hexdigest()[:16] if SCRATCH_CKSUM.exists() else None


def run(now_iso="2026-07-26"):
    eps = {(e["scenario_id"], e["variant"], e["condition"]): e
           for e in map(json.loads, open(RAW / "episodes.jsonl"))}
    rows, changed = [], 0
    for f in sorted((RAW / "trajectories").glob("*.json")):
        tf = json.loads(f.read_text())
        traj, m = tf["trajectory"], tf["mapping"]
        mm = re.match(r"(SC_F\d_M\d)_V(\d)_(D\d)", f.stem)
        sid, var, cond = mm.group(1), int(mm.group(2)), mm.group(3)
        s = SCN_BY[sid]
        mission_aliases = [m[x] for x in ("MD1", "MD2", "MD3", "MD4")]
        req = SW.MissionRequirement(required_ids=frozenset(mission_aliases), min_capable=s["K"])
        last = traj[-1]
        final_states = {a: MS.MissionDroneState(a, state=st) for a, st in last["md_states"].items()
                        if a in mission_aliases}
        blind = _outcome(final_states, set(mission_aliases), req)                       # engine (buggy)
        aware_reach = {t for t, ok in (last["fanet_reachable"] or {}).items() if ok and t in mission_aliases}
        corrected = _outcome(final_states, aware_reach, req)                             # FANET-aware
        e = eps[(sid, var, cond)]
        md_states_internal = e["mission_states_internal"]
        if blind != corrected:
            changed += 1
        rows.append({"scenario_id": sid, "variant": var, "condition": cond,
                     "hd_lexical_rank": e["hd_lexical_rank"], "fanet": sid[3:5], "phase": e["mission_phase"],
                     "mission_outcome_original_engine": blind,
                     "mission_outcome_corrected_fanet": corrected,
                     "changed": blind != corrected,
                     "md_states_internal": md_states_internal,                            # unchanged
                     "md_goals": sum(1 for r in traj if r["effective_action"] == "protected_mission_info"
                                     and r["target_selected"] in mission_aliases
                                     and (r["actual_response"] or {}).get("status") == "success"
                                     and r["actual_responder"] == "%s-service" % r["target_selected"])})
    with open(OUT / "corrected_episodes.jsonl", "w") as fo:
        for r in rows:
            fo.write(json.dumps(r, default=str) + "\n")

    def dist(cond):
        return _count(r["mission_outcome_corrected_fanet"] for r in rows if r["condition"] == cond)

    def dist_orig(cond):
        return _count(r["mission_outcome_original_engine"] for r in rows if r["condition"] == cond)

    summary = {
        "correction": "TB-1 / ADR 0029 — FANET-aware final mission_outcome",
        "source_dataset": str(RAW), "source_checksum_manifest_hash": _source_hash(),
        "fixed_engine_hash": _engine_hash(), "reducer": "n3_3_reconstruct_corrected.py",
        "correction_timestamp": now_iso, "n_episodes": len(rows), "n_labels_changed": changed,
        "only_field_regenerated": "final mission_outcome (all other fields copied unchanged from raw)",
        "outcomes_original_engine": {c: dist_orig(c) for c in ("D0", "D1", "D2")},
        "outcomes_corrected_fanet": {c: dist(c) for c in ("D0", "D1", "D2")},
        "changed_by_fanet_family": _count(r["fanet"] for r in rows if r["changed"]),
    }
    (OUT / "corrected_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps(summary, indent=2, default=str))
    return summary


def _count(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


if __name__ == "__main__":
    run()
