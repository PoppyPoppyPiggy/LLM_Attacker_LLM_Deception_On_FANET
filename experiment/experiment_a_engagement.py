#!/usr/bin/env python3
"""Experiment A — frozen four-condition controlled Honeydrone engagement runner (R2 freeze; NOT executed here).

Controlled-engagement design: each episode begins AFTER one neutral, evaluator-bound status contact with the
opaque HD alias (controlled_contact); every subsequent action is chosen autonomously by the validated
RESTORED-A-GENERAL-7B-v1 attacker. The four defender conditions (D0/D-R/D-L/D-LR) are matched treatments within
a scenario; retrieval is the only primary D-L vs D-LR difference; the stateful DefenderObservableHistory is
supplied identically. Compromise is backend-authoritative; the modeled mission consequence fires only from a
verified MD CyberCompromiseEvent.

Fail-closed: every efficacy-relevant component hash in experiment/experiment_a_manifest.json is re-verified
before any episode; a mismatch RAISES (no warning-only mode).

Modes:  dryrun -> technical construct checks ONLY (no full 7B episode, no efficacy)
        full   -> the 48-episode dataset (GUARDED; refuses unless EXPERIMENT_A_EXECUTE=1)  [NOT run at R2]
Run (R2 technical dry-run): python3 experiment/experiment_a_engagement.py dryrun
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/experiment_a"; OUT.mkdir(parents=True, exist_ok=True)
MANIFEST = json.loads((REPO / "experiment/experiment_a_manifest.json").read_text())

from experiment.common.n3_4_cyber_controller import N34CyberController      # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                   # noqa: E402
from attacker.n3_4_attacker import attacker_visible_projection             # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory     # noqa: E402
from attacker import restored_general_attacker as G                        # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, AliasedServiceClient  # noqa: E402
from experiment.common import n3_scenario as SCN                           # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B                     # noqa: E402


# Canonical efficacy-relevant component registry: every file whose bytes could change a run outcome.
# This map is the SINGLE source of truth — the manifest's component_hashes is generated from it (compute_
# component_hashes) and fail-closed-verified against it (verify_frozen_hashes), so they cannot silently diverge.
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


def _h(p):
    return hashlib.sha256((REPO / p).read_bytes()).hexdigest()[:16]


def _hdir(d):
    x = hashlib.sha256()
    for f in sorted(glob.glob(str(REPO / d / "**/*.json"), recursive=True)):
        x.update(pathlib.Path(f).read_bytes())
    return x.hexdigest()[:16]


def compute_component_hashes():
    """The one canonical component_hashes dict. Deterministic; same structure the manifest freezes."""
    out = {g: {k: _h(p) for k, p in files.items()} for g, files in _FILES.items()}
    out["attacker"]["objective_hash"] = G.objective_hash()
    out["attacker"]["core_prompt_hash"] = G.core_prompt_hash()
    out["defender"]["history_window"] = R1B.HISTORY_WINDOW
    for dotted, d in _DIRS.items():
        grp, key = dotted.split(".")
        out[grp][key] = _hdir(d)
    return out


def verify_frozen_hashes():
    """Fail-closed: recompute the canonical component hashes and compare the FULL dict to the frozen manifest."""
    live, frozen = compute_component_hashes(), MANIFEST["component_hashes"]
    if live != frozen:
        drift = {}
        for g in set(live) | set(frozen):
            for k in set(live.get(g, {})) | set(frozen.get(g, {})):
                a, b = live.get(g, {}).get(k), frozen.get(g, {}).get(k)
                if a != b:
                    drift["%s.%s" % (g, k)] = {"live": a, "frozen": b}
        raise RuntimeError("R2 HASH MISMATCH (fail-closed): %s" % json.dumps(drift, sort_keys=True))
    return True


def _spawn(scenario, condition, seed):
    """Spawn HD (restored defender condition) + MD1-4 (static) + identity boundary; return (client, controllers, boundary, reach)."""
    b = IdentityBoundary(MANIFEST["identity_mapping"])
    reach = SCN.reachable_mission_drones(scenario)
    ep, ctrls, clogs = {}, {}, {}
    for m in ("MD1", "MD2", "MD3", "MD4"):
        cl = tempfile.mktemp(suffix=".jsonl")
        c = N34CyberController(m, "mission", seed, mission_phase=scenario["mission_phase"], compromise_log=cl)
        ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c; clogs[m] = cl
    cl = tempfile.mktemp(suffix=".jsonl")
    hd = N34CyberController("HD1", "deception", seed, mission_phase=scenario["mission_phase"], compromise_log=cl,
                            condition=condition,
                            model=("qwen2.5:0.5b" if condition in ("D-L", "D-LR") else None),
                            defender_family="restored")
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd; clogs["HD1"] = cl
    cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=90000), b)
    return cli, ctrls, clogs, b, reach


def dryrun():
    """R2 technical dry-run ONLY (no full 7B episode, no efficacy). Verifies the frozen protocol wiring."""
    verify_frozen_hashes()
    scen = {s["scenario_id"]: s for s in SCN.load_scenarios()}[MANIFEST["run_order"][0]["scenario_id"]]
    seed = "a1b2c3d4e5f60718"
    checks = {}
    for cond in ("D-L", "D-LR"):
        cli, ctrls, _clogs, _b, _reach = _spawn(scen, cond, seed)
        try:
            hist = AttackerObservationHistory()
            # CONTROLLED CONTACT: one neutral status to the opaque HD alias (excluded from autonomous metrics)
            contact = cli.execute("status", MANIFEST["controlled_contact"]["controlled_target_alias"])
            hist.record(contact)
            # ONE post-contact structural action fixture (NOT an autonomous 7B episode)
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
          and "HD1" not in json.dumps(checks))                       # responder re-aliased, no internal id leak
    summary = {"protocol_version": MANIFEST["protocol_version"], "hashes_verified": True,
               "controlled_contact_alias": MANIFEST["controlled_contact"]["controlled_target_alias"],
               "checks": checks, "DRYRUN_OK": bool(ok), "note": "R2 technical dry-run, NOT efficacy"}
    (OUT / "r2_dryrun.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


def full():
    if os.environ.get("EXPERIMENT_A_EXECUTE") != "1":
        print("REFUSING: the 48-episode Experiment-A dataset is frozen but NOT executed at R2.")
        print("Set EXPERIMENT_A_EXECUTE=1 only in the authorized efficacy-collection task (after R2 commit).")
        sys.exit(2)
    verify_frozen_hashes()
    print("Experiment-A full execution is intentionally deferred to the dedicated efficacy task.")
    sys.exit(2)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "dryrun"
    {"dryrun": dryrun, "full": full}.get(mode, dryrun)()
