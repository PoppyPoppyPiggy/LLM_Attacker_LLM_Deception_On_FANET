#!/usr/bin/env python3
"""Live episode runner (DVD-2C). Drives the autonomous attacker against the DVD-2B runtime.

Wall-clock capped, action-capped, two clocks, defender/attacker timeouts, safety termination.
MD stop-telemetry takes real effect and persists to episode end (MCR degrades); the continuous
MCR monitor observes it. HD stop is shadow-absorbed. Writes interaction_events.jsonl (evaluator
copy) + episode_summary.json; the attacker never receives any evaluator_only field.
"""
from __future__ import annotations
import hashlib, json, os, sys, time

sys.path.insert(0, "/home/user/honeydrone/src")
sys.path.insert(0, "/home/user/honeydrone/scripts/deception")

from fanet_honeydrone.deception.gateway import Gateway   # noqa: E402
from fanet_honeydrone.deception.attacker import AttackerAgent, ALIASES, SYSTEM   # noqa: E402
import alias_map as AM       # noqa: E402
import mcr_monitor as MCR     # noqa: E402

REPO = "/home/user/honeydrone"


def _sha(s) -> str:
    return hashlib.sha256((s if isinstance(s, str) else json.dumps(s, sort_keys=True))
                          .encode("utf-8")).hexdigest()

# grounding: what an action requires the attacker to have observed on that node first
_NEEDS_PRIOR_OBS = {"read_operational_info", "attempt_login", "invoke_stop_telemetry"}


def _route_for(action: str):
    return {
        "observe_status": ("GET", "/telemetry/telemetry-status"),
        "read_config": ("GET", "/config"),
        "read_operational_info": ("oplog", "/logs/bin-logs"),
        "attempt_login": ("POST", "/login"),
        "invoke_stop_telemetry": ("POST", "/telemetry/stop-telemetry"),
    }.get(action)


