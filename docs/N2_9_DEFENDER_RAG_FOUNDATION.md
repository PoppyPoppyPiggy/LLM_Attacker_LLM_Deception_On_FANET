# N2-9 — Defender Knowledge / RAG Foundation (pre-LLM)

**Status:** IMPLEMENTED-UNCOMMITTED. Deterministic retrieval + rule-based consumer complete; benchmark
+ hermetic equivalence + a real-pod retrieval-guided run all pass. Parent phase: N2-8 (`a8fa269`,
PASS-COMMITTED). Primary ADR: `docs/adr/0023-versioned-defender-retrieval-before-llm.md`. Acceptance
namespace: **N2R**. Main test: `tests/integration/test_defender_rag_foundation_contract.py`.

## Purpose

Establish a versioned defender knowledge layer that retrieves relevant, provenance-preserving
deception guidance for the current Honeydrone interaction context **before** an LLM is introduced —
the rule-based context-aware retrieval baseline a later LLM/RAG defender must be measured against.

## Scope

Committed versioned corpus; deterministic metadata/state-aware retrieval with hash/provenance
validation; a bounded rule-based consumer; a deterministic benchmark; and observational integration
that preserves the committed N2-8 stateful behavior.

## Explicit Non-Scope

No LLM generation, no LLM-driven retrieval selection, no embeddings / vector DB / ANN, no external or
online retrieval, no online corpus mutation, no attacker-belief-aware/adaptive deception, no RL, no
MCP. No new deception outcomes are introduced.

## Preconditions

N2-8 PASS-COMMITTED (`a8fa269`, live D1/D2 closed). Frozen attacker stack N2-1..N2-5; ordinary
baseline N2-6; honeytoken N2-7; stateful deception N2-8 (single state owner `honeydrone_state.py`).

## Architecture

```
validated ATT action + Honeydrone state snapshot + attacker-visible interaction context
 → retrieval query (defender-known context only; NO attacker cognition)
 → deterministic retrieval over the versioned corpus (hard filters → transparent score → bounded)
 → retrieval result (corpus/policy version+hash, per-entry hash, provenance)
 → rule-based consumer → bounded guidance (rule ids + response/consistency constraints + prohibited disclosures)
 → existing N2-8 deterministic deception policy (UNCHANGED authority; HoneydroneController still sole state owner)
```

The defender knowledge chain is separate from the attacker chain
(`Action→Result→Evidence→Operational→Belief→Decision`); retrieval/consumer never mutate ATT evidence,
belief, decision, or the Honeydrone state.

## Corpus Design

`dvd/runtime/defender_corpus/` (committed source): `corpus_manifest.json` + `entries/<id>.json`.
**12 entries — 10 ACTIVE, 2 DEFERRED.** Each ACTIVE entry maps to a real implemented behavior:
K1 artifact continuity, K2 honeytoken metadata consistency, K3 repeated-read semantics, K4 retry/
idempotency, K5 network-failure separation, K6 temporal consistency, K7 cross-surface consistency,
K8 error/unsupported handling, K9 evaluator-truth non-disclosure, K10 state reset/isolation. Two
DEFERRED entries (K11 mission, K12 telemetry) document honestly that those surfaces are not
implemented (ADR 0020) — they are hard-excluded from retrieval by status.

## Corpus Integrity

`corpus_hash` is deterministic over the sorted `{entry_id: entry_hash}` map (not filesystem order),
`corpus_hash = e46e27ad7e51d421`. `load_corpus()` recomputes every entry hash + the corpus hash,
runs a prohibited-disclosure scan (rejects any entry carrying a ground-truth KEY like `is_honeytoken`
or a real-secret marker), and rejects duplicate ids / schema-invalid entries — **failing closed**
(raises) on any violation. Immutable per run.

## Retrieval Query

`docs/schemas/defender_retrieval_query.schema.json`. Carries only defender-known / current
attacker-visible context (action_type, surface_id, deception_phase, focus_artifact_state,
focus_value_class, network_observation_class, interaction_context, action_supported, max_results).
**Forbidden**: attacker `node_type_belief`/`target_value`/`deception_suspicion`/ranking/switch margin.

## Retrieval Policy

`dvd/runtime/defender_retrieval_policy.json` (`n2-9-retrieval-baseline-1.0`) — the single source of
all weights, hard-exclusion rules, tie-break, `max_results=3`, and hard cap 5. A deterministic
retrieval baseline, NOT a learned semantic retriever.

## Ranking

