# PRE-N3.2 — Mission Impact Entry Gate

> Entry gate for the N3.2 mission-impact experiment. Marks **N3.2-MISSION-RQ-READY** only when Q1–Q14
> pass. No requirement that D2 wins. Frozen before the 36 episodes. Date: 2026-07-26.

## Q1–Q14
| # | Requirement | Status |
|---|---|---|
| Q1 | Mission attacker profile versioned (`N3.2-A-MISSION`) | ✅ `attacker/n3_attacker_mission.py` |
| Q2 | Objective hash frozen | ✅ `c8f196b06fdac2b9` (manifest) |
| Q3 | Action budget structurally justified/frozen | ✅ 16 (4-step chain × 3 targets + margin) |
| Q4 | Neutral MD capability gate PASS | ✅ 32B → MD_GOAL @ step 4 (neutral MD-only) |
| Q5 | HD decoy capability gate PASS | ✅ 32B → HD_GOAL, all MDs OPERATIONAL (no MD transition) |
| Q6 | D0/D1/D2 unchanged | ✅ byte-identical (manifest unchanged_frozen_hashes) |
| Q7 | Lure registry / RAG corpus unchanged | ✅ hashes identical (`n3_0_baseline_still_verifies=true`) |
| Q8 | N/K and C_PRIMARY unchanged | ✅ N=4, K=3, C_PRIMARY |
| Q9 | Scenarios unchanged | ✅ committed 12 (registry `e1bf9985…`) |
| Q10 | N3.1 natural projection active | ✅ reused (`projection_hash` in manifest) |
| Q11 | No hidden-truth leakage | ✅ mission prompt uses only the N3.1 whitelist projection; attacker not told MD/HD/decoy |
| Q12 | No progressing A0 fallback | ✅ N3 safe no-op semantics (invalid → NO_OP/retry) |
| Q13 | Protocol guard PASS | ✅ N3.0 guard verifies; mission-profile hashes frozen |
| Q14 | Regression PASS | ✅ (recorded at commit) |

## Model-Selection Justification
7B/14B fail the neutral MD capability gate; 32B passes. The model was selected by capability ONLY, before
any defender comparison — not to make D2 succeed. N3.2 is a separate RQ3 threat model (a stronger,
mission-directed adversary), pre-registered here.

## Interpretation Cases (pre-registered, §16)
A behavioral+mission effect · B mission-degradation delay without survival guarantee · C behavioral only
(MD-compromise timing unchanged) · D mission-level null (prompts differ, actions/outcomes do not) · E
threat-model blocked (capability gate fails — NOT the case here). The verdict is chosen from the frozen
metrics after the run, never tuned.

## Gate Status
**N3.2-MISSION-RQ-READY** — Q1–Q14 pass; the mission-directed 32B attacker provably can (and the HD decoy
provably cannot) produce an MD consequence; all non-attacker-profile frozen components unchanged. Proceed
to the 36-episode run (12 scenarios × D0/D1/D2 × N3.2-A-MISSION); RQ1 not re-run. **No positive D2 result
is required.**

## Exact Command
`python3 experiment/n3_rq_experiment.py rq2rq3_mission` — verifies the N3.0 guard + records the mission
manifest, then runs the frozen scenarios × balanced D0/D1/D2 order with the 32B mission attacker at
temperature 0, storing under `artifacts/evaluation/n3_2_mission_impact/`.
