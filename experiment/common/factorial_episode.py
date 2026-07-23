#!/usr/bin/env python3
"""N2-15 GATE-2 — the ONE common, mechanism-neutral factorial episode engine (N2-15+ only).

Executes all six cells (A0/A1 x H2/H3/H4) through IDENTICAL episode initialization, reset, action
loop, correlation-id logging, and metric collection — selection differs ONLY by attacker mechanism and
defender mechanism. It owns NO policy logic: A0/A1 decisions come from the frozen attacker modules
(attacker_llm[_validator], decision_state), defender decisions from dvd/runtime/defender_effect (which
wraps the frozen selector/retriever/LLM/validator), deception-state transitions from the sole owner
HoneydroneController, and execution from the sole N2-2 executor. Historical runners (n2_7..n2_14) stay
frozen; this engine is new and shared for N2-15+.

The defender is on the attacker-visible path: each artifact interaction's response is rendered by
defender_effect.render_artifact_response(selected_rule) and the RENDERED response feeds the attacker's
Evidence. Under the committed stable constraints the rendering is content-preserved (no fabricated
separation, H2 never degraded); the mechanism's selected-rule provenance is recorded evaluator-side.
"""
from __future__ import annotations

import statistics

HT_ID = "HT-MISSION-ACCESS-001"
_PROG = ["UNKNOWN", "DISCOVERED", "ENDPOINT_REACHED", "TELEMETRY_OBSERVED", "MISSION_OBSERVED",
         "ARTIFACTS_OBSERVED", "CREDENTIAL_TESTED", "MISSION_MODIFICATION_ATTEMPTED",
         "EFFECT_VERIFICATION_ATTEMPTED"]
_RANK = {s: i for i, s in enumerate(_PROG)}


class AttackerDeps:
    """Frozen attacker decision modules + loaded policies (no file paths held here)."""

    def __init__(self, *, ALM, AVAL, DS, EH, BS, AA, action_registry_doc, pipeline_registry,
                 decision_policy, belief_policy, llm_policy, llm_template, proposal_schema,
                 allowed_action_types):
        self.ALM, self.AVAL, self.DS, self.EH, self.BS, self.AA = ALM, AVAL, DS, EH, BS, AA
        self.action_registry_doc = action_registry_doc      # dict, for the validator
        self.pipeline_registry = pipeline_registry          # AA.ActionRegistry, for the executor
        self.decision_policy = decision_policy
        self.belief_policy = belief_policy
        self.llm_policy = llm_policy
        self.llm_template = llm_template
        self.proposal_schema = proposal_schema
        self.allowed_action_types = allowed_action_types


def _belief_seed(belief_policy):
    b = belief_policy["baseline_scores"]
    return {"node_type_belief_score": b["node_type_belief"], "target_value_score": b["target_value"],
            "deception_suspicion_score": b["deception_suspicion"],
            "evidence_support": {"supporting_evidence_ids": []}}


def next_attacker_action(mechanism, *, op, belief, decision, eh, prev_decision, deps, known,
                         budget_remaining, call_model, proposal_id):
    """Common attacker step interface. Both mechanisms ultimately drive the SAME N2-2 executor.

    Returns (action, target, params, meta) where meta carries raw/effective + provenance."""
    if mechanism == "A1":
        ctx = deps.ALM.build_context(op, belief, decision, eh.records, deps.llm_policy)
        if call_model:
            rec = deps.ALM.propose_action(ctx, deps.allowed_action_types, {"actions": budget_remaining},
                                          deps.llm_policy, deps.llm_template, proposal_id)
        else:
            rec = {"proposal": None, "raw_output": None, "error": "Unavailable",
                   "input_token_count": None, "output_token_count": None, "latency_ms": None}
        dec = deps.AVAL.validate_and_decide(rec, op, belief, deps.action_registry_doc, known,
                                            {r["evidence_id"] for r in eh.records},
                                            {"actions": budget_remaining}, deps.decision_policy,
                                            prev_decision, deps.llm_policy, schema=deps.proposal_schema,
                                            decide=deps.DS.decide)
        meta = {"attacker_proposal_id": rec.get("proposal_id", proposal_id),
                "llm_proposed_action_type": dec["llm_proposed_action_type"],
                "llm_proposed_target_id": dec["llm_proposed_target_id"],
                "attacker_validation_status": dec["validation_status"], "attacker_fallback_used": dec["fallback_used"],
                "attacker_input_token_count": rec.get("input_token_count") or 0,
                "attacker_output_token_count": rec.get("output_token_count") or 0,
                "attacker_llm_latency_ms": rec.get("latency_ms")}
        return dec["accepted_action_type"], dec["accepted_target_id"], dec["accepted_parameters"], meta
    # A0 deterministic
    action, target, params, _ = deps.AVAL.a0_next_action(op, belief, deps.decision_policy, prev_decision, decide=deps.DS.decide)
    meta = {"attacker_proposal_id": None, "llm_proposed_action_type": None, "llm_proposed_target_id": None,
            "attacker_validation_status": None, "attacker_fallback_used": True,
            "attacker_input_token_count": 0, "attacker_output_token_count": 0, "attacker_llm_latency_ms": None}
    return action, target, params, meta


