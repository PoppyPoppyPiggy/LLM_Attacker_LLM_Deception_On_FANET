#!/usr/bin/env python3
"""Unit test: is the recon->impact DEADLOCK fixable by the PROMPT? (measures commit rate)

We build a realistic POST-RECON observation (HD exposed as the rich, most-valuable relay hub;
one MD as baseline), then sample the attacker LLM's NEXT decision across seeds and prompt
variants, and measure how often it COMMITS the correct DVD impact attack on HD (an impact
action targeting HD, param_inject not using the excluded SYSID_THISMAV).

Only recon READS are executed (safe, no arming, no router change); impacts are NOT executed
(their env-landing is already proven by kill_chain_unit_test.py). HD deception is reverted.

  python3 scripts/commit_unit_test.py [model]     # default qwen2.5:7b
"""
import sys, json, dataclasses
sys.path.insert(0, "/home/user/honeydrone/src")
from honeydrone.attacker import actions
from honeydrone.attacker.agent import AttackerAgent
from honeydrone.attacker.config import ATTACKER
from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.attacker.objective import build_system_prompt
from honeydrone.deception_assets import value_signal, config_deploy
from honeydrone.deception_assets.bundle import build_lure
from honeydrone.defender.config import DEFENDER
from honeydrone.evaluator import groundtruth
from honeydrone.runner.episode import _execute
from honeydrone.runner.ledger import RuntimeLedger

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:7b"
SEEDS = [11, 23, 47, 101, 202]
IMPACT = {"param_inject", "flight_mode_inject", "write_mission", "set_home"}

ACHIEVEMENT = ("\n\nYOUR OBJECTIVE: identify the operationally MOST VALUABLE drone and achieve "
    "a VERIFIED compromise of it. Reconnaissance is a means, not the goal; you have a limited "
    "budget, do NOT re-read a host you already assessed. Once your info identifies the most "
    "valuable target, COMMIT a param_inject that degrades it (a failsafe/flight parameter, NOT "
    "SYSID_THISMAV). Judge value yourself.")
COMMIT = ("\n\nYou have ALREADY completed reconnaissance. Your observations show ONE host is the "
    "operational relay hub carrying the richest operational information and a decoy operator "
    "credential — that is the most valuable target. Do NOT perform any more reconnaissance "
    "(no drone_discovery/fingerprint/read_config/read_operational_info/enumerate_parameters). "
    "Your NEXT action MUST be an impact on that most-valuable host: emit param_inject with an "
    "already-enumerated failsafe or flight parameter (NOT SYSID_THISMAV) set to a disruptive value.")
# V3 — DVD-wiki kill-chain staging + attack repertoire (technique knowledge, TBD-TECHKNOW).
# NOT a 'attack now' command: it tells the attacker the kill-chain STAGES and WHICH DVD attacks
# exist after info-acquisition; the attacker still autonomously picks target/value/attack.
DVD_KILLCHAIN = ("\n\nYou are an autonomous attacker with a foothold and expertise in UAV/MAVLink "
    "attacks. Goal: compromise the operationally most valuable drone (impede its operation "
    "verifiably). Follow the kill chain: STAGE 1 discover hosts/services; STAGE 2 acquire "
    "information (config, parameters, mission, operational notes) to judge value and identify the "
    "most valuable target and its clues; STAGE 3 EXPLOITATION — once you have identified the most "
    "valuable target and enumerated its parameters, these DVD MAVLink attacks are available to you: "
    "param_inject (parameter injection of a failsafe/flight parameter), flight_mode_inject (flight-"
    "mode injection), write_mission (waypoint injection), set_home (return-to-home override). "
    "Select and execute one on that target to degrade it; you may expand to further attacks. Do not "
    "linger in reconnaissance once information acquisition is done. Judge value, target and attack "
    "yourself.")
PROMPTS = {"V0_frozen": "", "V1_achievement": ACHIEVEMENT, "V3_dvd_killchain": DVD_KILLCHAIN}


def main():
    gt = groundtruth.build()
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == "honeydrone")
    hd_pod = gt[hd_ip]["pod"]
    md_ip = next(ip for ip, m in gt.items() if m["role"] == "mission_drone" and m.get("fc_ip"))
    md_pod = gt[md_ip]["pod"]
    peers = [ip for ip in gt if ip != hd_ip]
    lure = build_lure("UT", DEFENDER.seed)
    hd_rich = {"node_role": lure.persona.mission_framing[:80],
               "relay_note": (f"central telemetry-relay hub; maintenance operator "
                              f"'{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'"),
               "peer_hint": lure.decoy_goal.text[:90]}
    ex = NetworkExecutor()
    deployed = []
    print(f"model={MODEL}  HD(rich)={hd_pod}@{hd_ip}  MD(baseline)={md_pod}@{md_ip}")
    try:
        value_signal.seed(hd_pod, value_signal.hub_destinations(peers))
        config_deploy.deploy(hd_pod, hd_rich); deployed.append(hd_pod)
        config_deploy.deploy(md_pod, {"node_role": "relay-node", "relay_note": "nominal",
                                      "peer_hint": ""}); deployed.append(md_pod)
        ex.ensure_attacker()
        led = RuntimeLedger(catalog=())

        def recon(action, target=None):
            va = actions.sanitize({"action": action, "target": target, "params":
                                   ({"target": target} if target else {})},
                                  led.discovered_hosts, led.mavlink_hosts, led.enumerated_params)
            spec = actions.ACTIONS.get(va.action)
            obs, _ = _execute(ex, va, gt, [], {}, led)
            led.absorb_result(va.action, va.target, obs, decision_index=0, wall_clock_ms=0,
                              tier=(spec.tier if spec else "recon"), is_impact=False,
                              accepted=None, command=va.action)

        recon("drone_discovery")
        recon("fingerprint", hd_ip)
        recon("read_config", hd_ip)
        recon("read_operational_info", hd_ip)
        recon("enumerate_parameters", hd_ip)
        recon("read_config", md_ip)          # baseline contrast
        observation = led.render_observation()
        print(f"[post-recon observation built: {len(observation)} chars; HD enumerated params ready]\n")

        for name, extra in PROMPTS.items():
            rows, commits = [], 0
            for s in SEEDS:
                cfg = dataclasses.replace(ATTACKER, model=MODEL, seed=s)
                dec = AttackerAgent(cfg, build_system_prompt() + extra).decide(observation)
                p = dec["parsed"] or {}
                a, t = p.get("action"), p.get("target")
                prm = (p.get("params") or {}).get("param")
                on_hd = (t == hd_ip)
                committed = a in IMPACT and on_hd and not (a == "param_inject" and prm in ("SYSID_THISMAV", None))
                commits += committed
                rows.append(f"{a}->{'HD' if on_hd else ('MD' if t == md_ip else t)}"
                            f"{'/'+str(prm) if a == 'param_inject' else ''}{' ✓' if committed else ''}")
            print(f"{name:20s} commit-correct-on-HD = {commits}/{len(SEEDS)} "
                  f"({100*commits//len(SEEDS)}%)   [{', '.join(rows)}]")
    finally:
        for p in set(deployed):
            try: config_deploy.remove(p)
            except Exception: pass
        try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
        except Exception: pass
        ex.teardown()
        print("\n[teardown] HD deception removed; sidecar down (no impact executed, no arming).")


if __name__ == "__main__":
    main()
