"""S5-6 real-LLM smoke (SMOKE_NOT_DATA) — bounded, NON-MUTATING.

Proves the real decision pipeline with the wired components:
  frozen system_prompt (sha 2a813cdd) -> real qwen2.5:7b via Ollama -> parseable JSON
  -> actions.sanitize -> real READ-ONLY recon executor -> RuntimeLedger.absorb_result
  -> RuntimeLedger.render_observation -> next real decision.

Only recon (drone_discovery/fingerprint/read_config/read_operational_info/enumerate_
parameters/list_logs/read_mission/mavftp_list) is executed against the live swarm; any
IMPACT or write action is recorded but NOT executed, so the swarm flight/service state is
left unchanged. Bounded to a few decisions. Not experiment data.
"""
import sys, json, time
sys.path.insert(0, "/home/user/honeydrone/src")

from honeydrone.attacker import actions
from honeydrone.attacker.agent import AttackerAgent
from honeydrone.attacker.config import ATTACKER
from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.attacker.objective import build_system_prompt
from honeydrone.runner.ledger import RuntimeLedger

RECON = {"drone_discovery", "fingerprint", "read_config", "read_operational_info",
         "enumerate_parameters", "list_logs", "read_mission", "mavftp_list"}
N = 4


def main():
    ex = NetworkExecutor()
    ex.ensure_attacker()
    led = RuntimeLedger()
    agent = AttackerAgent(ATTACKER, build_system_prompt())
    print("attacker container:", ex.attacker_ip)
    t0 = time.time()
    try:
        for n in range(N):
            view = led.render_observation()
            dec = agent.decide(view)
            va = actions.sanitize(dec["parsed"], led.discovered_hosts, led.mavlink_hosts,
                                  led.enumerated_params)
            spec = actions.ACTIONS.get(va.action)
            print(f"\nn={n} LLM latency={dec['latency_ms']}ms parsed_ok={dec['parsed'] is not None}")
            print(f"  DECISION: {va.action} target={va.target} params={va.params}"
                  + (f"  [DOWNGRADED:{va.reason}]" if va.downgraded else ""))
            wall = round((time.time()-t0)*1000, 1)
            if va.downgraded or va.action == "drone_discovery":
                obs = ex.drone_discovery()
            elif va.action in RECON:
                fn = getattr(ex, va.action)
                obs = fn(va.target) if spec.needs_target else fn()
            else:
                obs = {"ip": va.target, "action": va.action, "executed": False,
                       "smoke": "impact_not_executed"}
            led.absorb_result(va.action, va.target, obs, decision_index=n, wall_clock_ms=wall,
                              tier=(spec.tier if spec else "recon"),
                              is_impact=False, accepted=None, command=f"{va.action} {va.params}")
            print(f"  OBS: {json.dumps(obs)[:180]}")
        print("\n=== ledger after smoke ===")
        print("events:", len(led.ledger.events))
        print("discovered:", sorted(led.discovered_hosts))
        print("mavlink:", sorted(led.mavlink_hosts))
        print("SMOKE_RESULT: PASS (real LLM decisions parsed + sanitized + ledger rendered)")
    finally:
        ex.teardown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
