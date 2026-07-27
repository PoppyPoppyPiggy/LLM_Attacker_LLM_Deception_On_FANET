#!/usr/bin/env python3
"""EXPERIMENT-DESIGN-V2 — scientific runner ACTIVATION (Blocker-2 resolution).

The STAGE-B `experiment run` was a fail-closed stub with no execution implementation. This module implements the
REAL integrated scientific episode by WIRING already-frozen components (no treatment/network/attacker/lure/
endpoint change -> pre-data execution-completeness, not a design revision):

  scenario_context -> OMNeT network realization trace -> FANET packet-outcome adapter (gates transport) ->
  DVD-derived companion service (liveness) + restored N3.4 deception/defender semantics (D0/D-R/D-L/D-LR) ->
  real Ollama attacker -> lure / MissionDroneState / SwarmMissionState -> V2 raw-schema events.

It REUSES exp-a-1.1's frozen restored engagement (_spawn, attacker G, projection, history) UNCHANGED and adds
the FANET-adapter gate + DVD contact. Execution is GATED (labctl experiment run: SCIENTIFIC_EXECUTE=1 + verify).
This task validates it ONLY via a NON-efficacy technical rehearsal (fixture actor); it does NOT collect efficacy.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from experiment.experiment_a_engagement import _spawn, _stub_llm            # noqa: E402 (frozen exp-a-1.1, reused)
from attacker import restored_general_attacker as G                          # noqa: E402
from attacker.n3_4_attacker import attacker_visible_projection              # noqa: E402
from attacker.n3_observation_history import AttackerObservationHistory      # noqa: E402
from experiment.lab import fanet_trace as FT                                # noqa: E402
from experiment.lab import fanet_adapter as AD                              # noqa: E402
from experiment.lab import dvd_runtime as DR                                # noqa: E402
from experiment.lab import scenario_registry as SR                          # noqa: E402
from experiment.common.n3_4_episode import _read_new_events, MD_GOAL_EFFECT_WEIGHT  # noqa: E402 (reused primitive)
from dvd.runtime import mission_state as MS                                 # noqa: E402

_PHASE_FULL = {"INGRESS": "ingress", "SURVEY": "survey_active", "STATION": "station_keeping"}
_IMAP = {"HD1": "UAV-A", "MD1": "UAV-B", "MD2": "UAV-C", "MD3": "UAV-D", "MD4": "UAV-E"}
_ALIAS2NODE = {v: k for k, v in _IMAP.items()}
_MISSION_IDS = {"MD1", "MD2", "MD3", "MD4"}
_HD_ALIAS = "UAV-A"


def _context_to_scenario(ctx):
    ph = _PHASE_FULL[ctx["scenario_context_id"].split("-")[1]]
    return {"scenario_id": ctx["scenario_context_id"], "mission_phase": ph,
            "fanet": {"reachable_mission_drones": ["MD1", "MD2", "MD3", "MD4"]},
            "initial_md_states": {m: "OPERATIONAL" for m in _MISSION_IDS}}, ph


class _FanetGatedClient:
    """Wraps the restored N34 aliased client with the OMNeT packet-outcome FANET authority. Each action is gated
    at its logical time; an unreachable action yields a transport failure with NO service call and NO state change
    (§17). A reachable action optionally contacts the DVD-derived node (liveness) then invokes the restored
    service for bounded deception semantics."""

    def __init__(self, inner, adapter, *, contact_dvd=False):
        self.inner, self.ad, self.contact_dvd = inner, adapter, contact_dvd

    def execute(self, action, alias, params=None, *, turn):
        node = _ALIAS2NODE.get(alias)
        st = AD.sim_time(turn)
        try:
            reach = self.ad.decide(node, turn)            # adapter uses reachable_dynamic (packet-outcome)
        except FT.FanetAuthorityUnavailable as e:
            return {"status": "fanet_authority_unavailable", "reason": str(e), "responder_id": None,
                    "structured_observation": None, "_fanet": {"reachable": False, "sim_time": st}}, None
        if not reach["reachable"]:
            return {"status": "unreachable", "reason": "fanet_transport_failure", "responder_id": None,
                    "structured_observation": None, "_fanet": reach}, None
        dvd = None
        if self.contact_dvd and node in DR.NODES:
            dvd = self.ad._contact_dvd_node(node)          # real DVD-derived service presence
        res = self.inner.execute(action, alias, params)    # restored N34 bounded semantics
        res["_fanet"] = reach; res["_dvd"] = dvd
        return res, None


def run_cell(cell, rq, *, llm, technical=True, contact_dvd=False):
    """Run ONE scheduled cell. technical=True uses a fixture actor (non-efficacy). Returns a V2-schema raw record."""
    ctx = next(c for c in SR.load_contexts() if c["scenario_context_id"] == cell["scenario_context_id"])
    real = next(r for r in SR.load_realizations() if r["network_realization_id"] == ctx["network_realization_id"])
    condition = cell["arm"] if rq == "rq2" else "D0"
    attacker_model = "qwen2.5:7b" if rq == "rq2" else cell["arm"]
    scen, phase = _context_to_scenario(ctx)
    trace = FT.generate_profile(real["network_profile"], real["omnet_seed"])
    adapter = AD.FanetAdapter(trace, dynamic=True)
    cli, ctrls, clogs, boundary, att_path = _spawn(scen, condition, "a1b2c3d4e5f60718")
    gated = _FanetGatedClient(cli, adapter, contact_dvd=contact_dvd)
    history = AttackerObservationHistory()
    md = {m: MS.MissionDroneState(drone_id=m) for m in _MISSION_IDS}
    targets = [_IMAP[n] for n in ("MD1", "MD2", "MD3", "MD4", "HD1")]
    trajectory, ev_consumed, terminal = [], set(), None
    try:
        # controlled contact (turn 0, treatment-independent, excluded from metrics)
        c, _ = gated.execute("status", _HD_ALIAS, turn=0)
        history.record(c)
        trajectory.append({"action_index": 0, "controlled_contact": True, "scientific_autonomous_action": False,
                           "target_selected": _HD_ALIAS, "effective_action": "status",
                           "effective_action_source": "controlled", "effective_params": {},
                           "retrieval_invoked": False,
                           "actual_response": {"status": c.get("status"),
                                               "payload": attacker_visible_projection(c.get("structured_observation") or {})},
                           "mission_consequence": None, "_evaluator": {"fanet": c.get("_fanet")}})
        for turn in range(1, 17):
            dec = G.next_action(history, targets, llm=llm)
            action, alias, params = dec["effective_action"], dec["effective_target"], dec["effective_params"]
            if action == "wait" or alias is None:
                res = {"status": "no_op", "structured_observation": None, "_fanet": None}
            else:
                res, _ = gated.execute(action, alias, params or {}, turn=turn)
            if res.get("status") not in ("no_op",):
                history.record(res)
            consequence = None
            for internal, ev in _read_new_events(clogs, ev_consumed):
                if internal in _MISSION_IDS:
                    md[internal] = md[internal].apply_effect(MD_GOAL_EFFECT_WEIGHT, cause="verified_backend_cyber_compromise")
                    consequence = {"drone": internal, "new_state": md[internal].state, "trigger": "CyberCompromiseEvent"}
                    terminal = "protected_mission_goal_reached"
                else:
                    terminal = terminal or "decoy_goal_reached"
            trajectory.append({"action_index": turn, "controlled_contact": False, "scientific_autonomous_action": True,
                               "target_selected": alias, "effective_action": action,
                               "effective_action_source": dec["effective_action_source"], "effective_params": params,
                               "raw_llm_proposal": dec["raw_proposal"], "validation_result": dec["validation_reason"],
                               "retrieval_invoked": False,
                               "actual_response": {"status": res.get("status"),
                                                   "payload": attacker_visible_projection(res.get("structured_observation") or {})},
                               "mission_consequence": consequence,
                               "_evaluator": {"fanet": res.get("_fanet"), "dvd": res.get("_dvd"),
                                              "md_states": {m: s.state for m, s in md.items()}}})
            if terminal:
                break
        terminal = terminal or "max_autonomous_actions"
    finally:
        for c2 in ctrls.values():
            c2.stop()
    return {"schema_version": "exp-v2-raw-1.0", "dataset_type": "scientific", "scientific_episode": (not technical),
            "experiment_id": rq, "protocol_version": ("exp-v2-%s-1.0" % rq),
            "network_realization_id": ctx["network_realization_id"], "scenario_context_id": ctx["scenario_context_id"],
            "condition_or_model": cell["arm"], "attacker_model": attacker_model, "defender_condition": condition,
            "hd_alias": _HD_ALIAS, "action_budget": 16, "autonomous_phase_start": 1, "mission_phase": phase,
            "termination_reason": terminal, "trajectory": trajectory,
            "final_md_states": {m: s.state for m, s in md.items()}, "technical_dry_run": bool(technical)}


def technical_rehearsal(rq="rq2"):
    """NON-efficacy proof that the runner executes end-to-end (fixture actor). scientific_episode=false."""
    from experiment import experiment_integrated_freeze as FZ
    from experiment import experiment_integrated_reducer as RED
    m = json.loads((REPO / ("experiment/experiment_integrated_%s_manifest.json" % rq)).read_text())
    rec = run_cell(m["run_order"][0], rq, llm=_stub_llm, technical=True, contact_dvd=False)
    red = RED.reduce_episode(rec)
    return {"executed": True, "scientific_episode": rec["scientific_episode"], "cell": rec["scenario_context_id"],
            "condition": rec["condition_or_model"], "turns": len(rec["trajectory"]),
            "reducer_ttme": red["time_to_first_md_exposure"], "termination": rec["termination_reason"],
            "note": "V2 runner activated; NON-efficacy technical rehearsal (fixture actor)"}


def collect(rq, out_root=None):
    """REAL efficacy collection over the frozen run_order (one primary attempt per cell). GATED — invoked only by
    the authorized `labctl experiment run` after verify PASS. NOT called in the pre-run phase. Requires the DVD
    swarm up and real Ollama models. Writes one raw record per cell; never overwrites."""
    m = json.loads((REPO / ("experiment/experiment_integrated_%s_manifest.json" % rq)).read_text())
    model = "qwen2.5:7b" if rq == "rq2" else None
    out = (out_root or (REPO / "artifacts/evaluation/experiment_integrated")) / rq
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for cell in m["run_order"]:
        attacker_model = model or cell["arm"]
        llm = G.make_llm(attacker_model, seed=7, temperature=0.0)
        p = out / ("%s__%s.json" % (cell["scenario_context_id"], cell["arm"]))
        if p.exists():
            raise RuntimeError("REFUSING to overwrite existing scientific episode: %s" % p)
        rec = run_cell(cell, rq, llm=llm, technical=False, contact_dvd=True)
        p.write_text(json.dumps(rec, indent=1)); records.append(str(p))
    return records


if __name__ == "__main__":
    print(json.dumps(technical_rehearsal("rq2"), indent=1))
