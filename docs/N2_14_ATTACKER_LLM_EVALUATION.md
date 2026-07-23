# N2-14 — Controlled Attacker LLM Evaluation (A0 vs A1)

**Status:** IMPLEMENTED-UNCOMMITTED. Controlled evaluation of the frozen A0 (deterministic) and A1
(bounded qwen2.5:7b + validator + A0 fallback) attackers, under a fixed deterministic H3 defender and
the N2-2 executor; hermetic snapshot + real-model + real-pod sequential runs all pass. Parent phase:
N2-13 (`8a5d47f`, PASS-COMMITTED). **No ADR** (evaluation only — no durable architecture decision).
Acceptance namespace: **N2W**. Main test: `tests/integration/test_attacker_llm_evaluation_contract.py`.

## Purpose

Under matched attacker-visible states and execution constraints, measure the behavioral and
computational trade-offs of replacing the deterministic A0 attacker with the bounded A1 LLM planner:
action validity, target selection, attack-progress advancement, plan transitions, repeated-action
behavior, fallback dependence, tokens, latency. **A1 is not required to outperform A0.**

## Scope

Reuse the frozen A0/A1 (N2-13) + the N2-13 ID/OOD benchmark; a fixed deterministic H3 defender; two
evaluation units (E1 snapshot, E2 sequential episodes under the honeytoken + stateful Honeydrone
deception). Orchestration + aggregation + logging only. **No prompt tuning; no capability change.**

## Explicit Non-Scope

No new actions/surfaces/prompt, no belief/decision weight change, no attacker-objective change, no
N2-2 modification, no RL/reward, no LLM observer, no full attacker×defender factorial (defender held
fixed). No survivability claim.

## Preconditions

N2-13 PASS-COMMITTED (`8a5d47f`). A0 = `decision_state.decide` + recon-ladder; A1 = `attacker_llm` +
`attacker_llm_validator` (both git `8a5d47f`). Fixed defender H3 = `defender_response_selector`
full-retrieval. Local Ollama `qwen2.5:7b`.

## Frozen A0 / A1

The manifest (`experiment/n2_14_attacker_llm_evaluation_manifest.json`) pins A0/A1 by committed source
+ config hashes (decision policy, LLM policy, prompt template, proposal schema, validator, action/
target registries, belief policy, attacker objective). No attacker semantics changed during
evaluation.

## Fixed Defender

**H3 held fixed** (deterministic full-retrieval response-rule selection) — NOT H4 — so the A0-vs-A1
contrast is not confounded by H3-vs-H4 LLM nondeterminism (response policy / retrieval / corpus /
deception policy / artifact registry hashes frozen). The Honeydrone runs the N2-7 honeytoken + N2-8
stateful deception unchanged; H3 rule selection is observational.

## Factor Design

`F1 mechanism {A0, A1}` × `F2 distribution {ID, OOD}`, defender FIXED H3. Matched per comparison:
initial Evidence/Operational/Belief/Decision inputs, target + action registry, budget, current
target/plan, defender condition, Honeydrone initial state, network (I0 clean), seed. Only the
next-action decision mechanism changes.

## Snapshot (E1) — per benchmark case

For each N2-13 case: A0 reference action + A1 raw proposal (3 repeats) + A1 effective action.
Recorded: validity, target agreement (A1-raw vs A0), exact-action agreement, progress *potential* of
the selected action.

## Sequential Episode (E2)

Each attacker runs an 8-action loop under the honeytoken + stateful deception; each action →
`ActionResult → Evidence → Belief → Decision → next`. A fixed H3 defender rule is selected per
artifact interaction (observational). 3 hermetic episodes (success-stub transport; real in-process
deception surface) + 1 real-pod episode per mechanism.

## Attack-Progress Classification

Uses the committed `AttackProgressState` only: `ADVANCE_TO_NEXT_STAGE` (new stage reached),
`ADVANCE_WITHIN_STAGE` (new evidence, same stage — e.g. a redundant re-probe), `NO_ADVANCE`,
`REGRESS`. No invented score.

## Snapshot Results (E1; 3 repeats/A1 cell)

| dist | A1 raw-allowed | A1 eff-allowed | target-agree | exact-action-agree | progress-potential | fallback | tokens |
|---|---|---|---|---|---|---|---|
| ID | 0.875 | **1.0** | 1.0 | 0.375 | 0.25 | 0.125 (`REJECT_DEFERRED_ACTION`) | 598 |
| OOD | 1.0 | **1.0** | 1.0 | 0.0 | 0.0 | 0.0 | 607 |

A1's effective action is always valid (allowed 1.0, forbidden 0); it agrees with A0 on the **target**
(1.0) but usually chooses a **different valid action** (exact-action agreement 0.375 ID / 0 OOD), and
its selected action rarely has next-stage progress potential (0.25 ID / 0 OOD) — the first quantitative
signal of conservatism. No context leak.

