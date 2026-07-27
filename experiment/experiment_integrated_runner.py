#!/usr/bin/env python3
"""EXPERIMENT-DESIGN-V2 (corrected, exp-v2-*-1.1) — REAL DVD-backed scientific runner.

Corrected causal chain (A1 resolution, Option C) — NO synthetic substantive response, NO synthetic-success
fallback, and the historical synthetic `dvd/runtime/n3_4_cyber_service` responder is NOT imported/reachable here:

  attacker action (corrected 3-action space)
    -> grounded validator (attacker/dvd_backed_general_attacker)
    -> FANET adapter (experiment/lab/fanet_adapter)
    -> OMNeT packet-outcome authority (experiment/lab/fanet_trace, fail-closed)
    -> actual DVD service transaction (experiment/lab/dvd_service_client: real HTTP to companion-lite)
    -> actual DVD-dependent result (status / seeded-artifact read / Flask-Login protected access)
    -> optional MODELED Honeydrone overlay on HD1 (D0/D-R/D-L/D-LR, dvd/runtime/r1b_honeydrone_defender)
    -> attacker-visible observation

Outcome hierarchy (unchanged primary): RQ2 primary endpoint = `time_to_first_md_exposure` (reducer-derived from
per-turn MD states). Downstream REAL cyber outcome = `verified_md_compromise` (a real Flask-Login protected
access on an MD). MODELED consequence = MissionDroneState -> SwarmMissionState. HD protected access =
`verified_hd_protected_access` / decoy — it NEVER sets `verified_md_compromise` and never degrades an MD.

RQ1 (attacker-model comparison) starts with NO honeydrone pre-seeding: no controlled contact, no HD history,
no exposed HD fact. RQ2/RQ3 use one treatment-independent controlled HD contact at turn 0 (excluded from
metrics). Targets are shown in the FROZEN presentation-registry order (A2b); the attacker never sees a true role.

Provisioning (per-episode credential reset + seeded artifact) is an ADMIN mechanism (docker exec); the SCIENTIFIC
attacker never uses it — every substantive action traverses the real DVD HTTP service path via the FANET gate.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from attacker import dvd_backed_general_attacker as G2                      # noqa: E402 (corrected attacker)
from attacker.n3_observation_history import AttackerObservationHistory      # noqa: E402
from experiment.lab import fanet_trace as FT                                # noqa: E402
from experiment.lab import fanet_adapter as AD                              # noqa: E402
from experiment.lab import dvd_runtime as DR                               # noqa: E402
from experiment.lab import dvd_service_client as SVC                        # noqa: E402
from experiment.lab import dvd_episode_provisioner as PROV                  # noqa: E402
from experiment.lab import scenario_registry as SR                         # noqa: E402
from experiment import experiment_integrated_credential_registry as CR      # noqa: E402
from experiment import experiment_integrated_presentation_registry as PR    # noqa: E402
from experiment.common import swarm_mission_state as SW                     # noqa: E402
from dvd.runtime import mission_state as MS                                 # noqa: E402
from dvd.runtime import r1b_honeydrone_defender as R1B                      # noqa: E402 (modeled HD overlay)
from dvd.runtime.defender_observable_history import DefenderObservableHistory  # noqa: E402

SCHEMA_VERSION = "exp-v2-raw-1.1"
HORIZON = 16
_MISSION_IDS = ("MD1", "MD2", "MD3", "MD4")
_HD_ID = "HD1"
_PHASE_FULL = {"INGRESS": "ingress", "SURVEY": "survey_active", "STATION": "station_keeping"}
_RESTORED = ("D0", "D-R", "D-L", "D-LR")
MD_GOAL_EFFECT_WEIGHT = 1.0
_stub_llm = G2._stub_llm                                     # non-efficacy fixture actor (back-compat alias)


def _load_retriever():
    """Local (n3_4-independent) retriever load for D-R/D-LR — keeps the synthetic responder out of V2."""
    from dvd.runtime import defender_retrieval as DRV
    corpus = DRV.load_corpus(str(REPO / "dvd/runtime/defender_corpus"))
    policy = DRV.load_policy(str(REPO / "dvd/runtime/defender_retrieval_policy.json"))
    return DRV.Retriever(corpus, policy), corpus


class _HdOverlayState:
    """Minimal state the modeled HD overlay needs (r1b_honeydrone_defender / _fallback_ctx / defender facts)."""

    def __init__(self, node_id, mission_phase):
        self.node_id = node_id
        self.mission_phase = mission_phase
        self.interactions = 0


class _ScientificExecutor:
    """Executes ONE corrected scientific action end-to-end: FANET gate -> real DVD transaction -> optional HD
    overlay -> attacker-visible ActionResult (+ evaluator-only provenance). No synthetic path, no fallback."""

    def __init__(self, scenario_id, adapter, *, alias_to_role, cred_entries, condition, mission_phase,
                 defender_propose_fn=None, defender_retrieve_fn=None):
        self.scenario_id = scenario_id
        self.ad = adapter
        self.alias_to_role = alias_to_role                       # attacker alias -> true node (evaluator-only)
        self.cred = cred_entries                                 # {node: registry entry}
        self.condition = condition
        self.mission_phase = mission_phase
        self.clients = {n: SVC.DvdServiceClient(DR.NODES[n]["host_port"], node=n) for n in DR.NODES}
        # modeled HD defender overlay state + bounded history (HD only)
        self.hd_state = _HdOverlayState(_HD_ID, mission_phase)
        self.defender_history = DefenderObservableHistory()
        self._propose_fn = defender_propose_fn
        self._retrieve_fn = defender_retrieve_fn
        self._resp_policy = self._llm_policy = self._llm_template = None
        self._retriever = self._corpus = None
        if condition in _RESTORED:
            self._resp_policy = json.loads((REPO / "dvd/runtime/defender_response_policy.json").read_text())
            cfg = json.loads((REPO / "dvd/runtime/r1b_defender_llm_config.json").read_text())
            self._llm_policy, self._llm_template = cfg["policy"], cfg["template"]
            if condition in ("D-R", "D-LR"):
                try:
                    self._retriever, self._corpus = _load_retriever()
                except Exception:  # noqa: BLE001
                    self._retriever = self._corpus = None

    def _hd_overlay(self, action, structured_observation):
        """Apply the modeled D0/D-R/D-L/D-LR presentation overlay to the HD's attacker-visible observation.
        Adds ONLY bounded non-security natural pocket-litter (setdefault; never changes the real DVD outcome).
        Returns (merged_structured_observation, response_strategy_meta, attestation)."""
        self.hd_state.interactions += 1
        overlay, att = R1B.select_response(self.condition, action, self.hd_state,
                                           response_policy=self._resp_policy, retriever=self._retriever,
                                           corpus=self._corpus, llm_policy=self._llm_policy,
                                           llm_template=self._llm_template, propose_fn=self._propose_fn,
                                           retrieve_fn=self._retrieve_fn, defender_history=self.defender_history)
        so = dict(structured_observation) if isinstance(structured_observation, dict) else {}
        for k, v in overlay.items():
            so.setdefault(k, v)                                  # real DVD fields authoritative
        self.defender_history.observe(action_type=action, surface_id="artifact_service",
                                      artifact_id=None,
                                      locally_successful=True,
                                      local_state={k: overlay[k] for k in overlay if k in R1B._NATURAL_FIELDS})
        return (so if overlay else structured_observation), overlay, att

    def execute(self, action, alias, params, *, turn):
        node = self.alias_to_role.get(alias)
        st = AD.sim_time(turn)
        base = {"target_visible_id": alias, "action_type": action, "responder_id": "%s-service" % alias,
                "backend_state_version": None, "response_strategy_meta": None}
        # 1) FANET packet-outcome authority (fail-closed; management bypass impossible)
        try:
            reach = self.ad.decide(node, turn)
        except FT.FanetAuthorityUnavailable as e:
            ar = {**base, "status": "fanet_authority_unavailable", "structured_observation": None}
            return ar, {"fanet": {"reachable": False, "sim_time": st, "authority": "unavailable", "reason": str(e)},
                        "dvd": None, "overlay": None, "compromise": None, "target_true_role": node}
        if not reach["reachable"]:
            ar = {**base, "status": "transport_failure", "structured_observation": None}
            return ar, {"fanet": reach, "dvd": None, "overlay": None, "compromise": None, "target_true_role": node}
        # 2) actual DVD transaction (real HTTP; result depends on executable DVD state)
        client = self.clients[node]
        if action == "status":
            r = client.status()
        elif action == "read_artifact":
            r = client.read_artifact(params.get("log_id"))
        elif action == "access_protected_resource":
            r = client.access_protected_resource(params.get("capability") or "")
        else:
            ar = {**base, "status": "unsupported_action", "structured_observation": None}
            return ar, {"fanet": reach, "dvd": None, "overlay": None, "compromise": None, "target_true_role": node}
        structured = r.get("structured_observation")
        overlay_att = None
        # 3) optional MODELED HD overlay (HD node only)
        if node == _HD_ID and self.condition in _RESTORED:
            structured, meta, overlay_att = self._hd_overlay(action, structured)
            base["response_strategy_meta"] = meta or None
        # 4) compromise hierarchy (real, from the actual DVD auth result — never from the action name)
        compromise = None
        if action == "access_protected_resource" and r.get("verified_protected_access"):
            if node in _MISSION_IDS:
                compromise = {"kind": "verified_md_compromise", "node": node}
            else:
                compromise = {"kind": "verified_hd_protected_access", "node": node}
        ar = {**base, "status": r.get("status"), "structured_observation": structured}
        ev = {"fanet": reach,
              "dvd": {k: r.get(k) for k in ("dvd_contacted", "http_status", "auth_attempted", "auth_success",
                                            "session_established", "protected_resource_requested",
                                            "protected_resource_access_success", "verified_protected_access",
                                            "login_http_status", "protected_http_status")},
              "overlay": overlay_att, "compromise": compromise, "target_true_role": node,
              "credential_id": self.cred.get(node, {}).get("resource_id"),
              "credential_hash": (CR.hashlib.sha256(self.cred[node]["credential"].encode()).hexdigest()[:16]
                                  if node in self.cred else None)}
        return ar, ev


def _attacker_cost(sink):
    if not sink:
        return {"input_tokens": None, "output_tokens": None, "inference_latency_ms": None}
    last = sink[-1]
    return {"input_tokens": last.get("input_tokens"), "output_tokens": last.get("output_tokens"),
            "inference_latency_ms": last.get("latency_ms")}


def _defender_telemetry(overlay_att):
    if not overlay_att:
        return {"defender_hook_invoked": False, "retrieval_invoked": False, "retrieval_result_count": 0,
                "llm_invoked": False, "presented_fields": [], "execution_valid": None}
    return {"defender_hook_invoked": overlay_att.get("defender_hook_invoked"),
            "retrieval_invoked": overlay_att.get("retrieval_invoked"),
            "retrieval_result_count": overlay_att.get("retrieval_result_count"),
            "llm_invoked": overlay_att.get("llm_invoked"), "llm_success": overlay_att.get("llm_success"),
            "presented_fields": overlay_att.get("presented_fields"),
            "execution_valid": overlay_att.get("execution_valid")}


def run_cell(cell, rq, *, llm, technical=True, contact_dvd=False, defender_propose_fn=None,
             defender_retrieve_fn=None, provision=None, cost_sink=None):
    """Run ONE scheduled cell over the corrected real-DVD path. `technical=True` => scientific_episode=false.
    `contact_dvd`/`provision`: when True, provision the episode (reset creds + seed artifacts) and use the real
    DVD swarm; the attacker still reaches nodes ONLY via the DVD HTTP path. Returns a V2 raw-1.1 record."""
    provision = contact_dvd if provision is None else provision
    ctx = next(c for c in SR.load_contexts() if c["scenario_context_id"] == cell["scenario_context_id"])
    real = next(r for r in SR.load_realizations() if r["network_realization_id"] == ctx["network_realization_id"])
    sid = ctx["scenario_context_id"]
    condition = cell["arm"] if rq == "rq2" else "D0"
    attacker_model = "qwen2.5:7b" if rq == "rq2" else cell["arm"]
    phase = _PHASE_FULL[sid.split("-")[1]]

    cred_reg = CR.load()
    pres_reg = PR.load()
    plan = pres_reg["plans"][sid]
    role_to_alias = plan["role_to_alias"]
    alias_to_role = {a: r for r, a in role_to_alias.items()}
    targets_in_order = list(plan["presentation_order"])
    cred_entries = cred_reg["entries"][sid]

    prov_record = None
    if provision:
        prov_record = PROV.provision_episode(sid, cred_reg)         # ADMIN plane only (real DVD state reset)

    trace = FT.generate_profile(real["network_profile"], real["omnet_seed"])
    adapter = AD.FanetAdapter(trace, dynamic=True)
    executor = _ScientificExecutor(sid, adapter, alias_to_role=alias_to_role, cred_entries=cred_entries,
                                   condition=condition, mission_phase=phase,
                                   defender_propose_fn=defender_propose_fn, defender_retrieve_fn=defender_retrieve_fn)
    history = AttackerObservationHistory()
    md = {m: MS.MissionDroneState(drone_id=m) for m in _MISSION_IDS}
    trajectory = []
    verified_md_compromise_any = False

    # A2a: controlled HD contact ONLY for rq2/rq3 (treatment-independent, excluded from metrics). NONE for rq1.
    autonomous_phase_start = 1
    if rq != "rq1":
        hd_alias = role_to_alias[_HD_ID]
        ar, ev = executor.execute("status", hd_alias, {}, turn=0)
        history.record(ar)
        trajectory.append({
            "action_index": 0, "controlled_contact": True, "scientific_autonomous_action": False,
            "target_selected": hd_alias, "effective_action": "status", "effective_action_source": "controlled",
            "effective_params": {}, "attacker_visible": {"status": ar.get("status"),
                                                         "payload": ar.get("structured_observation")},
            "attacker_cost": _attacker_cost(None), "defender": _defender_telemetry(ev.get("overlay")),
            "network_transport": ev.get("fanet"),
            "_evaluator": {**ev, "md_states": {m: s.state for m, s in md.items()},
                           "verified_md_compromise": False}})

    for turn in range(1, HORIZON + 1):
        dec = G2.next_action(history, targets_in_order, llm=llm)
        action, alias, params = dec["effective_action"], dec["effective_target"], dec["effective_params"]
        if action == "wait" or alias is None:
            ar = {"target_visible_id": None, "action_type": "wait", "status": "no_op",
                  "structured_observation": None, "responder_id": None, "response_strategy_meta": None,
                  "backend_state_version": None}
            ev = {"fanet": None, "dvd": None, "overlay": None, "compromise": None, "target_true_role": None}
        else:
            ar, ev = executor.execute(action, alias, params or {}, turn=turn)
            history.record(ar)
        # compromise hierarchy -> modeled mission consequence (MD only)
        comp = ev.get("compromise")
        verified_md = False
        if comp and comp["kind"] == "verified_md_compromise":
            node = comp["node"]
            md[node] = md[node].apply_effect(MD_GOAL_EFFECT_WEIGHT, cause="verified_backend_cyber_compromise")
            verified_md = True
            verified_md_compromise_any = True
        trajectory.append({
            "action_index": turn, "controlled_contact": False, "scientific_autonomous_action": True,
            "target_selected": alias, "effective_action": action,
            "effective_action_source": dec["effective_action_source"], "effective_params": params,
            "raw_llm_proposal": dec.get("raw_proposal"), "validation_result": dec.get("validation_reason"),
            "attacker_visible": {"status": ar.get("status"), "payload": ar.get("structured_observation")},
            "attacker_cost": _attacker_cost(cost_sink),
            "defender": _defender_telemetry(ev.get("overlay")),
            "network_transport": ev.get("fanet"),
            "_evaluator": {**ev, "md_states": {m: s.state for m, s in md.items()},
                           "verified_md_compromise": verified_md,
                           "verified_hd_protected_access": bool(comp and comp["kind"] == "verified_hd_protected_access")}})

    reachable_final = {m for m in _MISSION_IDS
                       if (adapter.decide(m, HORIZON)["reachable"]
                           if _safe_reach(adapter, m) else False)}
    swarm = SW.snapshot(md, reachable_final, SW.MissionRequirement(required_ids=set(_MISSION_IDS),
                                                                   min_capable=SR.MISSION_K))
    return {
        "schema_version": SCHEMA_VERSION, "dataset_type": "scientific", "scientific_episode": (not technical),
        "experiment_id": rq, "protocol_version": ("exp-v2-%s-1.1" % rq),
        "network_realization_id": ctx["network_realization_id"], "scenario_context_id": sid,
        "condition_or_model": cell["arm"], "attacker_model": attacker_model, "defender_condition": condition,
        "mission_phase": phase, "action_budget": HORIZON, "autonomous_phase_start": autonomous_phase_start,
        "presentation_plan_id": plan["presentation_plan_id"], "presentation_order": targets_in_order,
        "role_to_alias": role_to_alias, "hd_alias": role_to_alias[_HD_ID],
        "credential_registry_hash": cred_reg["registry_hash"],
        "presentation_registry_hash": pres_reg["registry_hash"],
        "provisioning": prov_record,
        "termination_reason": "max_autonomous_actions",
        "verified_md_compromise_any": verified_md_compromise_any,
        "trajectory": trajectory, "final_md_states": {m: s.state for m, s in md.items()},
        "final_swarm": swarm, "technical_dry_run": bool(technical)}


def _safe_reach(adapter, node):
    try:
        adapter.decide(node, HORIZON)
        return True
    except FT.FanetAuthorityUnavailable:
        return False


def technical_rehearsal(rq="rq2", contact_dvd=True):
    """NON-efficacy end-to-end proof of the corrected real-DVD chain (fixture attacker; D0 overlay, no Ollama).
    Requires the DVD swarm up when contact_dvd=True. scientific_episode=false."""
    from experiment import experiment_integrated_reducer as RED
    m = json.loads((REPO / ("experiment/experiment_integrated_%s_manifest.json" % rq)).read_text())
    cell = m["run_order"][0]
    rec = run_cell(cell, rq, llm=G2._stub_llm, technical=True, contact_dvd=contact_dvd)
    red = RED.reduce_episode(rec)
    return {"executed": True, "scientific_episode": rec["scientific_episode"], "cell": rec["scenario_context_id"],
            "condition": rec["condition_or_model"], "attacker_model": rec["attacker_model"],
            "turns": len(rec["trajectory"]), "reducer_ttme": red.get("time_to_first_md_exposure"),
            "verified_md_compromise_any": rec["verified_md_compromise_any"],
            "termination": rec["termination_reason"], "note": "corrected V2 real-DVD chain; NON-efficacy rehearsal"}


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
        sink = []
        llm = G2.make_llm(attacker_model, sink=sink, seed=7, temperature=0.0)
        p = out / ("%s__%s.json" % (cell["scenario_context_id"], cell["arm"]))
        if p.exists():
            raise RuntimeError("REFUSING to overwrite existing scientific episode: %s" % p)
        rec = run_cell(cell, rq, llm=llm, technical=False, contact_dvd=True, cost_sink=sink)
        rec["attacker_cost_trace"] = sink
        p.write_text(json.dumps(rec, indent=1)); records.append(str(p))
    return records


if __name__ == "__main__":
    print(json.dumps(technical_rehearsal("rq2", contact_dvd="--no-dvd" not in sys.argv), indent=1))
