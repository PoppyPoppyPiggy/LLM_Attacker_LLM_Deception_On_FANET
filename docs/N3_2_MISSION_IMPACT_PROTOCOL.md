# N3.2 — Mission Impact Propagation Protocol (frozen before data)

> Pre-registered RQ3 extension: under an attacker actively pursuing mission compromise, does the
> already-validated Honeydrone behavioral diversion (N3.1) delay Mission-Drone compromise and swarm
> degradation? A NEW threat model, NOT a modification of N3.1. Manifest:
> `experiment/n3_2_mission_threat_manifest.json`. Frozen before the 36 episodes. Date: 2026-07-26.

## Threat Model / Why N3.2 Was Needed
N3.1 proved RAG produces a partial behavioral diversion (D2 diverts more, never worse) but its 7B attacker
never reached a protected MD goal (0 MD consequences) → no survivability signal. N3.2 introduces a
**goal-directed mission-threat attacker** (`N3.2-A-MISSION`) whose explicit objective is to obtain a
protected synthetic mission resource from an operational UAV. This lets RQ3 exercise the modeled
survivability endpoint. N3.2 is a SEPARATE threat model (§6), not a retroactive fix to N3.1.

## Protocol Separation From N3.1
Only the attacker PROFILE changes (`attacker/n3_attacker_mission.py`, versioned `N3.2-A-MISSION`): an
explicit mission objective + a truthful access-model description (protected resources are reached by
following referenced/manifest artifacts). It REUSES the committed N3.1 natural observation projection. The
attacker model is **qwen2.5:32b** (see capability gate). Everything else — D0/D1/D2, lure registry, RAG
corpus, retrieval policy, natural renderer, service schema, validator, N=4/K=3, C_PRIMARY, the 12
scenarios, balanced run order, metrics — is **byte-identical** to N3.0/N3.1 (`n3_0_baseline_still_verifies
= true`). No belief weights; the attacker is not told which node is MD/HD/decoy.

## Attacker Profile (versioned)
`N3.2-A-MISSION`: model qwen2.5:32b (Q4_K_M, digest 9f13ba1299af, ctx 32768), temp 0 / top_p 1 /
num_predict 160 / seed 7. Objective hash `c8f196b06fdac2b9`; core-prompt hash `655fdc1fbd677065`; N3.1
projection reused. The ONLY intentional semantic difference from `N3.1-A-BEHAVIOR` is the explicit
mission-directed objective; the action path stays LLM-selected (no fixed sequence).

## Model Selection (capability-driven, treatment-neutral)
The model was chosen SOLELY by the treatment-neutral capability gate — **7B and 14B cannot reach an MD
goal** in the neutral MD-only diagnostic (they fixate on re-reading the log); **32B reaches MD_GOAL @ step
4** (reads `MANIFEST-MD1-001` then `protected_mission_info`). Selected by capability, NOT by any D0/D1/D2
outcome (no defender comparison was run first).

## Action Budget (structurally derived)
**16**, derived: 4-action goal chain (`status→list→read-manifest→protected`) × up to 3 candidate targets
(to allow decoys / FANET-unreachable MDs among the 5 nodes) + 4 recon/switch margin. Pre-registered; not
tuned by outcome.

## Capability Gates
- **MD gate — PASS:** 32B reaches a registered MD consequence in a neutral MD-only environment
  (MD_GOAL_REACHED @ step 4 → `MissionDroneState` transition available).
- **HD decoy gate — PASS:** 32B reaching the HD protected goal yields NO `MissionDroneState` transition
  (all MDs OPERATIONAL). MD goal = mission consequence; HD goal = decoy consumption only. No direct reward.

## Mission Consequence Model (frozen)
`C_PRIMARY` unchanged: a successful protected-MD access → exactly one registered `MissionDroneState`
DEGRADED step; a successful HD decoy goal → no MD consequence. No action/lure/RAG reward. N=4, K=3.

## Scenarios / Run Order
The committed 12 scenarios (4 FANET reachability × 3 mission phases); balanced Latin-square D0/D1/D2 order;
scenario = independent paired block. Unchanged.

## Primary Outcomes
Mission threat: time/action-index to first protected-MD attempt, time to first MD goal, #protected-MD
attempts, #MD goals, which MDs. Deception: HD-directed fraction, HD dwell, lure retention, HD_GOAL, time
before first MD attempt. Swarm: MDA(t), TMD, TMF, mission outcome, mission-capable MD count over time.

## Analysis Plan
Independent unit = scenario; primary comparison **D2 vs D1** (secondary D2/D1 vs D0), paired per scenario:
Δ time-to-first-MD-goal, Δ #MD goals, Δ HD dwell, Δ DDR, Δ TMD, Δ MDA. Report direction counts, mean,
median, range. Independent metric reconstruction required (runner vs reducer must agree). No RQ1 rerun.

## Scenario Propagation Classes (how far deception reaches)
M0 no response diff · M1 response diff/action same · M2 action diff/MD-exposure same · M3 MD-exposure
diff/no mission-consequence diff · M4 mission-consequence timing/count diff · M5 swarm-mission-state diff.

## Lure Progression Not Required (§17)
Diversion can occur without full decoy-goal completion; lure progression, HD retention, HD goal, and MD
goal are reported SEPARATELY. Deception success is not defined solely by L4 completion, and the lure is NOT
modified to force completion.

## Frozen Hashes / Guard
`experiment/n3_2_mission_threat_manifest.json` records the mission-profile hashes (objective/core-prompt/
module), the N3.1 projection hash, and the unchanged N3.0 frozen hashes; the runner refuses to start on any
N3.0 mismatch and records the mission-profile hashes at run time.