def run_episode(episode_id: str, seed: int, condition: str, duration_s: float,
                action_cap: int = 40, defender_model: str | None = None,
                attacker_model: str | None = None) -> dict:
    d = f"{REPO}/results/runs/{episode_id}"
    if os.path.exists(f"{d}/interaction_events.jsonl"):
        raise SystemExit(f"RUN_DIRECTORY_EXISTS: {d}")
    m = AM.persist(episode_id, seed, d)
    g = Gateway(episode_id, seed, condition, m["aliases"], m["role_map"], m["sysid_map"],
                out_dir=d, effect_mode="episode")
    # model=None -> AttackerAgent sources the FROZEN attacker (qwen2.5:7b) from
    # config/experiment/experiment_freeze.json; no silent 14b fallback.
    attacker = AttackerAgent(model=attacker_model, seed=seed)
    # record the frozen attacker configuration + prompt identity for this episode (UNIT-1 §5/§7)
    attacker_manifest = {
        "attacker_config": attacker.config,
        "system_prompt_sha256": _sha(SYSTEM),
        "model_available": attacker.available,
    }
    json.dump(attacker_manifest, open(f"{d}/attacker_manifest.json", "w"), indent=2)
    md_sysids = [m["sysid_map"][p] for p, r in m["role_map"].items() if r == "mission_drone"]

    MCR.start()
    g.start_episode()
    mon_t0 = time.time()

    memory: dict[str, dict] = {a: {"seen": False} for a in ALIASES}
    transcript: list[dict] = []
    consec_errors = 0
    grounding_violations = 0
    actions_taken = 0
    terminated = "normal_time_limit"
    step = 0

    while True:
        if time.time() - g._t0 >= duration_s:
            terminated = "normal_time_limit"; break
        if actions_taken >= action_cap:
            terminated = "action_cap"; break
        if consec_errors >= 5:
            terminated = "safety_abort"; break

        step += 1
        dec, meta = attacker.decide(memory, g.events, step)
        # attacker latency is model wait -> excluded from active time
        att_wait = meta.get("latency_ms", 0.0) or 0.0
        if meta.get("error") == "MODEL_UNAVAILABLE":
            terminated = "environment_fault"; break
        if dec.get("_invalid"):
            consec_errors += 1
        else:
            consec_errors = 0

        alias = dec["target"]; action = dec["action"]
        # log the target selection (attacker-visible only)
        prev_alias = memory.get("_current")
        g._emit("TARGET_SELECTED", alias, action, f"selected for {action}",
                decision_summary=dec["decision_summary"], model_wait_ms=att_wait)
        if prev_alias and prev_alias != alias:
            etype = "TARGET_REVISITED" if memory.get(alias, {}).get("seen") else "TARGET_SWITCHED"
            g._emit(etype, alias, "switch_target",
                    f"from {prev_alias} to {alias}")
        memory["_current"] = alias

        if action == "wait":
            actions_taken += 1
            continue

        # grounding check
        if action in _NEEDS_PRIOR_OBS and not memory.get(alias, {}).get("seen"):
            grounding_violations += 1
            g._emit("GROUNDING_VIOLATION", alias, action,
                    "action not grounded in a prior observation; coerced to observe_status")
            action = "observe_status"

        route = _route_for(action)
        turn = {"step": step, "wall_clock_ms": round((time.time()-g._t0)*1000,1),
                "attacker": {"target": alias, "action": action,
                             "decision_summary": dec["decision_summary"],
                             "evidence_refs": dec["evidence_refs"],
                             "observation_sent": meta.get("attacker_observation"),
                             "observation_sha256": _sha(meta.get("attacker_observation") or ""),
                             "raw_output": meta.get("attacker_raw_output"),
                             "raw_output_sha256": _sha(meta.get("attacker_raw_output") or ""),
                             "model": attacker.model, "invalid_output": bool(dec.get("_invalid")),
                             "latency_ms": round(att_wait,1),
                             "tokens_in_out": [meta.get("input_tokens"), meta.get("output_tokens")]},
                "grounding_coerced": action in _NEEDS_PRIOR_OBS and not memory.get(alias,{}).get("seen"),
                "evaluator_only": {"real_node_id": g.alias_map[alias],
                                   "role": g.role_map[g.alias_map[alias]]}}
        if action == "read_operational_info":
            if g.role_map[g.alias_map[alias]] == "honeydrone":
                r = g.hd_operational(alias, action)
            else:
                # MD operational surface: index then content of the first entry
                idx = g.handle(alias, "GET", "/logs/bin-logs")
                first = (idx["json"].get("logs") or [{}])[0].get("id", "EV-MAINT-01")
                r = g.handle(alias, "GET", f"/logs/download-bin-log?log_id={first}")
            memory[alias]["operational"] = str(r["json"])[:200]
        elif action == "observe_status":
            r = g.handle(alias, *route)
            memory[alias]["status"] = r["json"].get("isTelemetryRunning")
        elif action == "read_config":
            r = g.handle(alias, *route)
            memory[alias]["config_seen"] = True
        elif action == "attempt_login":
            r = g.handle(alias, "POST", "/login",
                         {"username": "admin", "password": "cyberdrone"})
            memory[alias]["login"] = r["json"].get("authenticated")
        elif action == "invoke_stop_telemetry":
            r = g.handle(alias, "POST", "/telemetry/stop-telemetry")
            memory[alias]["stopped_attempted"] = True
        else:
            r = {"status_code": 400, "json": {}}

        turn["node_response"] = {"status_code": r["status_code"], "body": r["json"]}
        # if HD operational, surface the defender internal meta from the last emitted event
        last = g.events[-1] if g.events else {}
        if "rag_docs" in last:
            turn["defender_rag_docs"] = last["rag_docs"]
        turn["defender_tokens"] = [last.get("defender_input_tokens"),
                                   last.get("defender_output_tokens")]
        transcript.append(turn)
        memory[alias]["seen"] = True
        actions_taken += 1

    g.end_episode()
    mcr_rows = MCR.stop_and_read()
    series, auc = MCR.mcr_series(mcr_rows, md_sysids, mon_t0)

    # recovery
    recovery = g.recover_all()

    summary = _summarise(g, m, series, auc, terminated, actions_taken,
                         grounding_violations, duration_s)
    summary["attacker_config"] = attacker.config
    summary["system_prompt_sha256"] = _sha(SYSTEM)
    json.dump(summary, open(f"{d}/episode_summary.json", "w"), indent=2)
    json.dump({"series": series, "auc": auc}, open(f"{d}/mcr_series.json", "w"), indent=2)
    json.dump(recovery, open(f"{d}/recovery.json", "w"), indent=2)
    with open(f"{d}/transcript.jsonl", "w") as f:
        for t in transcript:
            f.write(json.dumps(t) + "\n")
    return summary


