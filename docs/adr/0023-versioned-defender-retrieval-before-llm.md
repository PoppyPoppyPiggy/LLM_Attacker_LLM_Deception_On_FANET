# ADR 0023 — Versioned Defender Knowledge Retrieval before LLM

Status: Accepted
Date: 2026-07-23
Phase: N2-9 (Defender RAG Foundation)

Relates: ADR 0016 (deterministic action contract), 0018 (rule-based belief before LLM), 0019
(deterministic decision before LLM), 0020 (modeled-surface baseline), 0021 (controlled honeytoken),
0022 (stateful rule-based deception). Project rules 1/2/4/5/9/10.

## Context

Before any LLM generation or LLM-driven retrieval, the research needs a **defender knowledge layer**
whose relevance and provenance are reproducible and falsifiable — the rule-based context-aware
retrieval baseline (H3-side) that any later LLM/RAG defender (H4) must be measured against (rules
2/5). It must not leak evaluator ground truth, must not become adaptive to hidden attacker cognition,
and must not degrade the committed N2-8 stateful behavior.

## Decision

**Use a committed, versioned, hashed deception-knowledge corpus with deterministic, metadata/state-
aware retrieval and a bounded rule-based consumer — with no LLM, no embeddings, no vector database,
no external/online retrieval, and no attacker-cognition inputs.**

- **Committed structured corpus.** `dvd/runtime/defender_corpus/` (manifest + one JSON per entry) is
  committed source, versioned and hashed; each entry is machine-filterable operational guidance
  grounded in an implemented (or explicitly DEFERRED) N2-7/N2-8 behavior, with internal `source_refs`.
- **Deterministic metadata/state-aware retrieval first.** `dvd/runtime/defender_retrieval.py` applies
  hard filters (status/action/surface/phase/required_state/forbidden_state) BEFORE a transparent
  weighted score (all weights in `dvd/runtime/defender_retrieval_policy.json`), with a fixed
  tie-break and a bounded result (hard cap 5). No embeddings / ANN / nondeterministic ordering.
- **Provenance + hash validation, fail closed.** The loader recomputes per-entry hashes and the
  corpus hash, runs a prohibited-disclosure scan, and rejects duplicates / schema-invalid entries;
  any integrity violation raises (fails closed). Every result carries corpus/policy version+hash and
  per-entry hash.
- **Bounded rule-based consumer.** `dvd/runtime/defender_knowledge_consumer.py` converts a result
  into bounded constraints (rule ids, response/consistency constraints, prohibited disclosures) —
  read-only, never mutating Honeydrone state or attacker cognition, never emitting free-form text.
- **Not attacker-belief-aware.** The retrieval query carries only defender-known / current
  attacker-visible interaction context — never `node_type_belief`, `target_value`,
  `deception_suspicion`, ranking, or switch margin. N2-9 retrieval is non-adaptive.
- **Retrieval does not connect to an LLM.** N2-9 is retrieval + rule-based consumption only.

The defender knowledge chain stays separate from attacker cognition:
`validated action + Honeydrone state + attacker-visible context → query → retrieval → rule-based
consumer → existing deterministic deception policy` (the N2-8 `HoneydroneController` remains the sole
state owner; the deception policy remains authoritative for transitions).

## Alternatives Considered

- **Embedding / semantic retrieval immediately.** Rejected for N2-9: nondeterministic, unfalsifiable
  without a rule-based baseline, and would conflate retrieval quality with model quality.
- **External vector database.** Rejected: external/network dependency, non-reproducible, violates the
  offline/deterministic and containment constraints.
- **LLM-only knowledge selection.** Rejected: no rule-based baseline to attribute an LLM contribution
  against (rules 2/5); non-deterministic.
- **Hard-coded response logic without retrieval provenance.** Rejected: loses versioned traceability
  that later ablations (retrieval vs no-retrieval) require.
- **Online / self-updating corpus.** Rejected: not reproducible; the corpus is immutable per run
  (version + hash frozen), changes require a version bump + hash regen + revalidation.

## Rationale

A deterministic, hashed, provenance-preserving retrieval baseline makes "relevant knowledge for the
current interaction" a reproducible, testable quantity (required-entry recall, forbidden exclusion,
top-1 exact, deterministic replay) before any LLM is introduced, and keeps the evaluator/attacker and
defender/attacker-cognition boundaries intact.

## Consequences

- The project gains the rule-based context-aware retrieval baseline a later LLM/RAG defender is
  measured against (rules 2/5).
- Corpus integrity is enforced (fail closed); retrieval is bounded and reproducible under fixed
  corpus/policy versions.
- Claims are bounded to deterministic retrieval quality on the implemented surfaces — NOT semantic
  generalization, adaptivity, prompt-injection resistance, or survivability.

## Invariants Introduced

1. Corpus is committed, versioned, hashed, immutable per run; loader fails closed on any integrity
   violation (hash/schema/duplicate/prohibited-disclosure).
2. Retrieval is deterministic: hard filters before scoring; transparent decomposition; fixed
   tie-break; bounded by a hard cap; same query+corpus+policy → same result.
3. The query carries no attacker cognition; retrieval is non-adaptive.
4. The consumer is read-only: it never mutates Honeydrone state, attacker evidence/belief/decision,
   or the corpus, and never emits free-form text.
5. No LLM, no embeddings, no vector DB, no external/online retrieval.
6. Evaluator ground truth never enters retrieval output in a form reaching ATT; the N2-8 visibility
   boundary and single state owner are unchanged.
7. N2-8 behavior is preserved (retrieval is observational/constraint-confirming by default).

## Compatibility With Prior ADRs

Extends 0022 (adds a knowledge/retrieval layer that guides, but does not own, deception state) and is
consistent with 0018/0019 (deterministic rule-based before LLM; no attacker-cognition feedback),
0020/0021 (network-confound separation, evaluator-side truth), and 0016 (registered-action contract
unchanged). No prior ADR is superseded.

## Deferred Work

- Retrieval-conditioned deterministic response-rule selection + retrieval ablation (no/partial/full)
  — N2-10.
- LLM generation / LLM-driven retrieval, adaptive belief-aware deception, embedding retrieval,
  external vector store — later phases, each gated by its own ADR.
- Mission/telemetry/credential knowledge families are present as DEFERRED entries only (surfaces not
  implemented; ADR 0020).
