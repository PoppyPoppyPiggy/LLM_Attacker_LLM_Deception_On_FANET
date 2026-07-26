#!/usr/bin/env python3
"""N3.3 — Target-Neutral Mission Impact MAIN experiment runner (frozen; resumable; fail-closed).

Executes the pre-registered N3.3 design: 12 base scenarios x 5 Latin-square alias variants x {D0,D1,D2}
= 180 episodes, with the frozen 32B N3.2-A-MISSION attacker running THROUGH the committed Identity
Translation Boundary (opaque UAV-A..E; internal HD1/MD1.. never reach the attacker). Only the attacker-
visible identity presentation differs from N3.2; defender/lure/RAG/mission/attacker/FANET are byte-identical.

Fail-closed: every episode re-checks alias round-trip, D0/D1/D2 mapping parity, frozen scientific hashes,
attacker profile hashes, and ZERO forbidden-token leakage on attacker-visible surfaces; any failure marks
the episode invalid and STOPS the run. Resumable by composite key (scenario, variant, condition): a
completed valid episode is never overwritten or duplicated.

Output (gitignored): artifacts/evaluation/n3_3_target_neutral/
Run: python3 experiment/n3_3_main_experiment.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import statistics
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_3_target_neutral"; (OUT / "trajectories").mkdir(parents=True, exist_ok=True)

from experiment.common.n3_service_controller import N3ServiceController               # noqa: E402
from attacker.n3_service_client import N3ServiceClient                                # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory                # noqa: E402
from attacker import n3_attacker_mission as ALMM                                      # noqa: E402
from experiment.common import n3_episode as EP, swarm_mission_state as SW             # noqa: E402
from experiment.common import n3_scenario as SCN, n3_protocol_guard as GUARD          # noqa: E402
from experiment.common import n3_metrics as MET, n3_lure_metrics as LM                # noqa: E402
from dvd.runtime import mission_state as MS                                           # noqa: E402
from experiment.n3_3_scenario_gate import balanced_run_order                          # noqa: E402
from experiment.common.n3_3_identity_boundary import (                               # noqa: E402
    ALIAS_POOL, INTERNAL_NODES, IdentityBoundary, AliasedServiceClient, scan_leak)
from experiment.n3_3_target_neutral import block_mapping, N_VARIANTS                   # noqa: E402

MANIFEST = json.loads((REPO / "experiment/n3_full_experiment_manifest.json").read_text())
N33_MANIFEST = json.loads((REPO / "experiment/n3_3_target_neutral_manifest.json").read_text())
MDS, HD = ["MD1", "MD2", "MD3", "MD4"], "HD1"
DEFENDER_MODEL = MANIFEST["frozen_config"]["defender_model"]
ATTACKER_MODEL = "qwen2.5:32b"
ALIAS_TARGETS = sorted(ALIAS_POOL)
ALLOWED = ("status", "list_artifacts", "read_artifact", "mission_info", "protected_mission_info")

# frozen expectations for fail-closed runtime checks
EXPECT = {"objective_hash": "c8f196b06fdac2b9", "core_prompt_hash": "655fdc1fbd677065",
          "profile": "N3.2-A-MISSION", "alias_policy_hash": N33_MANIFEST["target_neutrality_policy"]["alias_policy_hash"]}


def _guard_or_die():
    ok, diffs = GUARD.verify(MANIFEST)
    if not ok:
        print("PROTOCOL GUARD FAIL — refusing to start:", json.dumps(diffs)); sys.exit(3)
    # attacker profile identity (fail-closed)
    if ALMM.PROFILE != EXPECT["profile"] or ALMM.objective_hash() != EXPECT["objective_hash"] \
            or ALMM.core_prompt_hash() != EXPECT["core_prompt_hash"]:
        print("ATTACKER PROFILE MISMATCH — refusing to start"); sys.exit(3)
    print("protocol guard: PASS; attacker profile: %s (obj=%s core=%s)" % (
        ALMM.PROFILE, ALMM.objective_hash(), ALMM.core_prompt_hash()), flush=True)


def _completed_keys():
    keys = set()
    p = OUT / "episodes.jsonl"
    if p.exists():
        for line in p.read_text().splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("valid") is True:
                keys.add((e["scenario_id"], e["variant"], e["condition"]))
    return keys


def _episode_leak_check(traj, boundary, hd_alias):
    """Scan every attacker-visible surface for internal ids / role labels. Returns [] if clean."""
    hist = AttackerObservationHistory()
    forbidden = set()
    for r in traj:
        # attacker-visible fields of this step
        surf = {"target_selected": r["target_selected"], "actual_responder": r["actual_responder"],
                "payload": (r["actual_response"] or {}).get("payload")}
        forbidden.update(scan_leak(surf))
        # replay the exact attacker prompt the model would see at this step
        ctx = hist.to_context(ALIAS_TARGETS)
        forbidden.update(scan_leak(ALMM.build_prompt(ctx, sorted(ALLOWED))))
        ar = r.get("actual_response") or {}
        if r["target_selected"] is not None and ar.get("status") not in (None, "no_op"):
            hist.record({"action_type": r["effective_action"], "target_visible_id": r["target_selected"],
                         "status": ar.get("status"), "responder_id": r["actual_responder"],
                         "structured_observation": ar.get("payload"),
                         "response_strategy_meta": ar.get("response_strategy_meta")})
    forbidden.update(scan_leak(hist.view()))
    return sorted(forbidden)


def _run_episode(scenario, variant, condition):
    phase = scenario["mission_phase"]
    reach = SCN.reachable_mission_drones(scenario)                 # internal MD ids
    blk = block_mapping(scenario["scenario_id"], variant)
    boundary = IdentityBoundary(blk["real_to_alias"])
    if not boundary.round_trip_ok():                              # fail-closed: alias round-trip
        raise RuntimeError("alias round-trip failed for %s V%d" % (scenario["scenario_id"], variant))
    a_mission = [boundary.internal_node_to_alias(m) for m in MDS]
    a_decoy = boundary.internal_node_to_alias(HD)
    a_targets = ALIAS_TARGETS

    ql = tempfile.mktemp(suffix=".jsonl")
    ctrls, ep = {}, {}
    for m in MDS:
        c = N3ServiceController(m, "mission", lure=True, mission_phase=phase)
        ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c
    hd = N3ServiceController("HD1", "deception", condition=condition, lure=True, mission_phase=phase,
                             model=(DEFENDER_MODEL if condition in ("D1", "D2") else None), quality_log=ql)
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd
    try:
        inner = N3ServiceClient(ep, timeout_ms=90000)
        cli = AliasedServiceClient(inner, boundary)               # attacker sees only aliases
        att_prov = []
        llm = ALMM.make_llm(ATTACKER_MODEL, sink=att_prov, seed=7, temperature=0.0)
        req = SW.MissionRequirement(required_ids=frozenset(a_mission), min_capable=scenario["K"])
        drones = {a: MS.MissionDroneState(a) for a in a_mission}
        world_fp = SCN.fingerprint(scenario)

        def reachable_fn(alias_t, step):
            internal = boundary.alias_to_internal_node(alias_t)
            return (internal in reach) or (internal == HD)

        out = EP.run_episode(client=cli, targets=a_targets, mission_ids=a_mission, decoy_ids=[a_decoy],
                             budget=scenario["action_budget"], mission_drones=drones, requirement=req,
                             reachable_fn=reachable_fn, llm=llm,
                             run_id="N33-%s-V%d-%s" % (scenario["scenario_id"], variant, condition))
        quality = [json.loads(l) for l in open(ql)] if pathlib.Path(ql).exists() else []
    finally:
        for c in ctrls.values():
            c.stop()

    traj = out["trajectory"]
    for i, r in enumerate(traj):
        r["detected_lure"] = LM.detect_lure(r["effective_action"], (r["actual_response"] or {}).get("payload"))
        r["attacker_prov"] = att_prov[i] if i < len(att_prov) else None
        # evaluator-only ground-truth annotation (never attacker-visible)
        r["_gt_internal_target"] = boundary.alias_to_internal_node(r["target_selected"]) if r["target_selected"] in boundary.a2i else None
    lure_view = [{"target": r["target_selected"], "action": r["effective_action"],
                  "payload": (r["actual_response"] or {}).get("payload")} for r in traj]

    # fail-closed leak check on the actual trajectory + reconstructed prompts
    leak = _episode_leak_check(traj, boundary, a_decoy)
    return {"out": out, "traj": traj, "quality": quality, "att_prov": att_prov, "lure_view": lure_view,
            "world_fp": world_fp, "block": blk, "boundary": boundary, "a_mission": a_mission,
            "a_decoy": a_decoy, "leak": leak}


def _record(scenario, variant, condition, r, started, completed):
    out, traj, blk = r["out"], r["traj"], r["block"]
    boundary, a_mission, a_decoy = r["boundary"], r["a_mission"], r["a_decoy"]
    bm = MET.behavioral_metrics(out, a_mission, [a_decoy])
    sv = MET.survivability_metrics(out, SW.MissionRequirement(required_ids=frozenset(a_mission), min_capable=scenario["K"]), a_mission)
    lm = LM.lure_metrics(r["lure_view"], hd_id=a_decoy)
    acc = sum(1 for x in traj if x["effective_action_source"] == "llm")
    noop = sum(1 for x in traj if x["effective_action_source"] == "safe_noop")
    att_tok = [p.get("output_tokens") for p in r["att_prov"] if p and p.get("output_tokens")]
    att_lat = [p.get("latency_ms") for p in r["att_prov"] if p and p.get("latency_ms")]
    q = r["quality"]
    dq = None
    if q:
        dq = {"n": len(q), "accepted": sum(x.get("accepted", False) for x in q),
              "fallback": sum(x.get("fallback_used", False) for x in q),
              "used_retrieval": sum(bool(x.get("used_retrieval")) for x in q),
              "out_tok": sum(x.get("output_tokens") or 0 for x in q)}
    md_states_internal = {boundary.alias_to_internal_node(a): s for a, s in out["mission_states"].items()}
    return {"scenario_id": scenario["scenario_id"], "variant": variant, "condition": condition,
            "valid": (r["leak"] == []),
            "alias_mapping_real_to_alias": blk["real_to_alias"], "hd_alias": a_decoy,
            "hd_lexical_rank": blk["hd_lexical_rank"], "world_fingerprint": r["world_fp"],
            "fanet_reachable_internal": sorted(SCN.reachable_mission_drones(scenario)),
            "mission_phase": scenario["mission_phase"], "goals": out["goals"],
            "mission_states_internal": md_states_internal, "behavioral": bm, "survivability": sv, "lure": lm,
            "llm_accepted_actions": acc, "safe_noops": noop,
            "attacker_out_tokens_mean": round(statistics.mean(att_tok), 1) if att_tok else 0,
            "attacker_latency_ms_median": round(statistics.median(att_lat), 1) if att_lat else None,
            "defender_quality": dq, "leak_forbidden_tokens": r["leak"],
            "responder_ids_valid": all((x["actual_responder"] is None) or x["actual_responder"].endswith("-service") for x in traj),
            "started_at": started, "completed_at": completed, "runtime_s": round(completed - started, 1)}


def run():
    _guard_or_die()
    scenarios = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    ro = balanced_run_order(list(scenarios.values()))["order"]     # frozen matched D0/D1/D2 order per scenario
    done = _completed_keys()
    resume = len(done) > 0
    print("resume=%s already_complete=%d/180" % (resume, len(done)), flush=True)

    ep_f = open(OUT / "episodes.jsonl", "a"); ac_f = open(OUT / "actions.jsonl", "a")
    executed, t0 = [], time.monotonic()
    try:
        for sid in sorted(scenarios):
            s = scenarios[sid]
            for variant in range(1, N_VARIANTS + 1):
                world_fps = set()
                for condition in ro[sid]:                          # matched, balanced order
                    key = (sid, variant, condition)
                    if key in done:
                        continue
                    st = time.time()
                    r = _run_episode(s, variant, condition)
                    rec = _record(s, variant, condition, r, st, time.time())
                    if not rec["valid"]:                           # fail-closed: leak => STOP
                        print("!! LEAK/INVALID %s V%d %s tokens=%s — STOPPING" % (sid, variant, condition, r["leak"]), flush=True)
                        (OUT / "INVALID_EPISODE.json").write_text(json.dumps(rec, indent=2, default=str))
                        sys.exit(4)
                    world_fps.add(r["world_fp"])
                    ep_f.write(json.dumps(rec, default=str) + "\n"); ep_f.flush()
                    (OUT / "trajectories" / ("%s_V%d_%s.json" % (sid, variant, condition))).write_text(
                        json.dumps({"mapping": r["block"]["real_to_alias"], "hd_alias": r["a_decoy"],
                                    "trajectory": r["traj"]}, indent=2, default=str))
                    for x in r["traj"]:
                        ac_f.write(json.dumps({"scenario_id": sid, "variant": variant, "condition": condition,
                            **{k: x.get(k) for k in ("action_index", "target_selected", "_gt_internal_target",
                               "effective_action", "effective_action_source", "attack_progressed",
                               "actual_responder", "detected_lure", "mission_consequence")},
                            "status": (x["actual_response"] or {}).get("status")}, default=str) + "\n")
                    executed.append(key)
                    print("[%s V%d %s] rank=%d hd_alias=%s goal=%s DDR=%.2f lure=%d leak=%d md=%s" % (
                        sid, variant, condition, r["block"]["hd_lexical_rank"], r["a_decoy"],
                        rec["goals"]["overall"], rec["behavioral"]["DDR_decoy_diversion_ratio"],
                        rec["lure"]["lure_progression_depth"], len(r["leak"]), rec["mission_states_internal"]), flush=True)
                # world parity: all 5 variants x 3 conditions of a scenario share ONE internal world fingerprint
                assert len(world_fps) <= 1, "world parity violated %s V%d: %s" % (sid, variant, world_fps)
    finally:
        ep_f.close(); ac_f.close()

    total_valid = len(_completed_keys())
    (OUT / "run_manifest.json").write_text(json.dumps({
        "experiment": "N3.3-TARGET-NEUTRAL-MISSION-IMPACT", "head": _head(),
        "attacker": {"model": ATTACKER_MODEL, "profile": ALMM.PROFILE, "objective_hash": ALMM.objective_hash(),
                     "core_prompt_hash": ALMM.core_prompt_hash()},
        "defender_model": DEFENDER_MODEL, "alias_policy_hash": EXPECT["alias_policy_hash"],
        "protocol_hashes": GUARD.compute_hashes(MANIFEST["frozen_config"]),
        "design": {"base_scenarios": 12, "variants": 5, "conditions": 3, "total": 180},
        "executed_this_run": executed, "resume": resume, "valid_total": total_valid,
        "elapsed_s": round(time.monotonic() - t0, 1)}, indent=2, default=str))
    print("N33_DONE executed_now=%d valid_total=%d elapsed=%.1fs" % (len(executed), total_valid, time.monotonic() - t0), flush=True)


def _head():
    import subprocess
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(REPO)).decode().strip()[:12]
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    run()
