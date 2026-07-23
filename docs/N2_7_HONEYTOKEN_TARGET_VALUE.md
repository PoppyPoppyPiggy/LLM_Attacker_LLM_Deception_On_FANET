# N2-7 — Controlled Honeytoken Target-Value Change (first controlled deception)

Successor to **N2-6** (`docs/N2_6_ORDINARY_HD1_BASELINE.md`, ADR 0020). N2-6 established the
non-deceptive control (ordinary MD1/HD1 comparable modeled surfaces). N2-7 adds the **first
controlled deception mechanism** — a single synthetic **honeytoken** placed on HD1 — and validates,
end-to-end against the frozen rule-based attacker stack, that *reading* it (and only reading it)
changes the attacker's target selection. See ADR
[`0021`](adr/0021-controlled-honeytoken-before-llm-deception.md).

Scope guard: **no LLM, RAG, adaptive deception, Decoy GCS, identity blinding, MCP, learned
attacker/defender, RL.** This is one static, pre-registered, deterministic mechanism.

## The causal chain demonstrated

```
honeytoken made observable on HD1  (modeled artifact surface, in-process)
 -> ATT discovers it via a legitimate modeled action (list_artifacts -> read_artifact)
 -> attacker-visible EvidenceRecord (credential_candidate_observed)   [is_honeytoken NEVER present]
 -> HD1 target_value_score += 0.30           (N2-4 belief; node_type/deception unchanged)
 -> target ranking recomputed                (N2-5 decision)
 -> priority delta 0.5*0.30 = 0.15 > switch_threshold 0.10, hold satisfied
 -> target switches MD1 -> HD1  +  plan revised to HD1
```

## Mechanism (what was built)

- **Synthetic artifact surface.** `dvd/runtime/uav_artifact_registry.json` +
  `dvd/runtime/uav_artifact_service.py`. Every artifact is `synthetic:true`,
  `external_validity:false` (schema `docs/schemas/uav_artifact.schema.json`), so the honeytoken is
  **not a real credential/secret** and has no reusable/external value. HD1 carries one ordinary log
  plus `HT-MISSION-ACCESS-001` (`artifact_type=credential_candidate`, `value_class=high`,
  `claimed_scope=mission-control`, synthetic content). MD1 carries one ordinary log.
- **Attacker-visible semantics only.** Value is discovered through
  `artifact_type`/`claimed_scope`/`value_class` — attacker-visible fields — never a hidden role. The
  service's `_visible()` strips every evaluator/ground-truth key (`is_honeytoken`,
  `experiment_condition`, `target_scope`, `ground_truth_role`, `node_type`, …) from metadata **and**
  content before anything reaches ATT. `is_honeytoken` lives only in the evaluator-side `_evaluator`
  block and in `artifacts/evaluation/` (gitignored).
