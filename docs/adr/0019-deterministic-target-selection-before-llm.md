# 0019 — Deterministic Target Selection and Plan Revision Before LLM

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-5 (Deterministic Target Selection and Plan Revision)
- Relates: ADR 0016/0017/0018, spec §6.

## Context

N2-4 produced per-target assessment scores but did not decide what to do. N2-5 is the first
decision layer. It had to (a) not collapse the decision to a single dimension, and (b) not turn
transient N1-3 network impairment into target abandonment.

## Decision

**A deterministic, rule-based selection + plan-revision baseline — not a learned/RL/probabilistic
planner and not autonomous free-form reasoning.**

- **Causal separation preserved**: `Evidence -> Operational State -> Belief State -> Decision
  State`. Decision reads ONLY attacker-visible derived state; ground-truth/evaluator labels are
  rejected. Decision is kept out of Belief (belief = assessment; decision = selected target/plan).
- **Ranking is multi-component**, not node-type belief alone: a transparent weighted sum of
  target-value, node-type plausibility, attack-progress utility, minus deception and reachability
  penalties. A high-value / lower-plausibility target can outrank a high-plausibility / low-value
  one. All weights + thresholds live in one versioned policy file (`attacker/decision_policy.json`)
  with recorded hash — documented as a reproducible baseline, **not** an optimal policy.
- **Transient network failure never forces a switch** (mandatory). A single timeout keeps the
  target (`retained`); only persistent failure (`>= maximum_consecutive_failures`) or explicit hard
  conditions (high deception suspicion, exhausted surface) may switch. Recovery resets the failure
  counter. Validated live: a short ATT:MD1 partition produced no target oscillation
  (`['MD1','MD1','MD1']`).
- **Hysteresis** (`switch_threshold` + `minimum_hold_steps`) prevents oscillation on minor score
  changes; tie-breaking is deterministic (priority → value → progress → suspicion → lexical id).
- **Coarse plan** from a finite template set keyed on `AttackProgressState`; plan revision is
  triggered by target change / progress advance / unsupported step / persistent failure / deception
  threshold. DEFERRED actions may appear as future template steps but never fake progress
  (progress comes from evidence only). N2-5 emits *intended* plans; it does NOT execute (execution
  stays the N2-2 deterministic executor).
- **No hidden role**: the policy ranks plain visible IDs; a rename `MD1->node-a`, `HD1->node-b`
  with identical evidence/belief yields equivalent behaviour (prepares later identity blinding).
- **No RL / reward / Q-value / learned utility** — a clean deterministic comparator for later LLM
  agents.

## Consequences

- New `attacker/decision_state.py` + `decision_policy.json` + `att_decision_state.schema.json`;
  contract tests N2D-01..30; decision artifacts gitignored.
- Live ordinary-node ranking sanity + transient-partition stability PASS.
- The generic causal chain **Target-Value change → Ranking change → Target switch → Plan revision**
  is testable now (synthetic value fixture); the Honeytoken-driven specialization comes later.
