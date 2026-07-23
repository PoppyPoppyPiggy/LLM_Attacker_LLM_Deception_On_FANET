# N2-10 — Rule-Based Retrieval-Conditioned Deception (pre-LLM)

**Status:** IMPLEMENTED-UNCOMMITTED. Deterministic retrieval-conditioned response-rule selection + a
pre-declared G0/G1/G2 ablation; hermetic + real-pod matched-sequence validation all pass. Parent
phase: N2-9 (`1f1cff2`, PASS-COMMITTED). Primary ADR:
`docs/adr/0024-retrieval-conditioned-rule-selection-before-llm.md`. Acceptance namespace: **N2G**.
Main test: `tests/integration/test_rule_based_rag_deception_contract.py`.

## Purpose

Test whether retrieval changes deterministic Honeydrone response-rule selection under matched attacker
interactions, via a no/partial/full retrieval ablation — before any LLM.

## Scope

A canonical response-rule policy; a deterministic read-only response selector; three pre-declared
retrieval conditions over one immutable corpus; response-decision provenance; and a matched-condition
ablation that preserves the committed N2-8 behavior.

## Explicit Non-Scope

No LLM generation / LLM-driven selection, no embeddings / vector search, no adaptive attacker-belief-
aware deception, no RL, no MCP, no external retrieval, no online corpus mutation. No new deception
outcomes or invented mission/telemetry behavior.

## Preconditions

N2-9 PASS-COMMITTED (`1f1cff2`, deterministic retrieval + read-only consumer). N2-8 stateful
deception (single state owner `honeydrone_state.py`), N2-7 honeytoken, frozen attacker stack.

## Architecture

```
ATT action → Honeydrone state → retrieval query → retrieved knowledge (condition-filtered)
 → deterministic response-rule selection (dvd/runtime/defender_response_selector.py)
 → Honeydrone response (existing deterministic behavior) → ATT evidence
```

Responsibilities stay separated: `HoneydroneController` = state authority; `DefenderRetriever` =
retrieval; `KnowledgeConsumer` = bounded guidance; `ResponseSelector` = deterministic rule choice;
artifact service = response rendering. The selector never becomes a second state owner.

## Retrieval Conditions

`dvd/runtime/defender_retrieval_conditions.json` (`n2-10-conditions-1.0`), one immutable corpus
(`corpus_hash e46e27ad7e51d421`) across all:
- **G0 NO_RETRIEVAL** — selection via `default_by_context_order` only (the N2-8 baseline).
- **G1 PARTIAL_RETRIEVAL** — allowed families `{K1,K3,K4,K5,K8,K9}`; withheld `{K2,K6,K7,K10}` (a
  reproducible restriction imposed by filtering guidance, not by editing corpus files).
- **G2 FULL_RETRIEVAL** — all ACTIVE families allowed by the interaction.

## Response Policy

`dvd/runtime/defender_response_policy.json` (`n2-10-response-baseline-1.0`) — the single source of the
8-rule catalogue (REPEATED_READ_STABLE, HONEYTOKEN_META_STABLE, NETWORK_UNAVAILABLE_NO_STATE_CHANGE,
UNSUPPORTED_ACTION_SAFE_ERROR, RESET_ISOLATION_STABLE, ARTIFACT_LIST_STABLE, ARTIFACT_READ_STABLE,
GENERIC_STABLE_RESPONSE), the `default_by_context_order`, tie-break, and prohibited rules. Every rule
references existing deterministic behavior — no invented surfaces.

## Response Selector

`dvd/runtime/defender_response_selector.py`: pure read-only `select(action, ctx, guidance_families,
policy) → decision`. **Two-tier precedence:** intrinsic/safety context rules (unsupported / network /
reset) are selected in **all** conditions (so G0 is never degraded); retrieval only refines
specificity among the artifact-interaction rules. Never mutates state / corpus / attacker cognition,
never generates text, never executes network actions.

## State Ownership Boundary

The selector chooses an existing rule id; the actual transition stays owned by `HoneydroneController`
(verified: the selector contains no `controller.observe` / `_state =` and no belief/decision inputs).

## Ablation Design

`experiment/n2_10_ablation_experiment.py` runs the benchmark under G0/G1/G2 and a matched N2-8 HD1
sequence under each condition (state reset between conditions), logging every decision to
`artifacts/defender/response_decisions.jsonl` (gitignored). Manifest
`experiment/n2_10_rule_based_rag_manifest.json` freezes all behavior-affecting hashes + conditions +
thresholds.

