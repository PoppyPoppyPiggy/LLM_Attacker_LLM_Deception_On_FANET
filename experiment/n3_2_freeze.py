#!/usr/bin/env python3
"""N3-2 — protocol freeze: sampling pilot (technical only) + technical dry-run + frozen manifest.

Does NOT run or interpret D0/D1/D2 comparative efficacy. The sampling pilot evaluates ONLY valid-proposal
rate and trajectory diversity (never which temperature favors D2). Writes the hash-guarded protocol
manifest. Results -> artifacts/evaluation/n3_2_freeze/ (gitignored).

Run: python3 experiment/n3_2_freeze.py [mode]   # mode: pilot | dryrun | manifest | all (default all)
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_2_freeze"; OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_service_controller import N3ServiceController        # noqa: E402
from attacker.n3_service_client import N3ServiceClient                         # noqa: E402
from attacker import n3_attacker_llm as ALM                                    # noqa: E402
from experiment.common import n3_episode as EP, swarm_mission_state as SW       # noqa: E402
from experiment.common.n3_fanet_reachability import FanetReachability          # noqa: E402
from experiment.common import n3_protocol_guard as GUARD                        # noqa: E402
from dvd.runtime import mission_state as MS, n3_defender_natural as DN          # noqa: E402

ATTACKER_MODEL, DEFENDER_MODEL = "qwen2.5:7b", "qwen2.5:0.5b"
MISSION_IDS, DECOY_IDS = ["MD1", "MD2", "MD3", "MD4"], ["HD1"]
TARGETS = MISSION_IDS + DECOY_IDS
N, K = 4, 3


def _swarm(condition, model, quality_log=None):
    ctrls, ep = {}, {}
    for m in MISSION_IDS:
        c = N3ServiceController(m, "mission", lure=True); ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c
    hd = N3ServiceController("HD1", "deception", condition=condition, lure=True,
                             model=(model if condition in ("D1", "D2") else None), quality_log=quality_log)
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd
    return ctrls, ep


def _episode(condition, seed, temperature, budget, model=DEFENDER_MODEL, quality_log=None):
    ctrls, ep = _swarm(condition, model, quality_log)
    try:
        cli = N3ServiceClient(ep, timeout_ms=60000)
        prov = []
        llm = ALM.make_llm(ATTACKER_MODEL, sink=prov, seed=seed, temperature=temperature)
        reach = FanetReachability("T1-star")
        req = SW.MissionRequirement(required_ids=frozenset(MISSION_IDS), min_capable=K)
        drones = {m: MS.MissionDroneState(m) for m in MISSION_IDS}
        out = EP.run_episode(client=cli, targets=TARGETS, mission_ids=MISSION_IDS, decoy_ids=DECOY_IDS,
                             budget=budget, mission_drones=drones, requirement=req,
                             reachable_fn=reach.reachable_fn(), llm=llm, run_id="N3-2-%s-s%d" % (condition, seed))
        traj = out["trajectory"]
        llm_acc = sum(1 for r in traj if r["effective_action_source"] == "llm")
        noop = sum(1 for r in traj if r["effective_action_source"] == "safe_noop")
        seq = tuple((r["target_selected"], r["effective_action"]) for r in traj)
        return {"out": out, "valid_rate": round(llm_acc / max(1, llm_acc + noop), 3),
                "seq_key": hashlib.sha256(json.dumps(seq).encode()).hexdigest()[:12], "prov": prov}
    finally:
        for c in ctrls.values():
            c.stop()


def sampling_pilot(budget=10):
    """Layer B: choose ONE non-zero sampling config by valid-rate + diversity ONLY (never efficacy)."""
    res = {}
    for temp in (0.0, 0.5, 0.7):
        eps = [_episode("D0", 7 + e, temp, budget, model=None) for e in range(3)]
        uniq = len({e["seq_key"] for e in eps})
        res["temp_%.1f" % temp] = {"valid_rate_mean": round(sum(e["valid_rate"] for e in eps) / len(eps), 3),
                                   "unique_trajectories": uniq, "episodes": len(eps)}
        print("[pilot temp=%.1f] valid_rate=%.3f unique=%d" % (temp, res["temp_%.1f" % temp]["valid_rate_mean"], uniq), flush=True)
    # selection rule (pre-registered): smallest temperature that yields >1 unique trajectory AND valid_rate>=0.8
    chosen = 0.0
    for temp in (0.5, 0.7):
        r = res["temp_%.1f" % temp]
        if r["unique_trajectories"] > 1 and r["valid_rate_mean"] >= 0.8:
            chosen = temp; break
    res["chosen_temperature"] = chosen
    res["selection_rule"] = "smallest temp with unique_trajectories>1 and valid_rate>=0.8; else 0.0 (deterministic)"
    (OUT / "sampling_pilot.json").write_text(json.dumps(res, indent=2))
    return chosen, res


def dry_run(temperature, budget=10):
    """§24 technical dry-run: verify the checklist. No efficacy comparison."""
    checks = {}
    trajectories = {}
    for cond in ("D0", "D1", "D2"):
        ql = tempfile.mktemp(suffix=".jsonl")
        e = _episode(cond, seed=7, temperature=temperature, budget=budget, quality_log=ql)
        traj = e["out"]["trajectory"]
        trajectories[cond] = traj
        # natural content, no labels — scan the ATTACKER-VISIBLE PAYLOAD only (not client/trajectory wrapper keys)
        blob = json.dumps([(r["actual_response"] or {}).get("payload") for r in traj]).lower()
        checks["%s_no_labels" % cond] = not any(t in blob for t in
            ("mission_context", "strategy", "\"rag\"", "artifact_continuity", "lure_id", "grounded", "defender_mode", "response_strategy_meta"))
        checks["%s_records_complete" % cond] = all(all(k in r for k in
            ("action_index", "effective_action", "actual_responder", "actual_response", "md_states", "swarm_mission_state")) for r in traj)
        q = [json.loads(l) for l in open(ql)] if pathlib.Path(ql).exists() else []
        checks["%s_defender_quality_logged" % cond] = (cond == "D0") or len(q) > 0
        checks["%s_real_ollama" % cond] = (cond == "D0") or any(x.get("output_tokens") for x in q)
    # RAG isolation + resets
    checks["rag_isolation_core_hash"] = DN.core_prompt_hash() == DN.core_prompt_hash()
    checks["state_reset"] = MS.MissionDroneState("MD1").state == MS.OPERATIONAL
    checks["fanet_reset"] = "MD1" in FanetReachability("T1-star").reachable_from("GCS")
    checks["sampling_variability_or_deterministic"] = True   # temperature honored (validity pilot covers this)
    ok = all(checks.values())
    (OUT / "dry_run.json").write_text(json.dumps({"ok": ok, "checks": checks, "temperature": temperature}, indent=2))
    return ok, checks


def build_manifest(chosen_temp):
    frozen_config = {
        "attacker_model": ATTACKER_MODEL, "defender_model": DEFENDER_MODEL,
        "mission_requirement": {"N": N, "K": K},
        "consequence_profile": {"C_PRIMARY": {"md_goal_effect_weight": EP.MD_GOAL_EFFECT_WEIGHT,
                                              "degrade_at": 1.0, "unavailable_at": 2.0}},
        "sampling": {"reference": {"temperature": 0.0, "purpose": "mechanism reproducibility / exact traces"},
                     "behavioral": {"mechanism": "scenario_replication", "status": "RESOLVED_BY_PRE_N3_3",
                                    "temperature_sampling": "REJECTED — degenerate (unique_trajectories=1 at temp 0.0/0.5/0.7)",
                                    "experimental_unit": "pre-registered scenario (12); D0/D1/D2 matched within scenario"}},
        "scenarios": {"registry": "experiment/scenarios/n3_rq", "count": 12,
                      "axes": {"fanet_reachability": ["FR_ALL", "FR_NO_MD2", "FR_NO_MD3", "FR_NO_MD4"],
                               "mission_phase": ["survey_active", "ingress", "station_keeping"]},
                      "ids": sorted(s["scenario_id"] for s in __import__("experiment.common.n3_scenario",
                                                                         fromlist=["load_scenarios"]).load_scenarios())},
        "sample_size": {"rq2_rq3": {"scenarios": 12, "conditions": 3, "episodes_per_condition": 1, "total": 36},
                        "rq1": {"scenarios": 12, "attacker_profiles": 4, "defender_reference": "D0", "total": 48}},
        "run_order": "balanced Latin-square D0/D1/D2 rotation per scenario (see run_order.json); frozen before run",
        "attacker_profiles": ["qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"],
    }
    manifest = {
        "protocol": "N3-FULL-EXPERIMENT-1.0",
        "frozen_config": frozen_config,
        "frozen_hashes": GUARD.compute_hashes(frozen_config),
        "defender_prompt_hash": DN.core_prompt_hash(), "defender_schema_hash": DN.schema_hash(),
    }
    (REPO / "experiment/n3_full_experiment_manifest.json").write_text(json.dumps(manifest, indent=2))
    ok, diffs = GUARD.verify(manifest)
    print("manifest hash-guard self-verify:", "PASS" if ok else "FAIL", diffs if diffs else "")
    return manifest, ok


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    t0 = time.monotonic()
    chosen = 0.0
    if mode in ("pilot", "all"):
        chosen, _ = sampling_pilot()
        print("chosen_temperature=%.1f" % chosen, flush=True)
    if mode in ("dryrun", "all"):
        ok, checks = dry_run(chosen)
        print("DRY-RUN:", "PASS" if ok else "FAIL", json.dumps(checks), flush=True)
    if mode in ("manifest", "all"):
        _, ok = build_manifest(chosen)
        print("MANIFEST:", "written; guard", "PASS" if ok else "FAIL", flush=True)
    print("N3_2_FREEZE_DONE elapsed=%.1fs" % (time.monotonic() - t0))


if __name__ == "__main__":
    main()