- **Modeled surface, not the network.** `list_artifacts`/`read_artifact` run in-process
  (`network_requirement="modeled_surface"`); they are not raw I/O and never touch the executor.
  Opaque IDs only — `_safe_artifact_id()` rejects `..`, `/`, `\`, leading `.`/`~`; unknown IDs →
  `not_found`.
- **Belief wiring (pre-registered v1.1).** `attacker/belief_policy.json`
  (`n2-4-belief-baseline-1.1`): reading a high-value credential-candidate emits
  `credential_candidate_observed` → `target_value += 0.30`; its `node_type` and `deception_suspicion`
  weights are **0.0**. A timeout/`network_unavailable` still contributes **0.0** everywhere (N1-3
  confound). No weight was changed after observing any live result.
- **Pre-registered manifest.** `experiment/n2_7_honeytoken_manifest.json` fixes — before execution —
  the policy/registry hashes, `token_value_contribution=0.30`, `switch_threshold=0.10`,
  `ranking_target_value_weight=0.5`, `expected_priority_delta=0.15`, `initial_target=MD1`.

## Live experiment (real MD1/HD1 pods)

`experiment/n2_7_live_experiment.py`. Reachability is **real**: `probe_endpoint` round-trips
ATT → N1-3 **clean (I0)** impairment proxy → ATT sink over the live pod bridge gateways
(`10.31.1.1` / `10.31.5.1`); the honeytoken/artifact surface is the in-process modeled surface. One
shared bounded executor + sinks; decisions are made **incrementally** (N2-5 hysteresis semantics),
so MD1 becomes the incumbent before HD1 is enumerated. Four conditions differ only in whether the
honeytoken is present and whether ATT enumerates/reads it:

| Condition | HD1 actions | HD1 target_value | selected | note |
|---|---|---|---|---|
| **H0** no token | discover, probe | 0.00 | **MD1** | control (token absent) |
| **H1** placed, not read | discover, probe | 0.00 | **MD1** | token in registry, never enumerated |
| **H2cf** enumerated, not read | + list | 0.05 | **MD1** | counterfactual: enumeration alone |
| **H2** placed + read | + list + read token | 0.35 | **HD1** | exposure → switch + plan revision |

(MD1 is enumerated in every condition → a small legitimate +0.05 lead, so the pre-registered
`initial_target=MD1` holds deterministically.)

**All invariants PASS** (`artifacts/attacker/n2_7_live_result.json`):

- `reachability_real_MD1_HD1` — both probes `success` on live pods (real transport).
- `H1_leakage_invariant_state_equals_H0` — H1 attacker state (HD1 tv, MD1 tv, selected target)
  **identical** to H0: the honeytoken's mere presence in the registry, unread, changes **nothing**.
- `no_ground_truth_leak_any_condition` — `is_honeytoken`/`_evaluator`/role fields absent from every
  attacker-visible result in all conditions.
- `honeytoken_read_contributes_registered_0.30` — H2 − H2cf HD1 target_value = **exactly 0.30**
  (the read is isolated from the enumeration).
- `enumeration_alone_does_not_switch` — H2cf stays **MD1**; a bare enumeration tie does not switch.
- `value_isolated_*` — H2 vs H2cf `node_type` and `deception_suspicion` unchanged (value only).
- `initial_target_MD1_in_H0_H1` and `H2_switched_to_HD1` (with `plan_target=HD1`).

## What is NOT claimed

- **No indistinguishability / undetectability / survivability claim.** This shows one attacker
  policy's target-value response to one honeytoken under one topology — not that the honeytoken is
  undetectable or that deception "wins".
- **No LLM contribution claim.** The attacker is the frozen deterministic rule-based stack; this is
  the controlled baseline mechanism that a later LLM/rule-based context-aware defender must be
  measured against (project rules 2/4/5).
- **Weights are pre-registered, not optimal.** 0.30/0.10/0.5 are declared values; no sensitivity
  analysis or optimality is asserted (rules 4/5).
- **Network is not deception.** Timeouts contribute 0 to target-value and suspicion; the live run
  used the clean (I0) schedule and separated transport from semantics.
- The attacker action *schedule* (which node is enumerated when) is scenario design, not a
  pre-registered quantity; the pre-registered policy/registry hashes and the 0.30 contribution are
  unchanged by it.

## Validation

- **30 N2-7 contract checkpoints** (`tests/integration/test_honeytoken_target_value_contract.py`,
  N2T-01..30) PASS — synthetic/no-real-credential, opaque-id + traversal rejection, evaluator-truth
  never attacker-visible, H1 hidden-placement no-change, evidence typing, value isolated from
  node-type/deception, provenance references the evidence id, deterministic, ranking/switch/plan,
  low-value control < honeytoken, decision-layer counterfactual = 0.30, timeout ≠ value, no LLM/RAG.
- Full repo suite **341 tests** PASS; repo validator + overlay drift PASS; `git diff --check` clean;
  upstream pristine (`d757a31…`).

## Next

**N2-8 — Stateful Honeydrone Deception (bounded, still pre-LLM).** See
`docs/CLAUDE_HANDOFF_N2_8_STATEFUL_HONEYDRONE_DECEPTION.md`.
