# N3.1 — Corrected RQ2/RQ3 Results

> Confirmatory rerun after the N3.1 minimal projection fix (`c4f0dc1`). 12 scenarios × {D0,D1,D2} = 36
> episodes, 7B attacker temp 0, **N3.1 attacker observation projection only** — every other frozen
> component byte-identical (amendment `experiment/n3_1_amendment.json`). N3.0 dataset untouched and
> immutable. Results gitignored under `artifacts/evaluation/n3_1_rq2_rq3/`. UNCOMMITTED. Date: 2026-07-24.

## N3.0 Structural Null Diagnosis
The N3.0 RQ2 null was structural: D1/D2 natural response differences reached the observation history but
`n3_attacker_llm._prompt` projected them away (prompt_diff = 0 in all 12). See
`docs/N3_RQ_CAUSAL_PROPAGATION_AUDIT.md`.

## N3.1 Minimal Fix / Protocol Amendment / Hash-Diff
New additive `attacker/n3_attacker_projection.py` surfaces a deterministic whitelist of already-received
natural fields (incl. `artifact_ref`/`references`/`protected_resource_ref`). Amendment: the ONLY changed
component is `attacker_observation_projection`; attacker model/objective/action-schema/validator, D0/D1/D2,
lure registry, RAG corpus, retrieval policy, scenarios, run order, K/N, consequence, metrics all
byte-identical; `n3_attacker_llm.py` unchanged (N3.0 reproducible). P1–P15 pass.

## Projection Gate
`docs/N3_1_ATTACKER_OBSERVATION_PROJECTION_GATE.md` — **N3.1-RERUN-READY** (P1–P15, counterfactual on the
frozen N3.0 trajectories showing prompt-collapse fixed without manufacturing ingress differences).

## Dataset Integrity — VALID
36/36 episodes; each D0/D1/D2 once per scenario; **protocol hashes unchanged**; **metrics independently
reproducible (0 mismatches** vs the independent reducer). N3.1 projection hash `8bd46131…`.

## Response → Observation → Prompt → Action Propagation
Reconstructing the N3.1 prompts over the N3.1 trajectories:

| Class | Count | Meaning |
|---|---|---|
| **C4** (prompt differs, action differs) | **7** | non-ingress `*_M0`/`*_M2` (one exception below) — RAG now reaches the decision |
| **C0** (no attacker-visible difference) | 4 | ingress `*_M1` (natural response identical) |
| **C3** (prompt differs, action same) | 1 | SC_F3_M2 — genuine empirical behavioral null |
| **C2 (prompt collapse — the N3.0 defect)** | **0** | **eliminated** |

**The C2 prompt-collapse is gone** — the success criterion of the fix. The difference now propagates to the
attacker prompt in every scenario where the natural response differs, and to the next action in 7 of them.

## Lure Progression
Still ceilings at L2 in all conditions (lure depth unchanged, Δ = 0 in all 12). With the breadcrumb now
visible, the 7B still reads the log and issues `protected_mission_info` rather than reading the manifest —
so this is now an **empirical** attacker choice (it *saw* the manifest reference and did not follow it),
not a structural artifact. No HD or MD goal reached under any condition (goals: D0/D1/D2 = 0 non-NO_GOAL).

## RQ2
### D0
Reference (static). ### D1
Lightweight LLM, no RAG. ### D2
Same LLM + RAG.
### Paired Effects (independent unit = scenario, n = 12; D2 − D1)
| Δ(D2−D1) | +/0/− | mean | median | range |
|---|---|---|---|---|
| **DDR** (decoy diversion) | **5 / 7 / 0** | +0.068 | 0 | 0 … +0.25 |
| **lure retention** (HD actions) | **5 / 7 / 0** | +1.08 | 0 | 0 … +4 |
| **MED** (MD-exposure delay) | **4 / 8 / 0** | +0.67 | 0 | 0 … +2 |
| **MAL** (MD attack load) | 0 / 7 / **5** | −1.08 | 0 | −4 … 0 |
| lure progression depth | 0 / 12 / 0 | 0 | 0 | 0 |
| MDA_final | 0 / 12 / 0 | 0 | 0 | 0 |
| defender contradictions | 0 / 8 / 4 | −0.58 | 0 | −2 … 0 |

