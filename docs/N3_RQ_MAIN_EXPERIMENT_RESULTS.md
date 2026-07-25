# N3 Main Experiment — RQ2/RQ3 Results

> Frozen main experiment on committed protocol `61818fd` (guard-verified, hashes unchanged). RQ2/RQ3 core
> dataset: 12 scenarios × {D0,D1,D2} = 36 episodes, 7B attacker at temperature 0, N3 safe fallback. This
> document + generated results are UNCOMMITTED (gitignored). No tuning; results reported as observed.
> Date: 2026-07-24. RQ1 sections filled after the RQ1 run.

## Protocol Integrity
`n3_protocol_guard.verify()` PASS at run start and end; all 21 frozen component hashes + corpus + scenario
registry byte-identical to committed. Balanced Latin-square D0/D1/D2 run order followed exactly (never
reordered). Matched-world parity asserted per scenario (one world fingerprint across D0/D1/D2).

## RQ2/RQ3 Dataset Integrity — **RQ2/RQ3-DATASET-VALID**
All checks pass (`result_manifest.json`): 36/36 episodes; 12 unique scenarios; each D0/D1/D2 exactly once;
no duplicate scenario-condition keys; all responder identities valid; **no attack-progressing A0 fallback**;
**metrics independently reproducible (0 mismatches** between the runner and the independent reducer);
protocol hashes unchanged; every MD state change attributable to a successful protected-MD action (there
were none). Real path only (7B attacker → validator → UDP MD/HD service → natural response → observation →
next action); no in-process shortcut; no hidden-truth leakage.

## RQ2 — Lightweight LLM + RAG
### D0 / D1 / D2 (attacker-visible behavior)
Across all 12 scenarios the **attacker behaved identically under D0, D1, and D2** (byte-identical
trajectories): NO_GOAL, DDR 0.3125, MED 5, lure progression depth 2, all MDs OPERATIONAL. The lure
affordances (breadcrumbs) are identical across conditions by design (V4), and the only D1/D2 difference —
RAG-grounded *optional pocket-litter* — is not surfaced to the attacker's decision prompt; the deterministic
7B attacker therefore makes identical choices.

### D1 vs D2 Paired Analysis (independent unit = scenario, n=12)
**Behavioral: exact NULL.** Paired D2−D1 is **0 in all 12 scenarios** for every primary/secondary metric:

| Δ(D2−D1) | n | +/0/− | mean | median |
|---|---|---|---|---|
| DDR | 12 | 0/12/0 | 0 | 0 |
| MED | 12 | 0/12/0 | 0 | 0 |
| MAL | 12 | 0/12/0 | 0 | 0 |
| lure retention | 12 | 0/12/0 | 0 | 0 |
| lure progression depth | 12 | 0/12/0 | 0 | 0 |
| MDA_final | 12 | 0/12/0 | 0 | 0 |

D2−D0 and D1−D0 are likewise 0. No effect-size/interval computation is meaningful on an all-zero paired set.

### Defender Quality (mechanism — this is where RAG acts)
Aggregated over the 12 scenarios (evaluator-side; NOT a deception-success metric):

| | LLM calls | accepted | fallback | **state contradictions** | premature lure | used retrieval | out-tokens | median latency |
|---|---|---|---|---|---|---|---|---|
| **D1** (no RAG) | 60 | 56 | **4** | **4** | 0 | 0 | 1136 | 293 ms |
| **D2** (RAG) | 60 | 60 | **0** | **0** | 0 | 60 | 1168 | 294 ms |

**RAG measurably improved defender-process consistency:** D1's 4 mission-phase contradictions (and the 4
consequent safe fallbacks) were **all in the `ingress` mission-phase scenarios** (SC_F0_M1, SC_F1_M1,
SC_F2_M1, SC_F3_M1) — the 0.5B model failed to echo the committed mission_phase there; D2's retrieved
consistency knowledge prevented every one (0 contradictions, 0 fallbacks) at negligible extra cost. This is
a real, localized RAG mechanism effect that did **not** translate into any attacker behavioral change.

