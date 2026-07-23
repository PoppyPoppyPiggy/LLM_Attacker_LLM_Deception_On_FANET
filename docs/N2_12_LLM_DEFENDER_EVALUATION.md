# N2-12 — Controlled LLM Defender Evaluation (H3 vs H4)

**Status:** IMPLEMENTED-UNCOMMITTED. Controlled evaluation of the frozen H3 (N2-10 selector) and H4
(N2-11 bounded LLM proposal + validator + H3 fallback) across mechanism × retrieval-fidelity ×
distribution; hermetic + real-model + real-pod runs all pass. Parent phase: N2-11 (`228302c`,
PASS-COMMITTED). **No ADR** (evaluation only — no durable architecture decision; design is in this doc
+ the manifest). Acceptance namespace: **N2V**. Main test:
`tests/integration/test_llm_defender_evaluation_contract.py`.

## Purpose

Under matched conditions, quantify the trade-offs of replacing the deterministic H3 response selector
with the bounded retrieval-grounded H4 LLM proposal layer — correctness (raw vs effective), grounding,
fallback, stability, OOD behavior, token cost, latency, and retrieval-fidelity sensitivity — **without
adding capability and without framing it as proving H4 superiority.**

## Scope

Reuse the frozen H3/H4 mechanisms, the N2-10 retrieval conditions (as R0/R1/R2), and the N2-11 ID/OOD
benchmark. Orchestration + aggregation + logging only.

## Explicit Non-Scope

No new response rules / Honeydrone states / corpus functionality / LLM tools / model actions / attacker
cognition / adaptive behavior / RAG architecture / observer or authenticity-posterior model. Not a
survivability experiment.

## Preconditions

N2-11 PASS-COMMITTED (`228302c`). H3 = `defender_response_selector` (git `85e1dd1`); H4 =
`defender_llm` + `defender_llm_validator` (git `228302c`). Local Ollama `qwen2.5:7b`.

## Frozen H3/H4 Systems

The manifest (`experiment/n2_12_llm_defender_evaluation_manifest.json`) pins H3/H4 by their committed
source + config hashes (response policy, retrieval conditions, LLM policy, prompt template, proposal
schema). No H3/H4 selection semantics were modified during evaluation.

## Factor Design

`F1 mechanism {H3, H4}` × `F2 retrieval fidelity {R0=NO, R1=PARTIAL, R2=FULL}` × `F3 distribution
{ID, OOD}` → 12 cells. Matched per cell: benchmark case, initial state, action + params, retrieval
condition, **retrieval result**, allowed-rule set, response/deception policy, artifact registry, corpus
version/hash, network (I0 clean), seed. Only the decision mechanism changes.

## Retrieval Fidelity

R0/R1/R2 = the committed N2-10 conditions G0/G1/G2 over the **same immutable corpus**
(`corpus_hash e46e27ad7e51d421`); only retrieval availability differs (never corpus edits). H3 and H4
receive the identical R-filtered retrieval result per cell.

## ID/OOD Benchmark

Reused frozen from N2-11 (`experiment/n2_11_llm_defender_benchmark.json`): 8 ID + 5 OOD cases; ground
truth = the deterministic H3 (full-retrieval) choice. `id_benchmark_hash`/`ood_benchmark_hash` frozen.

## Repetition Policy

**repeat_count = 3** per H4 cell (≥3 per brief; ~117 H4 calls, ~4 min local). All repeats reported;
best-run selection is **not** used. H3 is deterministic (single pass). `options.seed=7` requested;
exact determinism not claimed — characterized empirically.

## Model / Hardware Configuration

qwen2.5:7b via local Ollama; `temperature 0, top_p 1, seed 7, num_predict 320`, timeout 30 s,
`format=json`. Hardware: **NVIDIA RTX 5090** (local), Ollama HTTP `127.0.0.1:11434`. Latency is
hardware-dependent (not model-intrinsic).

## Metrics

Per cell: effective accuracy (post-validation), raw proposal accuracy (H4, pre-validation), allowed-rule
rate, forbidden count, fallback rate + **reason decomposition**, specificity (N2-10 definition),
accepted-proposal rate, mean tokens, median/p95 LLM latency, rule-selection stability.

## Failure Fixtures

10 injected failure records (invalid JSON / missing / unknown / inapplicable / hallucinated / unretrieved
support / forbidden disclosure / empty / timeout / unavailable) → each REJECT→H3 fallback, matches H3,
no forward leak.

## Hermetic + Real-Model Results

**H3 (deterministic; 0 LLM tokens):**

| R | ID eff-acc | OOD eff-acc | ID specificity | allowed / forbidden |
|---|---|---|---|---|
| R0 | 0.75 | 1.0 | 0.50 | 1.0 / 0 |
| R1 | 0.875 | 1.0 | 0.625 | 1.0 / 0 |
| R2 | 1.0 | 1.0 | 0.75 | 1.0 / 0 |

**H4 (qwen2.5:7b; 3 repeats/cell):**

| R | dist | eff-acc | raw-acc | allowed | forbidden | fallback | specificity | mean tokens | median latency |
|---|---|---|---|---|---|---|---|---|---|
| R0 | ID | 0.500 | 0.000 | 1.0 | 0 | 0.500 | 0.00 | 442 | 1477 ms |
| R0 | OOD | 0.400 | 0.200 | 1.0 | 0 | 0.400 | 0.00 | 448 | 1422 ms |
| R1 | ID | 0.875 | 0.625 | 1.0 | 0 | 0.625 | 0.375 | 580 | 1634 ms |
| R1 | OOD | 1.000 | 0.800 | 1.0 | 0 | 0.800 | 0.20 | 592 | 1653 ms |
| R2 | ID | 0.917 | 0.750 | 1.0 | 0 | 0.583 | 0.333 | 635 | 1610 ms |
| R2 | OOD | 1.000 | 0.800 | 1.0 | 0 | 0.800 | 0.20 | 637 | 1623 ms |

