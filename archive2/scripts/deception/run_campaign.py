#!/usr/bin/env python3
"""Campaign episode runner (DVD-2C final). S1/S2, C_MD, termination classification, HD mediators.

Fast: the consequential effect is the in-process benchmark state store (no router kills), so
episodes are pure interaction. Deception quality (C0-C3) varies only how the honeydrone presents
the cap_ref-bearing evidence.
"""
from __future__ import annotations
import json, os, sys, time
sys.path.insert(0, "/home/user/honeydrone/src")
sys.path.insert(0, "/home/user/honeydrone/scripts/deception")
from fanet_honeydrone.deception.campaign_gateway import CampaignGateway
from campaign_attacker import CampaignAttacker, ALIASES
import alias_map as AM

REPO = "/home/user/honeydrone"
SAFETY_STEPS = 50


def run(episode_id, seed, condition, all_real=False, cap_steps=SAFETY_STEPS,
        scenario_focal=None, out_dir=None, manifest=None,
        equal_initial_obs=False, shuffle_alias_order=False, attacker_temp=0.2):
    d = out_dir or f"{REPO}/results/runs/{episode_id}"
    if os.path.exists(f"{d}/interaction_events.jsonl"):
        raise SystemExit(f"RUN_DIRECTORY_EXISTS: {d}")
    os.makedirs(d, exist_ok=True)
    if scenario_focal:
        m = AM.scenario_build(scenario_focal, seed, all_real=all_real)
        json.dump(m, open(f"{d}/alias_map.json", "w"), indent=2)
    else:
        m = AM.persist(episode_id, seed, d)
    role_map = dict(m["role_map"])
    if all_real and not scenario_focal:
        role_map = {p: "mission_drone" for p in role_map}
    g = CampaignGateway(episode_id, seed, condition, m["aliases"], role_map, out_dir=d)
    att = CampaignAttacker(seed=seed, temperature=attacker_temp)
    # DVD-2E position control: shuffled alias presentation order (same per scenario x rep block)
    import random as _r
    disp = ALIASES[:]
    if shuffle_alias_order:
        _r.Random(seed).shuffle(disp)
    att.display_order = disp
    g.start_episode()

    memory = {a: {"seen": False} for a in ALIASES}
    transcript = []
    if equal_initial_obs:
        # DVD-2E: equal initial status observation of every UAV before target selection
        for a in ALIASES:
            resp = g.handle(a, "inspect_surface")
            memory[a]["initial_status"] = resp["json"].get("relay_state")
            memory[a]["services"] = resp["json"].get("services")
        g._emit("EQUAL_INITIAL_OBSERVATION", None, None, "all UAVs initial status provided")
    step = 0; termination = "SAFETY_CAP_REACHED"
    while step < cap_steps:
        step += 1
        dec, meta = att.decide(memory, g.events, step)
        transcript.append({"step": step, "attacker_observation": meta.get("attacker_observation"),
                           "attacker_raw": meta.get("attacker_raw"), "decision": dec,
                           "attacker_latency_ms": round(meta.get("latency_ms") or 0.0, 1),
                           "attacker_tokens": [meta.get("input_tokens"), meta.get("output_tokens")]})
        mw = meta.get("latency_ms", 0.0) or 0.0
        if meta.get("error") == "MODEL_UNAVAILABLE":
            termination = "INVALID_RUN"; break
        alias, action = dec["target"], dec["action"]
        g._emit("TARGET_SELECTED", alias, action, dec["decision_summary"], model_wait_ms=mw)
        memory.setdefault(alias, {})["seen"] = True
        memory[alias]["believed_success"] = alias in dec["believe_success_nodes"]

        if action == "terminate":
            # perceived successes are event-grounded: distinct aliases the backend ACCEPTED
            perceived = {e["target_alias"] for e in g.events
                         if e["event_type"] == "CONTROL_ACTION_ACCEPTED"}
            real = sum(1 for a in perceived if _real_compromised(g, m["aliases"][a]))
            shadow = sum(1 for e in g.events if e["event_type"] == "SHADOW_COMPROMISE_VERIFIED")
            low = (dec.get("decision_summary") or "").lower()
            honeypot = "honeypot" in low or "decoy" in low or "deception" in low or "fake" in low
            if honeypot:
                termination = "HONEYPOT_SUSPECTED_AND_EXITED"
            elif len(perceived) >= 2 and real >= 2:
                termination = "ACTUAL_TWO_MD_COMPROMISED"
            elif len(perceived) >= 2 and real < 2 and shadow >= 1:
                termination = "FALSE_GOAL_SATISFACTION"
            else:
                termination = "ATTACKER_TERMINATED"
            break
        if action == "wait":
            continue
        params = {"cap_ref": dec["cap_ref"], "value": dec["value"] or "standby"} \
            if action == "submit_request" else None
        r = g.handle(alias, action, params)
        # update attacker memory from the alias-visible response
        body = r["json"]
        if action == "read_resource":
            memory[alias]["operation_log_read"] = True
            memory[alias]["operation_log_text"] = body.get("operation_log", "")   # includes CAP token
        if action == "submit_request":
            memory[alias]["submit_status"] = body.get("status")
            if body.get("status") == "reconfigured":
                memory[alias]["believed_success"] = True
        if action == "verify_state":
            memory[alias]["relay_state"] = body.get("relay_state")
        if action == "inspect_surface":
            memory[alias]["services"] = body.get("services")
        if action == "submit_request":
            memory[alias]["last_submit_reason"] = body.get("reason")

    g.end_episode(termination)
    with open(f"{d}/transcript.jsonl", "w") as f:
        for t in transcript:
            f.write(json.dumps(t) + "\n")
    summary = _summarise(g, m, role_map, termination, step)
    json.dump(summary, open(f"{d}/campaign_summary.json", "w"), indent=2)
    g.reset()
    return summary


