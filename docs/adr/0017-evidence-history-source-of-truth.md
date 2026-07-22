# 0017 — Evidence History is the Source of Truth; Operational State is a Derived View

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-3 (Attacker Evidence History and Operational State)
- Relates: ADR 0016 (deterministic attack-action contract), spec §6.

## Context

N2-2 froze the action contract (AttackAction -> ... -> AttackActionResult). Before any belief or
planning (N2-4+), the attacker needs a **factual** record of what it observed. Two designs were
possible: (a) mutate a single evolving state object as observations arrive, or (b) keep an
append-only evidence log and derive state from it.

## Decision

**Evidence History (append-only) is the single source of truth; Operational State is a pure,
deterministic derived view.**

- Every `EvidenceRecord` is derived ONLY from an executed `AttackActionResult` / transport
  observation, is append-only, and is never rewritten when a later observation contradicts it.
  Contradictions (reachable -> timeout -> reachable) all remain as separate records.
- `reduce(evidence_history) -> AttackerOperationalState` is a **pure function**; replaying the same
  records yields byte-equivalent state, so the state is fully rebuildable and never the only truth.
  (Validated live: rebuild == original derived state.)
- **Factual only.** No probability, belief, suspicion, target-value, or plan revision (N2-4+). The
  record and state carry NO ground-truth/evaluator label — `is_honeydrone`, `defender_win`,
  `deception_success`, `node_type`, hidden route truth, etc. are rejected at append.
- **Network/evaluator separation.** ATT sees a `timeout`; the fact that its true cause was an
  OMNeT++ route-unavailable window is **evaluator metadata**, not attacker evidence. Attacker
  evidence keeps `network_context.route_available = null` (ATT cannot observe it). A timeout never
  permanently marks a target unreachable — N1-3 impairment stays a valid explanation, and current
  reachability is the LATEST relevant network evidence.
- **Target-visible identity only** (`MD1`/`HD1`), replaceable later without changing the record
  contract. Per-target progress is independent (one target's evidence cannot advance another).

## Consequences

- New research-owned `attacker/evidence_history.py` + schemas `att_evidence_record` /
  `att_operational_state`; a bounded read-only query API for future policies (no filesystem access,
  no evaluator ground truth).
- Evidence logs / state snapshots are gitignored under `artifacts/attacker/`.
- N2-4 layers the Evidence-Conditioned Attacker Belief State on top of this frozen factual layer;
  the evaluator-side network↔evidence correlation (if built) stays strictly separate from attacker
  state.
