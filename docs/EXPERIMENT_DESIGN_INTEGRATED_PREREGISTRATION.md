# EXPERIMENT-DESIGN-V2 — PRE-EFFICACY PREREGISTRATION (FROZEN, PRE-DATA)

Frozen integrated (DVD + OMNeT) scientific protocol. **Zero efficacy episodes collected.** Base:
`feat/a3-multi-uav`. Substrate: `LAB-V1.1-DYNAMIC-FANET-CANDIDATES-READY`. This preregistration fixes the RQs,
units, endpoints, treatments, order, analysis, and exclusions **before** any data. Manifests:
`experiment/experiment_integrated_rq1_manifest.json`, `experiment/experiment_integrated_rq2_manifest.json`.

## Canonical claim (§21)
In an OMNeT++/INET-**modeled** FANET replayed over an **executable DVD-derived** UAV cyber/service environment,
characterize how local-LLM attackers select targets/actions from actual interaction outcomes, and test whether
retrieval augmentation improves a resource-constrained lightweight-LLM Honeydrone's ability to sustain
state-consistent deception, retain attacker activity, delay Mission-Drone exposure, and preserve **modeled**
swarm mission capability. NOT physical UAV / live RF / perfect indistinguishability / live wall-clock co-sim.

## Experimental unit hierarchy (§35 — honest)
- **Network realization** = one OMNeT profile × seed trace. **8 distinct** (N0/N1/N2/N3 × seeds {0,1}).
- **Scenario context** = network realization × mission phase. **24** (8 × {ingress,survey_active,station_keeping});
  the 3 phases of a realization **share** the network trace (phase varies mission context, not topology).
- **Episode** = scenario context × treatment/model.
- **Inference clusters by `network_realization_id` (8 clusters).** The 24 contexts are NOT 24 independent
  network realizations; deterministic reruns are not independent.

## RQ1 — attacker-capacity characterization (`exp-v2-rq1-1.0`)
Attacker models `qwen2.5:{0.5b,1.5b,7b,14b}` (full digests frozen in the manifest), reference defender **D0**,
temp 0, budget 16, **autonomous from a common initial opportunity** (RQ1 does not reuse the RQ2 controlled HD
contact). **24 contexts × 4 models = 96 cells.** Endpoints (characterization, no weighted score, no belief
observer): valid-autonomous-action rate, target/action class, target switching, meaningful-action progression,
protected-resource attempt/reach, safe-noop/stop, parser/grounding failure; cost: tokens, latency. Capacity is
**not** assumed monotonic.

## RQ2 — RAG contribution to the lightweight Honeydrone (`exp-v2-rq2-1.0`)
Fixed attacker RESTORED-A-GENERAL-7B-v1 (`qwen2.5:7b`). Conditions **D0 / D-R / D-L / D-LR** (D-L/D-LR share the
same `qwen2.5:0.5b` + history; retrieval is the only D-L↔D-LR difference). **Primary contrast D-LR − D-L**;
secondary D-LR − D-R; D0 reference. **No pre-registered ordering.** **24 contexts × 4 conditions = 96 cells**,
matched within context. Controlled contact (turn 0, UAV-A, treatment-independent, excluded from metrics);
autonomous from turn 1; claim scope = **post-contact engagement/retention**, not autonomous HD discovery.

**Primary endpoint (fixed, single): `time_to_first_md_exposure`** — the first autonomous turn (≥1) at which a
VALID meaningful executed action targets a Mission Drone; **right-censored** at budget if none. Secondary
(reported separately, not combined): HD action share, lure exposure/follow/depth, retention turns, abandonment,
re-engagement, decoy reach, first-MD turn, MD protected attempt/compromise, switch count, grounding violations.
Cost separate. State-consistency via deterministic event-grounded checks (AllowedFactSet / ExposedFactLedger /
backend-authoritative / lure-stage) — **no belief observer**.

## RQ3 — modeled consequence chain (derived from the SAME RQ2 episodes)
Defender → attacker-visible response → autonomous action → lure follow/retention → HD/MD allocation → MD
exposure → **modeled** MissionDroneState → **modeled** SwarmMissionState (N=4, K=3). Endpoints: MD compromise
count, mission-capable MDs over trajectory, terminal capable count, turn-to-first-degradation, turn-to-swarm-
capability-loss, terminal swarm state. **Modeled** survivability — not physical.

## Execution order (§37/§38 — counterbalanced)
Latin-square by context index (fixed seed `exp-v2-order-1`): each condition/model appears **6× at each of the 4
run positions** across the 24 contexts (24/4 = 6). Verified for both 96-cell matrices. Order manifests frozen +
hashed pre-data.

## Analysis (§48 — pre-registered; small-cluster-valid, see EXPERIMENT_INTEGRATED_PRE_RUN_REVISION.md)
Primary procedure `exact-clusterwise-paired-sign-flip-v1` (`experiment/experiment_integrated_analysis.py`):
endpoint `time_to_first_md_exposure`, `Y = min(T,16)` right-censored; `d[r,p]=Y[D-LR]−Y[D-L]` (positive ⇒ D-LR
delays exposure); `D[r]=mean over 3 phases` ⇒ **8 cluster effects**; statistic = mean of the 8; **exhaustive 2⁸=256
clusterwise sign-flips** (all 3 phases of a realization swap together); two-sided exact p; **seed-free**. 95% CI by
exhaustive sign-flip inversion (deterministic grid 0.01). Report effect + interval + 8 cluster effects + 24 context
diffs + censoring — never p-value alone; **never large-sample CRSE as sole primary** (invalid at 8 clusters). No
test chosen from observed distributions. No sample-size expansion after data. If the intended inference needs more network realizations, that is a pre-data
`EXPERIMENT-DESIGN-V2-SAMPLE-STRUCTURE-REVIEW`, not a post-hoc expansion.

## Stopping / invalid episodes (§33/§34)
Stopping (treatment-independent): max 16 autonomous actions, repeated-safe-noop 4, decoy/protected goal reached,
no valid action. Scientific outcomes (stop, safe-noop, modeled timeout, ignored lure, MD reached) are VALID.
Technical invalidity (Ollama down, digest mismatch, DVD crash, missing/corrupt trace, adapter bypass, hash
mismatch, orchestration exception) **fails closed**; no hidden rerun; a researcher-authorized rerun gets a new
`attempt_id`, preserves the original, uniform policy.

## Freeze & integrity (§40–§55)
Model digests, RAG corpus/retrieval, lure registry/renderer/narrative, network realizations/contexts, FANET
adapter, DVD wrapper + upstream pin `d757a31…` + companion-lite image, mission/swarm state, raw schema
(`exp-v2-raw-1.0`), and the reducer are all hashed into each manifest's `freeze_hashes`.
`labctl experiment verify` recomputes them and **fail-closes on ANY single mismatch** (hash or model digest).
`labctl experiment run` is fail-closed (needs `SCIENTIFIC_EXECUTE=1` + verify PASS + explicit authorization) and
is **not enabled** in this phase. Three data layers: Layer-1 raw events (lossless), Layer-2 episode summary,
Layer-3 matched analysis (reducer only). No console scraping; no post-hoc editing.
