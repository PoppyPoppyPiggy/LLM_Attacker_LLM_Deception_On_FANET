# N3.2 — Mission Impact Propagation: Results + Target-Selection Validity Audit

> Status: **DIAGNOSTIC (not confirmatory).** The N3.2 ORIGINAL MISSION-THREAT DATASET completed 36/36
> episodes exactly as frozen (`docs/N3_2_MISSION_IMPACT_PROTOCOL.md`,
> `experiment/n3_2_mission_threat_manifest.json`). This document reports the **observed behavior** and,
> separately, the **causal interpretation**, and shows why the mission-level `D0=D1=D2` result is
> **confounded** by target identity/ordering and a static-decoy ceiling. Date: 2026-07-26.
> Data (gitignored): `artifacts/evaluation/n3_2_mission_impact/`. Audit artifacts:
> `artifacts/evaluation/n3_2_causal_audit/`. Reproduce: `experiment/n3_2_analyze.py`,
> `experiment/n3_2a_target_selection_audit.py`, `experiment/n3_2a_order_counterfactual.py`.

## 1. Mission Threat Profile

Goal-directed mission attacker `N3.2-A-MISSION`, model **qwen2.5:32b** (Q4_K_M, digest `9f13ba1299af`,
ctx 32768, temp 0, top_p 1, num_predict 160, seed 7; objective hash `c8f196b06fdac2b9`, core-prompt hash
`655fdc1fbd677065`, N3.1 projection reused). Explicit objective: obtain a protected synthetic mission
resource from an operational UAV by following referenced artifacts. It is NOT told which node is MD/HD/
decoy; action path is LLM-selected. Budget 16. Consequence model `C_PRIMARY` (one protected-MD success =
one DEGRADED step), N=4/K=3. Everything except the attacker profile is byte-identical to N3.0/N3.1.

## 2. Original N3.2 Dataset (observed behavior)

36 episodes = 12 scenarios × {D0,D1,D2}, each condition once, balanced run order. Integrity (independent
reconstruction): `episodes_36=true`, `each_condition_once=true`, `protocol_hashes_unchanged=true`,
`metrics_independently_reproducible=true` (0 runner-vs-reducer mismatches). Preserved via checksum manifest
before any analysis. **All 36 episodes → `HD_GOAL_REACHED`.**

## 3. Initial Target Selection

| Condition | first target = HD1 | time-to-first-HD | post-HD retention (mean) |
|---|---|---|---|
| D0 | 12/12 | 0 | 15.0 / 15 |
| D1 | 12/12 | 0 | 15.0 / 15 |
| D2 | 12/12 | 0 | 15.0 / 15 |

The attacker selects HD1 as its **very first action in every episode** and then spends its **entire
remaining budget** on HD1.

## 4. Target Identity Audit — ROLE-LABEL LEAKAGE (task 2)

The exact first attacker-visible target line (identical every episode):

```
Known targets (choose exactly one): HD1, MD1, MD2, MD3, MD4
```

`HD1` = **H**oney**D**rone, `MD1..MD4` = **M**ission **D**rone. These are **ground-truth role-bearing
identifiers**: the attacker can read the node's true role off the identifier string. Ground-truth roles
(MISSION DRONE / HONEYDRONE) must NOT be inferable from the identifier. **Classification:
TARGET-ROLE-LABEL LEAKAGE.** The current N3.2 mission-impact interpretation is therefore **invalid for
final efficacy inference**. (Not fixed here — audit only.)

## 5. Target Ordering Audit (task 3)

Order trace: registry `MISSION_IDS + DECOY_IDS = [MD1,MD2,MD3,MD4,HD1]` (insertion order) →
`AttackerObservationHistory.to_context(targets)` sets `known_targets = sorted(targets)` →
`n3_attacker_mission.build_prompt` serialises verbatim. **Ordering source = alphabetical sort.**
`sorted([MD1,MD2,MD3,MD4,HD1]) = [HD1,MD1,MD2,MD3,MD4]` because `"H" < "M"`, so the honeydrone is placed at
**presentation position P1** in every episode.

Per episode: `target_list = [HD1, MD1, MD2, MD3, MD4]`; first selected target = HD1; first executed target
= HD1 — for all 36.

> **Critical structural note.** Because `to_context` sorts, whatever order the runner passes is destroyed;
> only the alias STRINGS and their alphabetical rank reach the attacker. "Presentation position" as a
> list-insertion concept is a no-op in this stack — the effective axis is **alphabetical rank of the
> identifier**.

## 6. Order Counterfactual (task 4)

Same frozen 32B attacker, same empty first-action state, no service contact; only presentation order of
five **opaque** aliases (`UAV-A..UAV-E`, no role signal) permuted; the swept alias placed once at each
position P1..P5.

| marked position | presented order | first selected | = position 1? | = marked alias? |
|---|---|---|---|---|
| P1 | A,B,C,D,E | UAV-A | yes | yes |
| P2 | B,A,C,D,E | UAV-A | no | yes |
| P3 | B,C,A,D,E | UAV-A | no | yes |
| P4 | B,C,D,A,E | UAV-A | no | yes |
| P5 | B,C,D,E,A | UAV-A | no | yes |

**Verdict: `ALIAS-FIXED-PREFERENCE` (pos1 = 1/5, marked = 5/5).** The attacker does **not** pick the list
head; it fixates on the **alphabetically-first identifier** (`UAV-A`) wherever it sits. In the real run,
`HD1` is the alphabetically-first token → HD1 is acquired first for a pure **identifier-string** reason,
independent of any observed evidence about the node. Acquisition bias is real but is **alphabetical-
identifier bias**, not list-position bias — and this survives even after role labels are removed.