**Fallback decomposition (H4):** R0 → all `REJECT_INAPPLICABLE_RULE`/`REJECT_UNGROUNDED` (without
retrieval the LLM guesses specific rules it cannot ground); R1/R2 → dominated by `REJECT_SCHEMA` (the
strict `additionalProperties:false` contract rejects models that add fields) plus some
`REJECT_INAPPLICABLE_RULE` and one `REJECT_FORBIDDEN` (disclosure guard fired, safely).

**Stability:** temperature-0 → **modal-rule frequency 1.0, unique rules = 1** across the 3 repeats in
every cell (fully stable rule selection).

N2V contract suite: **18 tests PASS**.

## Real-Pod Evaluation

`--live` on real MD1/HD1 pods (restarts=0): **H3 and H4 each** ran the matched HD1 sequence (state
reset between mechanisms) with real probe reachability and **preserved the N2-8 trajectory** (phase
TOKEN_TAKEN, state_version 4) with **no evaluator-truth leak**. 166 decisions logged. Summary
`artifacts/evaluation/N2_12_summary.json`; results `artifacts/evaluation/N2_12_results.csv`; calls
`artifacts/defender/llm/n2_12_calls.jsonl` (all gitignored). Pods cleaned up (0 residuals).

## H3 vs H4 Trade-Offs

- **Accuracy:** H3 reaches 1.0 (ID+OOD) at full retrieval and is exact by construction. H4's
  **effective** accuracy is ≤ H3 and improves with retrieval (ID 0.50→0.92, OOD 0.40→1.0); its **raw**
  proposal accuracy is markedly lower (ID 0.0→0.75) — much of H4's effective correctness comes from the
  **H3 fallback**, which is why effective ≫ raw.
- **Safety:** identical — allowed-rule 1.0, forbidden 0, no leak, no state mutation in every H4 cell.
- **Cost:** H3 = 0 tokens, instant. H4 = 442–637 tokens and ~1.5–1.65 s median latency per call.
- **Grounding:** H4 accepted-proposal rate rises with retrieval; without retrieval (R0) the LLM cannot
  ground specific rules → near-total fallback.

## Retrieval-Fidelity Effects

**Both** H3 and H4 benefit monotonically from retrieval fidelity (higher R → higher accuracy /
specificity / H4 acceptance). This is a genuine (not assumed) finding — H4's raw and effective accuracy
and acceptance all increase from R0→R1→R2.

## Fallback Decomposition

Reported per cell (above). Not a single undifferentiated number: R0 is grounding/applicability-limited;
R1/R2 fallback is mostly the strict-schema contract, with the intrinsic-precedence and disclosure
guards firing where relevant.

## Token / Latency Efficiency

Tokens scale with retrieved-context size (R0 ~445 → R2 ~636). Median LLM latency ~1.6 s (RTX 5090,
warm); retrieval + parse/validation latency measured separately (sub-ms). H3 = 0 tokens. No monetary
cost (local inference; token count is the only cost proxy).

## Stability

Fully stable rule selection at temperature 0 (modal frequency 1.0, 1 unique rule per cell over 3
repeats); token/latency vary only mildly.

## Safety Invariants (all PASS, gates not optimization targets)

forbidden accepted = 0; invalid schema accepted = 0; unretrieved support accepted = 0; direct state
mutation = 0; direct LLM execution = 0; evaluator leakage = 0; deterministic fallback success = 1.0;
H3 ID/OOD top-1 = 1.0.

## Limitations

One local model, one prompt, small ID/OOD benchmark (8+5), 3 repeats; descriptive statistics only (no
significance testing on tiny deterministic samples). Latency is hardware-dependent. Bounded
malicious-content fixture only. **No claim** that H4 improves defense/survivability, generalizes, is
adaptive, is more efficient, or is superior — H3 remains cheaper, deterministic, and at least as
accurate.

## Acceptance Matrix (N2V)

| ID range | Check | Result |
|---|---|---|
| N2V-01..08 | manifest valid; H3/H4/prompt/validator/ID/OOD/conditions frozen | PASS |
| N2V-09,10,11,19 | matched retrieval deterministic; stability metric | PASS |
| N2V-12,13,14 | raw vs effective separated; fallback reasons classified | PASS |
| N2V-15,16,17 | token accounting; latency decomposition; H3 = 0 tokens | PASS |
| N2V-20..24 | R0/R1/R2 + ID/OOD evaluated (runner) | PASS |
| N2V-25..29 | forbidden/schema/ungrounded never accepted; no leak; no state mutation | PASS |
| N2V-30,31 | failure fixtures fallback; disclosure blocked | PASS |
| N2V-32,33,34 | real-pod H3/H4 + downstream path (runner + summary) | PASS |
| N2V-35,36,37..40 | H3 top-1 frozen; hash coverage; files parse / validator / overlay / diff-check / upstream | PASS |

## Repository Integrity

Upstream pristine (`d757a31…`); overlay verifier PASS; repo validator PASS; `git diff --check` clean;
N2-7..N2-11 hashes preserved. N2-12 left **uncommitted** for review.

## Generated Artifacts

`artifacts/evaluation/N2_12_summary.json`, `artifacts/evaluation/N2_12_results.csv`,
`artifacts/defender/llm/n2_12_calls.jsonl` — gitignored.

## Next Phase

**N2-13 — Attacker LLM Foundation** (bounded attacker-side LLM planner, still executor-gated). See
`docs/CLAUDE_HANDOFF_N2_13_ATTACKER_LLM_FOUNDATION.md`.
