# 0021 — Controlled Synthetic Honeytoken as the First Deception Mechanism (pre-LLM)

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-7 (Controlled Honeytoken Target-Value Change)
- Relates: ADR 0004 (attacker decision policy), 0005 (honeydrone baselines), 0020 (modeled-surface
  baseline), spec §12, project rules 1/2/3/4/7/10/11.

## Context

Before any LLM/RAG or adaptive deception, the research needs a **controlled, falsifiable** deception
primitive whose effect on the attacker is causally attributable and measured by environment state,
not self-report. It must not become a real-security liability (a usable credential) and must not
leak its own ground truth into the thing it is trying to influence (the attacker's belief).

## Decision

**A single synthetic honeytoken exposed through a modeled artifact surface, wired into the frozen
rule-based attacker only via attacker-visible semantics, and validated as a pre-registered
H0/H1/H2(+counterfactual) experiment.**

- **Synthetic-only, no external validity.** Every artifact is `synthetic:true`,
  `external_validity:false` (schema `docs/schemas/uav_artifact.schema.json`). The honeytoken is a
  `credential_candidate` with synthetic content — no real/reusable secret. It carries no security
  risk if exfiltrated.
- **Ground truth is evaluator-side only.** `is_honeytoken`/`experiment_condition`/role live in the
  registry's `_evaluator` block and in `artifacts/evaluation/` (gitignored). The artifact service
  strips every evaluator/ground-truth key from metadata and content before returning
  (`_visible()`); the attacker discovers value through `artifact_type`/`claimed_scope`/`value_class`
  only. **Verified**: `is_honeytoken` appears in zero attacker-visible results across H0/H1/H2.
- **Modeled surface, not the network.** `list_artifacts`/`read_artifact` are
  `network_requirement="modeled_surface"`, in-process, opaque-id, path-traversal-rejecting — never
  raw I/O and never the executor. A network timeout contributes **0** to target-value and suspicion
  (N1-3 impairment stays a valid explanation; rule 11-adjacent network/deception separation).
- **Belief effect is value-only and pre-registered.** Reading the high-value credential-candidate
  adds `+0.30` to `target_value` and `0` to `node_type`/`deception_suspicion`
  (`belief_policy.json` `n2-4-belief-baseline-1.1`). All weights are fixed in
  `experiment/n2_7_honeytoken_manifest.json` (policy/registry hashes) **before** execution; nothing
  was tuned after observing live results.
- **H1 leakage invariant is a hard requirement.** A honeytoken placed but not read must produce an
  attacker state **identical** to the no-token control. Verified live (H1 == H0) and in contract
  tests.
- **Falsifiable, environment-judged.** Success = a state-visible target switch (MD1→HD1) + plan
  revision, isolated from enumeration via an in-run counterfactual (H2 − H2cf = exactly the
  registered 0.30). No indistinguishability/survivability/LLM claim is attached.

## Consequences

- The project now has a controlled deception primitive that a later LLM or rule-based context-aware
  defender (S3/H3) must be measured against, satisfying "no LLM contribution claim without a
  rule-based baseline" (rules 2/4/5).
- Value flows through one channel (`credential_candidate_observed → target_value`), keeping the
  belief separation (evidence → operational → belief → decision) intact and auditable.
- The mechanism is deterministic and replayable; the attacker action schedule is scenario design,
  not a pre-registered quantity, and does not touch the registered contribution.

## Alternatives rejected

- **Real/leaked credential as honeytoken** — creates a genuine security liability and external
  validity; rejected for a synthetic non-reusable artifact.
- **Injecting `is_honeytoken`/role into attacker-visible payloads** — would leak ground truth into
  belief and invalidate the measurement; rejected (stripped at the service boundary).
- **Tuning weights to force a switch** — violates rules 4/5/10; rejected in favor of a pre-registered
  manifest and an isolating counterfactual.
- **Deferring deception until the LLM exists** — would leave the LLM's contribution unmeasurable
  against a controlled baseline; rejected.
