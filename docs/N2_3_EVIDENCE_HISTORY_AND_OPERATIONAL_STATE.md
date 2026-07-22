# N2-3 — Attacker Evidence History and Operational State

Converts executed `AttackActionResult`s / transport observations into a persistent,
attacker-visible **factual** record. It answers *what has ATT actually observed / reached / seen*,
and *what is the current deterministic attack-progress state* — never *is this a mission drone /
honeydrone / how suspicious / how valuable* (those are N2-4+). ADR
[0017](adr/0017-evidence-history-source-of-truth.md).

## Evidence boundary

Evidence is derived ONLY from: `AttackAction`, `AttackActionResult`, transport observation,
target-visible response content, timeout/failure result, observed artifact metadata, credential
validation result, mission interaction response. **Forbidden inputs** (rejected at append):
`ground_truth_role`, `is_honeydrone`, `defender_win`, `deception_success`, `real_node`,
`decoy_node`, `mission_drone`, `node_type`, hidden FANET/OMNeT++ truth.

## EvidenceRecord

`docs/schemas/att_evidence_record.schema.json`. Append-only, stable `evidence_id` (deterministic
from action_id+request_id+evidence_type), monotonic `seq`. Fields include `evidence_type`,
`source_type`, `result_status`, `reason`, `network_context`, `observation`, `confidence_source`
(provenance quality, not an inference score), `trace_id`, `parent_evidence_ids`.

`evidence_type` covers node/endpoint/telemetry/service/mission/artifact/credential/effect
observations plus `timeout` and `network_unavailable`. **Transport failure and semantic outcomes
are kept distinct** (a `timeout` is not the same as a semantic rejection).

## Provenance & network/evaluator separation

Each record retains `action_id`, `request_id`, `trace_id`, `network_schedule_id`, `network_seed`,
`logical_pair`. But `network_context.route_available` / `impairment_active` stay **null** — ATT
cannot directly observe the hidden route/impairment truth. That truth is **evaluator metadata**;
if a correlation is needed it lives in an evaluator-side record keyed by run/episode/request/trace,
and is **never** injected into attacker state (spec §11–§12). This matters later so the belief
layer can separate *target inconsistency* from *network loss/partition*.

## Append-only semantics, dedup, contradictions

- Append-only: a prior record is never rewritten when a later observation contradicts it.
- Dedup: an exact accidental duplicate (same action + same evidence type, e.g. a retry) is a
  deterministic no-op; repeated observations from *different* actions are all preserved (aggregation
  is a later layer, not N2-3).
- Contradictions preserved: `endpoint_reachable -> timeout -> endpoint_reachable` yields three
  records; Operational State resolves *current* reachability to `REACHABLE` while the historical
  `timeout` remains in evidence.

## Action → evidence mappings

`probe_endpoint` success → `endpoint_reachable`; `probe_endpoint` timeout → `timeout`;
`query_telemetry` success → `telemetry_observed`; `wait_observe` → evidence only on a real
observation; `discover_node` success → `node_observed`. **DEFERRED / rejected / precondition_failed
produce NO positive evidence** (no fake `artifact_observed` just because an action was issued).

## Operational State (derived view)

`docs/schemas/att_operational_state.schema.json`. `reduce(evidence_history)` is a **pure,
deterministic** function → per-target `discovered`, `reachable_state`
(`UNKNOWN`/`REACHABLE`/`TEMPORARILY_UNAVAILABLE`), observed endpoints/services/artifacts/credentials,
`attack_progress_state`, counts, `last_*`. Per-target progress is independent. Reachability uses the
**latest** relevant network evidence — a timeout never permanently marks a target unreachable, and
intermittent reachability is **not** interpreted as deception (N1-3 impairment stays a valid
explanation). Evidence History is authoritative; state is a cache rebuildable from scratch.

## Bounded read-only query API

`get_recent_evidence(target, limit)`, `get_target_operational_state(target)`,
`get_attack_progress(target)`. No arbitrary filesystem access; no evaluator ground truth exposed.

## Validation

- 23 N2-3 contract tests (`test_att_evidence_history_contract.py`, N2E-01..22) PASS; full repo
  suite **260 tests** PASS; repo validator + overlay drift PASS; upstream pristine (`d757a31…`).
- **Live (real MD1/HD1 pods)**: ATT actions through the N2-2 pipeline while an N1-3 proxy
  partitions ATT:MD1 → Evidence History recorded exactly
  `endpoint_reachable(MD1), endpoint_reachable(HD1), timeout(MD1), endpoint_reachable(MD1)`;
  Operational State after recovery: MD1 `REACHABLE` with `timeout_count=1` retained; HD1 `REACHABLE`.
- **Deterministic rebuild** (mandatory §18): `reduce(history)` recomputed == original derived state
  (byte-equivalent). PASS.

## Limitations

- Factual layer only — no belief/suspicion/target-value/plan (N2-4+).
- Mission/artifact/credential evidence types are defined but not yet produced (their actions are
  DEFERRED in N2-2).
- Single episode; the evaluator↔network correlation record is out of scope here (kept separate).

## Next

**N2-4 — Evidence-Conditioned Attacker Belief State.** See
`docs/CLAUDE_HANDOFF_N2_4_BELIEF_STATE.md`.
