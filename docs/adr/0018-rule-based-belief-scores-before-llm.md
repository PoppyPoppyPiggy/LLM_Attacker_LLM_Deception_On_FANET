# 0018 — Rule-Based Evidence-Conditioned Belief Scores Before Learned or LLM-Based Inference

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-4 (Evidence-Conditioned Attacker Belief State)
- Relates: ADR 0017 (Evidence History source of truth), spec §6, project rule 2/4/5.

## Context

N2-3 froze the factual layer (append-only Evidence History + deterministic Operational State).
N2-4 is the first *inference* layer: per-target assessment scores. Two questions had to be settled
before writing it: (1) probabilistic/learned vs. rule-based; (2) how to avoid reading N1-3 network
impairment as deception.

## Decision

**A transparent, rule-based, evidence-conditioned baseline — not a learned or LLM model, and not a
calibrated posterior.**

- Three scores in `[0,1]`, kept **conceptually distinct**: `node_type_belief_score`,
  `target_value_score`, `deception_suspicion_score`. They are documented as **deterministic
  heuristic assessment scores, NOT calibrated Bayesian posteriors** (no `P(real)` notation, no
  `bayes`/`posterior` in code). This satisfies project rule 2 (no LLM contribution claim without a
  rule-based context-aware baseline first).
- **All weights live in one versioned policy file** (`attacker/belief_policy.json`) with a recorded
  `policy_version` + hash — no scattered constants (rule 4/5: weights are a reproducible baseline,
  never presented as optimal).
- **Evidence-only derivation.** Belief reads ONLY Evidence History (and state reducible to it);
  ground-truth/evaluator labels are rejected at build. Deterministic: same evidence + same policy
  version → same belief (byte-equivalent rebuild).
- **Network failure is separated from deception (mandatory).** `timeout` / `network_unavailable`
  carry weight 0 for node-type and deception; the policy caps any network-attributable delta at 0.
  N1-3 impairment can time out a legitimate target, so a timeout is network-failure evidence, never
  role/deception evidence — validated live (partition/recovery on ordinary MD1: suspicion Δ = 0).
- **Deception suspicion is not `1 - node_type_belief`.** It stays at a neutral/low baseline unless
  EXPLICIT inconsistency evidence exists (semantic/temporal/cross-surface). Those evidence types are
  not produced by the current ordinary runtime, so meaningful suspicion testing uses a clearly
  labelled synthetic fixture; live ordinary nodes keep baseline suspicion.
- **Assessment only.** N2-4 does NOT select, rank, switch, or execute the next action (that is
  N2-5). Every contribution is explainable (`assessment_components` reference evidence ids).

## Consequences

- New `attacker/belief_state.py` + `belief_policy.json` + `att_belief_state.schema.json`; contract
  tests N2B-01..; belief artifacts gitignored under `artifacts/attacker/`.
- Live false-positive sanity + impairment false-positive tests PASS (ordinary MD1/HD1: baseline
  suspicion; impairment not read as deception).
- N2-5 will consume these scores + attack progress for deterministic target ranking/selection/plan
  revision; a learned/LLM inference model, if ever added, must be justified against this baseline.
