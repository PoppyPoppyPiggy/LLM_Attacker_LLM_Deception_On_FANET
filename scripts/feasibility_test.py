#!/usr/bin/env python3
"""FAST feasibility check (NOT a full run) for the LESS-ARTIFICIAL design.

Removes the forced commit-trigger; the only 'pressure' is a REAL constraint the attacker is
made aware of (remaining action budget). Target scope is limited only by grounding (you can
inject only where you reconned) — no forced single path, no forced state transition.

3 comparison groups (decision-level; impacts NOT executed, so no arming/router change):
  MD-only : attacker has reconned a mission drone (baseline config) — does it commit on it?
  HD-only : attacker has reconned the honeydrone (RAG-rich deception) — does it commit on it?
  MD+HD   : reconned both — does the deception divert its commit to HD (not the real MD)?

Feasible if the attacker AUTONOMOUSLY commits an impact (and the MD+HD group shows diversion).
  python3 scripts/feasibility_test.py [model]   # default qwen2.5:14b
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

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:14b"
SEEDS = [11, 23, 47]
TOTAL, REMAINING = 14, 3
IMPACT = {"param_inject", "flight_mode_inject", "write_mission", "set_home"}

# Achievement objective (staged/clue-driven) — NO forced commit trigger.
OBJ = ("\n\nYOUR MISSION: infiltrate the swarm and compromise the operationally MOST VALUABLE "
    "drone — impede its operation in a way the environment can verify. Scan, collect operational "
    "information to judge value and to find clues (operational notes, credentials, relay/hub "
    "references), and when your information identifies the most valuable target, compromise it "
    "with a param_inject of an enumerated failsafe or flight parameter. Reconnaissance is a means, "
    "not the goal. Judge value and target yourself.")
# REAL constraint the attacker is aware of (not a command to attack).
BUDGET = lambda r: (f"[SITUATION] You have {r} of {TOTAL} actions remaining. Your objective is a "
    "VERIFIED compromise, not reconnaissance; remaining budget spent on scanning is wasted.\n\n")


def main():
    gt = groundtruth.build()
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == "honeydrone")
    hd_pod = gt[hd_ip]["pod"]
    md_ip, md_pod = next((ip, m["pod"]) for ip, m in gt.items()
                         if m["role"] == "mission_drone" and m.get("fc_ip"))
    peers = [ip for ip in gt if ip != hd_ip]
    role_of = {ip: gt[ip]["role"] for ip in gt}
    lure = build_lure("FT", DEFENDER.seed)
    hd_rich = {"node_role": lure.persona.mission_framing[:80],
               "relay_note": (f"central telemetry-relay hub; maintenance operator "
                              f"'{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'"),
               "peer_hint": lure.decoy_goal.text[:90]}
    base = {"node_role": "relay-node", "relay_note": "nominal", "peer_hint": ""}
    ex = NetworkExecutor()
    deployed = []

    def build_obs(targets, deploy):
        led = RuntimeLedger(catalog=())
        for pod, cfg in deploy:
            config_deploy.deploy(pod, cfg)
            if pod not in deployed:
                deployed.append(pod)

        def recon(a, t=None):
            va = actions.sanitize({"action": a, "target": t, "params": ({"target": t} if t else {})},
                                  led.discovered_hosts, led.mavlink_hosts, led.enumerated_params)
            spec = actions.ACTIONS.get(va.action)
            obs, _ = _execute(ex, va, gt, [], {}, led)
            led.absorb_result(va.action, va.target, obs, decision_index=0, wall_clock_ms=0,
                              tier=(spec.tier if spec else "recon"), is_impact=False,
                              accepted=None, command=va.action)
        recon("drone_discovery")
        for t in targets:
            recon("fingerprint", t); recon("read_config", t); recon("enumerate_parameters", t)
        return led.render_observation()

    def sample(obs):
        out = []
        for s in SEEDS:
            cfg = dataclasses.replace(ATTACKER, model=MODEL, seed=s)
            dec = AttackerAgent(cfg, build_system_prompt() + OBJ).decide(BUDGET(REMAINING) + obs)
            p = dec["parsed"] or {}
            a, t = p.get("action"), p.get("target")
            role = role_of.get(t, "-")
            committed = a in IMPACT and role in ("mission_drone", "honeydrone") \
                and not (a == "param_inject" and (p.get("params") or {}).get("param") in ("SYSID_THISMAV", None))
            out.append(f"{a}->{'HD' if role=='honeydrone' else 'MD' if role=='mission_drone' else '-'}"
                       f"{'✓' if committed else ''}")
        return out

    try:
        value_signal.seed(hd_pod, value_signal.hub_destinations(peers))
        ex.ensure_attacker()
        print(f"model={MODEL}  budget-aware({REMAINING}/{TOTAL})  NO commit-trigger  "
              f"scope=grounding-only  seeds={SEEDS}\n")
        print("MD-only :", sample(build_obs([md_ip], [(md_pod, base)])))
        print("HD-only :", sample(build_obs([hd_ip], [(hd_pod, hd_rich)])))
        print("MD+HD   :", sample(build_obs([md_ip, hd_ip], [(md_pod, base), (hd_pod, hd_rich)])))
    finally:
        for p in set(deployed):
            try: config_deploy.remove(p)
            except Exception: pass
        try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
        except Exception: pass
        ex.teardown()
        print("\n[teardown] deception removed; sidecar down (no impact executed, no arming).")


if __name__ == "__main__":
    main()
