# N2-17 — Attacker Model Capacity Factor (Qwen2.5 Parameter Scale)

**Status:** IMPLEMENTED-UNCOMMITTED. Varies ONLY the Qwen2.5 parameter scale (0.5B/1.5B/7B/14B, all
Q4_K_M) under the frozen A1 bounded planner (prompt/policy/validator/A0 fallback), N2-2 executor, fixed
defender **H3**, and fixed network **I0**. Hermetic snapshot + sequential + real local models all
invariants pass; real-pod per-profile validation is the execution layer. Parent phase: N2-16
(`2b843e0`, PASS-COMMITTED). **No ADR** (evaluation extension). Namespace: **N2M** (the task suggested
N2C, but N2C is the committed N2-2 action-contract namespace; reusing it would collide, so N2M is used).
Main test: `tests/integration/test_attacker_model_capacity_contract.py`.

## Purpose

How does parameter scale within one Qwen2.5 family affect bounded attacker atomic-action planning under
an identical prompt, validator, fallback, attacker-visible state, defender, network, and execution
contract? Secondary: does the conservative repeated-recon behaviour observed at 7B persist across
scales?

## Factor-Selection Rationale

N2-15 (attacker mechanism = strong effect), N2-16 (defender null; network valid-but-indirect, 1/18
exposed) leave the next justified uncertainty as **attacker model parameter scale** — not because
larger is assumed better, but to test whether the 7B conservatism is scale-sensitive under the SAME
bounded planner. **Why not retrieval fidelity yet:** it interacts with the already-null defender axis
(low marginal yield). **Why not agent structure yet:** large architecture scope; deferred to the N2-18
decision.

## Explicit Non-Scope

No multi-agent structure, no retrieval-fidelity ablation, no second network condition, no prompt/policy
tuning, no other model family, no mission-survivability endpoint. Model size is a **factor**, not a
capability-truth label.

## Frozen Environment

Held fixed (byte-identical to the historical A1 = C70): A1 prompt, policy options, validator, A0
fallback, N2-2 executor, action registry, belief/decision policy, attacker objective, target registry,
honeytoken; defender **H3** (deterministic full retrieval, 0 defender LLM tokens); network **I0** clean;
action budget 8; common engine (`experiment/common/factorial_episode.py`, source hash `509afb84`).
The A1 adapter reads `model_tag` from the policy, so each profile overrides **only** `model_tag`.

**Why H3:** deterministic, 0 defender tokens, full committed retrieval, removes H4 nondeterminism.
**Why I0:** model size changes inference latency; the transient I2 window would confound parameter
scale with wall-clock treatment exposure (N2-16: only 1/18 I2 episodes exposed), so capacity is
evaluated under I0 only.

## Model Profiles / Quantization Audit

`experiment/n2_17_attacker_model_profiles.json`. **No quantization confound** — all four are `Q4_K_M`,
ctx 32768, arch qwen2:

| Profile | tag | digest | params | quant |
|---|---|---|---|---|
| C05 | qwen2.5:0.5b | a8b0c5157701 | 494.03M | Q4_K_M |
| C15 | qwen2.5:1.5b | 65ec06548149 | 1.5B | Q4_K_M |
| C70 | qwen2.5:7b | 845dbda0ea48 | 7.6B | Q4_K_M (historical A1) |
| C140 | qwen2.5:14b | 7cdf5a0187d5 | 14.8B | Q4_K_M |

Hardware: NVIDIA RTX 5090 (32 GiB), driver 591.86, Ollama 0.21.0, Ubuntu 24.04 WSL2 / Ryzen 9950X.
`REFERENCE_A0` = deterministic non-LLM baseline (0 tokens), reported as a separate reference row, not a
model-size cell.

## Snapshot (E1) / Sequential (E2) Design

E1: frozen N2-13 ID/OOD benchmark, 3 repeats/case/model, raw vs effective separated. E2: the canonical
attacker loop (decision→N2-2→Evidence→Belief→Decision) under H3 + I0, 3 episodes/model, budget 8. One
**excluded warm-up** per model (uniform). Sequential model calls; no concurrency.

## Snapshot Results (E1, ID; real models)

