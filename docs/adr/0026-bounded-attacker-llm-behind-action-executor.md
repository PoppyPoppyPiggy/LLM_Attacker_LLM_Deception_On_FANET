# ADR 0026 — Bounded Attacker LLM Planner behind the N2-2 Action Executor

Status: Accepted
Date: 2026-07-23
Phase: N2-13 (Bounded Attacker LLM Foundation)

Relates: ADR 0004 (attacker decision policy: LLM candidate evaluation + deterministic layer), 0008
(attacker objective/budget), 0015 (ATT host process), 0016 (deterministic action contract/executor),
0018/0019 (rule-based before LLM), 0025 (bounded LLM proposal behind a validator — defender side).
Project rules 2/4/5/7/8; spec §12.

## Context

The defender LLM (N2-11/N2-12) proved the bounded-proposal + deterministic-validator + fallback
pattern. N2-13 opens the **attacker** LLM layer. An attacker LLM is higher-risk (it drives actions
against the runtime), so it must be strictly contained: it may only *propose* a registered atomic
action, the N2-2 executor must remain the sole execution path, and evaluator/defender ground truth
must never enter its context. The system must remain fully functional with the LLM disabled (that is
the deterministic A0 attacker).

## Decision

**The attacker LLM may propose ONE registered atomic action against an attacker-visible target;
every proposal passes strict schema + registry + parameter + precondition + budget + grounding
validation, then the N2-2 executor validates and runs it; any invalid/unsupported/ungrounded/
unavailable proposal falls back to the deterministic A0 attacker. Local Ollama only.**

- **Bounded adapter.** `attacker/attacker_llm.py` exposes one capability, `propose_action(...)`,
  building a prompt from a WHITELISTED attacker-visible cognitive context (never a Python-object dump)
  and calling the LOCAL Ollama endpoint with deterministic options + a hard timeout. No execute/shell/
  socket/URL/filesystem/tool-calling/state-mutation.
- **Strict typed proposal.** `docs/schemas/attacker_llm_proposal.schema.json`
  (`additionalProperties:false`): target_id + action_type + bounded parameters + evidence_refs +
  reason_codes. No shell/URL/port/MAVLink/path/free-form command.
- **Registered actions + targets only.** action_type must resolve exactly to
  `attacker/action_registry.json` (no fuzzy match, no alias); DEFERRED actions are rejected
  (`REJECT_DEFERRED_ACTION`) and can never fake execution; target_id must be an attacker-visible
  registered target.
- **N2-2 executor is the sole execution path (the key invariant).** The accepted (target, action,
  params) is submitted to the existing `attacker/att_action.py` pipeline (schema → action allowlist →
  target → params → precondition → budget → mapping → execute); the LLM never reaches a socket/shell/
  filesystem/Docker/raw packet.
- **Deterministic A0 fallback.** Any non-ACCEPT (parse/schema/unknown-target/unknown-action/deferred/
  invalid-parameter/precondition/budget/ungrounded/forbidden/timeout/unavailable/empty) falls back to
  A0 = `decision_state.decide` (canonical target) + a documented recon-ladder atomic action
  (`attacker_llm_validator.a0_next_action`). Fallback is never arbitrary.
- **Attacker cognition allowed; ground truth forbidden.** The prompt MAY include attacker-owned
  cognitive state (Evidence summary, Operational State, node-type/target-value/deception-suspicion
  scores, ranking, current target/plan, budget) — this intentionally differs from the defender LLM. It
  MUST NOT include evaluator/defender ground truth (is_honeytoken, role, deception phase, hidden
  route/impairment cause, defender corpus/retrieval/response, Honeydrone internal state).
- **Belief/plan ownership unchanged.** The LLM proposes the next atomic action only; Evidence History,
  Operational State, Belief, and Decision/Plan remain owned by the existing deterministic subsystems.
  Executed LLM-originated actions flow through the same `ActionResult → Evidence → Belief → Decision`
  pipeline as A0.
- **Off-board + bounded + local.** Token/latency accounting; model/prompt/validator frozen (hashed);
  no cloud. **A1 need not outperform A0.**

## Alternatives Considered

- **LLM with arbitrary tools / shell / container / network access.** Rejected: catastrophic
  containment breach; the executor and deny-list must remain authoritative.
- **LLM executing network requests directly.** Rejected: violates the N2-2 sole-execution-path and
  ADR 0015/0016.
- **LLM replacing Evidence/Belief/Decision or free-form multi-step autonomous planning.** Rejected:
  removes the deterministic baseline (rules 2/5) and the auditable causal chain; N2-13 proposes one
  atomic action, not an unrestricted plan.
- **LLM receiving defender/evaluator ground truth.** Rejected: invalidates the measurement and the
  evaluator/attacker boundary.
- **Cloud LLM.** Rejected: off-board but must stay local/offline (containment).

## Rationale

A bounded proposal behind the existing action contract + executor + budget, with an always-available
deterministic A0 fallback, makes the attacker LLM's action-selection quality, tokens, latency, and
failure behaviour measurable while guaranteeing containment (no arbitrary execution, no ground-truth
leakage, no belief/plan mutation) regardless of model output.

## Consequences

- The project gains the first bounded attacker LLM (A1), contained and non-authoritative, comparable
  to the deterministic A0 under matched conditions.
- Claims are bounded to "integrated a validated, grounded attacker-action proposal layer behind the
  executor" — NOT attacker superiority, autonomous compromise, or capability advantage.

## Invariants Introduced

1. The LLM only proposes a registered atomic action against a registered target; DEFERRED actions
   never execute; the N2-2 executor is the sole execution path.
2. No arbitrary network/shell/filesystem/Docker/raw-packet from the LLM; parameters pass the N2-2
   contract (incl. opaque-artifact-id safety).
3. Any failure falls back deterministically to A0 (canonical target + recon-ladder); fallback carries
   provenance.
4. The prompt carries attacker cognition but NO evaluator/defender ground truth.
5. Belief/Operational/Decision/Plan remain owned by the deterministic subsystems; the LLM mutates none
   directly; executed actions flow through the canonical Evidence→Belief→Decision pipeline.
6. Local Ollama only; token/latency recorded; model/prompt/validator frozen + hashed.
7. All prior attacker invariants (deterministic contract, budget, network≠deception, containment) and
   the N2-7 honeytoken hidden-placement invariant are preserved.

## Compatibility With Prior ADRs

Mirrors 0025 (bounded proposal + validator + fallback) on the attacker side; preserves 0016 (the
executor/contract is authoritative), 0015 (ATT host process), 0008 (budget/parallelism), 0018/0019
(A0 rule-based baseline before A1). No prior ADR is superseded.

## Deferred Work

- Controlled A0-vs-A1 evaluation at scale (ID/OOD, fallback, agreement, efficiency) — N2-14.
- Any autonomous multi-step planning, tool use, or capability expansion remains out of scope, each
  gated by its own ADR.
