# N2-2 — Deterministic Attack Action Contract and Executor

The complete, frozen interface through which every future attacker — rule-based (N2-6) or, later,
LLM — must act. A decision source may only *select* a registered atomic action; the deterministic
executor translates it into the exact bounded runtime operation. N2-2 ends at `AttackActionResult`
(it records what was observed, never what it means). ADR
[0016](adr/0016-deterministic-attack-action-contract.md).

## Architecture

```
Attacker Decision Source (rule-based / LLM — later)
        v
Strict AttackAction JSON            docs/schemas/att_action.schema.json
        v
Deterministic Validator             schema -> action -> target -> params -> precondition -> budget -> mapping
        v
Deterministic ATT Executor          attacker/att_action.py Pipeline (reuses the N2-1 executor)
        v
Structured AttackActionResult       docs/schemas/att_action_result.schema.json
        v
(Evidence History — N2-3, not yet)
```

## Security boundary

Future LLMs may **never** emit shell commands, URLs, ports, MAVLink commands, filesystem paths, or
container operations. They emit only a typed action from the approved catalogue. Off-catalogue
action types (`run_shell`, `execute_command`, `http_get`, ...) are rejected; a `port`/`destination`/
`url` in `parameters` is never honored (the executor uses only the registry endpoint).

## Action catalogue (attacker/action_registry.json)

| Category | Actions | Status |
|---|---|---|
| Discovery | `discover_node`, `probe_endpoint`, `fingerprint_service` | first two IMPLEMENTED; fingerprint DEFERRED |
| State observation | `query_telemetry`, `request_mission_summary`, `wait_observe` | query/wait IMPLEMENTED; summary DEFERRED |
| Artifact | `list_artifacts`, `read_artifact` | DEFERRED |
| Credential | `validate_credential` | DEFERRED (high-impact) |
| Mission | `request_mission_detail`, `modify_mission`, `verify_effect` | DEFERRED (modify high-impact) |
| Control | `wait`, `switch_target` | IMPLEMENTED |

DEFERRED actions have full contracts but return `status=unsupported` (never a synthesized outcome).
Each action defines: purpose, allowed targets, parameters + bounds, preconditions, network
requirement, timeout bounds, budget cost, success/failure criteria, side effects, implementation
status.

## Validator order (rejected actions never reach the network)

`schema -> action allowlist -> target allowlist -> parameters -> preconditions -> budget ->
runtime mapping -> execute`. Statuses: `success | timeout | rejected | precondition_failed |
network_unavailable | target_error | unsupported | internal_error`. A duplicate `action_id` never
re-executes.

## Preconditions (deterministic action-state)

`discover_node` (none) -> produces `target_discovered`; `probe_endpoint` needs `target_discovered`
-> produces `endpoint_observed`; `query_telemetry` needs `endpoint_observed` -> `telemetry_observed`.
DEFERRED actions never produce their states, so their dependents (`read_artifact`,
`validate_credential`, `modify_mission`, `verify_effect`) stay honestly blocked
(`precondition_failed`) rather than faking progress.

## Budget

Deterministic counts (NOT tokens): `actions`, `network_requests`, `bytes_sent`, `high_impact`,
`elapsed_ms`. Hard limits enforced before execution; exhaustion -> `rejected (budget_exhausted:*)`.

## Executor integration

`probe_endpoint`/`query_telemetry`/`wait_observe` run through the **same** N2-1
`BoundedNetworkExecutor` (no legacy bypass). `/attack_action` is the contract entrypoint; `/action`
remains the N2-1 transport probe. The `AttackActionResult` references the N2-1 transport observation
(`transport_observation_ref`) rather than duplicating it; existing N2-1 live behaviour is unchanged.

## Result semantics / evidence boundary

The result carries `status`, `reason`, timing, bytes, `network_observation`,
`structured_observation`, `side_effect_observed`, `cost`. It carries **no** ground-truth role —
`target_is_honeydrone`, `deception_success`, `defender_win`, `node_type`, etc. are rejected by the
builder. N2-2 does **not** decide what observations mean: no belief probability, deception suspicion,
target ranking, plan revision, or attack-phase reasoning (those are N2-3+).

## Logging

Append-only `actions.jsonl` / `action_results.jsonl` (gitignored under `artifacts/attacker/`),
correlated by `run_id`, `episode_id`, `action_id`/`request_id`, `trace_id`, `network_schedule_id`,
`network_seed`. The N2-1 observation log remains the lower-level transport evidence; a result
references it, never duplicating ground truth.

## Validation

- 24 N2-2 contract tests (`test_att_action_contract.py`, N2C-01..20 + schema-validity) PASS; full
  repo suite **237 tests** PASS; repo validator + overlay drift PASS; upstream pristine.
- `/attack_action` HTTP smoke (loopback, no pods): health `is_uav_pod=false`; discover -> success;
  unknown -> rejected; DEFERRED read_artifact -> precondition_failed; probe -> executes through the
  N2-1 executor (`transport_observation_ref` set). Real transport is already proven by the N2-1
  live A0–A4 campaign; transport behaviour is unchanged, so no pod re-run was required.
- A real duplicate-`action_id` deadlock was found and fixed (non-reentrant lock re-entry).

## Future integration

The rule-based attacker (N2-6) and later the LLM attacker emit `AttackAction`s into this pipeline
unchanged — the contract is the frozen boundary. Evidence History and operational state (N2-3) sit
between the result stream and any belief/planning.

## Next

**N2-3 — Attacker Evidence History and Operational State.** See
`docs/CLAUDE_HANDOFF_N2_3_EVIDENCE_HISTORY.md`.
