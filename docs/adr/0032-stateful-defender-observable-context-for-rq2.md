# 0032 — Stateful defender-observable context for RQ2 (pre-data alignment)

Status: Accepted (2026-07-27)

Pre-registration for the PRE-R2-RQ2 stateful-construct alignment. Committed **before** any real-model
construct diagnostic and **before** R2 / Experiment A. Extends (does not invalidate) the PRE-R2 causal-channel
repair (`b5011d1`) and the PRE-R2-FINAL treatment audit (`4d21c53`).

## Context

The PRE-R2-FINAL audit (`4d21c53`) established that the retrieval independent variable is correctly
implemented (retrieval absent from D-L, genuinely enters D-LR's model input, same 0.5B/config/budget/
AllowedFactSet, response reaches the attacker) and that **no output difference is required** — the response is
a mediator. It also recorded a claim-to-code gap: the restored defender receives only a **single-action
context** (`r1a_rich_decision`/`_fallback_ctx`) — no multi-turn interaction history, no persistent
exposed-fact memory. The canonical claim (ADR 0031 RQ; PRE-R0 §RQ2: "**state-consistent**, context-adaptive
progressive deception"; `HONEYDRONE_DECEPTION_MODEL`: "RAG supports Protocol and **State Grounding**") is
**stateful (B)**. Therefore the frozen implementation does not yet fully operationalize the intended claim.

A `DefenderObservableHistory` abstraction already exists (`dvd/runtime/defender_observable_history.py`, PRE-N3)
but is not wired into the restored four-condition defender.

## Decision

Before efficacy data, supply a **bounded, treatment-independent, defender-observable interaction context** to
the restored defender, shared identically by D-R / D-L / D-LR. Retrieval remains the **only** primary
treatment difference (D-L vs D-LR).

1. **DefenderObservableHistory (bounded), shared by D-R/D-L/D-LR.** A `RecentInteractionWindow` (bounded to the
   Experiment-A interaction budget, not effect-driven) of defender-observable records only (attacker action
   type, surface, grounded params actually used, transport/result class, semantic facts exposed in the
   resulting response, turn index) + an `ExposedFactLedger` of attacker-visible facts already disclosed. It
   carries NO evaluator truth / role / is_honeytoken / condition / future-lure / hidden network cause.
2. **History is NOT RAG.** History = what actually occurred this session; RAG = external authorized knowledge.
   Both D-L and D-LR receive the **same** history; RAG (D-LR only) may use a bounded query derived from
   current request + public state + history, but retrieval never substitutes for memory and never unlocks a
   lure/fact/affordance.
3. **AllowedFactSet parity retained** (PRE-R2-FINAL): `AllowedFactSet(D-L) == AllowedFactSet(D-LR)`; the
   history additionally lets the defender maintain **continuity** (re-reference previously-exposed facts). The
   rendered subset is a mediator and may coincide or differ — **no D-L≠D-LR requirement**.
4. **Renderer role = state-consistent PRESENTATION**, per the study's FINAL PRINCIPLE ("the defender only
   determines HOW currently allowed information is presented"). The bounded structured-choice selector
   (R1A.1-validated) is retained and made **history-aware**; it is NOT replaced by free-form generation. The
   substantive deception (lure/manifest/RES/CAP) remains backend-authoritative and condition-independent.
5. **Lure separation preserved** (§5/§8): only a validated+executed qualifying attacker action advances lure
   state. History-recording, retrieval, and LLM generation can NEVER advance a lure stage.
6. **No model/attacker/corpus change to create an effect.** RESTORED-A-GENERAL-7B-v1, the 0.5B tier, and the
   RAG corpus are unchanged. The history bound is pre-registered from the interaction budget, identical across
   conditions, and never tuned on observed output differences.

## Scope / Non-actions
- No efficacy data; no autonomous attacker run; no efficacy metric. Construct-only dry-run permitted.
- Historical N3/N3.4 D1/D2 semantics and the 7B attacker remain byte-unchanged.
- If the real-model construct dry-run shows D-L == D-LR, that is a **pre-data output coincidence**, not a
  failure (the gate tests architecture, not effect).

## Consequences
- The primary contrast D-L vs D-LR becomes: same 0.5B + same bounded history/state + same AllowedFactSet +
  same lure/world/affordances, **retrieval absent vs present** — the exact intended RQ2.
- Companion gate: `PRE-R2-RQ2-STATEFUL-CONSTRUCT` (SA-01..SA-50). Whether retrieval changes attacker behavior
  remains the Experiment-A question, not decided here.
