# ADR 0027 — Common Factorial Engine and Defender-Effect Boundary

Status: Accepted
Date: 2026-07-23
Phase: N2-15 (Controlled Attacker × Defender Factorial)

## Context

Through N2-14 the attacker line (A0/A1) and defender line (H2/H3/H4) were each built and evaluated in
isolation, each phase with its own copy-paste experiment runner. The PRE-N2-15 audit
(`docs/PRE_N2_15_TECHNICAL_DEBT_AUDIT.md`) found three blockers to a trustworthy
Attacker × Defender factorial: (A-1) the defender response-rule decision was observational/logging-only
— H2/H3/H4 never reached the attacker-visible surface, so the defender factor would be inert; (A-2) no
single runner wired selectable H2/H3/H4 into an attacker-driven loop (H4 had never run under attacker-
chosen actions); (A-3) defender context was constructed by divergent per-runner stubs. A factorial in
which cells can drift in anything but the intended factor is not interpretable.

## Decision

1. **One common, mechanism-neutral episode engine** (`experiment/common/factorial_episode.py`) executes
   all six cells (A0/A1 × H2/H3/H4) through identical episode initialization, reset, action loop,
   correlation-id logging, and metric collection. It owns **no** policy logic: attacker decisions come
   from the frozen attacker modules, defender decisions from `dvd/runtime/defender_effect.py`,
   deception-state transitions from the sole owner `HoneydroneController`, and execution from the sole
   N2-2 executor. Historical runners (n2_7…n2_14) stay frozen for reproducibility; the engine is new
   and used for N2-15+ only.

2. **One canonical defender operational-context constructor** (`dvd/runtime/defender_context.py`) builds
   the defender context from defender-known, evaluator-side signals only (validated action + Honeydrone
   snapshot + modeled-surface observation + correlation ids). It structurally excludes attacker
   cognition (belief/target-value/deception-suspicion/ranking/switch-intent/plan) and evaluator ground
   truth. H2/H3/H4 consume the same context.

3. **One canonical defender-effect pathway** (`dvd/runtime/defender_effect.py`):
   `select_defender_response(context, mechanism) → EffectiveResponseDecision` dispatches H2 (empty
   guidance), H3 (full retrieval → selector), H4 (retrieval → bounded LLM → validator → H3 fallback)
   through the frozen decision modules; `render_artifact_response(decision, observation)`
   deterministically renders the attacker-visible response from the **selected rule's committed
   `response_constraint`**. The rendered response — never the internal rule id or raw model text — is
   what feeds the attacker's Evidence, so the defender sits genuinely on the attacker-visible path.

## Defender-effect boundary (the honest separation)

The defender mechanism MAY affect: which existing valid response rule is selected, specialized-vs-
fallback behaviour, retrieval-supported constraints, and existing follow-on exposure. It MUST NOT
directly affect attacker belief / target-value / deception-suspicion / ranking / plan, deception state,
or the network. The only path is `defender mechanism → attacker-visible response → ActionResult →
Evidence → Belief → Decision`. Because every committed response constraint is a stable / no-synthesized-
outcome variant (rule 3: equal exposure count/stage/depth), a successful artifact response is rendered
**content-preserved** across all mechanisms — H2 is never degraded and no H4 advantage is fabricated.
The measured consequence is that the defender mechanism differs in **rule-selection quality**
(specificity/grounding/fallback) and **cost**, while the consistent deception keeps the attacker's
environment-state trajectory equal across defenders. That null environment-state differential is the
pre-registered honest expectation, not engineered separation.

## Alternatives Considered

- **Make the defender alter deception content/exposure to force a differential.** Rejected: it would
  invent deception content, degrade H2, and fabricate an H4 advantage (violates rule 3 and the audit's
  no-fabrication constraint).
- **Let raw H4 model text become the attacker-visible response.** Rejected: destroys attribution and
  the bounded-LLM boundary (ADR 0025); the validator + deterministic renderer stay authoritative.
- **Extend a historical runner instead of a new engine.** Rejected: would rewrite frozen phase runners
  and risk invalidating prior manifests/results (audit Class D).
- **A generic plugin/DI/agent framework.** Rejected: over-engineering; the engine is a thin
  mechanism-selector.

## Rationale

A single engine + single defender interface is the minimum structure that guarantees the six cells
differ only in the two intended factors (machine-checked by the factor-difference validator). Keeping
all decision logic in the frozen modules preserves every prior safety/determinism guarantee; routing
the rendered response into Evidence makes the defender factor real without granting it state or
execution authority.

## Consequences

- N2-15+ factorials use `experiment/common/`; historical runners remain frozen.
- The defender factor is genuinely on the attacker-visible path but, under the committed consistent
  deception, produces no environment-state differential — reported honestly (not tuned away).
- New correlation ids (`cell_id`, defender retrieval/proposal ids, deception transition id) join every
  interaction record (`docs/schemas/factorial_interaction_record.schema.json`).

## Invariants Introduced

- The common engine contains no attacker/defender policy logic (mechanism selection only).
- H2/H3/H4 consume one canonical defender context; the context carries no attacker cognition / ground
  truth.
- The defender never mutates deception state (sole owner `HoneydroneController`), attacker cognition, or
  the network; the renderer never injects the rule id / evaluator truth into the attacker-visible
  response; raw model text is never the response.
- N2-2 remains the sole attack execution path; the deterministic renderer remains authoritative for the
  defender response.

## Compatibility With Prior ADRs

Extends and preserves 0016 (N2-2 sole executor), 0021/0022 (evaluator-only deception state; single
owner), 0024 (retrieval-conditioned selection before LLM), 0025 (bounded LLM behind deterministic
validator), 0026 (bounded attacker LLM behind executor). No prior decision is superseded.

## Deferred Work

- Hash-pin the concrete I0 clean schedule bytes in the manifest (audit Class B-1) for the reported
  real-pod run.
- Real-pod six-cell matrix (requires running MD1/HD1 pods; not executed in the implementing session).
- N2-16 adds network condition (I0/I2) as a third factor over the same engine.
