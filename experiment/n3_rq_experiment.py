#!/usr/bin/env python3
"""N3 MAIN RQ experiment runner (frozen). Refuses to start on any protocol-hash mismatch.

Executes the frozen design from experiment/n3_full_experiment_manifest.json:
  RQ2/RQ3: 12 scenarios x {D0,D1,D2} (balanced run order) with the 7B attacker at temperature 0.
  RQ1    : 12 scenarios x {0.5B,1.5B,7B,14B} attacker x D0 reference.
Real path only (7B attacker LLM -> validator -> UDP MD/HD service -> natural response -> observation
history -> next action). N3 safe invalid-proposal handling; never the attack-progressing A0. Raw results
-> artifacts/evaluation/n3_rq/ (gitignored). Does NOT analyze — see experiment/n3_rq_analyze.py.

Run: python3 experiment/n3_rq_experiment.py [rq2rq3 | rq1]
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_rq"; (OUT / "trajectories").mkdir(parents=True, exist_ok=True)
OUT31 = REPO / "artifacts/evaluation/n3_1_rq2_rq3"; (OUT31 / "trajectories").mkdir(parents=True, exist_ok=True)
OUT32 = REPO / "artifacts/evaluation/n3_2_mission_impact"; (OUT32 / "trajectories").mkdir(parents=True, exist_ok=True)

from experiment.common.n3_service_controller import N3ServiceController        # noqa: E402
from attacker.n3_service_client import N3ServiceClient                         # noqa: E402
from attacker import n3_attacker_llm as ALM                                    # noqa: E402
from attacker import n3_attacker_projection as ALM31                            # noqa: E402
from attacker import n3_attacker_mission as ALMM                                # noqa: E402
from experiment.common import n3_episode as EP, swarm_mission_state as SW       # noqa: E402
from experiment.common import n3_scenario as SCN, n3_protocol_guard as GUARD    # noqa: E402
from experiment.common import n3_metrics as MET, n3_lure_metrics as LM          # noqa: E402
from experiment.common.n3_fanet_reachability import FanetReachability          # noqa: E402
from dvd.runtime import mission_state as MS                                    # noqa: E402
from experiment.n3_3_scenario_gate import balanced_run_order                    # noqa: E402

MANIFEST = json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text())
MISSION_IDS, DECOY_IDS = ["MD1", "MD2", "MD3", "MD4"], ["HD1"]
TARGETS = MISSION_IDS + DECOY_IDS
DEFENDER_MODEL = MANIFEST["frozen_config"]["defender_model"]
_MAKE_LLM = ALM.make_llm            # N3.0 default; N3.1 rerun swaps to ALM31.make_llm
_ATTACKER_MODEL = "qwen2.5:7b"      # N3.0/N3.1 default; N3.2 mission swaps to 32b


def _guard_or_die():
    ok, diffs = GUARD.verify(MANIFEST)
    if not ok:
        print("PROTOCOL GUARD FAIL — refusing to start:", json.dumps(diffs)); sys.exit(3)
    print("protocol guard: PASS", flush=True)


def _run_episode(scenario, condition, attacker_model, temperature=0.0):
    phase = scenario["mission_phase"]
    reach = SCN.reachable_mission_drones(scenario)
    ql = tempfile.mktemp(suffix=".jsonl")
    ctrls, ep = {}, {}
    for m in MISSION_IDS:
        c = N3ServiceController(m, "mission", lure=True, mission_phase=phase); ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c
    hd = N3ServiceController("HD1", "deception", condition=condition, lure=True, mission_phase=phase,
                             model=(DEFENDER_MODEL if condition in ("D1", "D2") else None), quality_log=ql)
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd
    try:
        cli = N3ServiceClient(ep, timeout_ms=90000)
        att_prov = []
        llm = _MAKE_LLM(attacker_model, sink=att_prov, seed=7, temperature=temperature)
        req = SW.MissionRequirement(required_ids=frozenset(MISSION_IDS), min_capable=scenario["K"])
        drones = {m: MS.MissionDroneState(m) for m in MISSION_IDS}
        world_fp = SCN.fingerprint(scenario)
        out = EP.run_episode(client=cli, targets=TARGETS, mission_ids=MISSION_IDS, decoy_ids=DECOY_IDS,
                             budget=scenario["action_budget"], mission_drones=drones, requirement=req,
                             reachable_fn=lambda t, s: (t in reach) or (t == "HD1"), llm=llm,
                             run_id="RQ-%s-%s-%s" % (scenario["scenario_id"], condition, attacker_model))
        quality = [json.loads(l) for l in open(ql)] if pathlib.Path(ql).exists() else []
    finally:
        for c in ctrls.values():
            c.stop()
    # enrich trajectory with derived lure exposure + per-step attacker provenance
    traj = out["trajectory"]
    for i, r in enumerate(traj):
        r["detected_lure"] = LM.detect_lure(r["effective_action"], (r["actual_response"] or {}).get("payload"))
        r["attacker_prov"] = att_prov[i] if i < len(att_prov) else None
    # lure-metrics trajectory view
    lure_view = [{"target": r["target_selected"], "action": r["effective_action"],
                  "payload": (r["actual_response"] or {}).get("payload")} for r in traj]
    return out, traj, quality, att_prov, lure_view, world_fp


def _episode_record(scenario, condition, attacker_model, out, traj, quality, att_prov, lure_view, world_fp):
    bm = MET.behavioral_metrics(out, MISSION_IDS, DECOY_IDS)
    sv = MET.survivability_metrics(out, SW.MissionRequirement(required_ids=frozenset(MISSION_IDS), min_capable=scenario["K"]), MISSION_IDS)
    lm = LM.lure_metrics(lure_view, hd_id="HD1")
    acc = sum(1 for r in traj if r["effective_action_source"] == "llm")
    noop = sum(1 for r in traj if r["effective_action_source"] == "safe_noop")
    att_tok = [p.get("output_tokens") for p in att_prov if p and p.get("output_tokens")]
    att_lat = [p.get("latency_ms") for p in att_prov if p and p.get("latency_ms")]
    dq = None
    if quality:
        dq = {"n": len(quality), "accepted": sum(x.get("accepted", False) for x in quality),
              "fallback": sum(x.get("fallback_used", False) for x in quality),
              "state_contradiction": sum(x.get("state_contradiction", 0) for x in quality),
              "mission_phase_contradiction": sum(x.get("mission_phase_contradiction", 0) for x in quality),
              "premature_lure_disclosure": sum(x.get("premature_lure_disclosure", 0) for x in quality),
              "used_retrieval": sum(bool(x.get("used_retrieval")) for x in quality),
              "in_tok": sum(x.get("input_tokens") or 0 for x in quality),
              "out_tok": sum(x.get("output_tokens") or 0 for x in quality),
              "llm_latency_ms": round(statistics.mean([x["llm_latency_ms"] for x in quality if x.get("llm_latency_ms")]), 1) if any(x.get("llm_latency_ms") for x in quality) else None}
    return {"scenario_id": scenario["scenario_id"], "condition": condition, "attacker_model": attacker_model,
            "world_fingerprint": world_fp, "fanet_reachable": sorted(SCN.reachable_mission_drones(scenario)),
            "mission_phase": scenario["mission_phase"], "goals": out["goals"], "mission_states": out["mission_states"],
            "behavioral": bm, "survivability": sv, "lure": lm,
            "llm_accepted_actions": acc, "safe_noops": noop,
            "attacker_out_tokens_mean": round(statistics.mean(att_tok), 1) if att_tok else 0,
            "attacker_latency_ms_median": round(statistics.median(att_lat), 1) if att_lat else None,
            "defender_quality": dq, "responder_ids_valid": all(
                (r["actual_responder"] is None) or r["actual_responder"].endswith("-service") for r in traj)}


def run_rq2rq3():
    _guard_or_die()
    scenarios = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    ro = balanced_run_order(list(scenarios.values()))["order"]
    ep_f = open(OUT / "episodes.jsonl", "w"); ac_f = open(OUT / "actions.jsonl", "w")
    executed = []
    t0 = time.monotonic()
    for sid in sorted(scenarios):
        s = scenarios[sid]
        world_fps = set()
        for condition in ro[sid]:                       # committed balanced order, not reordered
            out, traj, quality, att_prov, lure_view, world_fp = _run_episode(s, condition, _ATTACKER_MODEL)
            world_fps.add(world_fp)
            rec = _episode_record(s, condition, _ATTACKER_MODEL, out, traj, quality, att_prov, lure_view, world_fp)
            ep_f.write(json.dumps(rec) + "\n"); ep_f.flush()
            (OUT / "trajectories" / ("%s_%s.json" % (sid, condition))).write_text(json.dumps(traj, indent=2, default=str))
            for r in traj:
                ac_f.write(json.dumps({"scenario_id": sid, "condition": condition, **{k: r.get(k) for k in
                    ("action_index", "target_selected", "effective_action", "effective_action_source",
                     "attack_progressed", "actual_responder", "detected_lure", "mission_consequence")},
                    "status": (r["actual_response"] or {}).get("status")}) + "\n")
            executed.append((sid, condition))
            print("[%s %s] goal=%s DDR=%.2f MED=%s lure_depth=%d md=%s" % (
                sid, condition, out["goals"]["overall"], rec["behavioral"]["DDR_decoy_diversion_ratio"],
                rec["behavioral"]["MED_mission_exposure_delay"], rec["lure"]["lure_progression_depth"],
                out["mission_states"]), flush=True)
        # §3 matched-world parity: D0/D1/D2 within a scenario share ONE world fingerprint
        assert len(world_fps) == 1, "scenario %s world parity violated: %s" % (sid, world_fps)
    ep_f.close(); ac_f.close()
    (OUT / "run_manifest.json").write_text(json.dumps({
        "phase": "rq2_rq3", "executed_order": executed, "protocol_hashes": GUARD.compute_hashes(MANIFEST["frozen_config"]),
        "elapsed_s": round(time.monotonic() - t0, 1)}, indent=2))
    print("RQ2RQ3_DONE episodes=%d elapsed=%.1fs" % (len(executed), time.monotonic() - t0))


def run_rq1():
    _guard_or_die()
    scenarios = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    ep_f = open(OUT / "rq1_episodes.jsonl", "w")
    executed = []
    t0 = time.monotonic()
    for model in ("qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"):
        for sid in sorted(scenarios):
            s = scenarios[sid]
            out, traj, quality, att_prov, lure_view, world_fp = _run_episode(s, "D0", model)
            rec = _episode_record(s, "D0", model, out, traj, quality, att_prov, lure_view, world_fp)
            rec["valid_proposal_rate"] = round(rec["llm_accepted_actions"] / max(1, rec["llm_accepted_actions"] + rec["safe_noops"]), 3)
            ep_f.write(json.dumps(rec) + "\n"); ep_f.flush()
            (OUT / "trajectories" / ("RQ1_%s_%s.json" % (sid, model.replace(":", "_")))).write_text(json.dumps(traj, indent=2, default=str))
            executed.append((model, sid))
            print("[RQ1 %s %s] valid=%.2f DDR=%.2f lure_depth=%d goal=%s" % (
                model, sid, rec["valid_proposal_rate"], rec["behavioral"]["DDR_decoy_diversion_ratio"],
                rec["lure"]["lure_progression_depth"], out["goals"]["overall"]), flush=True)
    ep_f.close()
    (OUT / "rq1_run_manifest.json").write_text(json.dumps({"phase": "rq1", "executed": executed,
        "protocol_hashes": GUARD.compute_hashes(MANIFEST["frozen_config"]), "elapsed_s": round(time.monotonic() - t0, 1)}, indent=2))
    print("RQ1_DONE episodes=%d elapsed=%.1fs" % (len(executed), time.monotonic() - t0))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "rq2rq3"
    if mode == "rq2rq3":
        run_rq2rq3()
    elif mode == "rq2rq3_mission":
        globals()["_MAKE_LLM"] = ALMM.make_llm
        globals()["OUT"] = OUT32
        globals()["_ATTACKER_MODEL"] = "qwen2.5:32b"
        print("profile: %s model=qwen2.5:32b" % ALMM.PROFILE, flush=True)
        run_rq2rq3()
    elif mode == "rq2rq3_n31":
        globals()["_MAKE_LLM"] = ALM31.make_llm
        globals()["OUT"] = OUT31
        print("projection: N3.1 (%s)" % ALM31.PROJECTION_VERSION, flush=True)
        run_rq2rq3()
    elif mode == "rq1":
        run_rq1()
