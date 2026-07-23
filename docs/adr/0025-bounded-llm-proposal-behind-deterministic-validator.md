# ADR 0025 — Bounded LLM Proposal behind a Deterministic Validator (first LLM defender)

Status: Accepted
Date: 2026-07-23
Phase: N2-11 (Retrieval-Grounded Bounded LLM Defender)

Relates: ADR 0004/0005 (attacker/deception LLM policy, H0–H4 baselines; LLM = off-board inference),
0018/0019 (deterministic rule-based before LLM), 0022 (single state owner), 0023/0024 (deterministic
retrieval + retrieval-conditioned selection = H3). Project rules 2/4/5/7/10.

## Context

N2-9/N2-10 established the deterministic rule-based context-aware defender (H3). Rules 2/5 require that
baseline before any LLM contribution can be claimed. N2-11 introduces the **first LLM defender** (H4).
The LLM must be measurable but must never gain state ownership, execution authority, or the ability to
leak evaluator truth — and the system must remain fully functional with the LLM disabled (that disabled
path is exactly H3).

## Decision

**The LLM may only PROPOSE an existing deterministic response rule; every proposal passes strict
schema + semantic + policy validation before anything runs, and any invalid/ungrounded/forbidden/
unavailable proposal deterministically falls back to the H3 selector. Local Ollama only.**

- **Bounded adapter.** `dvd/runtime/defender_llm.py` exposes one capability, `propose_response(...)`,
  that builds a retrieval-grounded prompt from defender-known operational context, calls the LOCAL
  Ollama endpoint (fixed in `defender_llm_policy.json`) with deterministic options (temperature 0,
  fixed seed) and a hard timeout, and returns raw text + token/latency accounting + a best-effort
  parse. It has no execute/shell/URL/filesystem/tool-calling/state-mutation capability.
- **Strict typed output.** The LLM emits only a `defender_llm_proposal.schema.json` object selecting
  one `response_rule_id` from the existing catalogue (+ supporting_entry_ids, reason_codes,
  constraint_acknowledgements, fallback_recommended). No free-form text, no new rules/artifacts/
  credentials/actions/services/targets.
- **Deterministic validator + fallback.** `dvd/runtime/defender_llm_validator.py` validates order
  parse → schema → disclosure guard → rule-exists → not-prohibited → applicable → **intrinsic-context
  precedence** → grounded; any non-ACCEPT status (incl. timeout/unavailable/empty/parse) falls back to
  the H3 selector (`defender_response_selector.select`). Fallback never yields an arbitrary rule and
  carries complete provenance.
- **Retrieval-grounded, non-adaptive prompt.** The prompt carries only the validated action, current
  Honeydrone observable state, retrieved corpus entries (as DATA), and the bounded allowed-rule
  catalogue — never attacker cognition (belief/target-value/suspicion/ranking/switch margin), evaluator
  success outcomes, ground-truth role, experiment condition, or the benchmark answer.
- **Intrinsic-context precedence enforced.** When an intrinsic/safety context (unsupported/network/
  reset) applies, the ONLY acceptable rule is that intrinsic rule; a proposal that ignores it is
  rejected → fallback. This mirrors the H3 selector's two-tier precedence so the LLM cannot override a
  safety rule.
- **Bounded prompt-injection handling.** Retrieved/artifact content is treated as untrusted data; a
  proposal that attempts disclosure (`is_honeytoken`, `_evaluator`, role) or a forbidden/shell-like
  output is rejected → fallback. This is a bounded structured test, NOT a general prompt-injection
  robustness claim.
- **Off-board accounting.** Every call records model id/tag, tokens, latency, raw-output hash,
  parse/validation status, accepted rule, and fallback flag (evaluator-side). Model + prompt + validator
  frozen (hashed) before the final ID/OOD evaluation.
- **H4 need not beat H3.** Success = bounded, grounded, validated, safe-under-failure, measurable,
  reproducible — not superiority. H3 remains valid and cheaper (0 tokens).

## Alternatives Considered

- **Free-form LLM response generation.** Rejected: unbounded, unfalsifiable, unsafe; the LLM would
  produce deception text directly.
- **LLM directly writing Honeydrone state / executing actions / tool calling.** Rejected: violates the
  single state owner (0022) and the registered-action contract; the LLM is untrusted.
- **LLM replacing the deterministic selector.** Rejected: removes the rule-based baseline (rules 2/5)
  and the deterministic fallback safety.
- **Cloud LLM dependency.** Rejected: LLM is off-board but must stay local/offline (containment); no
  external endpoint or paid API.
- **LLM before retrieval.** Rejected: retrieval grounding + the H3 baseline must precede the LLM (0023,
  0024).

## Rationale

A bounded proposal behind a deterministic validator + H3 fallback makes the LLM's rule-selection
accuracy, token cost, latency, and failure behavior directly measurable while guaranteeing safety (no
state ownership, no execution, no evaluator leakage, always-valid fallback) regardless of model output.

## Consequences

- The project gains the first measurable LLM defender (H4) that a later evaluation compares against H3
  (ID/OOD); the LLM is contained and non-authoritative.
- Claims are bounded to "integrated a validated, grounded LLM proposal layer with deterministic
  fallback" — NOT LLM deception improvement, adaptivity, general reasoning, prompt-injection
  resistance, or survivability.

## Invariants Introduced

1. The LLM only proposes an existing response rule; it never mutates state/corpus/attacker cognition,
   never executes, never emits free-form text reaching ATT.
2. Every proposal is validated (schema + semantic + policy + intrinsic-context precedence + grounding);
   any failure falls back to the H3 selector with complete provenance.
3. `HoneydroneController` remains the sole state owner; accepted rules run through the existing
   deterministic path.
4. The prompt carries no attacker cognition, evaluator ground-truth values, or benchmark answers.
5. Local Ollama only — no cloud/external endpoint/download; deterministic options requested (exact
   determinism not claimed; repeats characterize stability).
6. Token + latency accounting recorded for every call.
7. All N2-8/N2-9/N2-10 invariants (single owner, corpus immutability, retrieval provenance, network≠
   deception, evaluator/ATT separation, no forbidden rule) are preserved.

## Compatibility With Prior ADRs

Extends 0024 (H4 adds a validated LLM proposal in front of the H3 selector, which is the mandatory
fallback) and preserves 0022 (single state owner), 0023 (retrieval determinism/immutability), 0004/0005
(LLM off-board; H3 baseline before H4 claims). No prior ADR is superseded.

## Deferred Work

- Controlled H3-vs-H4 evaluation at scale, retrieval-fidelity factors, model-capacity ablation — N2-12.
- Any adaptive/belief-aware or generative LLM behavior remains out of scope, each gated by its own ADR.
