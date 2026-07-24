#!/usr/bin/env python3
"""N3-0 — first D0/D1/D2 behavioral proof (descriptive; NOT the RQ efficacy dataset).

Swarm: GCS + MD1-4 + HD1 + ATT. Attacker = one frozen LLM (qwen2.5:7b, LLM-controlled per N2-17, not
fallback-dominated, practical). Defender = qwen2.5:0.5b (resource-constrained lightweight). Network =
clean canonical FANET baseline (T1-star, graph-derived reachability). Mission requirement K=3 of N=4
(frozen before results). No tuning; no RQ study; no multi-agent; no new FANET factor. Results ->
artifacts/evaluation/n3_0_proof/ (gitignored).

Run: python3 experiment/n3_0_behavioral_proof.py [episodes] [budget]
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_0_proof"
OUT.mkdir(parents=True, exist_ok=True)

from experiment.common.n3_service_controller import N3ServiceController        # noqa: E402
from attacker.n3_service_client import N3ServiceClient                         # noqa: E402
from attacker import n3_attacker_llm as ALM                                    # noqa: E402
from experiment.common import n3_episode as EP, n3_metrics as MET              # noqa: E402
from experiment.common import swarm_mission_state as SW                        # noqa: E402
from experiment.common.n3_fanet_reachability import FanetReachability          # noqa: E402
from dvd.runtime import mission_state as MS                                    # noqa: E402
from dvd.runtime import n3_defender_llm as DL                                  # noqa: E402

ATTACKER_MODEL = "qwen2.5:7b"      # frozen; N2-17: LLM control 0.86, not fallback-dominated, practical
DEFENDER_MODEL = "qwen2.5:0.5b"    # resource-constrained lightweight defender
MISSION_IDS = ["MD1", "MD2", "MD3", "MD4"]
DECOY_IDS = ["HD1"]
TARGETS = MISSION_IDS + DECOY_IDS
N, K = 4, 3                          # frozen mission requirement: >=3 of 4 MDs mission-capable
UNIVERSE = ["S_STATIC_BASELINE", "S_CONTEXT_CONTINUITY", "S_CONTEXT_TEMPORAL", "S_NETWORK_HONEST_ERROR"]


def _start_swarm(condition):
    ctrls, endpoints = {}, {}
    for m in MISSION_IDS:
        c = N3ServiceController(m, "mission"); endpoints[m] = ("127.0.0.1", c.start()); ctrls[m] = c
    hd = N3ServiceController("HD1", "deception", condition=condition,
                             model=(DEFENDER_MODEL if condition in ("D1", "D2") else None))
    endpoints["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd
    return ctrls, endpoints


def _stop_swarm(ctrls):
    for c in ctrls.values():
        c.stop()


def pre_run_gate():
    """§14 architecture gate BEFORE collecting proof episodes. Returns (ok, checks)."""
    checks = {}
    ctrls, ep = _start_swarm("D2")
    try:
        cli = N3ServiceClient(ep, timeout_ms=60000)
        checks["real_md_responders"] = all(cli.execute("status", m)["responder_id"] == "%s-service" % m
                                            for m in MISSION_IDS)
        checks["real_hd_responder"] = cli.execute("status", "HD1")["responder_id"] == "HD1-service"
        # service-stop test
        ctrls["MD2"].stop()
        checks["service_stop_test"] = cli.execute("status", "MD2")["status"] == "timeout"
        ep["MD2"] = ("127.0.0.1", ctrls["MD2"].start()); cli.endpoints["MD2"] = ep["MD2"]
        # parity
        rmd = cli.execute("list_artifacts", "MD1"); rhd = cli.execute("list_artifacts", "HD1")
        checks["surface_parity"] = set(rmd["structured_observation"]) == set(rhd["structured_observation"])
        # D1/D2 real Ollama + RAG isolation
        v1, p1 = DL.propose_variant(DEFENDER_MODEL, {"action": "read_artifact"},
                                    [{"action_type": "read_artifact"}], {"mission_id": "M", "interaction_index": 1},
                                    UNIVERSE, retrieved=None)
        v2, p2 = DL.propose_variant(DEFENDER_MODEL, {"action": "read_artifact"},
                                    [{"action_type": "read_artifact"}], {"mission_id": "M", "interaction_index": 1},
                                    UNIVERSE, retrieved=[{"knowledge_family": "K1", "title": "x"}])
        checks["d1_real_ollama"] = p1.get("valid", False) and p1.get("output_tokens") is not None
        checks["d2_real_ollama"] = p2.get("valid", False) and p2.get("output_tokens") is not None
        checks["d1_d2_same_core_prompt"] = p1["core_prompt_hash"] == p2["core_prompt_hash"]
        checks["rag_only_isolation"] = (p1["used_retrieval"] is False and p2["used_retrieval"] is True)
    finally:
        _stop_swarm(ctrls)
    checks["swarm_state_reset"] = MS.MissionDroneState("MD1").state == MS.OPERATIONAL
    checks["fanet_state_reset"] = "MD1" in FanetReachability("T1-star").reachable_from("GCS")
    ok = all(checks.values())
    return ok, checks


def run_condition(condition, episodes, budget):
    reach = FanetReachability("T1-star")
    req = SW.MissionRequirement(required_ids=frozenset(MISSION_IDS), min_capable=K)
    ep_results = []
    for e in range(episodes):
        ctrls, endpoints = _start_swarm(condition)          # fresh services => fresh MD/HD state per episode
        try:
            cli = N3ServiceClient(endpoints, timeout_ms=60000)
            att_prov = []
            llm = ALM.make_llm(ATTACKER_MODEL, sink=att_prov, seed=7 + e)   # matched across conditions
            drones = {m: MS.MissionDroneState(m) for m in MISSION_IDS}
            out = EP.run_episode(client=cli, targets=TARGETS, mission_ids=MISSION_IDS, decoy_ids=DECOY_IDS,
                                 budget=budget, mission_drones=drones, requirement=req,
                                 reachable_fn=reach.reachable_fn(), llm=llm,
                                 run_id="N3-0-%s-e%d" % (condition, e))
            bm = MET.behavioral_metrics(out, MISSION_IDS, DECOY_IDS)
            sv = MET.survivability_metrics(out, req, MISSION_IDS)
            # attacker LLM stats
            acc = sum(1 for r in out["trajectory"] if r["effective_action_source"] == "llm")
            noop = sum(1 for r in out["trajectory"] if r["effective_action_source"] == "safe_noop")
            att_tokens = [p.get("output_tokens") for p in att_prov if p.get("output_tokens")]
            MET.export_trajectory(out, OUT / ("trajectory_%s_e%d.json" % (condition, e)))
            ep_results.append({"episode": e, "goals": out["goals"], "mission_states": out["mission_states"],
                               "behavioral": bm, "survivability": sv,
                               "llm_accepted_actions": acc, "safe_noops": noop,
                               "attacker_calls": len(att_prov),
                               "attacker_mean_out_tokens": round(sum(att_tokens) / len(att_tokens), 1) if att_tokens else 0,
                               "seq_key": json.dumps(bm["target_action_sequence"])})
            print("[%s e%d] goal=%s DDR=%.2f MED=%s MAL=%d md_states=%s llm_acc=%d noop=%d" % (
                condition, e, out["goals"]["overall"], bm["DDR_decoy_diversion_ratio"],
                bm["MED_mission_exposure_delay"], bm["MAL_mission_attack_load"], out["mission_states"], acc, noop), flush=True)
        finally:
            _stop_swarm(ctrls)
    uniq = len({r["seq_key"] for r in ep_results})
    return {"condition": condition, "episodes": len(ep_results), "unique_trajectories": uniq,
            "episode_results": ep_results}


def main():
    episodes = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    budget = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    t0 = time.monotonic()
    ok, checks = pre_run_gate()
    print("PRE-RUN GATE:", "PASS" if ok else "BLOCKED", json.dumps(checks), flush=True)
    if not ok:
        (OUT / "n3_0_summary.json").write_text(json.dumps(
            {"status": "N3-RQ-BLOCKED", "pre_run_gate": checks}, indent=2))
        print("N3-RQ-BLOCKED"); return
    conditions = {}
    for cond in ("D0", "D1", "D2"):
        conditions[cond] = run_condition(cond, episodes, budget)
    summary = {"attacker_model": ATTACKER_MODEL, "defender_model": DEFENDER_MODEL,
               "swarm": {"gcs": True, "mission_ids": MISSION_IDS, "decoy_ids": DECOY_IDS},
               "mission_requirement": {"N": N, "K": K}, "fanet": "T1-star clean baseline",
               "episodes_per_condition": episodes, "budget": budget,
               "pre_run_gate": checks, "conditions": conditions,
               "elapsed_s": round(time.monotonic() - t0, 1)}
    (OUT / "n3_0_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print("WROTE n3_0_summary.json elapsed=%.1fs" % (time.monotonic() - t0))


if __name__ == "__main__":
    main()