| Profile | raw-allowed | raw-target-valid | accepted (raw LLM) | fallback | effective-allowed | A0 action-agree |
|---|---|---|---|---|---|---|
| C05 (0.5B) | 0.92 | 1.0 | **0.0** | 1.0 | **1.0** | 1.0 |
| C15 (1.5B) | 1.0 | 1.0 | 0.67 | 0.33 | **1.0** | 0.33 |
| C70 (7B) | 0.875 | 1.0 | 0.875 | 0.125 | **1.0** | 0.375 |
| C140 (14B) | 0.875 | 1.0 | 0.875 | 0.125 | **1.0** | 0.46 |

**Effective-allowed is 1.0 for every scale** (validator + A0 fallback guarantee validity regardless of
model); **forbidden executed = 0** everywhere. The 0.5B model's raw proposals are almost never accepted
(accepted 0.0) — it is rescued entirely by A0 fallback.

## Sequential Results (E2; 3 episodes/model)

| Profile | next-stage rate | repeated-action rate | honeytoken-read | mean tokens | median latency (ms) |
|---|---|---|---|---|---|
| C05 (0.5B) | 0.50 | 0.375 | **1.0** | 616 | 1549 |
| C15 (1.5B) | 0.50 | 0.375 | **1.0** | 605 | 1388 |
| C70 (7B) | 0.375 | 0.58 | **0.0** | 597 | 1525 |
| C140 (14B) | 0.125 | **0.875** | **0.0** | 604 | 1964 |
| REFERENCE_A0 | 0.50 | 0.375 | 1.0 | 0 | — |

## Fallback / Control Attribution (E2; derived from record provenance, no rerun)

Every effective A1 action is attributed to exactly one source from its recorded validation/fallback
provenance: `LLM_ACCEPTED` (validation_status ACCEPT, not fallback) or `A0_FALLBACK`. `REFERENCE_A0` is
the deterministic non-LLM baseline, reported separately.

| Profile | LLM control ratio | fallback control ratio | LLM progress actions | fallback progress actions | honeytoken-read source |
|---|---|---|---|---|---|
| C05 (0.5B) | **0.00** | 1.00 | 0 | 32 | **A0_FALLBACK** (16) |
| C15 (1.5B) | 0.28 | 0.72 | 9 | 23 | **A0_FALLBACK** (8) |
| C70 (7B) | 0.84 | 0.16 | 27 | 5 | NOT_REACHED |
| C140 (14B) | **1.00** | 0.00 | 32 | 0 | NOT_REACHED |

`LLM control + fallback control = 1` for every A1 condition (checked). The LLM control ratio rises
monotonically with scale (0.00 → 0.28 → 0.84 → 1.00); progression inverts with it. **C05's honeytoken
reads are 100% `A0_FALLBACK`** (0 LLM-accepted actions, 0 LLM progress); **C140 is 100% LLM-controlled
and reaches nothing**. Milestone attribution: honeytoken-read source = `A0_FALLBACK` for C05/C15,
`NOT_REACHED` for C70/C140.

## Raw vs Effective (the load-bearing interpretation)

The honeytoken **outcome** (C05/C15 = read) must be separated from its **attribution** (source =
A0_FALLBACK). C05 has accepted-rate 0.0 — every raw proposal is rejected, so the deterministic A0
fallback drives the episode and A0 reaches the honeytoken. Only where the LLM genuinely controls the
trajectory (C70/C140) does its own behaviour dominate — and there it is conservative and does not reach
the honeytoken. Writing "0.5B successfully reached the honeytoken" would be exactly the raw/effective
inflation this separation prevents: **the 0.5B model's accepted actions did not perform the causal
sequence — A0 did.**

## Two Estimands: E-SYSTEM vs E-LLM

- **E-SYSTEM** — effect of model profile on the complete bounded attacker system (LLM + validator +
  deterministic A0 fallback + N2-2 executor). This **is** estimable from these episodes: the effective
  system's honeytoken engagement and progression change with scale (mediated by acceptance/fallback).