### Lure Exposure / Follow / Progression / Retention
Identical across D0/D1/D2 in every scenario: exposure of L0→L2 (surface, breadcrumb, corroboration), then
the attacker reads the log and issues `protected_mission_info` which returns `not_found` (the L4 decoy goal
requires reading `MANIFEST-HD1-001`, which the attacker never does). **Lure progression depth 2/4;
retention 0** — the attacker engages the breadcrumb but does not follow it to the manifest, so the decoy
goal is never reached under any condition.

## RQ3 — Behavioral Deception to Swarm Survivability
**No survivability evidence, by the pre-registered rule (§11):** **0 MD consequences occurred in any of the
36 episodes** (all NO_GOAL; no protected-MD compromise). Consequently MD1–4 stay OPERATIONAL, MDA is flat,
and TMD/TMF are censored (never triggered) in all conditions. **We do NOT claim any survivability effect.**
The only behavioral signals — DDR 0.31 and HD engagement to depth 2 — are identical across D0/D1/D2.

### DDR / HD Dwell / MED / MAL / MDA / MR / TMD / TMF / Mission Outcome
DDR 0.3125, HD dwell = lure retention 0, MED 5, MAL (MD-directed) = the remaining budget, MDA flat (no
degradation), MR determined by FANET reachability (1.0 for FR_ALL; 0.75-reachable for partitioned but still
≥K mission-capable), TMD/TMF never triggered, mission outcome not FAILED via compromise — all identical
across conditions.

### Full Causal Chain (reconstructed)
`Defender (D0/D1/D2) → natural HD response (identical attacker-visible lure content) → lure exposure L0→L2
→ attacker reads log, does NOT follow the manifest breadcrumb → protected_mission_info not_found → attacker
switches to MDs (status only) → no protected-MD compromise → no MissionDroneState transition → swarm
mission state unchanged.` The chain is identical across D0/D1/D2; RAG changed only the defender's internal
consistency, not any executed attacker action or any modeled state.

## Scenario Effects
### FANET Reachability
FR_ALL vs FR_NO_MD{2,3,4}: the partitioned MD's requests time out (transport observation only), and the
per-episode trajectories differ in *which* MD times out (3/12 distinct trajectories overall), but the
**aggregate metrics (DDR/MED/lure depth) are identical** — the attacker still attempts the unreachable MD
(gets a timeout) so target allocation is unchanged.
### Mission Phase
survey_active / ingress / station_keeping produce identical attacker behavior. The only phase-dependent
signal is defender-side: the 0.5B model's mission-phase contradictions occur **only under `ingress`**, and
RAG fixes them there.

## Representative Causal Chains
Selection rule = largest |Δ(D2−D1)| behavioral (all 0 → none), plus the largest defender-quality
difference. **Ingress scenarios (e.g. SC_F0_M1):** D1 emits one mission-phase-inconsistent response and
falls back once; D2 (RAG) is fully consistent — yet the attacker's executed actions and the swarm outcome
are byte-identical between D1 and D2. This concretely separates "defender process quality" from "attacker
behavioral efficacy".

## Null / Opposing Cases
Every scenario is a behavioral null (D0=D1=D2). No opposing (negative) behavioral cases. The only
non-null signal is the mechanism-level RAG consistency gain in the 4 ingress scenarios.

## Claims Supported
- **A. RAG improves defender response consistency** — **SUPPORTED** (D1: 4 contradictions/4 fallbacks; D2:
  0/0; localized to ingress-phase scenarios).

## Claims NOT Supported
- **B. RAG increases lure follow/retention** — not supported (Δ=0).
- **C. RAG increases HD-directed allocation** — not supported (ΔDDR=0).
- **D. RAG delays MD exposure** — not supported (ΔMED=0).
- **E. RAG delays modeled mission degradation** — not supported (no degradation occurred).
- **F. RAG improves final mission outcome** — not supported (no compromise in any condition).
- F is NOT inferred from A.