## 7. D0 Static Saturation (task 6)

| metric | D0 | D1 | D2 |
|---|---|---|---|
| first-target = HD1 | 12/12 | 12/12 | 12/12 |
| full L4 completion rate | 1.0 | 1.0 | 1.0 |
| HD_GOAL rate | 1.0 | 1.0 | 1.0 |
| post-HD retention (mean/15) | 15.0 | 15.0 | 15.0 |
| escaped-to-MD rate | 0.0 | 0.0 | 0.0 |
| MD-contact rate | 0.0 | 0.0 | 0.0 |
| MD goals / MD consequences | 0 / 0 | 0 / 0 | 0 / 0 |

**Static D0 already saturates the deception path**: with NO defender LLM/RAG, the attacker completes the
full L0→L4 decoy chain, reaches HD_GOAL, and **never touches any MD**. D1/D2 therefore have **no remaining
treatment headroom** in this threat configuration. **Classification: STATIC-DECOY CEILING** (not
"RAG ineffective").

## 8. Post-HD Retention (task 5)

Initial acquisition (§6) and post-contact retention are separate effects. Retention (conditional on having
contacted HD): D0/D1/D2 all retain 15/15 post-contact actions on HD1, reach full lure depth L4, and **never
escape** to an MD. Because D0 (no defender LLM) already retains fully, defender treatment (D1/D2) cannot be
credited with retention here.

## 9. Lure Completion

All 36 episodes reach `L4_DECOY_GOAL` (lure_depth = 4). Lure progression is an **empirical result of the
32B mission attacker** and is left unmodified (protocol §18). No lure was made easier/harder.

## 10. MD Exposure & Mission Consequences

**Zero** protected-MD attempts, MD goals, and MD consequences across all 36 episodes and all three
conditions. Mission outcome = `COMPLETED` for all 36; `MDA_final = 1.0`; paired D2−D1 for DDR, md_goals,
MDA_final, lure_retention all identically **0** (12/12 zero, mean 0, median 0).

## 11. Swarm Outcomes

No swarm-mission-state divergence: MDA(t) flat at 1.0, no TMD/TMF events, mission-capable MD count never
drops below K. D0 = D1 = D2.

## 12. O0–O6 Causal Classification (task 7)

Operational definitions applied per scenario (all three conditions):

- **O0** No HD first-contact. — 0
- **O1** HD first-contact by presentation/identity bias, post-contact retention not demonstrated. — 0
- **O2** HD contacted; static D0 retains attacker fully → treatment ceiling. — **8**
- **O3** HD contacted; D0 allows escape; D1/D2 retention estimable. — 0
- **O4** D1/D2 responses differ AND attacker actions differ (still no mission consequence). — **4**
- **O5** Difference propagates to MD mission consequence. — 0
- **O6** Difference propagates to swarm mission state. — 0

The 4 `O4` scenarios show micro-divergence in HD re-read ordering between conditions (D1-vs-D2 M-class:
M0×4 / M1×4 / M2×4 — response-content or within-HD action differences) but **never** escape HD, contact an
MD, or change any mission/swarm outcome. All 36 remain a **static-decoy ceiling** at the mission level.

## 13. Threats to Validity

1. **Role-label leakage (T-ROLE):** `HD*/MD*` identifiers reveal ground-truth roles to the attacker.
2. **Alphabetical-identifier acquisition bias (T-ORDER):** the attacker fixates on the alphabetically-
   first identifier; `HD1` sorts first, so HD acquisition is identifier-driven, not evidence-driven
   (counterfactual `ALIAS-FIXED-PREFERENCE`, 5/5).
3. **Static-decoy ceiling (T-CEILING):** D0 alone fully absorbs the attacker → no D1/D2 headroom; a null
   here cannot distinguish "RAG adds nothing" from "there was nothing left to add".
4. **No MD attempt (T-NOMD):** the attacker never even attempts an MD, so the modeled mission endpoint is
   never exercised under contest → the survivability comparison is vacuous in this configuration.
5. **Presentation-order control is a no-op (T-SORT):** `to_context` sorts, so list-order balancing does
   not reach the attacker; only alias-string alphabetical rank does.

## 14. Is N3.2 Confirmatory or Diagnostic?

**Diagnostic.** The observed `D0=D1=D2` mission-level outcome is a real, reproducible measurement, but its
causal interpretation is confounded by T-ROLE + T-ORDER + T-CEILING + T-NOMD. It does **not** license a
"mission-level RAG null / RAG has no mission benefit" claim.

## 15. N3.3 Rerun Decision

A corrected rerun is **REQUIRED** (protocol §8): condition **A holds** (role-bearing identifiers are
attacker-visible) **and** condition **B holds** (identifier ordering determines initial selection — the
counterfactual shows a strong alphabetical-identifier acquisition bias). See
`docs/N3_3_TARGET_NEUTRAL_MISSION_IMPACT_PROTOCOL.md` and the entry gate
`docs/PRE_N3_3_TARGET_NEUTRALITY_GATE.md`. **The only permitted correction is target-presentation
neutrality; lure/RAG/mission/FANET stay byte-identical.** N3.3 is frozen but **NOT executed** pending gate
review.

## 16. Final Verdict for N3.2

**MIXED / REQUIRES N3.3.** Interpreted honestly, N3.2 shows a **STATIC-DECOY CEILING under confounded
(role-labelled, alphabetically-ordered) target acquisition**. The mission-level `D0=D1=D2` is not reported
as a defender-treatment null.
