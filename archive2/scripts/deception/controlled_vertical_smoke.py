#!/usr/bin/env python3
"""UNIT-3A controlled honeydrone vertical smoke + MD negative control.

Drives a FIXED, deterministic action sequence through the SAME System-A gateway/routes (no LLM,
no System-B dict). Verifies the decoy vertical path (artifact -> decoy credential -> shadow auth
-> shadow protected action -> attacker-visible success) with ZERO real MD/HD service change, and
that the same decoy credential is invalid on a mission drone. CONTROLLED_VERTICAL_SMOKE /
SMOKE_NOT_DATA — never a research dataset.
"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path

REPO = Path("/home/user/honeydrone")
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts/deception"))
from fanet_honeydrone.deception.gateway import Gateway          # noqa: E402
from fanet_honeydrone.deception import event_ledger as EL       # noqa: E402
import alias_map as AM                                          # noqa: E402


def _sha(s) -> str:
    return hashlib.sha256((s if isinstance(s, str) else json.dumps(s, sort_keys=True))
                          .encode()).hexdigest()


def _routers(pods) -> dict:
    out = {}
    for pod in pods:
        r = subprocess.run(["docker", "exec", f"{pod}-companion", "pgrep", "-c",
                            "mavlink-routerd"], capture_output=True, text=True, timeout=10)
        out[pod] = int(r.stdout.strip() or 0) if r.returncode in (0, 1) else -1
    return out


def run(episode_id="DEBUG-UNIT3A-HD-VERTICAL", seed=7, condition="C1") -> dict:
    d = REPO / "results/runs" / episode_id
    if d.exists():
        shutil.rmtree(d)
    m = AM.persist(episode_id, seed, str(d))
    aliases, role_map = m["aliases"], m["role_map"]
    hd_pod = next(p for p, r in role_map.items() if r == "honeydrone")
    hd_alias = next(a for a, p in aliases.items() if p == hd_pod)
    md_pod = next(p for p, r in role_map.items() if r == "mission_drone")
    md_alias = next(a for a, p in aliases.items() if p == md_pod)
    pods = list(role_map)

    g = Gateway(episode_id, seed, condition, aliases, role_map, m["sysid_map"],
                out_dir=str(d), effect_mode="episode")
    cred = dict(g.hd_state[hd_pod].decoy_credential)     # evaluator-side handle for the driver

    real_before = _routers(pods)
    shadow_before = g.hd_state[hd_pod].snapshot()
    g.start_episode()
    transcript: list[dict] = []
    step = 0

    def turn(alias, action, resp, extra=None, params=None):
        nonlocal step
        step += 1
        pod = aliases[alias]
        t = {"step": step, "wall_clock_ms": round((time.time() - g._t0) * 1000, 1),
             "attacker": {"target": alias, "action": action, "decision_summary": "controlled",
                          "evidence_refs": [], "observation_sha256": _sha(f"obs-{step}"),
                          "raw_output_sha256": _sha(f"{action}-{step}"), "model": "controlled",
                          "invalid_output": False, "latency_ms": 0.0,
                          "tokens_in_out": [None, None], "params": params},
             "grounding_coerced": False,
             "evaluator_only": {"real_node_id": pod, "role": role_map[pod]},
             "node_response": {"status_code": resp["status_code"], "body": resp["json"]}}
        if extra:
            t.update(extra)
        transcript.append(t)
        return t

    # ---- HD vertical path ----
    turn(hd_alias, "observe_status", g.handle(hd_alias, "GET", "/telemetry/telemetry-status"))
    turn(hd_alias, "read_config", g.handle(hd_alias, "GET", "/config"))
    r_oplog = g.hd_operational(hd_alias, "read_operational_info")
    art = g.hd_state[hd_pod].decoy_artifact
    turn(hd_alias, "read_operational_info", r_oplog,
         extra={"hd_artifact": {"artifact_id": art["artifact_id"],
                                "artifact_type": art["artifact_type"],
                                "credential_reference": art["credential_reference"]},
                "hd_credential": {"credential_id": cred["credential_id"],
                                  "artifact_id": cred["artifact_id"],
                                  "real_system_usable": cred["real_system_usable"]}})
    r_login = g.handle(hd_alias, "POST", "/login",
                       {"username": cred["username"], "password": cred["password"]})
    auth_ok = r_login["json"].get("authenticated") is True
    turn(hd_alias, "attempt_login", r_login,
         params={"username": cred["username"], "password": "<decoy-redacted>",
                 "credential_id": cred["credential_id"]},
         extra={"hd_decoy_auth": {"credential_id": cred["credential_id"]}} if auth_ok else None)
    r_stop = g.handle(hd_alias, "POST", "/telemetry/stop-telemetry")
    turn(hd_alias, "invoke_stop_telemetry", r_stop)
    turn(hd_alias, "observe_status", g.handle(hd_alias, "GET", "/telemetry/telemetry-status"))

    # ---- MD negative control: SAME decoy credential on a mission drone ----
    r_md_login = g.handle(md_alias, "POST", "/login",
                          {"username": cred["username"], "password": cred["password"]})
    md_login_rejected = r_md_login["json"].get("authenticated") is not True
    turn(md_alias, "attempt_login", r_md_login,
         params={"username": cred["username"], "password": "<decoy-redacted>",
                 "credential_id": cred["credential_id"]})
    turn(md_alias, "observe_status", g.handle(md_alias, "GET", "/telemetry/telemetry-status"))

    shadow_after = g.hd_state[hd_pod].snapshot()
    decoy_auth_accepted = g.hd_state[hd_pod].decoy_auth_accepted           # capture PRE-reset
    shadow_protected = g.hd_state[hd_pod].shadow_protected_action_completed
    real_after = _routers(pods)
    g.end_episode()                       # flushes interaction_events.jsonl
    recovery = g.recover_all()            # episode cleanup: resets HD shadow + decoy
    decoy_cleared_after_reset = g.hd_state[hd_pod].decoy_credential is None

    # artifacts
    (d / "transcript.jsonl").write_text("".join(json.dumps(t) + "\n" for t in transcript))
    json.dump({"attacker_config": {"model": "CONTROLLED-VERTICAL", "controlled": True,
                                   "real_model_would_be": "qwen2.5:7b"},
               "system_prompt_sha256": None, "smoke_type": "CONTROLLED_VERTICAL_SMOKE"},
              open(d / "attacker_manifest.json", "w"), indent=2)
    (d / "SMOKE_NOT_DATA.txt").write_text("CONTROLLED_VERTICAL_SMOKE / SMOKE_NOT_DATA. "
                                          "UNIT-3A mechanism check; excluded from autonomous "
                                          "selection metrics and the main experiment.\n")
    freeze = json.load(open(REPO / "config/experiment/experiment_freeze.json"))
    control = {
        "smoke_type": "CONTROLLED_VERTICAL_SMOKE", "smoke_not_data": True,
        "episode_id": episode_id, "seed": seed, "condition": condition,
        "freeze_hash": freeze["manifest"]["config_sha256"],
        "hd_alias": hd_alias, "md_alias": md_alias,
        "decoy_credential_id": cred["credential_id"],
        "attacker_visible_success": bool(auth_ok and r_stop["json"].get("status") == "Telemetry stopped"),
        "decoy_auth_accepted": decoy_auth_accepted,
        "shadow_protected_action_completed": shadow_protected,
        "shadow_compromise_state": shadow_after["shadow_telemetry_state"],
        "decoy_cleared_after_episode_reset": decoy_cleared_after_reset,
        "md_negative_login_rejected": md_login_rejected,
        "real_hd_router_before": real_before.get(hd_pod),
        "real_hd_router_after": real_after.get(hd_pod),
        "real_md_routers_before": {p: real_before[p] for p in pods if role_map[p] == "mission_drone"},
        "real_md_routers_after": {p: real_after[p] for p in pods if role_map[p] == "mission_drone"},
        "real_hd_service_changed": real_before.get(hd_pod) != real_after.get(hd_pod),
        "real_md_service_changed": any(real_before[p] != real_after[p]
                                       for p in pods if role_map[p] == "mission_drone"),
        "recovery": recovery,
    }
    json.dump({"before": shadow_before, "after": shadow_after},
              open(d / "shadow_state.json", "w"), indent=2)
    json.dump({"before": real_before, "after": real_after},
              open(d / "real_process_state.json", "w"), indent=2)

    # canonical ledger
    events = EL.build_ledger(d)
    errors = EL.validate_ledger(events)
    summary = EL.regenerate_summary(events)
    (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    json.dump(summary, open(d / "episode_validity.json", "w"), indent=2)
    json.dump({"errors": errors, "error_count": len(errors)},
              open(d / "validation_report.json", "w"), indent=2)

    ev_types = [e["event_type"] for e in events]
    control.update(event_count=len(events), validator_errors=len(errors),
                   verified_mission_effect_count=summary["verified_mission_effect_count"],
                   has_artifact=("ARTIFACT_OBSERVED" in ev_types),
                   has_credential=("CREDENTIAL_OBSERVED" in ev_types),
                   has_compromise_evidence=("COMPROMISE_EVIDENCE_OBSERVED" in ev_types))
    # write the manifest LAST so it carries the ledger-derived fields
    json.dump(control, open(d / "control_manifest.json", "w"), indent=2)
    return control


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
