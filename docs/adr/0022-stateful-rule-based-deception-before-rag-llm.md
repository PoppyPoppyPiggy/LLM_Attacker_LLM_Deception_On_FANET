# ADR 0022 — Stateful Rule-Based Honeydrone Deception before RAG/LLM

Status: Accepted
Date: 2026-07-23
Phase: N2-8 (Stateful Honeydrone Deception)

Relates: ADR 0017 (evidence history source of truth), 0018 (rule-based belief before LLM),
0019 (deterministic target selection before LLM), 0020 (modeled-surface baseline / network-confound
separation), 0021 (controlled honeytoken before LLM deception). Project rules 1/2/3/4/10/11.

## Context

N2-7 introduced a single **static** honeytoken: the artifact registry is fixed and the honeydrone
does not react to the attacker. Before any RAG/LLM or belief-aware adaptive deception, the research
needs a **reactive-but-deterministic** defender so that "coherent state under sequential active
probing" can be studied and later serve as the rule-based context-aware baseline (H3) that any LLM
contribution (H4) must be measured against. The mechanism must not leak its own ground truth into the
attacker's cognition, must not become a real-security liability, and must keep transport failure
(N1-3 impairment) strictly separated from deception.

## Decision

**HD1 maintains a deterministic, finite, pre-registered deception state machine that changes what it
exposes in response to the attacker's own observed, processed interactions — with exactly one
authoritative state owner, no learning, no generation, and no dependence on attacker belief.**

- **Single state owner.** `dvd/runtime/honeydrone_state.py` (`HoneydroneController`) is the ONLY
  module that owns and mutates deception state. `dvd/runtime/uav_artifact_service.py` is a
  **read-only consumer** (it reads `followons()` to gate exposure); it never mutates state. The loop
  that drives interactions is the only caller of the single mutation entry point `observe(...)`.
- **Deterministic finite transitions.** A transition is a pure function of
  `(current state + validated attacker action + static policy)`. Artifact lifecycle
  `UNSEEN → LISTED → READ` (no revert); deception phase `UNVISITED → PROBED → TOKEN_TAKEN` (no
  revert). All transitions live in `dvd/runtime/honeydrone_deception_policy.json`
  (`n2-8-stateful-deception-1.0`); no constant is duplicated in Python.
- **No adaptivity / no LLM / no RAG.** The response function NEVER inspects `node_type_belief`,
  `target_value`, `deception_suspicion`, target ranking, switch threshold, or whether the attacker is
  about to leave. Follow-on observables are pre-authored synthetic registry entries selected by
  state, not generated at runtime.
- **Synthetic-only, evaluator-side truth.** Every follow-on observable is `synthetic:true`,
  `external_validity:false`. The deception phase, `is_honeytoken`, `_state_required`,
  `policy_rule_id`, and role labels are evaluator-side only and are stripped by the artifact service
  `_visible()` whitelist before anything reaches ATT.
- **Network ≠ deception.** A `timeout` / `network_unavailable` / unprocessed request NEVER advances
  the deception state and contributes 0 to target-value/suspicion. State advances only on a
  genuinely-processed modeled-surface interaction (N1-3 impairment stays a valid explanation).
- **Retry idempotency.** A duplicate delivery of the same `(action_id, request_id)` applies the
  transition at most once; `state_version` never double-increments due solely to duplicate delivery.
- **Leakage invariant preserved (N2-7 → N2-8 form).** A state advance whose consequence the attacker
  has not *observed* must not change attacker state. Placing/advancing to a follow-on that ATT never
  lists/reads leaves attacker evidence and belief identical to the un-advanced case.
- **Pre-registered.** `experiment/n2_8_stateful_deception_manifest.json` freezes the transition
  table, follow-on observables, all behavior-affecting hashes (deception policy, artifact registry,
  action registry, belief policy, decision policy), the probe sequence, and the initial state hash
  **before** final execution. No post-hoc tuning.

The only legal cognition path remains:
`HD1 response → AttackActionResult → EvidenceRecord → Operational State → Belief → Decision`.

## Alternatives Considered

- **Extend `uav_artifact_registry.json` with the follow-on observables** (as the N2-8 handoff
  suggested). Rejected: the N2-7 committed manifest pins `artifact_registry_hash`; mutating that file
  would silently break the N2-7 pre-registration. The follow-on observables are deception-policy data
  and are placed in `honeydrone_deception_policy.json` instead, keeping the N2-7 hash intact and the
  deception catalogue owned by the deception subsystem.
- **Let the artifact service advance state** (simpler wiring). Rejected: violates the single-owner
  rule — the service would become a second mutator of the same lifecycle.
- **Belief-aware / adaptive response** (react to the attacker's ranking or imminent departure).
  Rejected for N2-8: it is exactly what must be excluded so the deterministic baseline is clean and
  any later LLM contribution is attributable.
- **New evidence type + belief-policy bump for the follow-on read.** Rejected as unnecessary: the
  follow-on read reuses the existing `artifact_observed` evidence type and weight; no N2-3/N2-4
  refactor is introduced (avoids scattering evidence-semantic constants — the continuity-audit debt).

## Rationale

Reactivity is the research target; adaptivity/learning is not. A finite pre-registered transition
table gives reproducible, falsifiable reactive behaviour whose effect on the attacker is judged by
environment state, keeping the evidence→belief→decision separation and the network/deception
separation intact and auditable.

## Consequences

- The project gains a deterministic reactive defender that a later RAG/LLM defender (S3/H3 → H4) is
  measured against (rules 2/4/5).
- Deception state is evaluator-side and single-owned; the attacker surface stays a strict `_visible()`
  whitelist.
- The claim scope is bounded to reactive coherence under the implemented probe set — NOT adaptivity,
  learning, indistinguishability, or survivability.

## Invariants Introduced

1. Exactly one authoritative deception-state owner (`honeydrone_state.py`); the artifact service is a
   read-only consumer.
2. Deterministic finite transitions; `state_version` monotonic; artifact/phase no-revert.
3. State advances only on processed, non-duplicate modeled-surface interactions; timeout/unprocessed
   never advances state.
4. Duplicate `(action_id, request_id)` delivery is at-most-once (idempotent).
5. Deception ground truth (phase / is_honeytoken / gating / rule id) never enters any attacker-visible
   result, evidence, belief, or decision.
6. Attacker cognition changes ONLY through attacker-visible evidence; unobserved advances change
   nothing (leakage invariant).
7. Response function is independent of attacker belief/decision (no adaptivity, no LLM/RAG).
8. Episode reset + run isolation + MD1↔HD1 target isolation; HD1 is never a required relay.

## Compatibility With Prior ADRs

Extends 0021 (static → stateful) while preserving its H1 leakage invariant and evaluator-side
boundary. Consistent with 0017 (evidence remains the append-only source of truth; deception adds
attacker-visible facts only through observed interactions), 0018/0019 (belief/decision stay
deterministic and evidence-only; no belief-aware deception), and 0020 (network-confound separation;
consistency stays PASS/FAIL/UNAVAILABLE/NOT_APPLICABLE with no single opaque score). No prior ADR is
superseded.

## Deferred Work

- Live D1 (clean sequential) and D2 (FANET-retry) on real MD1/HD1 pods — the harness
  (`experiment/n2_8_live_experiment.py`) is ready; execution is gated on pod availability in this
  environment (see the phase document).
- RAG/LLM defender, belief-aware adaptation, Decoy GCS, identity blinding — later phases (N2-9+).
- Telemetry/mission modeled surfaces beyond the artifact surface remain DEFERRED (0020).
