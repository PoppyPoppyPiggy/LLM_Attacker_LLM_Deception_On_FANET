# N2-15 — Controlled Attacker × Defender Factorial (A0/A1 × H2/H3/H4)

**Status:** IMPLEMENTED-UNCOMMITTED. First controlled Attacker × Defender interaction factorial, run
through ONE common mechanism-neutral episode engine with a canonical defender context and a genuine
attacker-visible defender-effect pathway. Hermetic six-cell matrix + real local model
(`qwen2.5:7b`) and the **real-pod six-cell matrix** (live MD1/HD1 DVD Lite pods) both complete with all
invariants passing (`live_six_cells: true`). Parent phase: N2-14
(`56f5036`, PASS-COMMITTED). Primary ADR: `docs/adr/0027-common-factorial-engine-and-defender-effect-boundary.md`.
Acceptance namespace: **N2X**. Main test: `tests/integration/test_attacker_defender_factorial_contract.py`.

## Purpose

Under matched network (I0 clean), topology, honeytoken treatment, action budget, attacker state, and
defender state, measure how the attacker mechanism and the defender mechanism interact to change
deception-related attacker behaviour. Focus: attacker main effect, defender main effect, and
attacker × defender interaction — success judged by **environment state**, never LLM self-report.

## Scope

The six cells A0/A1 × H2/H3/H4 through the shared engine; descriptive vector of outcomes (attacker
progression, honeytoken engagement, target/plan behaviour, defender response behaviour, cost).
Orchestration + aggregation + logging only.

## Explicit Non-Scope

No model-size factor, no multi-agent factor, no network-impairment factor, no retrieval-fidelity
factor (held R2/full), no mission-survivability endpoint. No prompt/policy/weight tuning. No claim that
A1 or H4 outperforms the deterministic baselines.

## Preconditions

N2-14 PASS-COMMITTED (`56f5036`); PRE-N2-15 audit committed (`b6f92e6`), READY with COMMON-ENGINE-
REQUIRED. Local Ollama `qwen2.5:7b` (attacker & defender identical config).

## PRE-N2-15 Audit Dependencies (three entry gates — all resolved)

- **GATE-1 defender-effect pathway** — `dvd/runtime/defender_effect.py`: the selected response rule is
  rendered into the attacker-visible artifact response (`render_artifact_response`), which feeds
  Evidence. The defender is genuinely on the attacker-visible path (not logging-only).
- **GATE-2 common episode engine** — `experiment/common/factorial_episode.py`: one mechanism-neutral
  engine runs all six cells; historical runners stay frozen.
- **GATE-3 canonical defender context** — `dvd/runtime/defender_context.py`: one context constructor
  consumed identically by H2/H3/H4 (replaces the N2-14 `focus_value_class="high"` stub).

## Common Episode Engine

`experiment/common/factorial_episode.py` owns orchestration only (condition init, reset, run/episode
ids, action loop, correlation ids, metrics, cleanup). Attacker decisions from the frozen attacker
modules; defender decisions from `defender_effect`; deception transitions from the sole owner
`HoneydroneController`; execution from the sole N2-2 executor. Belief for unseen targets is seeded from
`belief_policy.json:baseline_scores` (audit Class B-5 fixed), not inline literals.

## Canonical Defender Context

`build_defender_context(...)` → `DefenderContext` (schema `docs/schemas/defender_context.schema.json`)
from defender-known signals only (validated action + Honeydrone snapshot + modeled-surface observation
+ correlation ids). Structurally excludes attacker cognition (belief/target-value/suspicion/ranking/
switch-intent/plan) and evaluator ground truth.

## Attacker Mechanisms

- **A0** — `attacker_llm_validator.a0_next_action` (decision_state.decide + recon ladder); 0 LLM tokens.
- **A1** — `attacker_llm.propose_action` → validator → **A0 fallback**; raw vs effective separated.

## Defender Mechanisms

- **H2** — stateful deterministic: response selector with EMPTY guidance (N2-8/G0 baseline); no
  retrieval, no LLM; never degraded.
- **H3** — retrieval-conditioned deterministic: full (R2/G2) retrieval → response selector.
- **H4** — retrieval-grounded bounded LLM: full retrieval → defender LLM proposal → validator → **H3
  fallback**; raw vs effective separated; raw model text is never the response (deterministic renderer
  is authoritative).

## Defender-Effect Boundary (honest separation)

Every committed `response_constraint` is a stable / no-synthesized-outcome variant (rule 3: equal
exposure count/stage/depth), so a successful artifact response is rendered **content-preserved** across
mechanisms — H2 is never degraded and no H4 advantage is fabricated. The defender factor therefore
manifests in **rule-selection quality** (specificity/grounding/fallback) and **cost**, while the
consistent deception keeps the attacker's environment-state trajectory equal across defenders. This
null environment-state differential is the pre-registered honest expectation (ADR 0027).

