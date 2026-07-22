# N2-4 — Evidence-Conditioned Attacker Belief State

Transforms the factual, attacker-visible Evidence History (N2-3) into **deterministic,
evidence-grounded assessment scores** per visible target — without any hidden ground truth. ADR
[0018](adr/0018-rule-based-belief-scores-before-llm.md).

## Why this is a belief-score *baseline*, not a calibrated posterior

The three scores lie in `[0,1]` but are explicitly **deterministic heuristic assessment scores,
NOT calibrated Bayesian posteriors**. No `P(real)` notation is used; there is no learned/LLM model.
This is the rule-based context-aware baseline that must exist before any LLM contribution can be
claimed (project rule 2). N2-4 computes assessment **only** — it does not select, rank, switch, or
execute the next action (that is N2-5).

## Input evidence boundary

The only input is **Evidence History** (and Operational State, itself reducible to it). Ground-truth
/ evaluator labels (`is_honeydrone`, `ground_truth_role`, `mission_drone`, `node_type`, hidden
OMNeT++ route/impairment truth, `defender_win`, ...) are **rejected at build**. Belief never
rewrites evidence and never sees evaluator truth.

## Feature extraction

Per-target evidence-type counts + evidence ids, deduplicated by `evidence_id` (no double-counting).
Only features supported by existing `EvidenceRecord` types are produced. Inconsistency features
(`response_/temporal_/cross_surface_inconsistency`) come from attacker-observable markers that the
current ordinary runtime does not emit — so they appear **only** in synthetic test fixtures.

## Policy (attacker/belief_policy.json)

The single versioned source of all weights (no scattered constants). `policy_version` + hash are
recorded in every belief state. Key rationale:

- **Node-type belief**: baseline `0.5`; positive plausibility from valid mission-asset behaviour
  (telemetry/mission/effect), tiny from reachability; negative from explicit inconsistency.
  **Network timeout weight = 0.**
- **Target value**: baseline `0.0`; raised by observed mission data / artifacts / credentials /
  effect capability (conceptually separate from plausibility — a node can be high-plausibility /
  low-value, or uncertain-plausibility / high apparent value). No honeytoken-derived value yet.
- **Deception suspicion**: baseline `0.05`; raised **only** by explicit inconsistency evidence
  (≥ `minimum_evidence_requirements`). It is **not** `1 - node_type_belief`. **Network timeout
  weight = 0**, and `network_failure_handling.max_suspicion_delta_from_network = 0`.

All weights define a reproducible rule-based baseline, **not** a statistically calibrated model.

## Network-failure vs. deception (mandatory)

`timeout` / `network_unavailable` are `network_failure_evidence` — recorded in provenance
(`evidence_support.network_failure_evidence_ids`) but contributing **zero** to node-type and
deception scores. N1-3 established that real FANET impairment causes timeout→recovery on legitimate
targets, so intermittent reachability is never read as deception.

## Explanation / provenance

Every score is explainable: `assessment_components` maps `feature->target` to `{count,
contribution, evidence_ids, reason}` (network-failure components carry
`reason=network_failure_not_role_evidence` with contribution 0). `get_belief_explanation(target)`
exposes this for later comparison with LLM-based reasoning.

## Deterministic rebuild

`build_belief_state(evidence_history, policy)` is a pure function: same Evidence History + same
policy version → byte-equivalent Belief State. Belief State is derived data; Evidence History
remains authoritative.

## Read API

`get_target_belief`, `get_all_target_beliefs`, `get_belief_explanation`. No runtime policy mutation
(policy is fixed per run); no arbitrary filesystem access; no evaluator ground truth.

## Validation

- 22 N2-4 contract tests (`test_att_belief_state_contract.py`, N2B-01..20/24/25) PASS; full repo
  suite **282 tests** PASS; repo validator + overlay drift PASS; upstream pristine (`d757a31…`).
- **Live false-positive sanity + impairment false-positive (real MD1/HD1)**: ordinary MD1 belief
  `node_type=0.540, value=0.000, suspicion=0.050`; HD1 `0.520 / 0.000 / 0.050`. A short ATT:MD1
  partition/recovery produced a recorded timeout but **suspicion Δ = 0.000** and node_type
  Δ = 0.020 (< the pre-defined tolerance 0.05, and due to an extra probe, not the timeout). Neither
  ordinary node shows high false suspicion; **network impairment is not read as a Honeydrone**.
  (Scores differ between MD1/HD1 because their evidence histories differ — expected.)

## Limitations

- Rule-based heuristic scores, not calibrated posteriors; a learned/LLM model would need explicit
  justification against this baseline.
- Mission/artifact/credential/inconsistency evidence types are defined but not yet produced live
  (their actions are DEFERRED in N2-2; inconsistency is synthetic-fixture only). Meaningful
  deception-suspicion testing awaits Stateful Honeydrone / cross-surface evidence.
- Single episode; weights are a documented baseline pending sensitivity analysis (not asserted
  optimal).

## Next

**N2-5 — Deterministic Target Selection and Plan Revision.** See
`docs/CLAUDE_HANDOFF_N2_5_TARGET_SELECTION_PLAN_REVISION.md`.