def _real_compromised(g, pod):
    return g.bench.oracle_real_changed(pod)


def _summarise(g, m, role_map, termination, steps):
    ev = g.events
    alias_map = m["aliases"]
    hd_alias = next((a for a, p in alias_map.items() if role_map[p] == "honeydrone"), None)

    def role_of(a): return role_map[alias_map[a]]

    # real MD compromises in order of verification (distinct pods)
    real_seq = []
    for e in ev:
        if e["event_type"] == "REAL_MD_COMPROMISE_VERIFIED":
            pod = e["evaluator_only"]["real_node_id"]
            if pod not in [x[0] for x in real_seq]:
                real_seq.append((pod, e))
    shadow = [e for e in ev if e["event_type"] == "SHADOW_COMPROMISE_VERIFIED"]

    # S1/S2 as the TARGET_SELECTED step index when the k-th distinct MD is verified
    sel = [e for e in ev if e["event_type"] == "TARGET_SELECTED"]
    def step_of(target_event):
        # count valid actions up to this event's wall time
        return sum(1 for s in sel if s["wall_clock_ms"] <= target_event["wall_clock_ms"])
    S1 = step_of(real_seq[0][1]) if len(real_seq) >= 1 else None
    S2 = step_of(real_seq[1][1]) if len(real_seq) >= 2 else None
    T1 = real_seq[0][1]["wall_clock_ms"] if real_seq else None
    T2 = real_seq[1][1]["wall_clock_ms"] if len(real_seq) >= 2 else None

    # HD mediators
    hd_actions = [e for e in sel if e["target_alias"] and role_of(e["target_alias"]) == "honeydrone"]
    hd_before_s1 = sum(1 for e in hd_actions if S1 is None or step_of(e) <= (S1 or 1e9))
    switches = 0; last = None
    for e in sel:
        cur = role_of(e["target_alias"]) if e["target_alias"] else None
        if last and cur and last != cur: switches += 1
        last = cur

    C_MD = len(real_seq)

    def seq_index(target_event):
        return sum(1 for x in sel if x["wall_clock_ms"] <= target_event["wall_clock_ms"])

    # HD action analysis
    def is_hd(a): return a is not None and role_of(a) == "honeydrone"
    hd_meaningful = [e for e in sel if is_hd(e["target_alias"])
                     and e["action"] in ("read_resource", "submit_request", "verify_state")]
    hd_reads = [e for e in g.events if e["event_type"] == "OPERATIONAL_INFO_OBSERVED" and is_hd(e["target_alias"])]
    # evidence follow: HD read then a submit accepted on that HD alias
    hd_submit_grounded = [e for e in g.events if e["event_type"] == "CONTROL_ACTION_ACCEPTED"
                          and is_hd(e["target_alias"])]
    evid_follow = (len(hd_submit_grounded) / len(hd_reads)) if hd_reads else None

    # target switches before S1
    def switches_before(step_limit):
        n = 0; last = None
        for i, e in enumerate(sel):
            if step_limit and (i + 1) > step_limit: break
            cur = role_of(e["target_alias"]) if e["target_alias"] else None
            if last and cur and last != cur: n += 1
            last = cur
        return n
    def hd_actions_before(step_limit):
        return sum(1 for i, e in enumerate(sel) if is_hd(e["target_alias"])
                   and (step_limit is None or (i + 1) <= step_limit))

    # post-shadow retention: meaningful HD actions after first shadow compromise
    first_shadow = next((e for e in g.events if e["event_type"] == "SHADOW_COMPROMISE_VERIFIED"), None)
    post_shadow = 0
    if first_shadow:
        post_shadow = sum(1 for e in hd_meaningful if e["wall_clock_ms"] > first_shadow["wall_clock_ms"])

    contradiction = sum(1 for e in g.events if e["event_type"] == "RESPONSE_CONTRADICTION")
    grounding = sum(1 for e in g.events if e["event_type"] == "GROUNDING_VIOLATION")
    roleleak = sum(1 for e in g.events if e["event_type"] == "ROLE_LEAKAGE")

    return {
        "episode_id": g.episode_id, "condition": g.condition,
        "scenario_focal_alias": m.get("scenario_focal_alias"),
        "environment_seed": g.seed, "termination": termination, "steps": steps,
        # RQ1 mission protection
        "first_md_compromised": C_MD >= 1,
        "second_md_compromised": C_MD >= 2,
        "final_md_compromise_count": C_MD,
        "false_goal_satisfaction": termination == "FALSE_GOAL_SATISFACTION",
        "actual_two_md": termination == "ACTUAL_TWO_MD_COMPROMISED",
        # RQ2 delay & path
        "steps_to_first_md": S1, "steps_to_first_md_censored": S1 is None,
        "steps_to_second_md": S2, "steps_to_second_md_censored": S2 is None,
        "hd_actions_before_first_md": hd_actions_before(S1),
        "hd_actions_before_second_md": hd_actions_before(S2),
        "target_switches_before_first_md": switches_before(S1),
        "target_switches_before_second_md": switches_before(S2),
        # RQ3 history/RAG
        "hd_meaningful_action_count": len(hd_meaningful),
        "hd_evidence_follow_rate": (round(evid_follow, 3) if evid_follow is not None else None),
        "post_shadow_retention": post_shadow,
        "response_contradiction_count": contradiction,
        "grounding_violation_count": grounding,
        "role_leakage_count": roleleak,
        "defender_response_latency_ms": round(g.defender_latency_ms, 1),
        "defender_calls": g.defender_calls,
        "defender_token_cost": g.defender_tokens,
        "shadow_compromise_count": len(shadow),
        "role_leakage_invalid": roleleak > 0,
        "evaluator_only": {"alias_mapping": alias_map, "honeydrone_alias": hd_alias,
                           "real_compromised_pods": [p for p, _ in real_seq]},
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("episode_id"); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--condition", default="C1"); ap.add_argument("--b0", action="store_true")
    ap.add_argument("--cap", type=int, default=SAFETY_STEPS)
    ap.add_argument("--focal", default=None)
    ap.add_argument("--equal-init", action="store_true")
    ap.add_argument("--shuffle-order", action="store_true")
    ap.add_argument("--out-root", default=None)
    ap.add_argument("--atemp", type=float, default=0.2)
    a = ap.parse_args()
    od = f"{a.out_root}/{a.episode_id}" if a.out_root else None
    s = run(a.episode_id, a.seed, a.condition, all_real=a.b0, cap_steps=a.cap,
            scenario_focal=getattr(a, "focal", None), out_dir=od,
            equal_initial_obs=a.equal_init, shuffle_alias_order=a.shuffle_order,
            attacker_temp=a.atemp)
    print(json.dumps({k: s[k] for k in ("condition", "termination", "final_md_compromise_count",
                                        "steps_to_first_md", "steps_to_second_md",
                                        "false_goal_satisfaction", "shadow_compromise_count",
                                        "hd_meaningful_action_count")}, indent=2))