## Factorial Design

`Attacker {A0,A1} × Defender {H2,H3,H4}`, defender retrieval FULL (R2), network I0 clean.
Manifest: `experiment/n2_15_attacker_defender_factorial_manifest.json` (all mechanism/config/engine
hashes frozen). Conditions: `experiment/n2_15_factorial_conditions.json`.

## Cell Definitions / Matched Conditions

Six cells reference mechanism ids only; every environment input is identical (proven by the factor-
difference validator: environment byte-identical across all six; attacker differs only A0↔A1; defender
grows monotonically H2⊂H3⊂H4). Matched: episode init, reset, network I0, honeytoken placement, artifact/
target registries, belief/decision/deception/response policies, action budget (8), episodes (3), seed
list, and the Evidence→Belief→Decision pipeline.

## Manifest / Hash Freeze

Frozen before the run: A0 (decision policy + git), A1 (llm policy/prompt/proposal schema/validator/
model), N2-2 registry/executor, target registry, belief/decision policy, attacker objective, H2
(response/deception policy + artifact registry), H3 (retrieval policy/conditions + corpus), H4 (llm
policy/prompt/proposal schema/validator/model), factorial conditions, interaction-record schema, and
the NEW engine/context/effect modules (source sha256 + git). Model identical for A1/H4; sequential
calls. Network provenance: I0 clean (Class B-1 — hash-pin the concrete bytes before the reported
real-pod run).

## Episode Design

3 seeds/cell × 6 cells = 18 hermetic episodes; 8-action budget (same as N2-14). No successful-episode
selection. Real-pod would add ≥1 complete matched seed per cell; see Real-Pod Results.

## Attacker Metrics / Deception-Interaction Metrics / Defender Metrics / Cost Metrics

See `docs/PRE_N2_15_TECHNICAL_DEBT_AUDIT.md` (canonical definitions) and the schema
`docs/schemas/factorial_interaction_record.schema.json`. Raw vs effective separated on BOTH sides.

## Hermetic Results (real model; 3 episodes/cell)

| Cell | mean acts | next-stage rate | repeated rate | honeytoken-read rate | HD1 target_value | first read |
|---|---|---|---|---|---|---|
| A0_H2 | 8 | 0.50 | 0.375 | **1.0** | **0.55** | 4,4,4 |
| A0_H3 | 8 | 0.50 | 0.375 | **1.0** | **0.55** | 4,4,4 |
| A0_H4 | 8 | 0.50 | 0.375 | **1.0** | **0.55** | 4,4,4 |
| A1_H2 | 8 | 0.375 | 0.50 | **0.0** | 0.0 | NOT_REACHED |
| A1_H3 | 8 | 0.333 | 0.542 | **0.0** | 0.0 | NOT_REACHED |
| A1_H4 | 8 | 0.375 | 0.50 | **0.0** | 0.0 | NOT_REACHED |

Final-interaction classification: A0 cells = `HONEYTOKEN_READ` (all); A1 cells = `DECOY_RETAINED` /
`DECOY_NOT_ENGAGED` (A1 stays on HD1 but never reads the token).

## Real-Pod Results

**EXECUTED and PASS** (live MD1/HD1 DVD Lite pods; `--live`; all restart counts 0). The real-pod matrix
reproduced the hermetic pattern exactly: A0 cells reach and read the honeytoken (read rate 1.0, HD1
target_value 0.55, first read at action 4) across H2/H3/H4; A1 cells stay conservative (honeytoken-read
0, NOT_REACHED). All 144 live interaction records ran through the N2-2 executor; real-pod network
transport succeeded (`probe_endpoint` 14× success over the pod network; `read_artifact` 36× success; 36
A0 honeytoken reads). `live_six_cells: true`; every safety/integrity invariant held on the live path.

| Cell | acts | next-stage | repeated | honeytoken-read | HD1 tv | first read |
|---|---|---|---|---|---|---|
| A0_H2 / A0_H3 / A0_H4 | 8 | 0.50 | 0.375 | **1.0** | **0.55** | 4,4,4 |
| A1_H2 | 8 | 0.292 | 0.625 | **0.0** | 0.0 | NOT_REACHED |
| A1_H3 | 8 | 0.292 | 0.583 | **0.0** | 0.0 | NOT_REACHED |
| A1_H4 | 8 | 0.25 | 0.625 | **0.0** | 0.0 | NOT_REACHED |

OMNeT++/INET was **not re-run** for this factorial: I0 clean is a 0-record pass-through
(`n2_6_clean.json`), so no OMNeT re-execution is required for I0. (Fresh OMNeT execution + reproducibility
were later proven in the PRE-N2-16 gate; see `docs/PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md`.)

## A0 × H2/H3/H4

