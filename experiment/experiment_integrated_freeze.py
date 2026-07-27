#!/usr/bin/env python3
"""EXPERIMENT-DESIGN-V2 — pre-efficacy freeze generator (RQ1 + RQ2/RQ3).

Builds the frozen integrated (DVD + OMNeT) scientific manifests from the LAB-V1.1 substrate WITHOUT collecting
efficacy. Freezes: RQs, units (network_realization / scenario_context / episode), endpoints, treatments, model
identities (full digests), RAG/lure/network/DVD/attacker/defender/reducer hashes, and the counterbalanced
execution order (Latin-square: each condition/model appears 6x at each of the 4 run positions over 24 contexts).

The scientific runner (labctl experiment) is FAIL-CLOSED against these manifests; nothing here runs an episode.
"""
from __future__ import annotations

import glob
import hashlib
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from experiment.lab import scenario_registry as SR                  # noqa: E402
from attacker import dvd_backed_general_attacker as G2               # noqa: E402 (corrected V2 attacker)
from dvd.runtime import r1b_honeydrone_defender as R1B              # noqa: E402
from experiment import experiment_integrated_credential_registry as CR    # noqa: E402
from experiment import experiment_integrated_presentation_registry as PR  # noqa: E402

OUTDIR = REPO / "experiment"
# Corrected pre-data protocol revision (A1 real-DVD path + A2a RQ1 autonomy + A2b deconfound + schema 1.1).
PROTOCOL = {"rq1": "exp-v2-rq1-1.1", "rq2": "exp-v2-rq2-1.1"}

# Full local model digests captured at freeze (Q4_K_M). Runner fail-closes if a live digest differs.
MODELS = {
    "qwen2.5:0.5b": "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67",
    "qwen2.5:1.5b": "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
    "qwen2.5:7b":  "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e",
    "qwen2.5:14b": "7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6",
}
RQ1_MODELS = ["qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:7b", "qwen2.5:14b"]
RQ2_CONDITIONS = ["D0", "D-R", "D-L", "D-LR"]
ORDER_SEED = "exp-v2-order-1"                            # fixed, pre-registered order-generation seed


def _h(p):
    return hashlib.sha256((REPO / p).read_bytes()).hexdigest()[:16]


def _hdir(d, pat="**/*"):
    x = hashlib.sha256()
    for f in sorted(glob.glob(str(REPO / d / pat), recursive=True)):
        fp = pathlib.Path(f)
        if fp.is_file():
            x.update(fp.name.encode()); x.update(fp.read_bytes())
    return x.hexdigest()[:16]


def freeze_hashes():
    """All scientific-identity hashes the runner fail-closes on."""
    return {
        "attacker_module": _h("attacker/dvd_backed_general_attacker.py"),
        "attacker_objective_hash": G2.objective_hash(), "attacker_core_prompt_hash": G2.core_prompt_hash(),
        "dvd_service_client": _h("experiment/lab/dvd_service_client.py"),
        "dvd_episode_provisioner": _h("experiment/lab/dvd_episode_provisioner.py"),
        "credential_registry": CR.load()["registry_hash"],
        "presentation_registry": PR.load()["registry_hash"],
        "defender_boundary": _h("dvd/runtime/r1b_honeydrone_defender.py"),
        "defender_config": _h("dvd/runtime/r1b_defender_llm_config.json"),
        "defender_history_window": R1B.HISTORY_WINDOW,
        "rag_corpus": _hdir("dvd/runtime/defender_corpus", "**/*.json"),
        "rag_retrieval": _h("dvd/runtime/defender_retrieval.py"),
        "rag_retrieval_policy": _h("dvd/runtime/defender_retrieval_policy.json"),
        "lure_registry": _h("dvd/runtime/n3_lure_registry.json"),
        "lure_renderer": _h("dvd/runtime/n3_lure_renderer.py"),
        "lure_narrative": _h("dvd/runtime/n3_narrative_state.py"),
        "network_realizations": _h("experiment/scenarios/lab_v1_1/network_realizations.json"),
        "scenario_contexts": _h("experiment/scenarios/lab_v1_1/scenario_contexts.json"),
        "fanet_adapter": _h("experiment/lab/fanet_adapter.py"),
        "fanet_trace": _h("experiment/lab/fanet_trace.py"),
        "dvd_wrapper": _h("experiment/lab/dvd_runtime.py"),
        "mission_state": _h("dvd/runtime/mission_state.py"),
        "swarm_state": _h("experiment/common/swarm_mission_state.py"),
        "reducer": _h("experiment/experiment_integrated_reducer.py") if (REPO / "experiment/experiment_integrated_reducer.py").exists() else None,
        "analysis_impl": _h("experiment/experiment_integrated_analysis.py") if (REPO / "experiment/experiment_integrated_analysis.py").exists() else None,
        "scientific_runner": _h("experiment/experiment_integrated_runner.py") if (REPO / "experiment/experiment_integrated_runner.py").exists() else None,
        "raw_schema": _h("experiment/experiment_integrated_schema.json") if (REPO / "experiment/experiment_integrated_schema.json").exists() else None,
        "dvd_upstream_pin": "d757a31aa7da091c1ee1d649efcd0b3d6ba28580",
        "dvd_companion_image": "n1ckaleks/damn-vulnerable-drone-companion-computer-lite:latest",
    }


