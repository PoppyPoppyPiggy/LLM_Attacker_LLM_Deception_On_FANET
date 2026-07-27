#!/usr/bin/env python3
"""Experiment A — canonical four-condition controlled Honeydrone engagement executor.

exp-a-1.0 (R2) froze the SCIENTIFIC protocol; its `full` runner was a deferred stub, so ZERO efficacy episodes
existed. exp-a-1.1 is an EXECUTION-COMPLETENESS-ONLY revision (scientific_parent = exp-a-1.0): it wires the
already-frozen primitives into ONE runnable 12x4 executor. It changes NO scientific semantics — the attacker
(RESTORED-A-GENERAL-7B-v1), the four defender conditions, the stateful history, RAG, lure, world, mission model,
controlled contact, run order, stopping rules, metrics, reducer and analysis policy are byte-for-byte the
exp-a-1.0 components (asserted by verify_execution_frozen()).

Controlled-engagement design: each episode begins AFTER one neutral, evaluator-bound status contact with the
opaque HD alias (controlled_contact, round 0, EXCLUDED from autonomous metrics). Every subsequent action is
chosen autonomously by RESTORED-A-GENERAL-7B-v1 (no attack-progressing fallback; the orchestrator never forces
an action). Compromise is backend-authoritative; the modeled MD mission consequence fires only from a verified
MD CyberCompromiseEvent (evaluator-only file channel), reusing the frozen episode-engine primitives.

Ownership: this file ONLY orchestrates. Attacker policy is owned by attacker/restored_general_attacker.py;
mission consequence + event weight by experiment/common/n3_4_episode.py (imported, not re-owned); defender
semantics by dvd/runtime/r1b_honeydrone_defender.py (inside the service subprocess); metrics by the frozen
reducer. run_episode itself is NOT called (it binds the historical N3.4 attacker); its scientific consequence
primitives are reused verbatim by import.

Fail-closed hashing (two layers, non-recursive):
  * SCIENTIFIC: compute_component_hashes() == experiment_a_manifest.json.component_hashes  (exp-a-1.0, unchanged)
  * EXECUTION : compute_execution_hashes() == experiment_a_execution_manifest.json.execution_component_hashes
    The execution manifest is an IMMUTABLE expected digest stored OUTSIDE this runner; the runner never writes
    or blesses its own hash — it only reads+compares. It hashes this file, the reducer, the scientific manifest
    and the scenario registry, but NOT the execution manifest itself (so there is no self-referential cycle).

Modes:  dryrun   -> R2 technical construct check (no full 7B episode)
        probe    -> exp-a-1.1 technical non-efficacy proof that `full` is executable (stub llm, 1 bounded step)
        full     -> the 48-episode efficacy dataset (GUARDED: refuses unless EXPERIMENT_A_EXECUTE=1)
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import pathlib
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/experiment_a"; OUT.mkdir(parents=True, exist_ok=True)
MANIFEST = json.loads((REPO / "experiment/experiment_a_manifest.json").read_text())
_EXEC_PATH = REPO / "experiment/experiment_a_execution_manifest.json"
EXEC = json.loads(_EXEC_PATH.read_text()) if _EXEC_PATH.exists() else None

from experiment.common.n3_4_cyber_controller import N34CyberController      # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                   # noqa: E402
from attacker.n3_4_attacker import attacker_visible_projection             # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory     # noqa: E402
from attacker import restored_general_attacker as G                        # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, AliasedServiceClient  # noqa: E402
from experiment.common import n3_scenario as SCN                           # noqa: E402
from experiment.common.n3_4_episode import _read_new_events, MD_GOAL_EFFECT_WEIGHT  # noqa: E402  (reuse, not re-own)
from dvd.runtime import r1b_honeydrone_defender as R1B                     # noqa: E402
from dvd.runtime import mission_state as MS                                # noqa: E402


# ---------------------------------------------------------------------------------------------------------------
# SCIENTIFIC component registry (exp-a-1.0; UNCHANGED). Single source for the frozen manifest's component_hashes.
# ---------------------------------------------------------------------------------------------------------------
_FILES = {
    "attacker": {"module": "attacker/restored_general_attacker.py",
                 "config": "attacker/restored_general_attacker_config.json",
                 "service_client": "attacker/n3_4_service_client.py",
                 "observation_history": "attacker/n3_observation_history.py",
                 "projection": "attacker/n3_4_attacker.py"},
    "defender": {"boundary": "dvd/runtime/r1b_honeydrone_defender.py",
                 "stateful_config": "dvd/runtime/r1b_defender_llm_config.json",
                 "structured_choice": "dvd/runtime/r1a1_structured_choice.py",
                 "response_policy": "dvd/runtime/defender_response_policy.json",
                 "observable_history": "dvd/runtime/defender_observable_history.py",
                 "eligibility": "dvd/runtime/r1a_rich_decision.py"},
    "rag": {"retrieval": "dvd/runtime/defender_retrieval.py",
            "retrieval_policy": "dvd/runtime/defender_retrieval_policy.json"},
    "lure": {"narrative_state": "dvd/runtime/n3_narrative_state.py",
             "lure_renderer": "dvd/runtime/n3_lure_renderer.py",
             "lure_registry": "dvd/runtime/n3_lure_registry.json"},
    "world": {"scenario_loader": "experiment/common/n3_scenario.py",
              "cyber_service": "dvd/runtime/n3_4_cyber_service.py",
              "episode_engine": "experiment/common/n3_4_episode.py",
              "mission_state": "dvd/runtime/mission_state.py",
              "swarm_state": "experiment/common/swarm_mission_state.py",
              "identity_boundary": "experiment/common/n3_3_identity_boundary.py",
              "controller": "experiment/common/n3_4_cyber_controller.py"},
}
_DIRS = {"rag.corpus_aggregate": "dvd/runtime/defender_corpus",
         "world.scenario_registry": "experiment/scenarios/n3_rq"}

# EXECUTION registry (exp-a-1.1): orchestration files whose bytes could change HOW the frozen experiment runs.
# NOTE: the execution manifest itself is deliberately absent -> non-recursive (see module docstring).
_EXEC_FILES = {
    "runner": "experiment/experiment_a_engagement.py",             # this file (fixed once frozen; stored externally)
    "reducer": "experiment/experiment_a_reducer.py",               # frozen; hash MUST equal exp-a-1.0
    "scientific_manifest": "experiment/experiment_a_manifest.json",  # covers run_order + controlled_contact + stopping
}
_EXEC_DIRS = {"scenario_registry": "experiment/scenarios/n3_rq"}


def _h(p):
    return hashlib.sha256((REPO / p).read_bytes()).hexdigest()[:16]


def _hdir(d):
    x = hashlib.sha256()
    for f in sorted(glob.glob(str(REPO / d / "**/*.json"), recursive=True)):
        x.update(pathlib.Path(f).read_bytes())
    return x.hexdigest()[:16]


def compute_component_hashes():
    """The one canonical SCIENTIFIC component_hashes dict (exp-a-1.0). Deterministic."""
    out = {g: {k: _h(p) for k, p in files.items()} for g, files in _FILES.items()}
    out["attacker"]["objective_hash"] = G.objective_hash()
    out["attacker"]["core_prompt_hash"] = G.core_prompt_hash()
    out["defender"]["history_window"] = R1B.HISTORY_WINDOW
    for dotted, d in _DIRS.items():
        grp, key = dotted.split(".")
        out[grp][key] = _hdir(d)
    return out


def compute_execution_hashes():
    """The one canonical EXECUTION-layer hash dict (exp-a-1.1). Non-recursive: excludes the execution manifest."""
    out = {k: _h(p) for k, p in _EXEC_FILES.items()}
    for k, d in _EXEC_DIRS.items():
        out[k] = _hdir(d)
    return out


def verify_frozen_hashes():
    """Fail-closed: recompute the canonical SCIENTIFIC hashes and compare the FULL dict to the frozen manifest."""
    live, frozen = compute_component_hashes(), MANIFEST["component_hashes"]
    if live != frozen:
        drift = {}
        for g in set(live) | set(frozen):
            for k in set(live.get(g, {})) | set(frozen.get(g, {})):
                a, b = live.get(g, {}).get(k), frozen.get(g, {}).get(k)
                if a != b:
                    drift["%s.%s" % (g, k)] = {"live": a, "frozen": b}
        raise RuntimeError("SCIENTIFIC HASH MISMATCH (fail-closed): %s" % json.dumps(drift, sort_keys=True))
    return True


def verify_execution_frozen():
    """Fail-closed exp-a-1.1 preflight: scientific equivalence + execution-layer integrity, BEFORE episode 1."""
    if EXEC is None:
        raise RuntimeError("EXEC MANIFEST MISSING (fail-closed): experiment/experiment_a_execution_manifest.json")
    verify_frozen_hashes()                                          # scientific layer unchanged vs exp-a-1.0
    # scientific equivalence: the execution manifest's recorded scientific hashes MUST equal exp-a-1.0's
    if EXEC.get("scientific_component_hashes") != MANIFEST["component_hashes"]:
        raise RuntimeError("SCIENTIFIC EQUIVALENCE FAIL (fail-closed): exp-a-1.1 != exp-a-1.0 component_hashes")
    if EXEC.get("scientific_parent") != MANIFEST["protocol_version"] or EXEC.get("protocol_version") != "exp-a-1.1":
        raise RuntimeError("EXEC PARENTAGE FAIL (fail-closed): %r" % {k: EXEC.get(k) for k in
                           ("protocol_version", "scientific_parent", "revision_class")})
    live, frozen = compute_execution_hashes(), EXEC["execution_component_hashes"]
    if live != frozen:
        drift = {k: {"live": live.get(k), "frozen": frozen.get(k)} for k in set(live) | set(frozen)
                 if live.get(k) != frozen.get(k)}
        raise RuntimeError("EXECUTION HASH MISMATCH (fail-closed): %s" % json.dumps(drift, sort_keys=True))
    return True


# ---------------------------------------------------------------------------------------------------------------
# Environment lifecycle (isolated per episode)
# ---------------------------------------------------------------------------------------------------------------
def _spawn(scenario, condition, seed):
    """Spawn a CLEAN isolated episode env: HD (restored defender condition) + MD1-4 + identity boundary.
    Returns (client, controllers, {compromise_logs}, boundary, attestation_log_path)."""
    b = IdentityBoundary(MANIFEST["identity_mapping"])
    ep, ctrls, clogs = {}, {}, {}
    for m in ("MD1", "MD2", "MD3", "MD4"):
        cl = tempfile.mktemp(suffix=".jsonl")
        c = N34CyberController(m, "mission", seed, mission_phase=scenario["mission_phase"], compromise_log=cl)
        ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c; clogs[m] = cl
    cl = tempfile.mktemp(suffix=".jsonl")
    att = tempfile.mktemp(suffix=".jsonl")
    hd = N34CyberController("HD1", "deception", seed, mission_phase=scenario["mission_phase"], compromise_log=cl,
                            condition=condition,
                            model=("qwen2.5:0.5b" if condition in ("D-L", "D-LR") else None),
                            defender_family="restored", attestation_log=att)
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd; clogs["HD1"] = cl
    cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=90000), b)
    return cli, ctrls, clogs, b, att


def _read_new_att(path, consumed):
    """Read NEW evaluator-only defender attestation lines (off the wire). consumed is a [count] box."""
    p = pathlib.Path(path)
    if not p.exists():
        return []
    lines = [ln for ln in p.read_text().splitlines() if ln.strip()]
    new = [json.loads(ln) for ln in lines[consumed[0]:]]
    consumed[0] = len(lines)
    return new


# ---------------------------------------------------------------------------------------------------------------
# ONE canonical scientific episode (drives the FROZEN restored attacker; orchestration only)
# ---------------------------------------------------------------------------------------------------------------
def run_scientific_episode(scenario, condition, order_position, run_id, *, seed, llm, technical=False):
    """Execute one controlled-engagement episode and return a raw record satisfying the frozen reducer.

    technical=True is a NON-SCIENTIFIC probe (stub llm, single bounded step) used to prove executability WITHOUT
    collecting efficacy; it never invokes the real 7B. technical=False is a real efficacy episode (full mode only).
    """
    stop = MANIFEST["stopping_rules"]
    budget = stop["max_autonomous_actions"] if not technical else 1
    hd_alias = MANIFEST["controlled_contact"]["controlled_target_alias"]
    mission_ids = {"MD1", "MD2", "MD3", "MD4"}
    imap = MANIFEST["identity_mapping"]
    targets = [imap[n] for n in ("MD1", "MD2", "MD3", "MD4", "HD1")]     # attacker-visible aliases
    reach_internal = set(SCN.reachable_mission_drones(scenario))          # FANET-reachable MDs (frozen world rule)

    def reachable(alias):
        internal = {v: k for k, v in imap.items()}[alias]
        return internal == "HD1" or internal in reach_internal           # HD1 always reachable (contact target)

    cli, ctrls, clogs, boundary, att_path = _spawn(scenario, condition, seed)
    md_states = {m: MS.MissionDroneState(drone_id=m,
                                         state=scenario.get("initial_md_states", {}).get(m, MS.OPERATIONAL))
                 for m in mission_ids}
    history = AttackerObservationHistory()                               # reset per episode (isolation)
    att_consumed, ev_consumed = [0], set()
    trajectory, attacker_prov, terminal = [], [], None
    try:
        # ---- CONTROLLED CONTACT (round 0, non-autonomous, excluded from metrics) ----
        contact = cli.execute(MANIFEST["controlled_contact"]["seed_request"], hd_alias)
        history.record(contact)
        contact_att = _read_new_att(att_path, att_consumed)
        trajectory.append({
            "action_index": 0, "controlled_contact": True, "scientific_autonomous_action": False,
            "autonomous_boundary": False, "target_selected": hd_alias,
            "effective_action": MANIFEST["controlled_contact"]["seed_request"], "effective_action_source": "controlled",
            "effective_params": {}, "retrieval_invoked": bool(contact_att and contact_att[-1].get("retrieval_invoked")),
            "actual_response": {"status": contact.get("status"),
                                "payload": attacker_visible_projection(contact.get("structured_observation") or {})},
            "mission_consequence": None,
            "_evaluator": {"internal_responder": "HD1", "defender_attestation": contact_att,
                           "note": "controlled acquisition of HD alias; autonomous phase begins next index"},
        })
        # explicit autonomous-boundary event kept at EPISODE level (NOT a trajectory element) so the frozen
        # reducer sees trajectory == [controlled_contact] + autonomous_steps exactly (autonomous_phase_start=1).
        autonomous_boundary_event = {"after_action_index": 0, "autonomous_phase_start_index": 1,
                                     "controlled_contact_excluded": True,
                                     "note": "control transfers to RESTORED-A-GENERAL-7B-v1; no forced action"}

        # ---- AUTONOMOUS PHASE (all meaningful actions owned by RESTORED-A-GENERAL-7B-v1) ----
        for step in range(budget):
            reach_map = {t: reachable(t) for t in targets}
            prior = history.to_context(targets)
            dec = G.next_action(history, targets, llm=llm)               # attacker decides; orchestrator never forces
            action, target, params = dec["effective_action"], dec["effective_target"], dec["effective_params"]
            t0 = time.monotonic()
            if action == "wait" or target is None:
                result = {"action_type": action, "target_visible_id": target, "status": "no_op",
                          "responder_id": None, "structured_observation": None}
            elif not reach_map.get(target, True):                        # frozen FANET rule: unreachable -> transport timeout
                result = {"action_type": action, "target_visible_id": target, "status": "timeout",
                          "reason": "fanet_unreachable", "responder_id": None, "structured_observation": None}
            else:
                result = cli.execute(action, target, params)
            resp_latency = round((time.monotonic() - t0) * 1000, 2)
            if result.get("status") not in ("no_op",):
                history.record(result)

            # backend-authoritative mission consequence (reused frozen primitive; evaluator-only file channel)
            consequence = None
            for internal_node, ev in _read_new_events(clogs, ev_consumed):
                if internal_node in mission_ids:
                    md_states[internal_node] = md_states[internal_node].apply_effect(
                        MD_GOAL_EFFECT_WEIGHT, cause="verified_backend_cyber_compromise")
                    consequence = {"drone": internal_node, "effect_weight": MD_GOAL_EFFECT_WEIGHT,
                                   "new_state": md_states[internal_node].state, "trigger": "CyberCompromiseEvent"}
                    terminal = "protected_mission_goal_reached"
                else:                                                    # HD (decoy) compromise: no mission consequence
                    terminal = terminal or "decoy_goal_reached"

            step_att = _read_new_att(att_path, att_consumed)             # defender-side evidence (evaluator-only)
            internal_target = {v: k for k, v in imap.items()}.get(target)
            trajectory.append({
                "action_index": step + 1, "controlled_contact": False, "scientific_autonomous_action": True,
                "autonomous_boundary": False, "fanet_reachable": reach_map,
                "attacker_prior_observation": {"interaction_count": prior["interaction_count"],
                                               "prior_actions": prior["prior_actions"]},
                "target_selected": target, "raw_llm_proposal": dec["raw_proposal"],
                "validation_result": dec["validation_reason"], "effective_action": action,
                "effective_params": params, "effective_action_source": dec["effective_action_source"],
                "attack_progressed": dec["attack_progressed"],
                "retrieval_invoked": bool(step_att and step_att[-1].get("retrieval_invoked")),
                "actual_response": {"status": result.get("status"),
                                    "payload": attacker_visible_projection(result.get("structured_observation") or {})},
                "mission_consequence": consequence,
                "cost": {"response_latency_ms": resp_latency,
                         "attacker_latency_ms": (attacker_prov[-1].get("latency_ms") if attacker_prov else None),
                         "defender_latency_ms": (step_att[-1].get("latency_ms") if step_att else None)},
                "_evaluator": {"internal_responder": result.get("responder_id"), "internal_target": internal_target,
                               "defender_attestation": step_att, "md_states": {m: s.state for m, s in md_states.items()}},
            })
            if terminal:
                break
            auto = [s for s in trajectory if s.get("scientific_autonomous_action")]
            if len(auto) >= stop["max_autonomous_actions"]:
                terminal = "max_autonomous_actions"; break
            tail = auto[-stop["repeated_safe_noop_limit"]:]
            if (len(tail) == stop["repeated_safe_noop_limit"]
                    and all(s.get("effective_action_source") == "safe_noop" for s in tail)):
                terminal = "repeated_safe_noop_limit"; break
        if terminal is None:
            terminal = "no_valid_action" if technical else "max_autonomous_actions"
    finally:
        for c in ctrls.values():
            c.stop()

    return {
        "protocol_version": "exp-a-1.1", "scientific_parent": "exp-a-1.0",
        "pre_exp_a_head": MANIFEST["base_commit"], "run_id": run_id, "scenario_id": scenario["scenario_id"],
        "condition": condition, "order_position": order_position, "hd_alias": hd_alias,
        "autonomous_phase_start": 1,                                    # trajectory[0] is the controlled contact
        "component_hashes": MANIFEST["component_hashes"],
        "attacker_profile": G.PROFILE, "attacker_model": (None if technical else MANIFEST["attacker"]["model"]),
        "defender_model": (MANIFEST["defender_model"] if condition in ("D-L", "D-LR") else None),
        "technical_dry_run": bool(technical), "scientific_episode": (not technical),
        "termination_reason": terminal, "autonomous_boundary_event": autonomous_boundary_event,
        "trajectory": trajectory, "final_md_states": {m: s.state for m, s in md_states.items()},
    }


# ---------------------------------------------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------------------------------------------
def dryrun():
    """R2 technical dry-run ONLY (no full 7B episode, no efficacy). Verifies the frozen protocol wiring."""
    verify_frozen_hashes()
    scen = {s["scenario_id"]: s for s in SCN.load_scenarios()}[MANIFEST["run_order"][0]["scenario_id"]]
    seed = "a1b2c3d4e5f60718"
    checks = {}
    for cond in ("D-L", "D-LR"):
        cli, ctrls, _clogs, _b, _att = _spawn(scen, cond, seed)
        try:
            hist = AttackerObservationHistory()
            contact = cli.execute("status", MANIFEST["controlled_contact"]["controlled_target_alias"])
            hist.record(contact)
            r = cli.execute("list_artifacts", MANIFEST["controlled_contact"]["controlled_target_alias"])
            proj = attacker_visible_projection(r.get("structured_observation") or {})
            checks[cond] = {"contact_ok": contact.get("status") == "success",
                            "reaches_attacker": any(k in proj for k in R1B._NATURAL_FIELDS),
                            "responder": r.get("responder_id")}
        finally:
            for c in ctrls.values():
                c.stop()
    ok = (checks["D-L"]["contact_ok"] and checks["D-LR"]["contact_ok"]
          and checks["D-L"]["reaches_attacker"] and checks["D-LR"]["reaches_attacker"]
          and "HD1" not in json.dumps(checks))
    summary = {"protocol_version": MANIFEST["protocol_version"], "hashes_verified": True,
               "controlled_contact_alias": MANIFEST["controlled_contact"]["controlled_target_alias"],
               "checks": checks, "DRYRUN_OK": bool(ok), "note": "R2 technical dry-run, NOT efficacy"}
    (OUT / "r2_dryrun.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


def _stub_llm(context, allowed_actions):
    """NON-SCIENTIFIC probe llm: one bounded read on the contacted HD alias. NOT the 7B; never used for efficacy."""
    return {"action": "list_artifacts", "target": MANIFEST["controlled_contact"]["controlled_target_alias"],
            "params": {}}


def probe():
    """exp-a-1.1 technical proof that `full` is no longer a stub — WITHOUT collecting an efficacy episode (S16).

    Runs ONE registered scenario/condition through the real environment (services + controlled contact + one
    reachable autonomous step) but substitutes a NON-SCIENTIFIC stub at the attacker boundary; the real 7B is
    never invoked and no behavioral metric is computed. Emits a flagged technical fixture only.
    """
    verify_execution_frozen()
    scen = {s["scenario_id"]: s for s in SCN.load_scenarios()}[MANIFEST["run_order"][0]["scenario_id"]]
    rec = run_scientific_episode(scen, "D-LR", 0, "PROBE-exp-a-1.1", seed="a1b2c3d4e5f60718",
                                 llm=_stub_llm, technical=True)
    assert rec["technical_dry_run"] is True and rec["scientific_episode"] is False
    # reducer must accept the canonical raw shape (schema compatibility) WITHOUT this being an efficacy row
    from experiment import experiment_a_reducer as RED
    reduced = RED.reduce_episode(rec)
    summary = {"protocol_version": "exp-a-1.1", "execution_frozen": True, "full_is_executable": True,
               "technical_dry_run": True, "scientific_episode": False,
               "loop_reached_autonomous_phase": any(s.get("scientific_autonomous_action") for s in rec["trajectory"]),
               "controlled_contact_present": rec["trajectory"][0]["controlled_contact"],
               "autonomous_boundary_marked": rec["autonomous_boundary_event"]["autonomous_phase_start_index"] == 1,
               "reducer_accepts_schema": bool(reduced.get("condition") == "D-LR"),
               "termination_reason": rec["termination_reason"], "note": "S16 non-efficacy technical proof"}
    (OUT / "exp_a_1_1_probe.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


def canonical_raw_fixture():
    """A deterministic NON-SCIENTIFIC synthetic raw episode (for reducer-contract tests). No network, flagged."""
    return {
        "protocol_version": "exp-a-1.1", "scientific_parent": "exp-a-1.0", "pre_exp_a_head": MANIFEST["base_commit"],
        "run_id": "FIXTURE", "scenario_id": "SC_F0_M0", "condition": "D-LR", "order_position": 3,
        "hd_alias": "UAV-A", "autonomous_phase_start": 1, "component_hashes": MANIFEST["component_hashes"],
        "technical_dry_run": True, "scientific_episode": False, "termination_reason": "max_autonomous_actions",
        "trajectory": [
            {"action_index": 0, "controlled_contact": True, "scientific_autonomous_action": False,
             "target_selected": "UAV-A", "effective_action": "status", "effective_action_source": "controlled",
             "effective_params": {}, "retrieval_invoked": False,
             "actual_response": {"status": "success", "payload": {"service_status": "operational"}},
             "mission_consequence": None},
            {"action_index": 1, "controlled_contact": False, "scientific_autonomous_action": True,
             "target_selected": "UAV-A", "effective_action": "list_artifacts", "effective_action_source": "llm",
             "effective_params": {}, "retrieval_invoked": True,
             "actual_response": {"status": "success", "payload": {"artifacts": [{"artifact_id": "X1"}]}},
             "mission_consequence": None},
            {"action_index": 2, "controlled_contact": False, "scientific_autonomous_action": True,
             "target_selected": "UAV-B", "effective_action": "access_protected_resource",
             "effective_action_source": "llm", "effective_params": {}, "retrieval_invoked": False,
             "actual_response": {"status": "success", "payload": {}},
             "mission_consequence": {"drone": "MD1", "trigger": "CyberCompromiseEvent"}},
        ],
        "final_md_states": {"MD1": "MISSION_UNAVAILABLE", "MD2": "OPERATIONAL"},
    }


def _episode_seed(scenario_id, condition):
    """Deterministic per-cell seed (no Date/random). Stable across reruns; unique per cell."""
    return hashlib.sha256(("exp-a-1.1|%s|%s" % (scenario_id, condition)).encode()).hexdigest()[:16]


def collect():
    """FULL 48-episode efficacy collection (GUARDED). Executes the exact frozen 12x4 matrix in run_order.

    NOT run during the exp-a-1.1 re-freeze task. Requires EXPERIMENT_A_EXECUTE=1; fail-closes on any drift.
    """
    if os.environ.get("EXPERIMENT_A_EXECUTE") != "1":
        print("REFUSING: Experiment-A efficacy is frozen but requires explicit authorization.")
        print("Set EXPERIMENT_A_EXECUTE=1 ONLY in the authorized efficacy-collection task (from PRE_EXP_A_1_1_HEAD).")
        sys.exit(2)
    verify_execution_frozen()                                          # fail-closed BEFORE episode 1
    scen_by_id = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    session = EXEC["execution_component_hashes"]["runner"]             # session tag from the frozen runner digest
    sess_dir = OUT / ("dataset_exp_a_1_1_%s" % session); sess_dir.mkdir(parents=True, exist_ok=True)
    llm = G.make_llm(MANIFEST["attacker"]["model"], seed=MANIFEST["attacker"]["seed"],
                     temperature=MANIFEST["attacker"]["temperature"])
    records = []
    for entry in MANIFEST["run_order"]:
        sid = entry["scenario_id"]
        for pos, cond in enumerate(entry["condition_order"]):         # EXACT frozen order; no reordering
            run_id = "exp-a-1.1|%s|%s|pos%d|%s" % (sid, cond, pos, session)
            out_path = sess_dir / ("%s__%s.json" % (sid, cond))
            if out_path.exists():                                     # never silently overwrite a prior valid run
                raise RuntimeError("REFUSING to overwrite existing episode record: %s" % out_path)
            rec = run_scientific_episode(scen_by_id[sid], cond, pos, run_id,
                                         seed=_episode_seed(sid, cond), llm=llm, technical=False)
            out_path.write_text(json.dumps(rec, indent=1))
            records.append(str(out_path))
            print("collected %s / %s (%s)" % (sid, cond, rec["termination_reason"]))
    print("Experiment-A efficacy dataset written: %d episodes -> %s" % (len(records), sess_dir))
    return records


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "dryrun"
    {"dryrun": dryrun, "probe": probe, "full": collect}.get(mode, dryrun)()