Hard filters (status/action/surface/phase/required_state/forbidden_state) run **before** scoring — a
high soft score can never override an incompatibility. Score = transparent weighted sum
(action_type_match + state_match[3.0×constraints] + surface_match + phase_match +
knowledge_family_match + priority_component); each component is exposed in `ranking_components` and
sums to `score`. Specificity dominates, so the most-specific applicable entry ranks first; the
always-applicable non-disclosure guardrail (K9) stays present via priority.

## Provenance

Every result carries corpus_version/hash, retrieval_policy_version/hash, per-entry hash,
matched_fields, and reason_codes. The retrieval-guided run appends evaluator-side events to
`artifacts/defender/retrieval_events.jsonl` (gitignored). Never exposed to ATT.

## Rule-Based Consumer

`dvd/runtime/defender_knowledge_consumer.py`: a pure read-only function of (result, corpus, state
snapshot, action) → bounded guidance {selected_rule_ids, required_response_constraints,
required_consistency_constraints, prohibited_disclosures, unsupported_behavior}. It never mutates
state/belief/decision/corpus and never emits free-form text; rule ids come only from the corpus.

## Integration With N2-8

Observational / constraint-confirming: retrieval + consumption run alongside the committed N2-8 HD1
sequence and produce guidance + provenance without changing transitions. The deception policy remains
authoritative; the `HoneydroneController` remains the sole state owner.

## Benchmark Design

`experiment/n2_9_retrieval_benchmark.json` — 8 cases grounded in N2-8 interactions (list in UNSEEN,
read of the honeytoken in LISTED, repeated read in READ, probe timeout, retry-duplicate, episode
reset, cross-target, unsupported action). Each case pre-declares expected required / allowed /
forbidden entries.

## Static Results

- **required-entry recall = 1.0**, **forbidden-entry retrieval count = 0**,
  **top-1 exact (single-rule cases) = 1.0**, **deterministic replay = 1.0** (8 cases; avg 3.0
  selected/query, max 3).
- N2R contract suite: **31 tests PASS**. Corpus integrity fail-closed paths (duplicate id,
  prohibited disclosure, corpus-hash mismatch) verified via temp corpora.

## Live Results

Real-pod retrieval-guided run (`experiment/n2_9_retrieval_experiment.py --live`, MD1/HD1 up,
restarts=0): the committed N2-8 HD1 sequence with retrieval enabled preserved the N2-8 state
trajectory (phase TOKEN_TAKEN, state_version 4), logged retrieval provenance per action, and leaked
no evaluator truth. Hermetic equivalence identical. Summary:
`artifacts/evaluation/N2_9_retrieval_summary.json` (gitignored).

## Acceptance Matrix (N2R)

| ID range | Check | Result |
|---|---|---|
| N2R-01..04 | manifest/entry schema + corpus/entry hashes | PASS |
| N2R-05,06,21 | duplicate id / prohibited disclosure / corpus-hash mismatch fail closed | PASS |
| N2R-07..09 | policy + query + result schemas valid | PASS |
| N2R-10..13,18,19 | hard action/state/surface filters; deferred excluded; unknown action/surface safe | PASS |
| N2R-14..17,20 | score decomposition; deterministic order/tie-break; max-results cap; determinism; malformed rejected | PASS |
| N2R-22,23,24 | recall 1.0; forbidden 0; top-1 exact 1.0 | PASS |
| N2R-25..27 | consumer bounded / no state mutation / no cognition mutation | PASS |
| N2R-28,29,30 | result carries no ground truth; provenance complete; corpus immutable | PASS |
| N2R-31 | manifest hash coverage; N2-8 preserved | PASS |
| N2R-32 | live retrieval-guided validation (real pods) | PASS |
| N2R-33..36 | no LLM / no external network / no vector DB / no online mutation | PASS |
| N2R-37..41 | files parse / validator / overlay / diff-check / upstream | PASS (run report) |

## Limitations

Deterministic metadata/state-aware retrieval, NOT semantic/learned. Small deliberate corpus (12
entries) covering only implemented N2-7/N2-8 surfaces; DEFERRED families are documented, not
functional. No statistical generalization is claimed from the small deterministic benchmark. No
LLM/adaptivity/prompt-injection/survivability claim.

## Repository Integrity

Upstream pristine (`d757a31…`); overlay verifier PASS; repo validator PASS; `git diff --check` clean;
N2-7/N2-8 hashes preserved. N2-9 left **uncommitted** for review.

## Generated Artifacts

`artifacts/defender/retrieval_events.jsonl`, `artifacts/evaluation/N2_9_retrieval_summary.json` — both
gitignored.

## Next Phase

**N2-10 — Rule-based RAG-conditioned deception response selection** (still pre-LLM). See
`docs/CLAUDE_HANDOFF_N2_10_RULE_BASED_RAG_DECEPTION.md`.
