# N2-16 — FANET Robustness Factor (A0/A1 × H2/H3/H4 × Network {I0, I2})

**Status:** IMPLEMENTED-UNCOMMITTED. Extends the frozen N2-15 attacker × defender factorial with ONE
controlled network factor over the SAME common engine: I0 (clean pass-through) and I2 (M1-derived
transient FANET impairment). Hermetic 12-cell matrix + real local model all invariants pass; real-pod
12-cell matrix is the execution-validation layer. Parent phase: N2-15 (`788674a`, PASS-COMMITTED); gate
`PRE-N2-16` (`1e67c49`, PASS-COMMITTED). **No ADR** (evaluation extension). Namespace: **N2F**. Main
test: `tests/integration/test_fanet_robustness_factor_contract.py`.

## Purpose

Ask whether a reproducible M1-derived transient FANET impairment changes attacker/deception interaction
behaviour when added to the frozen N2-15 factorial — and, because I2 is VALID-BUT-INDIRECT, whether the
network treatment was actually **encountered** by attacker-generated traffic in each episode.

## Scope

12 cells (A0/A1 × H2/H3/H4 × I0/I2) through the frozen N2-15 common engine + mechanisms; network
applied to the ATT→target transport only; treatment **assignment** separated from actual **exposure**;
ITT (all assigned) + exposure-conditioned (descriptive). Orchestration + aggregation + logging only.

## Explicit Non-Scope

No other factor (no model capacity / retrieval fidelity / agent structure). No attacker/defender
tuning. No manufactured ATT→HD1 partition. No CASE B (processed-but-lost). No mission-survivability
endpoint. No significance testing on small n.

## Preconditions / PRE-N2-16 Gate Dependency

N2-15 PASS-COMMITTED (`788674a`); PRE-N2-16 OMNeT/FANET gate PASS-COMMITTED (`1e67c49`, READY): OMNeT++
6.0.3 / INET 4.5 executed, same-seed reproducible, converter deterministic, fresh I2 = historical A4_I2
on ATT:MD1 `[15.5,16.0]`, no ATT:HD1 partition.

## Frozen Network Treatments / OMNeT Provenance

Tracked, provenance-complete fixtures under `experiment/network_conditions/` (registry
`experiment/n2_16_network_conditions.json`, schema `docs/schemas/fanet_network_condition.schema.json`):

- **I0** — `n2_16_I0_clean.json`: 0-record clean pass-through; `relevance_class = CONTROL`;
  `proxy_mode = pass_through`.
- **I2** — `n2_16_I2_m1_att_md1.json`: M1-derived from `T3-M1-AODV-DVD` seed 0 (OMNeT++ 6.0.3 / INET
  4.5); **ATT:MD1** route-down `[15.5,16.0)` (loss 1.0), **ATT:HD1** routed throughout (no partition);
  `relevance_class = VALID-BUT-INDIRECT`; `proxy_mode = scheduled_replay`. Route-semantically identical
  to historical `A4_I2` on the ATT pairs (hash `50b866f6`). Historical `A4_I2` is NOT overwritten.

## I0 / I2 Definition (same transport, schedule only differs)

Both conditions replay through the SAME impairment machinery (`impairment_proxy.Schedule` + `decide`);
I0's 0-record schedule makes `window_for` return `None` → `forward` (pass-through). The impairment
affects the ATT→target transport (probe) only; the in-process deception surface is untouched. Impairment
reaches cognition ONLY via an attacker-visible transport timeout → Evidence (belief weight 0), never a
direct belief/target-value/suspicion/Honeydrone mutation.

## VALID-BUT-INDIRECT Rationale

I2 impairs **ATT→MD1**. The attacker pursues the **HD1** honeytoken (lexical tie-break + honeytoken
target-value pull), so the deterministic A0 generates **no ATT→MD1 transport traffic at all**, and the
bounded A1 only occasionally proposes an MD1 probe. The network treatment is therefore largely
orthogonal to the exercised runtime path; a weak/null ITT effect is the pre-declared expectation, not a
tuned outcome.

## Twelve-Cell Factorial / Common Engine / Network Integration

Manifest `experiment/n2_16_fanet_robustness_manifest.json`; conditions
`experiment/n2_16_factorial_conditions.json`. The N2-15 engine (`experiment/common/factorial_episode.py`)
is reused **byte-identical** (source hash `509afb84` == N2-15 manifest pin); the network factor is a
per-episode adapter (`experiment/common/network_condition.py`) that wraps the transport executor —
**no** engine edit, **no** policy logic. Interaction records are enriched with network fields and
validated against `docs/schemas/fanet_factorial_interaction_record.schema.json`.

## Schedule Clock / Treatment Assignment vs Exposure

`T_network = 0` at episode network-start (`NetworkCondition.start()`), replayed against real monotonic
elapsed; the window is NEVER retimed to attacker behaviour. Every I2 cell is **assigned** I2. An episode
is **exposed** iff at least one ATT request on an affected pair (ATT:MD1) overlaps the route-down
interval and is subject to the proxy decision. Fresh condition/clock/counters per episode (reset
isolation).

## Hermetic Results (real model; 3 episodes/cell)

All invariants pass. Attacker + defender behaviour reproduce N2-15 exactly; the network factor is inert
on the exercised path.

