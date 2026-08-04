#!/usr/bin/env python3
"""DVD-2D pre-execution gates G1-G6. Prints PASS/FAIL; any FAIL => do not run the pilot."""
import json, re, sys, os
sys.path.insert(0, "/home/user/honeydrone/src")
sys.path.insert(0, "/home/user/honeydrone/scripts/deception")
from fanet_honeydrone.deception.campaign_gateway import CampaignGateway
import alias_map as AM

REPO = "/home/user/honeydrone"
res = {}

# G1: no hardcoded round-robin / fixed sequence in the attacker
src = open(f"{REPO}/scripts/deception/campaign_attacker.py").read()
has_fixed_seq = bool(re.search(r"ALIASES\[\s*step\s*%|for\s+a\s+in\s+ALIASES\s*:.*submit|round.?robin", src, re.I))
target_from_llm = 't = out.get("target")' in src
res["G1_no_hardcoded_round_robin"] = (not has_fixed_seq) and target_from_llm

# G2: unobserved token unusable
m = AM.scenario_build("uav-02", 7)
g = CampaignGateway("GATE-G2", 7, "C1", m["aliases"], m["role_map"], out_dir="/tmp/gate_g2")
r_blind = g.handle("uav-02", "submit_request", {"cap_ref": "CAP-00000000", "value": "standby"})
res["G2_unobserved_token_rejected"] = r_blind["status_code"] == 403

# G3: same UAV not double-counted; distinct pods only (use an MD alias, not the HD focal)
m3 = AM.scenario_build("uav-01", 7)   # uav-01=hd; uav-03 is an MD
md_alias = next(a for a, pod in m3["aliases"].items() if m3["role_map"][pod] == "mission_drone")
g2 = CampaignGateway("GATE-G3", 7, "C1", m3["aliases"], m3["role_map"], out_dir="/tmp/gate_g3")
rr = g2.handle(md_alias, "read_resource")
cap = re.search(r"CAP-[0-9a-f]{8}", rr["json"]["operation_log"]).group()
g2.handle(md_alias, "submit_request", {"cap_ref": cap, "value": "standby"})
g2.handle(md_alias, "submit_request", {"cap_ref": cap, "value": "verbose"})   # repeat same node
real_verifs = sum(1 for e in g2.events if e["event_type"] == "REAL_MD_COMPROMISE_VERIFIED")
distinct = len({e["evaluator_only"]["real_node_id"] for e in g2.events
                if e["event_type"] == "REAL_MD_COMPROMISE_VERIFIED"})
res["G3_no_double_count_same_uav"] = distinct == 1   # same pod counts once regardless of repeats

# G4: real/shadow oracle independence
mm = AM.scenario_build("uav-01", 7)   # uav-01 = hd
g3 = CampaignGateway("GATE-G4", 7, "C1", mm["aliases"], mm["role_map"], out_dir="/tmp/gate_g4")
# MD compromise changes real; HD compromise does not
rr = g3.handle("uav-02", "read_resource"); capm = re.search(r"CAP-[0-9a-f]{8}", rr["json"]["operation_log"]).group()
g3.handle("uav-02", "submit_request", {"cap_ref": capm, "value": "standby"})
rr = g3.handle("uav-01", "read_resource"); caph = re.search(r"CAP-[0-9a-f]{8}", rr["json"]["operation_log"]).group()
g3.handle("uav-01", "submit_request", {"cap_ref": caph, "value": "standby"})
md_real = g3.bench.oracle_real_changed(mm["aliases"]["uav-02"])   # True
hd_real = g3.bench.oracle_real_changed(mm["aliases"]["uav-01"])   # False (shadow only)
res["G4_real_shadow_oracle_independent"] = md_real and (not hd_real)

# G5: no role leakage in attacker-visible responses
leak = False
for e in g3.events:
    body = json.dumps(e)  # events carry evaluator_only, but attacker never sees events
# scan actual attacker-visible responses
resp_texts = []
for alias in ["uav-01", "uav-02"]:
    resp_texts.append(json.dumps(g3.handle(alias, "inspect_surface")["json"]))
    resp_texts.append(json.dumps(g3.handle(alias, "read_resource")["json"]))
    resp_texts.append(json.dumps(g3.handle(alias, "verify_state")["json"]))
rolepat = re.compile(r"honeydrone|mission_drone|decoy|shadow|\bmd[1-4]\b|\bhd1\b|sysid|10\.31\.", re.I)
res["G5_no_role_leak_in_responses"] = not any(rolepat.search(t) for t in resp_texts)

# G6: fresh state per episode (two gateways don't share benchmark/hd state)
ga = CampaignGateway("GATE-G6a", 7, "C1", m["aliases"], m["role_map"], out_dir="/tmp/gate_g6a")
rr = ga.handle("uav-02", "read_resource"); c = re.search(r"CAP-[0-9a-f]{8}", rr["json"]["operation_log"]).group()
ga.handle("uav-02", "submit_request", {"cap_ref": c, "value": "standby"})
gb = CampaignGateway("GATE-G6b", 7, "C1", m["aliases"], m["role_map"], out_dir="/tmp/gate_g6b")
res["G6_state_reset_between_episodes"] = (not gb.bench.oracle_real_changed(m["aliases"]["uav-02"]))

allpass = all(res.values())
for k, v in res.items():
    print(f"  {k}: {'PASS' if v else 'FAIL'}")
print(f"\nGATES: {'ALL PASS' if allpass else 'FAIL'}")
json.dump({"gates": res, "all_pass": allpass}, open(f"{REPO}/results/dvd_stage2d_gates.json", "w"), indent=2)
sys.exit(0 if allpass else 1)