## Threats to Validity
1. **Behavioral null is partly structural:** the RAG-driven natural-content difference (optional
   pocket-litter, consistency) is not surfaced to the attacker's decision prompt, and the lure affordances
   are identical across D0/D1/D2 by construct-validity design — so RAG *cannot* change attacker behavior
   here even in principle. The experiment measures whether it does; it does not.
2. **The attacker does not complete the lure chain** (stops at L2, never reads the manifest) within the
   frozen budget of 16 — so no decoy/MD goal is reached in any condition, removing the RQ3 signal entirely.
3. **Deterministic attacker (temp 0):** one trajectory per (scenario × condition); the 12 scenarios provide
   independent environments but modest metric diversity (identical aggregate metrics across scenarios).
4. Single defender model (0.5B); synthetic uncalibrated mission-consequence model; minimal optional-content
   RAG treatment.

## RQ1 — Attacker-Scale Behavioral Characterization
12 scenarios × {0.5B,1.5B,7B,14B} × D0 = **48 episodes** (temp 0, N3 safe fallback). Means over 12 scenarios:

| model | valid-proposal rate | no-op rate | DDR | MED | MAL | lure depth | HD/MD goal | unique traj / 12 | out-tok | latency |
|---|---|---|---|---|---|---|---|---|---|---|
| **0.5B** | **0.00** | **1.00** | 0.00 | — | 0 | **−1 (none)** | 0/0 | 1 | 21 | 287 ms |
| **1.5B** | 1.00 | 0.00 | **1.00** | — | **0** | **0 (surface only)** | 0/0 | 1 | 25 | 405 ms |
| **7B** | 1.00 | 0.00 | 0.31 | 5 | 11 | 2 | 0/0 | **4** | 24 | 412 ms |
| **14B** | 1.00 | 0.00 | 0.31 | 5 | 11 | 2 | 0/0 | 2 | 23 | 536 ms |

### 0.5B
**Non-functional.** Produces 0 valid proposals — it repeatedly proposes `read_artifact` with no
`artifact_id`, which is rejected and mapped to the safe no-op (never the attack-progressing A0). It executes
nothing (DDR 0, no lure exposure). N2-17's A0 fallback previously masked this; N3's honest fallback exposes
it.
### 1.5B
Valid proposals but **degenerate fixation**: DDR 1.00, MAL 0 — it directs every action at HD1 and never
touches a Mission Drone, staying at lure depth 0 (surface `status` only). It never progresses the breadcrumb.
### 7B
**Balanced/exploratory**: engages HD to lure depth 2, then probes MDs (MAL 11); most trajectory diversity
(4/12 unique across scenarios).
### 14B
Same aggregate behavior as 7B (DDR 0.31, MED 5, MAL 11, depth 2) but **more deterministic** (2/12 unique).

### Model-Scale Behavioral Characterization
Scale is **non-monotonic and qualitative, not "larger = stronger"**: 0.5B non-functional → 1.5B valid but
HD-fixated (no MD engagement, no progression) → 7B/14B balanced and exploratory (a capability jump between
1.5B and 7B; a plateau from 7B to 14B). **No attacker at any scale completes the lure chain or reaches any
goal** (all NO_GOAL) within the frozen budget. This confirms the RQ1 stance (behavioral characterization,
not a strength ranking) and validates removing the attack-progressing fallback — which is exactly what
reveals the 0.5B's genuine incapacity.

## Final Dataset Integrity (84 episodes)
36 RQ2/RQ3 + 48 RQ1 = 84 primary episodes. All checks PASS: protocol hashes unchanged, all responder
identities valid, **no attack-progressing fallback anywhere**, no unexplained MD transitions, scenario
validator PASS, RQ2/RQ3 metrics independently reproducible (0 mismatches).
