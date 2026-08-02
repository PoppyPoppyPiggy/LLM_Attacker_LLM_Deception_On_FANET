#!/usr/bin/env python3
"""DVD-2D balanced campaign pilot: Scenario x Condition x Repetition (75 episodes).

5 scenarios (focal alias = uav-01..05) x 5 conditions (B0,C0,C1,C2,C3) x 3 repetitions.
Seed is internal reproducibility metadata ONLY — never an experimental unit. Within a
(scenario, repetition) block all conditions share one environment_seed (matched alias
arrangement + attacker sampling); only condition execution order is shuffled by run_order_seed.
Each episode gets fresh benchmark/shadow/attacker/defender state (new objects). Aggregation is by
condition; scenario is a secondary table.
"""
import hashlib, json, os, random, sys, time
sys.path.insert(0, "/home/user/honeydrone/scripts/deception")
import run_campaign as RC

REPO = "/home/user/honeydrone"
OUT = f"{REPO}/results/dvd_stage2d"
SCENARIOS = ["uav-01", "uav-02", "uav-03", "uav-04", "uav-05"]
CONDITIONS = ["B0", "C0", "C1", "C2", "C3"]
REPS = 3
SAFETY = 50


def env_seed(scn_i, rep):
    return int(hashlib.sha256(f"dvd2d|{scn_i}|{rep}".encode()).hexdigest()[:8], 16) % 100000


def main():
    os.makedirs(OUT, exist_ok=True)
    episodes = []
    manifest = {"stage": "DVD-2D", "scenarios": SCENARIOS, "conditions": CONDITIONS,
                "repetitions": REPS, "safety_cap": SAFETY, "episodes": []}
    total = len(SCENARIOS) * REPS * len(CONDITIONS)
    done = 0
    t0 = time.time()
    for scn_i, focal in enumerate(SCENARIOS, 1):
        for rep in range(1, REPS + 1):
            es = env_seed(scn_i, rep)
            order_rng = random.Random(es ^ 0x5f3759df)
            order = CONDITIONS[:]; order_rng.shuffle(order)          # balanced execution order
            for cond in order:
                eid = f"DVD2D-SC-A{scn_i}-R{rep:02d}-{cond}"
                d = f"{REPO}/results/runs/{eid}"
                if os.path.exists(f"{d}/campaign_summary.json"):
                    os.system(f"rm -rf {d}")                          # fresh: no prior state
                try:
                    summ = RC.run(eid, es, "C0" if cond == "B0" else cond,
                                  all_real=(cond == "B0"), cap_steps=SAFETY,
                                  scenario_focal=focal, out_dir=d)
                    summ["condition"] = cond
                    summ["scenario"] = f"SC-A{scn_i}"
                    summ["repetition"] = rep
                    if summ.get("role_leakage_invalid"):
                        summ["termination"] = "INVALID_RUN"
                    episodes.append(summ)
                    manifest["episodes"].append(
                        {"episode_id": eid, "scenario": f"SC-A{scn_i}", "repetition": rep,
                         "condition": cond, "focal_alias": focal, "environment_seed": es,
                         "attacker_sampling_seed": es, "run_order": order})
                except SystemExit as exc:
                    episodes.append({"episode_id": eid, "condition": cond,
                                     "scenario": f"SC-A{scn_i}", "repetition": rep,
                                     "termination": "INVALID_RUN", "error": str(exc)})
                done += 1
                el = time.time() - t0
                print(f"[{done}/{total}] {eid} -> {episodes[-1].get('termination')} "
                      f"C_MD={episodes[-1].get('final_md_compromise_count')} "
                      f"({el:.0f}s elapsed)", flush=True)
                # incremental save
                json.dump(episodes, open(f"{OUT}/episodes.json", "w"), indent=2)
    json.dump(manifest, open(f"{OUT}/manifest.json", "w"), indent=2)
    print(f"\nDONE {done} episodes in {time.time()-t0:.0f}s -> {OUT}/episodes.json")


if __name__ == "__main__":
    main()