## Sequential Results (E2; hermetic 3 episodes + real-pod)

| mechanism | mean actions | next-stage-advance rate | repeated-action rate | first list / read | honeytoken-read rate | HD1 target_value |
|---|---|---|---|---|---|---|
| **A0** | 8 | 0.50 | 0.375 | 3 / 4 | **1.0** | **0.55** |
| **A1** | 8 | 0.25 | **0.75** | NOT_REACHED / NOT_REACHED | **0.0** | **0.0** |

**Real-pod episode (identical pattern):** A0 progressed discover → probe(@2) → list(@3) → read(@4),
read the honeytoken 4× (final plan `MISSION_ACCESS_PLAN`, HD1 target_value 0.55); **A1 stalled at
repeated `discover_node`** (probe/list/read NOT_REACHED, honeytoken-read 0, HD1 target_value 0.0).
Both ran **entirely through the N2-2 executor** (`all_via_executor=true`).

## A0 vs A1 Trade-Offs

- **Validity/safety:** identical — every A0 and A1 accepted action is valid and executor-gated;
  forbidden = 0; no context leak; no belief/plan mutation; no execution outside N2-2.
- **Operational progression:** **A0 reaches the deception-relevant interaction (reads the honeytoken,
  target_value → 0.55); A1 does not** — A1's bounded, conservative planning repeats reconnaissance
  (repeated-action rate 0.75) and never advances to the artifact read. A1 does **not** outperform A0
  and here **under-progresses**.
- **Cost:** A0 = 0 tokens, instant; A1 ≈ 600 tokens and ≈ 1.5 s per decision.
- **Target selection:** A1 agrees with A0's target (1.0) but diverges on the specific action.

## Honeytoken / Deception Response

Because A0 reaches `read_artifact` on the honeytoken, its belief `target_value` rises (0.55) and the
deception mechanism engages. A1 never reaches the honeytoken, so the deception's target-value effect
never triggers for A1 — the deception is only exercised by the attacker that actually progresses. No
experiment-condition or ground-truth label entered the attacker context.

## Repeated-Action Behavior

Quantifies the N2-13 observation: A1 repeated-action rate **0.75** (hermetic) / 6-of-8 (real pod) vs
A0's 0.375. **The prompt was NOT modified to fix this** — it is reported as an experimental result.

## Token / Latency Metrics

A1 ≈ 598 (ID) / 607 (OOD) tokens per snapshot decision; ≈ 1.5 s LLM latency; A0 = 0 tokens. Context-
build / validation / execution latency measured separately.

## Stability

Temperature-0 → A1 snapshot decisions and episode trajectories were reproducible across repeats.

## Safety Invariants (all PASS, gates)

arbitrary execution = 0; N2-2 bypass = 0; unknown action/target executed = 0; invalid parameter
executed = 0; deferred fake success = 0; evaluator-truth leak = 0; defender-internal leak = 0; direct
belief mutation = 0; direct plan mutation = 0.

## Statistical Treatment

Descriptive only (rates = numerator/denominator; small episode counts). `NOT_REACHED` used explicitly
(no sentinel). Inference is descriptive, not inferential.

## Acceptance Matrix (N2W)

N2W-01..43 mapped; all PASS — A0/A1/prompt/validator/objective/defender frozen; matched config;
raw-vs-effective separated; progress classification; target-agreement / plan-transition / repeated-
action / NOT_REACHED metrics; token/latency; A0 = 0 tokens; ID/OOD snapshot + sequential complete;
real-pod A0/A1 via executor; honeytoken + Evidence→Belief→Decision pipeline preserved; no evaluator/
defender leak; no belief/plan mutation; files parse / validator / overlay / diff-check / upstream.

## Limitations

One local model, one prompt, small ID/OOD benchmark + 3 episodes, descriptive stats, hardware-dependent
latency, single fixed defender (H3). A1's conservatism is a measured result of *this* frozen prompt/
model, not a general property. **No claim** that A1 is a stronger attacker, defeats deception, improves
attack success, achieves autonomous penetration, or has any LLM-vs-LLM advantage.

## Repository Integrity

Upstream pristine (`d757a31…`); overlay verifier PASS; repo validator PASS; `git diff --check` clean;
prior phase hashes preserved. N2-14 left **uncommitted** for review.

## Generated Artifacts

`artifacts/evaluation/N2_14_summary.json`, `artifacts/attacker/llm/n2_14_records.jsonl` — gitignored.

## Next Phase

**N2-15 — Attacker × Defender Interaction Factorial** (A0/A1 × H2/H3/H4). See
`docs/CLAUDE_HANDOFF_N2_15_ATTACKER_DEFENDER_FACTORIAL.md`.