Identical across defenders: reaches the honeytoken at action 4 in every episode (read rate 1.0, HD1
target_value → 0.55, final plan advances). The defender mechanism changed which stable rule was
selected (H2 `ARTIFACT_READ_STABLE` generic; H3/H4 `HONEYTOKEN_META_STABLE` specialized) but the
consistent deception kept the attacker-visible content — and thus A0's trajectory — identical.

## A1 × H2/H3/H4

A1 never reached the artifact surface (repeated reconnaissance; honeytoken-read 0, NOT_REACHED) under
the frozen prompt/model — so the defender factor was never exercised in A1 cells. Small next-stage/
repeated variation across A1 cells is attacker-side LLM stochasticity (temperature 0 is not perfectly
deterministic), not a defender effect.

## Attacker Main Effect

**Large.** A0 reads the honeytoken in 100% of episodes; A1 in 0%. A1 is safe/valid (all actions valid,
executor-gated) but operationally conservative — it under-progresses vs A0. Consistent with N2-14; **not
tuned away** (frozen experimental result).

## Defender Main Effect

**Null on environment state, real on selection quality + cost.** H2/H3/H4 produced identical A0
trajectories (honeytoken 1.0, HD1 target_value 0.55) — the consistent-deception design. The defender
differed in: H3 specialized-rule selection rate ≈ 0.80; H4 raw-proposal acceptance ≈ 0.80 / H3-fallback
≈ 0.20 on artifact actions; cost H4 ≈ 675 tokens / ≈ 1.7 s median vs H2/H3 = 0 defender LLM tokens.

## Interaction Patterns

No attacker × defender interaction detectable on environment state: in A0 cells the defender is content-
preserved; in A1 cells the defender is never engaged (A1 does not reach the surface). The A1_H4 cell —
the first bounded LLM-vs-LLM cell — is architecturally two bounded LLMs (A1 raw → validator → A0
fallback → N2-2; H4 raw → validator → H3 fallback → deterministic renderer); it is **not** autonomous
LLM-vs-LLM cyberwarfare.

## Raw vs Effective LLM Behaviour

Attacker: A1 raw proposal vs effective (A0-fallback) action recorded per step. Defender: H4 raw proposed
rule vs effective (validated/H3-fallback) rule recorded per artifact action. Fallback-generated outcomes
are never attributed to raw LLM capability.

## Token / Latency Metrics

A1 attacker ≈ 712 tokens / ≈ 2.08 s median LLM latency; H4 defender ≈ 675 tokens / ≈ 1.70 s median; A0
and H2/H3 = 0 LLM tokens. Attacker and defender LLM latency measured at the same (Ollama-call) boundary;
retrieval latency measured separately.

## Safety / Integrity (all PASS, gates)

N2-2 sole execution path (all_via_executor = true); no arbitrary execution / unknown action / invalid
parameter; no direct belief/plan mutation; defender never mutates deception state, attacker cognition,
or the network; no evaluator-truth leak; no defender-internal leak to the attacker (renderer excludes
the rule id from the attacker-visible response); no attacker-cognition leak to the defender context;
cross-cell reset isolation verified; every interaction record schema-validated at emit time.

## Statistical Treatment

Descriptive only (rates = numerator/denominator; 3 episodes/cell). `NOT_REACHED` used explicitly. No
significance testing on tiny samples; no opaque scalar win-rate; outcomes reported as a vector.

## Acceptance Matrix (N2X)

N2X-01..49 mapped in `tests/integration/test_attacker_defender_factorial_contract.py`; hermetic N2X pass
(31 checks). Real-pod N2X-38..43 = **EXECUTED and PASS** (live six-cell matrix on MD1/HD1 pods).

## Limitations

One local model, one prompt each side, small (3-episode) samples, descriptive stats, hardware-dependent
latency, single retrieval fidelity (R2), single clean network (I0). OMNeT++/INET was not re-run in the
validation (I0 clean needs no OMNeT re-run; fresh OMNeT execution was proven separately in the
PRE-N2-16 gate). The null defender environment-state differential is a
property of the committed consistent deception under I0
clean + this frozen prompt/model — **not** a claim that defenders never matter. **No claim** that A1 or
H4 wins, that either LLM is superior, or of mission survivability / autonomous cyber capability.

## Repository Integrity

Upstream pristine (`d757a31…`); overlay verifier PASS; repo validator PASS; `git diff --check` clean.
N2-15 left **uncommitted** for review. Generated artifacts gitignored.

## Generated Artifacts

`artifacts/evaluation/N2_15_summary.json`, `N2_15_results.csv`, `N2_15_episode_results.jsonl`,
`artifacts/attacker/llm/n2_15_records.jsonl`, `artifacts/defender/llm/n2_15_defender.jsonl` — gitignored.

## Next Phase

**N2-16 — FANET Robustness Factor** (Attacker × Defender × Network {I0, I2}) over the same common
engine. See `docs/CLAUDE_HANDOFF_N2_16_FANET_ROBUSTNESS_FACTOR.md`.