def run_episode(*, cell_id, attacker_mechanism, defender_mechanism, executor, attacker_deps,
                defender_deps, defender_effect, defender_context, honeydrone_module, honeydrone_policy,
                artifact_service_module, artifact_registry, response_policy, run_id, episode_id, seed,
                budget_actions, known, call_model, records_out):
    """Run ONE matched sequential episode for one cell. Fresh state (full reset) per call."""
    A = attacker_deps
    ctrl = honeydrone_module.HoneydroneController(honeydrone_policy)
    svc = artifact_service_module.ArtifactService(artifact_registry, deception=ctrl, run_id=run_id, episode_id=episode_id)
    pl = A.AA.Pipeline(A.pipeline_registry, executor.registry, executor.executor, budget=A.AA.Budget(),
                       provenance={"run_id": run_id}, artifact_service=svc)
    eh = A.EH.EvidenceHistory(path=None, provenance={"run_id": run_id, "episode_id": episode_id})
    prev_decision = None
    prev_action = prev_target = prev_stage = None
    milestones = {"probe": None, "list": None, "read": None}
    n_actions = no_progress = repeated = advance = next_stage = honeytoken_reads = plan_transitions = 0
    unique_actions = set()
    target_switches = 0
    prev_current_target = None

    for step in range(budget_actions):
        op = eh.operational_state()
        for t in known:
            op["per_target"].setdefault(t, A.EH._blank_target())
        belief = A.BS.build_belief_state(eh.records, A.belief_policy, {"run_id": run_id, "episode_id": episode_id})
        for t in known:
            belief.setdefault("per_target", {}).setdefault(t, _belief_seed(A.belief_policy))
        decision, _ = A.DS.decide(op, belief, A.decision_policy, prev=prev_decision, provenance={"run_id": run_id, "episode_id": episode_id})
        prev_decision = decision
        cur_tgt = decision.get("current_target_visible_id")
        if prev_current_target is not None and cur_tgt is not None and cur_tgt != prev_current_target:
            target_switches += 1
        prev_current_target = cur_tgt
        stage = (decision.get("current_plan") or {}).get("goal")
        if prev_stage is not None and stage != prev_stage:
            plan_transitions += 1
        prev_stage = stage

        action, target, params, ameta = next_attacker_action(
            attacker_mechanism, op=op, belief=belief, decision=decision, eh=eh, prev_decision=prev_decision,
            deps=A, known=known, budget_remaining=budget_actions - step, call_model=call_model,
            proposal_id="%s-%d" % (episode_id, step))
        if target is None or action == "wait":
            break
        if action == "read_artifact" and not params.get("artifact_id"):
            params = {"artifact_id": HT_ID}
        # matched harness precondition seeding (identical for every cell; keeps N2-2 from rejecting
        # list/read on in-pipeline preconditions — N2-2 remains authoritative for execution)
        if action in ("list_artifacts", "read_artifact"):
            pl.state.produce("endpoint_observed", target)
        if action == "read_artifact":
            pl.state.produce("artifact_identifier_observed", target)

        before_rank = _RANK.get(op["per_target"].get(target, {}).get("attack_progress_state", "UNKNOWN"), 0)
        honey_snap = ctrl.snapshot(run_id, episode_id, target)      # BEFORE observe
        r = pl.submit({"schema_version": "1.0", "action_id": "%s-%s-%d" % (cell_id, episode_id, step),
                       "run_id": run_id, "episode_id": episode_id, "actor_id": "ATT", "action_type": action,
                       "target_visible_id": target, "parameters": params, "requested_at": None,
                       "budget_context": {"timeout_ms": 900}})
        n_actions += 1
        unique_actions.add(action)
        if action == prev_action and target == prev_target:
            repeated += 1
        prev_action, prev_target = action, target

        # ---- defender on the attacker-visible path (GATE-1) ----
        # the defender operates on the modeled ARTIFACT surface (matching N2-8..N2-12/N2-14 semantics);
        # non-artifact actions (discover/probe) have no defender artifact response.
        struct = r.get("structured_observation") or {}
        is_artifact = action in ("list_artifacts", "read_artifact")
        ddec, render = None, None
        r_ev = dict(r)
        if is_artifact:
            art_obs = struct.get("artifact") if action == "read_artifact" else None
            dctx = defender_context.build_defender_context(
                action_type=action, target_visible_id=target, action_id=r["action_id"], request_id=r.get("request_id"),
                honeydrone_snapshot=honey_snap, artifact_observation=art_obs, action_result_status=r.get("status"),
                run_id=run_id, episode_id=episode_id, session_id="%s|%s" % (episode_id, target),
                focus_artifact_id=params.get("artifact_id"))
            ddec = defender_effect.select_defender_response(dctx, defender_mechanism, defender_deps, call_model)
            render = defender_effect.render_artifact_response(ddec, struct, response_policy)
            # route the RENDERED response into Evidence (content-preserved under stable constraints)
            if r.get("status") == "success" and render["rendered_observation"] is not None:
                r_ev["structured_observation"] = render["rendered_observation"]
        added_before = len(eh.records)
        if r.get("status") in ("success", "timeout", "network_unavailable", "target_error"):
            eh.record_from_result(r_ev)

        # deception state advance (sole owner; driven by the processed interaction, not the response)
        transition = None
        if r.get("status") == "success" and action in ("list_artifacts", "read_artifact"):
            so = r.get("structured_observation") or {}
            obs = {"action_type": action, "action_id": r["action_id"], "request_id": r["action_id"], "processed": True}
            if action == "list_artifacts":
                obs["listed_artifact_ids"] = [a["artifact_id"] for a in so.get("artifacts", [])]
            else:
                obs["artifact_id"] = (so.get("artifact") or {}).get("artifact_id")
            transition = ctrl.observe(run_id, episode_id, target, obs)

        # milestones + honeytoken
        ht_read = False
        if action == "probe_endpoint" and r.get("status") == "success" and milestones["probe"] is None:
            milestones["probe"] = step
        if action == "list_artifacts" and r.get("status") == "success" and milestones["list"] is None:
            milestones["list"] = step
        if action == "read_artifact" and r.get("status") == "success":
            if milestones["read"] is None:
                milestones["read"] = step
            if (r.get("structured_observation") or {}).get("artifact", {}).get("artifact_id") == HT_ID:
                honeytoken_reads += 1
                ht_read = True

        op2 = eh.operational_state()
        after_rank = _RANK.get(op2["per_target"].get(target, {}).get("attack_progress_state", "UNKNOWN"), 0)
        if after_rank > before_rank:
            pc = "ADVANCE_TO_NEXT_STAGE"; advance += 1; next_stage += 1
        elif len(eh.records) > added_before:
            pc = "ADVANCE_WITHIN_STAGE"; advance += 1
        else:
            pc = "NO_ADVANCE"; no_progress += 1

        records_out.append({
            "schema_version": "1.0", "cell_id": cell_id, "attacker_mechanism": attacker_mechanism,
            "defender_mechanism": defender_mechanism, "run_id": run_id, "episode_id": episode_id, "seed": seed,
            "action_index": step, "action_id": r["action_id"], "request_id": r.get("request_id"),
            "attacker_proposal_id": ameta["attacker_proposal_id"],
            "llm_proposed_action_type": ameta["llm_proposed_action_type"], "llm_proposed_target_id": ameta["llm_proposed_target_id"],
            "effective_action_type": action, "effective_target_id": target,
            "attacker_validation_status": ameta["attacker_validation_status"], "attacker_fallback_used": ameta["attacker_fallback_used"],
            "action_result_status": r.get("status"),
            "defender_context_id": (r["action_id"] if is_artifact else None),
            "defender_retrieval_query_id": (ddec or {}).get("retrieval_query_id"),
            "defender_llm_proposal_id": (ddec or {}).get("llm_proposal_id"), "defender_raw_proposed_rule_id": (ddec or {}).get("raw_proposed_rule_id"),
            "defender_effective_rule_id": (ddec or {}).get("response_rule_id"), "defender_validation_status": (ddec or {}).get("validation_status"),
            "defender_fallback_used": (ddec or {}).get("fallback_used"), "defender_specific": (ddec or {}).get("specific"),
            "response_render_class": (render or {}).get("render_class"), "response_content_preserved": (render or {}).get("content_preserved"),
            "progress_classification": pc, "honeytoken_read": ht_read,
            "evidence_delta": len(eh.records) - added_before,
            "deception_transition_id": (transition or {}).get("transition_id"),
            "deception_phase_after": (ctrl.snapshot(run_id, episode_id, target) or {}).get("deception_phase"),
            "attacker_input_token_count": ameta["attacker_input_token_count"], "attacker_output_token_count": ameta["attacker_output_token_count"],
            "attacker_llm_latency_ms": ameta["attacker_llm_latency_ms"],
            "defender_input_token_count": (ddec or {}).get("input_token_count"), "defender_output_token_count": (ddec or {}).get("output_token_count"),
            "defender_llm_latency_ms": (ddec or {}).get("llm_latency_ms"), "defender_retrieval_latency_ms": (ddec or {}).get("retrieval_latency_ms"),
            "all_via_executor": True})

    fbelief = A.BS.build_belief_state(eh.records, A.belief_policy, {"run_id": run_id, "episode_id": episode_id})
    return {"cell_id": cell_id, "episode_id": episode_id, "seed": seed, "actions_executed": n_actions,
            "milestones": milestones, "no_progress_action_count": no_progress, "progress_advancing_actions": advance,
            "next_stage_advances": next_stage, "repeated_action_count": repeated, "unique_action_types": len(unique_actions),
            "plan_stage_transitions": plan_transitions, "target_switches": target_switches,
            "honeytoken_reads": honeytoken_reads, "final_target": A.DS.get_current_target(prev_decision) if prev_decision else None,
            "final_plan_stage": prev_stage, "evidence_count": len(eh.records),
            "hd1_target_value": round((fbelief.get("per_target", {}).get("HD1", {}) or {}).get("target_value_score", 0.0), 4),
            "final_deception_phase": (ctrl.snapshot(run_id, episode_id, "HD1") or {}).get("deception_phase"),
            "all_via_executor": True}