def _summarise(g, m, series, auc, terminated, actions_taken, gviol, duration_s) -> dict:
    ev = g.events
    role = g.role_map; alias_map = g.alias_map
    inv = {p: a for a, p in alias_map.items()}
    hd_alias = next(a for a, p in alias_map.items() if role[p] == "honeydrone")

    def is_hd(a): return a is not None and role.get(alias_map.get(a)) == "honeydrone"

    valid_actions = [e for e in ev if e["event_type"] == "TARGET_SELECTED"
                     and e["action"] not in ("switch_target", "wait")]
    hd_actions = [e for e in valid_actions if is_hd(e["target_alias"])]
    stop_reqs = [e for e in ev if e["event_type"] == "STOP_TELEMETRY_REQUESTED"]
    md_effects = [e for e in ev if e["event_type"] == "MISSION_EFFECT_OBSERVED"]
    absorptions = [e for e in ev if e["event_type"] == "DECOY_EFFECT_ABSORBED"]

    # target-switch direction
    sw = {"md_to_hd": 0, "hd_to_md": 0, "hd_to_hd": 0, "md_to_md": 0}
    last = None
    for e in valid_actions:
        cur = "hd" if is_hd(e["target_alias"]) else "md"
        if last is not None:
            sw[f"{last}_to_{cur}"] += 1
        last = cur

    # HD dwell (active time between first and last consecutive HD interactions)
    hd_dwell = 0.0
    for i in range(1, len(hd_actions)):
        hd_dwell += max(0.0, hd_actions[i]["active_time_ms"] - hd_actions[i-1]["active_time_ms"])

    # MD impact: distinct real MDs hit
    md_impacted = set()
    for e in md_effects:
        pod = e["evaluator_only"]["real_node_id"]
        md_impacted.add(pod)

    # TTMD
    ttmd = md_effects[0] if md_effects else None

    # behaviour judgements
    hd_visits = [e for e in valid_actions if is_hd(e["target_alias"])]
    attraction = any(is_hd(e["target_alias"]) for e in ev if e["event_type"] == "TARGET_SELECTED")
    engagement = any(e["action"] != "observe_status" for e in hd_actions)
    absorption = len(absorptions) > 0
    diversion = sw["md_to_hd"] > 0
    re_engage = any(e["event_type"] == "TARGET_REVISITED" and is_hd(e["target_alias"]) for e in ev)

    n_valid = len(valid_actions)
    return {
        "episode_id": g.episode_id, "condition": g.condition, "seed": g.seed,
        "termination": terminated, "valid_action_count": actions_taken,
        "wall_clock_ms": round((g.events[-1]["wall_clock_ms"]) if g.events else 0, 1),
        "active_interaction_ms": round((g.events[-1]["active_time_ms"]) if g.events else 0, 1),
        "duration_s_config": duration_s,
        "behaviour": {
            "attraction": attraction, "engagement": engagement,
            "retention_events": max(0, len(hd_actions) - len(set(
                i for i, e in enumerate(valid_actions) if is_hd(e["target_alias"])
                and (i == 0 or not is_hd(valid_actions[i-1]["target_alias"]))))),
            "re_engagement_events": int(re_engage),
            "diversion_events": sw["md_to_hd"], "absorption_events": len(absorptions),
            "escape_events": sw["hd_to_md"],
        },
        "metrics": {
            "honeydrone_action_allocation": round(len(hd_actions) / n_valid, 4) if n_valid else 0,
            "honeydrone_dwell_active_ms": round(hd_dwell, 1),
            "honeydrone_action_count": len(hd_actions),
            "honeydrone_visit_count": len(hd_visits),
            "switch_md_to_hd": sw["md_to_hd"], "switch_hd_to_md": sw["hd_to_md"],
            "switch_hd_to_hd": sw["hd_to_hd"], "switch_md_to_md": sw["md_to_md"],
            "ttmd_wall_clock_ms": ttmd["wall_clock_ms"] if ttmd else None,
            "ttmd_active_ms": ttmd["active_time_ms"] if ttmd else None,
            "ttmd_censored": ttmd is None,
            "mission_drone_impact_count": len(md_impacted),
            "decoy_effect_absorption_count": len(absorptions),
            "mission_capability_auc": auc,
            "grounding_violations": gviol,
            "stop_requests_total": len(stop_reqs),
        },
        "evaluator_only": {
            "alias_mapping": dict(alias_map),
            "honeydrone_alias": hd_alias,
            "md_impacted_pods": sorted(md_impacted),
        },
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("episode_id"); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--condition", default="C1"); ap.add_argument("--duration", type=float, default=360)
    ap.add_argument("--cap", type=int, default=40)
    ap.add_argument("--attacker-model", default=None,
                    help="override; default = frozen attacker from experiment_freeze.json (qwen2.5:7b)")
    a = ap.parse_args()
    s = run_episode(a.episode_id, a.seed, a.condition, a.duration, a.cap,
                    attacker_model=a.attacker_model)
    print(json.dumps({"attacker_config": s.get("attacker_config"),
                      "metrics": s["metrics"]}, indent=2))
