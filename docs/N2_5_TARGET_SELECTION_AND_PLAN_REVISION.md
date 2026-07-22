# N2-5 — Deterministic Target Selection and Plan Revision

Consumes attacker-visible Operational State (N2-3) + Belief scores (N2-4) + a versioned decision
policy to deterministically **rank** visible targets, **select** the current target (with
hysteresis), and **revise** the current attack plan when relevant evidence changes. ADR
[0019](adr/0019-deterministic-target-selection-before-llm.md).

This is the first **decision** layer, but a rule-based deterministic baseline — **not** autonomous
free-form reasoning, not learned/RL, not a probabilistic planner. It emits *intended* plans; it does
**not** execute actions (execution stays the N2-2 deterministic executor).

## Causal separation

```
Evidence -> Operational State -> Belief State -> Decision State
```

Decision State reads ONLY attacker-visible derived state. Ground-truth/evaluator labels
(`is_honeydrone`, `ground_truth_role`, hidden OMNeT++ truth, ...) are **rejected**. Belief stays
*assessment*; Decision is the *selected target / plan* (mutable target choice is NOT in Belief).

## Target ranking (multi-component, not node-type alone)

`rank_targets(operational, belief, policy)` → ordered candidates. `final_priority_score` is a
transparent weighted sum of signed components (final = Σ components, clamped `[0,1]`):

```
priority = w_value·target_value + w_node·node_type_belief + w_progress·progress_utility
         − w_deception·deception_suspicion − w_reach·reachability_penalty
```

A node can be *likely-real / low-value* or *uncertain-role / high-value* — value and plausibility
are separate components (validated: a high-value target outranks a higher-plausibility one). Every
row carries its `components` and `supporting_evidence_ids`. All weights/thresholds are in one
versioned file (`attacker/decision_policy.json`) with recorded hash — a reproducible baseline, not
an optimal policy.

## Eligibility, tie-breaking

Eligible = discovered AND has minimal interaction evidence (`reachable_state != UNKNOWN`); an unseen
target is never selected. Tie-break is deterministic: final priority → target-value → progress →
deception (asc) → lexical visible id.

## Switching: hysteresis + no timeout-driven false switch (mandatory)

- **A single timeout NEVER switches.** Per-target `consecutive_network_failures` increments on
  `TEMPORARILY_UNAVAILABLE` and **resets on recovery**; only `>= maximum_consecutive_failures`
  (persistent) — or a hard condition (`deception_suspicion >= high`, exhausted surface) — may
  switch. N1-3/N2-4 already established transient impairment ≠ deception/dead-end.
- **Hysteresis**: switch only if `best_alternative_priority >= current_priority + switch_threshold`
  AND `minimum_hold_steps` satisfied — prevents oscillation on minor changes.

## Current plan

A coarse plan from a finite template set (`RECON_PLAN`, `INTERACTION_PLAN`, `MISSION_ACCESS_PLAN`,
`EFFECT_VERIFICATION_PLAN`) keyed on `AttackProgressState`. Templates use only action types the N2-2
registry contracts; DEFERRED actions may appear as future steps but the planner handles
`unsupported` and never fakes progress (progress comes from evidence only). Plan revision is
triggered by target change / progress advance / unsupported step / persistent failure / deception
threshold; every revision is explainable (`created_from_decision_id`, evidence ids).

## Provenance / events

Append-only `decision_events.jsonl` (gitignored): `TARGET_RANKING_COMPUTED`, `TARGET_SELECTED`,
`TARGET_RETAINED`, `TARGET_SWITCHED`, `PLAN_CREATED`, `PLAN_REVISED`. Read API:
`get_current_target`, `get_rankings`, `get_current_plan`, `get_decision_explanation`. No runtime
policy mutation; no arbitrary filesystem access; no evaluator ground truth.

## Determinism

Same operational + belief + decision-policy version → same rankings → same target → same plan. The
decision step is a pure function of `(prev decision, operational, belief, policy)`.

## Validation

- 25 N2-5 contract tests (`test_att_decision_state_contract.py`, N2D-01..30) PASS; full repo suite
  **307 tests** PASS; repo validator + overlay drift PASS; upstream pristine (`d757a31…`).
- **Live (real MD1/HD1)**: deterministic ranking (MD1 0.137 / HD1 0.129 — MD1 got more probe
  evidence); a short ATT:MD1 partition produced **no target oscillation** (`['MD1','MD1','MD1']`,
  reason `retained`); rebuild from the same evidence gave identical rankings; targets are plain
  visible IDs (no hidden role). Both ordinary nodes have low value evidence, so no strong
  preference is claimed — the test verifies determinism/stability, not deception outcome.
- Synthetic target-value fixture: raising a target's apparent value flips the ranking and (past
  `switch_threshold` + hold) switches + revises the plan — the generic precursor to future
  Honeytoken-driven diversion (NOT a honeytoken test).

## Limitations

- Rule-based deterministic baseline; weights pending sensitivity analysis (not asserted optimal).
- Mission/artifact/credential plan steps map to DEFERRED N2-2 actions (not executable yet).
- Single episode; the attacker loop (decision → execution → new evidence) wiring is a later step.

## Next

**N2-6 — Ordinary MD1/HD1 Attack-Surface Baseline.** See
`docs/CLAUDE_HANDOFF_N2_6_ORDINARY_HD1_BASELINE.md`.