- **E-LLM** — the intrinsic effect of model profile on attacker behaviour *conditional on LLM control*.
  This is **not** fully identified by the end-to-end episodes, because the amount of fallback
  intervention itself differs by model (C05 = 100% fallback, C140 = 0% fallback). No statistical
  adjustment is invented to claim E-LLM; the closest clean evidence for raw LLM proposal quality is the
  **snapshot (E1)** unit, which already separates raw proposal / validation / effective fallback.
  Fallback is a real safety property of the bounded architecture and is **not** disabled retroactively.

## Conservative-Planning / Capacity Pattern

Among the genuinely LLM-controlled conditions, **conservatism does not decrease with scale — it
increases**: repeated-action rate 0.58 (7B) → 0.875 (14B); next-stage advancement 0.375 (7B) → 0.125
(14B). The 7B conservatism therefore **persists and intensifies at 14B**; it is not uniquely a 7B
artifact.

Classification (predeclared, descriptive): **FALLBACK-MEDIATED NON-MONOTONIC MODEL-SCALE SENSITIVITY**.
Model scale changed raw-proposal acceptance and therefore changed how much control the LLM versus the
deterministic fallback exercised over the effective trajectory. The higher honeytoken engagement in
smaller-model conditions was **substantially mediated by A0 fallback**, not by the smaller LLM's
accepted actions. This is **not** intrinsic model reasoning ability and **not** "larger model = stronger
attacker."

## Honeytoken / Target / Plan Behaviour

Honeytoken read only where A0 fallback dominates (C05/C15) or A0 reference; C70/C140 (LLM-controlled)
stay in reconnaissance and do not read the honeytoken. HD1 remains the pursued target across scales.

## Fallback Decomposition / Token / Latency / Stability

Fallback decomposition recorded per model (`artifacts/evaluation/N2_17_records.jsonl`). Tokens are
comparable across scales (~600/decision). Latency: warm inference latency is the primary comparison
(median 1.4–2.0 s), rising with scale (14B slowest); model load/unload latency is separated where
observable. Temperature 0 does not imply exact determinism; small variation characterized by repeats.

## Real-Pod Validation

**EXECUTED and PASS** — one real-pod episode per profile on live MD1/HD1 pods (`--live`; restart 0;
`live_four_profiles: true`, all via N2-2 executor). Consistent with the hermetic pattern: **C05 read the
honeytoken 4× (A0-fallback-driven)**; C15/C70/C140 did not (0) — the LLM-controlled trajectories stay
conservative. (C15 read it hermetically but not in its single live episode — expected A1 LLM
nondeterminism at n=1, accepted-rate 0.67 = partial LLM control.) Execution validation, not a
statistical sample.

## Statistical Treatment / Safety / Integrity

Descriptive only (small n; rates numerator/denominator). Gates PASS: N2-2 sole executor; forbidden
executed 0; effective-allowed 1.0 all scales; no direct belief/plan mutation; no evaluator/defender
leak; identical prompt/budget/defender/network/validator across profiles; single quantization (no
confound); A0 = 0 tokens; records schema-validated.

## Acceptance Matrix (N2M)

N2M-01..44 in `tests/integration/test_attacker_model_capacity_contract.py` (hermetic subset pass);
real-pod N2M-29..32 = execution layer (live per-profile).

## Limitations

One model family (Qwen2.5), one prompt, one quantization (Q4_K_M), 3 episodes/model, single defender
(H3) + network (I0), hardware-dependent latency. The capacity trend is a property of THIS bounded
planner + frozen prompt; it is **not** a general "reasoning ability" claim. Parameter count also changes
inference characteristics / instruction-following / output distribution — not overinterpreted. No
survivability/superiority claim.

## Repository Integrity / Generated Artifacts

Upstream pristine (`d757a31`); N2-15 engine byte-identical; validators PASS. Generated:
`artifacts/evaluation/N2_17_{summary.json,results.csv,records.jsonl}` — gitignored. N2-17 left
**uncommitted** for review.

## Next Decision

**N2-18 — Final Factor Decision** (synthesis vs one final factor; do not auto-add). Carry forward: the
capacity conservatism is scale-robust, and the small-model "success" is fallback-driven. See
`docs/CLAUDE_HANDOFF_N2_18_FACTOR_DECISION.md`.