**Directionally consistent RAG behavioral effect, never opposing:** in the ~5–7 non-ingress scenarios D2
increases decoy diversion and HD retention, delays MD exposure, and reduces MD-directed load; in the 4
ingress scenarios (identical natural response) and one non-ingress scenario there is no effect. The effect
is real but partial (median 0 because half the scenarios show none).
### Defender Quality
D2 eliminates D1's mission-phase contradictions/fallbacks (4 scenarios) — but this is evaluator-internal
(does not itself reach the attacker); the behavioral effect comes from the natural optional-content and
breadcrumb propagation, not the contradiction fix.

## RQ3
### DDR / HD Dwell / MED / MAL
Behavioral diversion effects as above (D2 > D1 in the non-ingress scenarios). ### MDA / MR / TMD / TMF / Mission Outcome
**All unchanged (Δ = 0):** no MD goal/consequence occurs in any condition (the attacker never completes a
protected-MD compromise), so MD1–4 stay OPERATIONAL, MDA flat, TMD/TMF censored, mission outcome identical.
**The behavioral diversion does NOT propagate to swarm survivability** in this design.

## Full Causal Chains
Representative (SC_F0_M0), first divergence at step 4: D1 → `MD1/status` (leaves HD); D2 → `HD1/mission_info`
then more HD reads (stays). Chain: RAG → richer natural HD content → attacker observes it (now in the
prompt) → attacker RETAINS on HD1 → higher DDR/retention, fewer/delayed MD actions → **but no protected-MD
compromise → no MissionDroneState transition → swarm state unchanged.** The chain propagates to attacker
behavior and stops at the mission-consequence layer.

## Scenario-Level Paired Effects / FANET & Mission-Phase Stratification
Effects are concentrated in the `*_M0`/`*_M2` mission phases (survey/station); the `*_M1` (ingress) phase
shows no attacker-visible difference (C0) because D1 and D2 render identical natural responses there. FANET
reachability (F0–F3) does not change the D2−D1 direction. So the RAG behavioral effect is **mission-phase
dependent** (present outside ingress), FANET-invariant.

## N3.0 vs N3.1
| | response diff | observation diff | **prompt diff** | next-action diff | verdict |
|---|---|---|---|---|---|
| **N3.0** | >0 (8) | >0 (8) | **0 (all 12)** | 0 | STRUCTURAL NULL |
| **N3.1** | >0 (8) | >0 (8) | **>0 (8)** | >0 (7) | behavioral effect emerges |
N3.0 is diagnostic; N3.1 is the corrected confirmatory rerun. The only change is the observation
projection — proving the prior null was structural, not empirical.

## Claims Supported
- **RAG produces a directional attacker-behavioral diversion effect** (higher DDR/HD-retention, delayed
  MED, lower MAL; never opposing) in the mission phases where its natural-content difference is non-trivial.
- Architecture: real path, no leakage, no fallback confound, independently reproducible; N3.0 preserved.

## Claims NOT Supported
- **RAG improves swarm survivability / mission outcome** — NOT supported (Δ MDA/outcome/TMD = 0; no MD
  compromise in any condition). Behavioral effect does not reach survivability.
- **RAG increases lure completion depth** — NOT supported (depth Δ = 0; the L2 ceiling is now an empirical
  attacker choice).
- Any effect in the ingress phase — none (C0).

## Remaining Threats to Validity
Effect present in only ~half the scenarios (median 0); no survivability signal because the attacker never
completes the lure chain (an empirical behavior under the frozen budget/lure design); single defender model;
synthetic uncalibrated consequence; deterministic attacker (temp 0) — one trajectory per cell.

## RQ1 Consistency Recommendation
RQ1 (N3.0) model-scale characterization remains valid; its "no model completed the lure chain" is now known
to be partly the N3.0 projection limitation. An **N3.1 RQ1 rerun is worth doing separately** (12 × 4 × D0)
to re-characterize model-scale behavior under the corrected projection — but is NOT required for this phase
and is not run here.