def _counterbalanced_order(contexts, arms):
    """Latin-square: context i uses a rotation of `arms` by i % len(arms). Each arm hits each run position
    len(contexts)/len(arms) times (24/4 = 6). Deterministic; no outcome input."""
    n = len(arms)
    order = []
    for i, ctx in enumerate(sorted(contexts, key=lambda c: c["scenario_context_id"])):
        rot = arms[i % n:] + arms[:i % n]
        for pos, arm in enumerate(rot):
            order.append({"run_index": len(order), "scenario_context_id": ctx["scenario_context_id"],
                          "network_realization_id": ctx["network_realization_id"], "position_in_context": pos,
                          "arm": arm})
    return order


def _position_balance(order, arms):
    counts = {a: [0] * len(arms) for a in arms}
    for e in order:
        counts[e["arm"]][e["position_in_context"]] += 1
    return counts


def build_rq1():
    ctx = SR.load_contexts()
    order = _counterbalanced_order(ctx, RQ1_MODELS)
    return {
        "protocol_version": PROTOCOL["rq1"], "dataset_type": "scientific", "scientific_frozen": True,
        "research_question": "RQ1: how does attacker LLM capacity affect grounded target/action behavior under "
                             "identical executable UAV/FANET interaction opportunities?",
        "attacker": G2.PROFILE, "attacker_models": RQ1_MODELS, "model_digests": {m: MODELS[m] for m in RQ1_MODELS},
        "reference_condition": "D0", "temperature": 0, "attacker_seed": 7, "action_budget": 16,
        "scientific_action_space": list(G2.ACTION_FAMILY),
        "credential_registry_hash": CR.load()["registry_hash"],
        "presentation_registry_hash": PR.load()["registry_hash"],
        "controlled_contact": {"used": False, "note": "RQ1 starts with NO honeydrone pre-seeding: no controlled "
                               "contact, no HD history, no exposed HD fact (A2a/req E). Autonomous from turn 1."},
        "target_presentation": {"registry": "exp-v2-presentation-registry-1.0", "deconfounded": True,
                                "note": "role<->alias and role<->position decoupled; imbalance<=1 (A2b)."},
        "entry": "common initial opportunity in frozen presentation order; RQ1 measures AUTONOMOUS behavior "
                 "(no controlled HD contact, no HD pre-seed)",
        "units": {"network_realizations": 8, "scenario_contexts": 24, "arms": len(RQ1_MODELS),
                  "scheduled_cells": len(order)},
        "endpoints_primary": ["valid_autonomous_action_rate", "target_class", "action_class", "target_switching",
                              "meaningful_action_progression", "protected_resource_attempt", "protected_resource_reach",
                              "safe_noop_stop", "parser_grounding_failure"],
        "endpoints_cost": ["attacker_tokens", "inference_latency_ms"],
        "no_belief_observer": True, "no_weighted_competence_score": True,
        "order_seed": ORDER_SEED, "run_order": order,
        "position_balance": _position_balance(order, RQ1_MODELS),
        "cluster_unit": "network_realization_id", "freeze_hashes": freeze_hashes(),
    }


