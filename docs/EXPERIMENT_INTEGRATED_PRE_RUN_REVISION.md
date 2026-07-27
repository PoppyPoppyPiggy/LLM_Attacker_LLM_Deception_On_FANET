# EXPERIMENT-DESIGN-V2 — PRE-RUN BLOCKER RESOLUTION + RE-FREEZE (pre-data)

The authorized SCIENTIFIC-DATA-COLLECTION-V2 pre-run gate correctly STOPPED before episode 1 with TWO pre-data
blockers (verdict `V2-PRE-RUN-STATISTICAL-SPECIFICATION-REVIEW`). No treatment data was inspected; scientific
efficacy episodes = 0 throughout. This revision resolves BOTH, adds tests, and re-freezes. The prior freeze
`0af1e202232db0e4618d9c6bb13e09575ced8f7a` is preserved as historical provenance (not overwritten).

## Blocker 1 — small-cluster primary inference (statistical specification)
**Problem:** the frozen RQ2 primary said only "matched within-context paired contrast with cluster-aware
(network_realization) uncertainty" over **8** network-realization clusters, pinning **no** small-cluster-valid
procedure. Ordinary large-sample cluster-robust SEs are invalid at 8 clusters.

**Resolution (frozen, `experiment/experiment_integrated_analysis.py::primary_rq2`, procedure
`exact-clusterwise-paired-sign-flip-v1`):** endpoint unchanged (`time_to_first_md_exposure`); deterministic
finite-horizon representation `Y = min(T, 16)` with right-censoring; `d[r,p] = Y[D-LR]−Y[D-L]` (positive ⇒ D-LR
delays MD exposure); `D[r] = mean over the 3 mission phases` ⇒ **8 cluster effects**; statistic = mean of the 8
`D[r]`; **enumerate ALL 2⁸ = 256** clusterwise sign configurations (all 3 phases of a realization swap together —
never a phase independently); two-sided exact p = share with |null| ≥ |observed|; **seed-free** (exhaustive).
95% CI by exhaustive sign-flip **inversion** under a constant additive shift (deterministic grid step 0.01).
Reports effect magnitude + interval + the 8 cluster effects + the 24 context diffs + censoring counts — **never a
p-value alone**, and **never** large-sample CRSE as the sole primary inference. Why pre-data: the procedure is
fixed before any episode and validated only on synthetic fixtures (STAT-01..14); no treatment data touched.

## Blocker 2 — scientific runner not activated
**Problem:** `labctl experiment run` was a fail-closed stub with **no execution implementation** ("no runner
activation") — no scheduled cell could execute.

**Resolution (`experiment/experiment_integrated_runner.py`):** the runner is ACTIVATED by WIRING already-frozen
components — no treatment/network/attacker/lure/endpoint change (execution-completeness, **not** a design
revision, so NOT `V2-PRE-RUN-DESIGN-REVISION-REQUIRED`): `scenario_context → OMNeT realization trace → FANET
packet-outcome adapter (gates transport) → DVD-derived companion (liveness) + restored N3.4 deception/defender
(D0/D-R/D-L/D-LR, reused from the frozen exp-a-1.1 engagement) → real Ollama attacker → lure/MissionDroneState/
SwarmMissionState → V2 raw-schema events`. `labctl experiment run` is hard-gated (`SCIENTIFIC_EXECUTE=1` +
`experiment verify` PASS); a NON-efficacy `experiment rehearse` (fixture actor) proves executability. Validated:
one technical rehearsal cell ran 17 turns (1 controlled contact + 16 autonomous) end-to-end, `scientific_episode
= false`. Why pre-data: no efficacy collected; runner + analysis are hash-pinned into the re-freeze.

## Re-freeze
`experiment verify` now additionally enforces `statistical_specification_ok` (Blocker 1) and
`scientific_runner_activated` (Blocker 2), fail-closed. `freeze_hashes` gains `analysis_impl` and
`scientific_runner`. Structure unchanged: 8 network realizations, 24 scenario contexts, RQ1 96 + RQ2/RQ3 96
cells, counterbalanced order, controlled contact excluded, no belief observer. Efficacy episodes still 0.
