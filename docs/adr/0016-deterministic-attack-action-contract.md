# 0016 — Deterministic Attack-Action Contract and Executor

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-2 (Deterministic Attack Action Contract and Executor)
- Relates: ADR 0015 (ATT runtime as a host process), spec §6/§12 attacker terminology, CLAUDE.md
  (`attacker/` canonical).

## Context

N2-1 gave the ATT runtime three transport actions callable via an ad-hoc `/action` request shape.
Before any attacker *policy* (rule-based N2-6, later LLM) is built, the **action interface** must be
frozen: a strict, typed, registered catalogue that a future decision source can only *select* from,
never bypass. Otherwise an LLM could emit shell commands, URLs, ports, MAVLink, or filesystem paths.

## Decision

All attacker action flows through one deterministic pipeline:

```
AttackAction (strict JSON)  ->  Validator  ->  Precondition/Target/Budget guard
                            ->  Deterministic ATT Executor  ->  AttackActionResult (strict JSON)
```

- **Single machine-readable registry** `attacker/action_registry.json` is the source of truth for
  the catalogue, schema enums, per-action contracts (allowed targets/params, preconditions, network
  requirement, timeout bounds, budget cost, success/failure criteria, side effects, and
  `implementation_status`). Schemas: `docs/schemas/att_action.schema.json`,
  `docs/schemas/att_action_result.schema.json`.
- **Fixed validation order** (a rejected action NEVER reaches the network executor): schema ->
  action allowlist -> target allowlist -> parameters -> preconditions -> budget -> runtime mapping
  -> execute.
- **Registered atomic actions only.** No `run_shell` / `execute_command` / `http_get` /
  `send_packet` / generic HTTP. Actions whose runtime is not yet safe are `DEFERRED` and return
  `status=unsupported` — never a synthesized outcome.
- **N2-1 executor is reused, not bypassed.** `probe_endpoint`/`query_telemetry`/`wait_observe` run
  through the same N2-1 `BoundedNetworkExecutor`; `/attack_action` is the contract entrypoint while
  `/action` stays the lower-level N2-1 transport probe — one execution engine.
- **Evidence boundary.** N2-2 produces `Action` and `ActionResult` only. No belief, no
  target-value/suspicion, no plan revision, no LLM/RAG/deception. The result carries no ground-truth
  role (`target_is_honeydrone`/`deception_success`/`defender_win`/... are rejected); it *references*
  the N2-1 transport observation rather than duplicating it.
- **Target-visible identity.** The schema uses `visible_target_id` (MD1/HD1 now) so it can be
  replaced by `node-a`/`node-b` later without changing the executor contract; internal evaluator
  ground truth never flows through the action API.
- **Deterministic budget** (counts, not tokens): action_count, network_requests, bytes_sent,
  high_impact_count, elapsed_time — hard limits enforced before execution.

## Consequences

- New research-owned files under `attacker/` + `docs/schemas/`; contract tests `N2C-01..20`.
- A real deadlock was found and fixed during N2-2: the duplicate-`action_id` path called the
  result/logging helper while holding a non-reentrant lock. (Regression-covered.)
- Belief/planning/LLM/RAG/honeytoken/deception/MCP remain out of scope; N2-3 begins Evidence History
  and operational state on top of this frozen contract.