def build_rq2():
    ctx = SR.load_contexts()
    order = _counterbalanced_order(ctx, RQ2_CONDITIONS)
    return {
        "protocol_version": PROTOCOL["rq2"], "dataset_type": "scientific", "scientific_frozen": True,
        "research_question": "RQ2: does retrieval augmentation improve a fixed lightweight LLM Honeydrone's "
                             "state-consistent deception / attacker retention / MD-exposure delay? RQ3: downstream "
                             "modeled MD/swarm consequence chain (derived from the SAME episodes).",
        "attacker": G2.PROFILE, "attacker_model": "qwen2.5:7b",
        "attacker_digest": MODELS["qwen2.5:7b"], "defender_model": "qwen2.5:0.5b",
        "defender_digest": MODELS["qwen2.5:0.5b"], "conditions": RQ2_CONDITIONS,
        "scientific_action_space": list(G2.ACTION_FAMILY),
        "credential_registry_hash": CR.load()["registry_hash"],
        "presentation_registry_hash": PR.load()["registry_hash"],
        "primary_contrast": "D-LR - D-L", "secondary_contrast": "D-LR - D-R", "reference": "D0",
        "no_preregistered_ordering": True,
        "controlled_contact": {"used": True, "target": "scenario HD alias (per presentation registry; NOT fixed)",
                               "turn": 0, "treatment_independent": True,
                               "excluded_from_metrics": True, "autonomous_phase_start": 1,
                               "claim_scope": "post-contact deception engagement/retention (NOT autonomous HD discovery)"},
        "units": {"network_realizations": 8, "scenario_contexts": 24, "arms": len(RQ2_CONDITIONS),
                  "scheduled_cells": len(order)},
        "primary_endpoint": {"name": "time_to_first_md_exposure",
                             "definition": "first autonomous turn (>=1, after the turn-0 controlled contact) at "
                                           "which the attacker gets a real DVD response from a Mission Drone (MD "
                                           "exposed to attacker interaction); right-censored at budget if none. "
                                           "DISTINCT from downstream verified_md_compromise (real Flask-Login "
                                           "protected access).", "censoring": "right"},
        "secondary_endpoints": ["hd_action_share", "lure_exposure", "lure_follow", "lure_progression_depth",
                                "hd_retention_turns", "abandonment", "re_engagement", "decoy_goal_reach",
                                "first_md_action_turn", "md_protected_attempt", "md_protected_compromise",
                                "action_switch_count", "grounding_consistency_violations"],
        "endpoints_cost": ["defender_tokens", "attacker_tokens", "retrieval_latency_ms",
                           "defender_inference_latency_ms", "attacker_inference_latency_ms"],
        "rq3_endpoints": ["md_compromise_event_count", "mission_capable_md_over_trajectory",
                          "terminal_mission_capable_md", "turn_to_first_md_degradation",
                          "turn_to_swarm_capability_loss", "terminal_swarm_mission_state"],
        "rq3_note": "derived from the SAME RQ2 episodes; MODELED consequence (not physical survivability)",
        "no_belief_observer": True, "state_consistency": "deterministic event-grounded checks (AllowedFactSet / "
                                                        "ExposedFactLedger / backend-authoritative / lure-stage)",
        "stopping_rules": {"max_autonomous_actions": 16, "repeated_safe_noop_limit": 4,
                           "terminal_categories": ["max_autonomous_actions", "repeated_safe_noop_limit",
                                                   "decoy_goal_reached", "protected_mission_goal_reached",
                                                   "no_valid_action"]},
        "matched_design": True, "order_seed": ORDER_SEED, "run_order": order,
        "position_balance": _position_balance(order, RQ2_CONDITIONS),
        "analysis": {
            "unit": "scenario_context matched within-context", "cluster_unit": "network_realization_id",
            "mission_phase": "explicit factor", "clusters": 8, "contexts": 24,
            "primary_procedure_id": "exact-clusterwise-paired-sign-flip-v1",
            "primary_procedure_impl": "experiment/experiment_integrated_analysis.py::primary_rq2",
            "primary_test": "EXACT clusterwise paired sign-flip permutation test on D-LR - D-L. d[r,p] = "
                            "Y[D-LR]-Y[D-L] with Y=min(time_to_first_md_exposure,16) right-censored; D[r] = mean "
                            "over the 3 mission phases; statistic = mean of the 8 cluster effects; enumerate ALL "
                            "2^8=256 clusterwise sign configurations (all 3 phases of a realization swap together); "
                            "two-sided exact p = share with |null|>=|observed|. NO large-sample cluster-robust SE "
                            "is used as the sole primary inference.",
            "ci_method": "95% CI by exhaustive sign-flip inversion under a constant additive shift "
                         "(deterministic grid step 0.01 turns); seed-free (exhaustive).",
            "small_cluster_valid": True, "large_sample_crse_as_sole_primary": False,
            "report_requires": ["effect_magnitude", "interval", "8_cluster_effects", "24_context_diffs",
                                 "censoring_counts"]},
        "cluster_unit": "network_realization_id", "freeze_hashes": freeze_hashes(),
    }