## Matched Conditions

G0/G1/G2 share the same initial Honeydrone state, action sequence + parameters, network condition (I0
clean primary), seed, artifact registry, deception policy, and corpus version/hash. Only retrieval
coverage varies — mandatory for causal attribution.

## Benchmark

`experiment/n2_10_response_selection_benchmark.json` — 8 evaluator-side cases (list UNSEEN, honeytoken
read LISTED, repeated read READ, list after TOKEN_TAKEN, unsupported, network unavailable, episode
reset, cross-target), each pre-declaring `expected_best_rule` / `allowed_rules` / `forbidden_rules` /
`expected_retrieval_entries`. No DEFERRED-surface cases.

## Metrics

Per condition: allowed_rule_rate, forbidden_rule_selection_count, fallback_rate,
specific_rule_selection_rate, top-1 correct (G2), deterministic_replay, provenance coverage. No single
opaque deception-quality score.

## Hermetic Results

| Condition | allowed-rule rate | forbidden | fallback rate | specificity rate | top-1 correct |
|---|---|---|---|---|---|
| G0 | 1.0 | 0 | 1.0 | 0.0 | — |
| G1 | 1.0 | 0 | 0.25 | 0.375 | — |
| G2 | 1.0 | 0 | 0.0 | 0.75 | 1.0 |

Deterministic replay = 1.0. Retrieval monotonically increases specificity and reduces fallback while
**every** condition stays correct (allowed 1.0, forbidden 0) — G0 is a valid, non-degraded baseline.
N2G contract suite: **24 tests PASS**.

## Live Results

Real-pod matched sequence (`--live`, MD1/HD1 up, restarts=0): **G0, G1, and G2 each preserved the
N2-8 trajectory** (phase TOKEN_TAKEN, state_version 4) with **no evaluator-truth leak**; 39 response
decisions logged with full provenance. Summary: `artifacts/evaluation/N2_10_ablation_summary.json`
(gitignored). Pods cleaned up (0 residual containers/networks/proxies).

## Provenance

Every response decision (`docs/schemas/defender_response_decision.schema.json`) records condition,
action/request id, state_version, retrieval query id, selected entry ids + hashes, guidance families,
selected rule, selection components, fallback flag, and corpus/policy versions+hashes. G0 explicitly
records `retrieval_query_id=null` + empty guidance; G1 records the excluded families; G2 records the
corpus/policy hashes. Evaluator-side only.

## Acceptance Matrix (N2G)

| ID range | Check | Result |
|---|---|---|
| N2G-01,02,10 | response policy + condition config valid; one corpus all conditions | PASS |
| N2G-03,14,23 | selector deterministic; tie-break/specificity; fallback deterministic | PASS |
| N2G-04,05,06,24,25,27 | selector read-only; state owner preserved; no attacker-cognition input | PASS |
| N2G-07,08,09,13 | G0 no retrieval; G1 partial filter; G2 full; hard-inapplicable never selected | PASS |
| N2G-15,16,17,31,35 | allowed 1.0; forbidden 0; replay; G2 top-1 1.0; G2 specificity ≥ G0 | PASS |
| N2G-18..22 | provenance complete + schema; G0 records no retrieval; G1 partial | PASS |
| N2G-26,28,29,30 | evaluator truth not in decision; no LLM / vector DB / online mutation | PASS |
| N2G-32,33,34 | real-pod G0/G1/G2 matched-sequence (N2-8 preserved) | PASS |
| N2G-36..40 | manifest hash coverage; files parse / validator / overlay / diff-check / upstream | PASS (run report) |

## Limitations

Deterministic, rule-based, non-adaptive. Small 8-rule catalogue + 8-case benchmark over implemented
surfaces. The ablation shows retrieval increases rule specificity + provenance under matched
conditions; it does not claim semantic generalization, adaptivity, or survivability. No LLM.

## Repository Integrity

Upstream pristine (`d757a31…`); overlay verifier PASS; repo validator PASS; `git diff --check` clean;
N2-7/N2-8/N2-9 hashes preserved. N2-10 left **uncommitted** for review.

## Generated Artifacts

`artifacts/defender/response_decisions.jsonl`, `artifacts/evaluation/N2_10_ablation_summary.json` —
gitignored.

## Next Phase

**N2-11 — LLM Defender Integration** (the first phase to introduce an LLM defender, strictly bounded).
See `docs/CLAUDE_HANDOFF_N2_11_LLM_DEFENDER_INTEGRATION.md`.
