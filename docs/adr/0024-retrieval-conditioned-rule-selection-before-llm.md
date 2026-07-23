# ADR 0024 — Retrieval-Conditioned Deterministic Response-Rule Selection before LLM

Status: Accepted
Date: 2026-07-23
Phase: N2-10 (Rule-Based Retrieval-Conditioned Deception)

Relates: ADR 0018/0019 (deterministic rule-based before LLM), 0021 (controlled honeytoken), 0022
(stateful rule-based deception, single state owner), 0023 (versioned deterministic retrieval).
Project rules 2/4/5.

## Context

N2-9 built a deterministic retrieval layer that retrieves provenance-preserving deception guidance,
integrated observationally. Before any LLM, the research needs to test whether that retrieved
knowledge **changes deterministic response-rule selection** under matched attacker interactions — and
to measure it with a no/partial/full retrieval ablation — while the committed N2-8 stateful behavior
and state ownership stay intact.

## Decision

**Retrieval may condition which existing deterministic response rule is selected, via a bounded
read-only selector, measured by a pre-declared G0/G1/G2 ablation — with state transitions still owned
solely by `HoneydroneController`, and no LLM / embeddings / vector DB / attacker-belief-awareness.**

- **One canonical response policy.** `dvd/runtime/defender_response_policy.json`
  (`n2-10-response-baseline-1.0`) holds the response-rule catalogue (each referencing existing
  deterministic behavior — no invented mission/telemetry), the `default_by_context_order` (the valid
  N2-8 baseline), tie-break, and prohibited rules. No selection constant lives in Python.
- **One deterministic selector.** `dvd/runtime/defender_response_selector.py` chooses a rule from
  (validated action + Honeydrone state + condition-filtered retrieval guidance). It is read-only:
  never generates text, never mutates state / corpus / attacker cognition, never executes network
  actions.
- **Two-tier precedence (G0 never degraded).** Intrinsic/safety context rules (unsupported /
  network-failure / reset) take precedence in **all** conditions (they are part of the N2-8
  baseline); retrieval only refines **specificity** among the artifact-interaction rules
  (repeated-read, honeytoken-metadata, list/read). So G0 selects valid-but-broad rules; G2 selects
  the most-specific guidance-backed rule; correctness holds in every condition.
- **Three pre-declared conditions, one corpus.** G0 NO_RETRIEVAL, G1 PARTIAL_RETRIEVAL (a reproducible
  restricted family set), G2 FULL_RETRIEVAL — differences imposed **only** by
  `dvd/runtime/defender_retrieval_conditions.json`, never by editing corpus files or making per-
  condition corpus copies. Same `corpus_hash e46e27ad7e51d421` across all conditions.
- **Not attacker-belief-aware.** Neither the retrieval query nor the selector reads
  `node_type_belief`/`target_value`/`deception_suspicion`/ranking/switch margin.
- **Pre-registered + hashed.** `experiment/n2_10_rule_based_rag_manifest.json` freezes the response
  policy, condition config, corpus, deception policy, registries, benchmark, and thresholds before the
  final run.

The causal chain: `ATT action → Honeydrone state → retrieval query → retrieved knowledge →
deterministic response-rule selection → Honeydrone response → ATT evidence`. Still no LLM.

## Alternatives Considered

- **LLM generation immediately after N2-9.** Rejected: no deterministic retrieval-conditioned baseline
  to attribute an LLM contribution against (rules 2/5).
- **Retrieval directly mutating state.** Rejected: violates the single-state-owner rule (0022); the
  selector must remain read-only, transitions stay with `HoneydroneController`.
- **Separate corpora per ablation condition (`corpus_full/partial/none`).** Rejected: not comparable;
  the ablation must vary only retrieval coverage over one immutable corpus.
- **Attacker-belief-aware response optimization.** Rejected: N2-10 is non-adaptive by design.
- **Random response variation.** Rejected: non-deterministic, unfalsifiable.

## Rationale

A deterministic ablation over one immutable corpus makes "does retrieval change response-rule
selection" a reproducible, falsifiable quantity (allowed-rule rate, forbidden count, specificity,
fallback rate, top-1 correctness, provenance completeness), while a two-tier precedence keeps the
no-retrieval baseline valid so the comparison is honest.

## Consequences

- The project gains a measurable retrieval→response-selection ablation that a later LLM defender is
  compared against; retrieval demonstrably increases rule specificity + provenance without changing
  correctness or state ownership.
- Claims are bounded to deterministic retrieval-conditioned rule selection with a measurable ablation
  — NOT LLM contribution, adaptivity, or survivability.

## Invariants Introduced

1. `HoneydroneController` remains the sole state owner; the selector never mutates state/corpus/
   attacker cognition and issues no direct state mutation.
2. All three conditions share one committed corpus; condition differences come only from the condition
   config (no corpus edits / copies).
3. Intrinsic context rules take precedence in all conditions, so G0 stays a valid N2-8 baseline
   (allowed-rule rate 1.0, forbidden selection 0).
4. Selection is deterministic and replayable; retrieval query + selector carry no attacker cognition.
5. Every response decision records full provenance (condition, retrieval query, selected entries +
   hashes, guidance, chosen rule, corpus/policy versions+hashes).
6. No LLM / embeddings / vector DB / external retrieval / online corpus mutation.
7. N2-8 invariants (single owner, monotonicity, retry idempotency, isolation, visibility boundary,
   network≠deception) are preserved in every condition.

## Compatibility With Prior ADRs

Extends 0023 (retrieval now conditions rule selection, still deterministic and pre-LLM) and preserves
0022 (single state owner), 0018/0019 (deterministic, no belief feedback), 0021 (evaluator-side truth,
H1 leakage). No prior ADR is superseded.

## Deferred Work

- LLM defender integration (strict output schema, retrieval-grounded prompt, response validator,
  deterministic fallback, token/latency accounting, failure containment, no direct state mutation) —
  N2-11, gated by its own ADR.
- Any adaptive/belief-aware response optimization remains out of scope.