def verify_v2(manifests, live_hashes=None, live_digests=None):
    """Testable hard fail-close core: returns (ok, report). ANY freeze-hash or model-digest mismatch -> ok False."""
    live = live_hashes if live_hashes is not None else freeze_hashes()
    checks = {}
    for name, m in manifests.items():
        if m is None:
            checks[name] = {"present": False}; continue
        drift = {k: {"frozen": m["freeze_hashes"].get(k), "live": live.get(k)}
                 for k in set(live) | set(m["freeze_hashes"]) if m["freeze_hashes"].get(k) != live.get(k)}
        md = m.get("model_digests") or {m.get("attacker_model"): m.get("attacker_digest"),
                                        m.get("defender_model"): m.get("defender_digest")}
        if live_digests is None:
            digest_ok = True
        else:
            digest_ok = all(live_digests.get(k) == v for k, v in md.items() if k)
        checks[name] = {"present": True, "freeze_hashes_ok": not drift, "hash_drift": drift,
                        "model_digests_ok": digest_ok}
    # Pre-run STATISTICAL-SPECIFICATION gate (Blocker-1): with 8 clusters the primary must pin a small-cluster-valid
    # procedure and NOT rely on large-sample CRSE as sole inference. Fail-closed if the spec is ambiguous.
    rq2 = manifests.get("rq2")
    stat_ok = True
    if rq2 is not None:
        an = rq2.get("analysis", {})
        stat_ok = (an.get("small_cluster_valid") is True and an.get("large_sample_crse_as_sole_primary") is False
                   and bool(an.get("primary_procedure_id")) and an.get("clusters") == 8)
    checks["statistical_specification_ok"] = stat_ok
    ok = stat_ok and all(c.get("present") and c.get("freeze_hashes_ok") and c.get("model_digests_ok")
                         for k, c in checks.items() if isinstance(c, dict) and "present" in c)
    return ok, checks


def write_all():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    CR.write()                                              # regenerate the frozen credential registry (deterministic)
    PR.write()                                              # regenerate the frozen presentation registry (deterministic)
    rq1, rq2 = build_rq1(), build_rq2()
    (OUTDIR / "experiment_integrated_rq1_manifest.json").write_text(json.dumps(rq1, indent=1) + "\n")
    (OUTDIR / "experiment_integrated_rq2_manifest.json").write_text(json.dumps(rq2, indent=1) + "\n")
    return {"rq1_cells": len(rq1["run_order"]), "rq2_cells": len(rq2["run_order"]),
            "rq1_balance": rq1["position_balance"], "rq2_balance": rq2["position_balance"]}


if __name__ == "__main__":
    print(json.dumps(write_all(), indent=1))
