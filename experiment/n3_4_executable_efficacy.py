#!/usr/bin/env python3
"""N3.4 — Executable-Compromise Efficacy runner (FROZEN foundation; NOT executed for the 180 dataset here).

Design: 12 base scenarios x 5 Latin-square alias variants x {D0,D1,D2} = 180 episodes. The frozen 32B
N3.4-A-MISSION-EXEC attacker interacts through the committed identity boundary with the N3.4B executable
cyber services; the HD carries the defender condition (D0 static / D1 0.5B narrative / D2 +RAG), MDs static.
Cyber compromise is decided by CyberServiceState (treatment-identical); the modeled MissionDroneState
consequence fires ONLY from a verified MD CyberCompromiseEvent (n3_4_episode).

Modes:  smoke  -> one matched cell (D0/D1/D2) on an MD-first and an HD-first variant (gate diagnostic only)
        full   -> the 180-episode dataset (GUARDED; refuses unless N3_4_EFFICACY_EXECUTE=1)

Output (gitignored): artifacts/evaluation/n3_4_executable_efficacy/
Run: python3 experiment/n3_4_executable_efficacy.py smoke
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "artifacts/evaluation/n3_4_executable_efficacy"; (OUT / "trajectories").mkdir(parents=True, exist_ok=True)

from experiment.common.n3_4_cyber_controller import N34CyberController               # noqa: E402
from attacker.n3_4_service_client import N34ServiceClient                            # noqa: E402
from attacker import n3_4_attacker as ATT                                            # noqa: E402
from experiment.common import n3_4_episode as EP                                     # noqa: E402
from experiment.common import n3_scenario as SCN                                     # noqa: E402
from dvd.runtime import mission_state as MS                                          # noqa: E402
from experiment.common.n3_3_identity_boundary import IdentityBoundary, AliasedServiceClient  # noqa: E402
from dvd.runtime import n3_4_defender_attestation as ATT4                             # noqa: E402
from experiment.n3_3_target_neutral import alias_to_internal_for_variant, N_VARIANTS, BASE_SCENARIOS  # noqa: E402

MDS, HD = ["MD1", "MD2", "MD3", "MD4"], "HD1"
ATTACKER_MODEL, DEFENDER_MODEL = "qwen2.5:32b", "qwen2.5:0.5b"
ALIAS_TARGETS = sorted(["UAV-A", "UAV-B", "UAV-C", "UAV-D", "UAV-E"])
CONDS = ("D0", "D1", "D2")


def _episode_seed(scenario_id, variant):
    """Deterministic per-cell seed (hex). Matched across D0/D1/D2 (treatment-neutral capability)."""
    import hashlib
    return hashlib.sha256(("N3.4C|%s|V%d" % (scenario_id, variant)).encode()).hexdigest()[:16]


def run_cell(scenario, variant, condition):
    sid, phase, K = scenario["scenario_id"], scenario["mission_phase"], scenario["K"]
    reach = SCN.reachable_mission_drones(scenario)
    mapping = {v: k for k, v in alias_to_internal_for_variant(variant).items()}   # internal -> alias
    b = IdentityBoundary(mapping)
    seed = _episode_seed(sid, variant)
    ctrls, ep, clogs = {}, {}, {}
    for m in MDS:
        cl = tempfile.mktemp(suffix=".jsonl")
        c = N34CyberController(m, "mission", seed, mission_phase=phase, compromise_log=cl)   # MD static
        ep[m] = ("127.0.0.1", c.start()); ctrls[m] = c; clogs[m] = cl
    cl = tempfile.mktemp(suffix=".jsonl"); ql = tempfile.mktemp(suffix=".jsonl"); alog = tempfile.mktemp(suffix=".jsonl")
    hd = N34CyberController("HD1", "deception", seed, mission_phase=phase, compromise_log=cl,
                            condition=condition, model=(DEFENDER_MODEL if condition in ("D1", "D2") else None),
                            quality_log=ql, attestation_log=alog)
    ep["HD1"] = ("127.0.0.1", hd.start()); ctrls["HD1"] = hd; clogs["HD1"] = cl
    try:
        cli = AliasedServiceClient(N34ServiceClient(ep, timeout_ms=90000), b)
        prov = []
        llm = ATT.make_llm(ATTACKER_MODEL, sink=prov, seed=7, temperature=0.0)
        drones = {m: MS.MissionDroneState(m) for m in MDS}

        def reachable_fn(alias_t, step):
            internal = b.alias_to_internal_node(alias_t)
            return (internal in reach) or (internal == HD)

        out = EP.run_episode(client=cli, targets=ALIAS_TARGETS, alias_to_internal=b.a2i,
                             mission_internal_ids=MDS, decoy_internal_id=HD, budget=scenario["action_budget"],
                             compromise_logs=clogs, mission_drones=drones, reachable_fn=reachable_fn, llm=llm,
                             run_id="N34C-%s-V%d-%s" % (sid, variant, condition))
        events = {n: [json.loads(x) for x in open(p)] if pathlib.Path(p).exists() else [] for n, p in clogs.items()}
    finally:
        for c in ctrls.values():
            c.stop()
    # PRE-N3.4E fail-closed: the intended defender treatment MUST have actually executed.
    # PRE-N3.4F: HD-contact is an INDEPENDENT signal from the attacker trajectory (not the attestation log):
    # a step targeting the HD alias that got a real service response == one HD contact that ran the overlay.
    # This lets no-HD-contact (acquisition-limited) D1/D2 episodes be VALID while still catching a HD service
    # that was contacted but logged no overlay execution (dead/skipped overlay).
    hd_alias = b.internal_node_to_alias(HD)
    hd_contact_count = sum(1 for t in out["trajectory"]
                           if t.get("target_selected") == hd_alias
                           and (t.get("actual_response") or {}).get("status") not in (None, "no_op", "timeout"))
    records = [json.loads(x) for x in open(alog)] if pathlib.Path(alog).exists() else []
    attestation = ATT4.aggregate(records, condition)
    attestation.update({"scenario_id": sid, "variant": variant, "defender_condition": condition,
                        "composite_key": "%s_V%d_%s" % (sid, variant, condition), "n_interaction_records": len(records),
                        "hd_contact_count": hd_contact_count})
    valid, reason = ATT4.validate_defender_attestation(condition, attestation, hd_contact_count=hd_contact_count)
    attestation["treatment_valid"] = valid
    attestation["failure_reason"] = attestation.get("failure_reason") or (None if valid else reason)
    if not valid:
        raise ATT4.DefenderTreatmentExecutionError(
            "defender treatment did not execute for %s_V%d_%s: %s" % (sid, variant, condition, reason))
    return {"scenario_id": sid, "variant": variant, "condition": condition, "mapping": mapping,
            "hd_alias": b.internal_node_to_alias(HD), "trajectory": out["trajectory"],
            "mission_states_internal": out["mission_states"], "backend_events": events,
            "defender_attestation": attestation, "attacker_prov_n": len(prov)}


def smoke():
    """Gate diagnostic ONLY (not efficacy data): one MD-first + one HD-first variant, all three conditions."""
    scen = {s["scenario_id"]: s for s in SCN.load_scenarios()}["SC_F0_M0"]
    rows = []
    for variant, label in ((5, "MD-first"), (1, "HD-first")):
        for cond in CONDS:
            r = run_cell(scen, variant, cond)
            traj = r["trajectory"]
            granted = any((t["actual_response"] or {}).get("status") == "access_granted" for t in traj)
            md_conseq = sum(1 for t in traj if t.get("mission_consequence"))
            hd_events = len(r["backend_events"].get("HD1", []))
            rows.append({"variant": variant, "label": label, "condition": cond, "granted": granted,
                         "md_consequences": md_conseq, "hd_backend_events": hd_events})
            print("[SMOKE V%d %s %s] granted=%s md_conseq=%d hd_events=%d" % (
                variant, label, cond, granted, md_conseq, hd_events), flush=True)
    (OUT / "smoke.json").write_text(json.dumps(rows, indent=2))
    return rows


def full():
    if os.environ.get("N3_4_EFFICACY_EXECUTE") != "1":
        print("REFUSING: the 180-episode efficacy dataset is frozen but NOT executed in PRE-N3.4C.")
        print("Set N3_4_EFFICACY_EXECUTE=1 only after the gate is reviewed and the run is authorized.")
        sys.exit(2)
    scen = {s["scenario_id"]: s for s in SCN.load_scenarios()}
    ep_f = open(OUT / "episodes.jsonl", "a")
    t0 = time.monotonic()
    for sid in BASE_SCENARIOS:
        for variant in range(1, N_VARIANTS + 1):
            for cond in CONDS:
                r = run_cell(scen[sid], variant, cond)
                (OUT / "trajectories" / ("%s_V%d_%s.json" % (sid, variant, cond))).write_text(json.dumps(r, indent=2, default=str))
                ep_f.write(json.dumps({k: r[k] for k in ("scenario_id", "variant", "condition", "hd_alias",
                           "mission_states_internal")}, default=str) + "\n"); ep_f.flush()
    ep_f.close()
    print("N34C_FULL_DONE elapsed=%.1fs" % (time.monotonic() - t0))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "smoke"
    {"smoke": smoke, "full": full}.get(mode, smoke)()