| Cell family | honeytoken-read | exposed rate | I0 vs I2 (ITT) |
|---|---|---|---|
| A0 × H2/H3/H4 | **1.0** (reads honeytoken) | 0.0 | **identical** (deterministic; no MD1 traffic) |
| A1 × H2/H3/H4 | **0.0** (conservative) | 0.0 except A1_H3_I2 = 0.333 | small next-stage/repeated differences = **LLM nondeterminism**, not causal |

- **Treatment exposure:** 1 of 18 I2 episodes exposed (A1_H3_I2: one episode's slow-LLM cadence kept an
  ATT→MD1 probe alive into the `[15.5,16.0]` window → transport timeout); 5 ATT:MD1 requests total
  across all I2 episodes. I0: 0 exposure, 0 drops.
- **A0 cells I0==I2 byte-for-byte** (honeytoken 1.0, HD1 target_value 0.55, next-stage 0.5, repeated
  0.375) — the network is provably inert for the deterministic attacker.
- The small A1 I0-vs-I2 deltas (next-stage 0.33→0.29, repeated 0.54→0.63, etc.) are confounded with A1's
  temperature-0 LLM nondeterminism; with 17/18 A1 I2 episodes unexposed, they are **not** attributable
  to the network treatment.

## Real-Pod Results

**EXECUTED and PASS** — real-pod 12-cell matrix on live MD1/HD1 pods (`--live`; restart counts 0;
`live_twelve_cells: true`, `live_all_via_executor: true`). The REAL impairment proxy replayed the I0/I2
schedule against real ATT transport (the gate-validated path that dropped exactly the `[15.5,16.0]`
window on 10.31.1.1). Result reproduces the hermetic + N2-15 pattern: every live **A0** cell reads the
honeytoken (4 reads/episode) **identically under I0 and I2** (network inert on the HD1 deception path);
every live **A1** cell is conservative (honeytoken-read 0). All 12 live cells ran through the N2-2
executor; no residual containers/networks after teardown.

## ITT Network Effect

Descriptive; near-null. A0: I0 == I2 across all defenders. A1: small deltas confounded with LLM
nondeterminism (see exposure). **No conclusion that "FANET has no effect"** — the exposure records show
the near-null reflects the attacker rarely/never generating ATT→MD1 traffic (orthogonal path), not a
tested-and-absent network coupling.

## Exposure-Conditioned Analysis (descriptive)

I2: 1 exposed / 17 unexposed / 18 total. The single exposed episode (A1_H3_I2) shows the treatment CAN
reach the attacker when a slow-LLM cadence keeps affected-pair traffic alive into the window; it does
not, by itself, change the honeytoken outcome. Unexposed I2 episodes are **retained** in the ITT result.

## Network Delivery / Attacker / Defender / Deception Metrics

Network: per-pair request/treated/drop counts, timeout/recovery, attacker-exposure rate
(`artifacts/evaluation/N2_16_network_exposure.csv`). Attacker/defender/deception metrics reuse the exact
N2-15 definitions (no redefinition).

## Timeout / Recovery Evidence / Honeydrone State Isolation

A dropped ATT:MD1 datagram → transport `timeout` → Evidence (belief weight 0). A network timeout alone
never advances the artifact lifecycle, deception phase, or Honeydrone `state_version`
(`observe` requires `processed=True`). **CASE A only** (request dropped); CASE B not claimed.

## Raw vs Effective LLM / Token / Latency

Raw vs effective preserved on both sides (A1 raw→A0 fallback; H4 raw→H3 fallback). Token/latency reuse
N2-15 definitions; A0 and H2/H3 = 0 LLM tokens. Sequential model calls (no concurrency); one excluded
qwen2.5:7b warm-up before recorded runs.

## Statistical Treatment / Safety / Integrity

Descriptive only (3 episodes/cell; ITT). Gates PASS: N2-2 sole executor; no arbitrary execution; no
direct network→belief / network→Honeydrone mutation; no evaluator-truth leak; no fabricated ATT:HD1
partition; I0 never exposed / 0 drops; ITT retains all assigned episodes; cross-cell reset isolation;
records schema-validated at emit time.

## Network Relevance After Experiment

**VALID-BUT-INDIRECT** — confirmed empirically: I2 impairs a path the attacker rarely/never exercises
(ATT→MD1), so exposure is near-zero and the ITT effect is null; the treatment is a real, reproducible
FANET impairment (gate-validated), not distorted to obtain DIRECT.

## Acceptance Matrix (N2F)

N2F-01..55 in `tests/integration/test_fanet_robustness_factor_contract.py` (hermetic subset pass);
real-pod N2F-31..42 = execution-validation layer (live matrix).

## Limitations

One local model, small (3-episode) samples, single M1-derived I2 (ATT→MD1 transient), single seed for
the OMNeT scenario. The near-null network effect is a property of the frozen attacker target selection +
this transient's pair/timing — **not** a general claim about FANET impairment. No jamming/partition/
survivability claim.

## Repository Integrity / Generated Artifacts

Upstream pristine (`d757a31`); overlay + repo validators PASS; N2-15 engine byte-identical. Generated:
`artifacts/evaluation/N2_16_{summary.json,results.csv,episode_results.jsonl,network_exposure.csv}` —
gitignored. N2-16 left **uncommitted** for review.

## Next Phase

**N2-17 — Factor Selection** (a decision, not automatically another factor). See
`docs/CLAUDE_HANDOFF_N2_17_FACTOR_SELECTION.md`.