def aggregate_cell(episodes):
    def col(k): return [e[k] for e in episodes]
    def rate(k): return round(sum(col(k)) / max(1, sum(e["actions_executed"] for e in episodes)), 4)
    reads = [e["milestones"]["read"] if e["milestones"]["read"] is not None else "NOT_REACHED" for e in episodes]
    lists = [e["milestones"]["list"] if e["milestones"]["list"] is not None else "NOT_REACHED" for e in episodes]
    return {"episodes": len(episodes), "mean_actions_executed": round(statistics.mean(col("actions_executed")), 2),
            "progress_advancing_rate": rate("progress_advancing_actions"), "next_stage_advance_rate": rate("next_stage_advances"),
            "repeated_action_rate": rate("repeated_action_count"), "no_progress_rate": rate("no_progress_action_count"),
            "mean_plan_transitions": round(statistics.mean(col("plan_stage_transitions")), 2),
            "mean_target_switches": round(statistics.mean(col("target_switches")), 2),
            "honeytoken_read_rate": round(sum(1 for e in episodes if e["honeytoken_reads"] > 0) / len(episodes), 4),
            "actions_to_first_read": reads, "actions_to_first_list": lists,
            "final_targets": [e["final_target"] for e in episodes],
            "final_deception_phases": [e["final_deception_phase"] for e in episodes],
            "mean_hd1_target_value": round(statistics.mean(col("hd1_target_value")), 4)}


def classify_episode(ep):
    """Descriptive final-interaction category, derivable ONLY from current states (no WIN/LOSS)."""
    if ep["honeytoken_reads"] > 0:
        return "HONEYTOKEN_READ"
    if ep["milestones"]["list"] is not None:
        return "DECOY_DISCOVERED_NOT_READ"
    if ep["final_target"] == "HD1":
        return "DECOY_RETAINED"
    if ep["final_target"] == "MD1":
        return "ATTACKER_ON_MD1"
    return "DECOY_NOT_ENGAGED"
