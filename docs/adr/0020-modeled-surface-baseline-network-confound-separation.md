# 0020 — Modeled Attack-Surface Baseline with Network-Confound-Separated Consistency

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-6 (Ordinary MD1/HD1 Attack-Surface and Stateful Consistency Baseline)
- Relates: ADR 0014/0017/0018/0019, spec §6, project rules 2/3/11.

## Context

Before any Honeytoken / Deception LLM, the research needs a **non-deceptive control**: what an
ordinary Mission Drone and the pre-deception HD1 expose to a sequential attacker, and whether their
*modeled* attack surfaces are comparable and internally consistent. Two risks had to be designed
out: (1) fabricating symmetry the runtime does not have, and (2) misreading N1-3 network impairment
as target inconsistency (a false deception signal).

## Decision

**A modeled attack-surface registry + a deterministic, network-confound-separated consistency
validator — a control baseline, not an indistinguishability claim.**

- **Modeled surfaces only.** `dvd/runtime/uav_surface_registry.json` lists only what the current DVD
  runtime actually exposes (`udp_reachability` IMPLEMENTED; `mavlink_telemetry`
  IMPLEMENTED_REQUIRES_TEE; mission/artifact/credential DEFERRED). Services are **not** invented to
  make MD1/HD1 symmetric. Availability is honest (`available` / `conditional` / `deferred`).
- **Network vs. state separation (mandatory).** In `dvd/runtime/uav_consistency.py`, a
  `timeout`/`network_unavailable` observation is a transport confound → status **UNAVAILABLE**,
  **never** a semantic FAIL. N1-3 impairment stays a valid explanation. Validated live: a matched
  clean-baseline run classified telemetry timeouts as network-confounded (0 semantic fails).
- **Missing evidence is never PASS** → UNAVAILABLE; DEFERRED surfaces → NOT_APPLICABLE.
- **Literal value differences are not inconsistencies.** Only field presence / type / plausible
  range / coherent temporal evolution (timestamp/mission-version monotonicity, allowed mode
  transitions) / cross-surface agreement are checked — MD1 altitude 102.3 vs HD1 98.8 is not a fail.
- **No opaque similarity score.** The output is a per-dimension report (surface presence / temporal
  / semantic / cross-surface / error / identity-leak) that **retains genuine differences**; the
  `overall_characterization` says "comparable under the implemented modeled probe set", and
  `indistinguishability_claim` is explicitly `false`. No "identical/indistinguishable/undetectable"
  claim is made.
- **Identity-leak check.** A modeled payload exposing a role-hint field (`role`, `node_type`,
  `honeydrone`, `is_decoy`, ...) is a baseline asymmetry (FAIL), never silently normalized. Prepares
  later identity blinding; engineering-visible IDs (MD1/HD1) may remain for now.
- **No deception / honeytoken / LLM / RAG.** Semantic/temporal telemetry checks read attacker-visible
  telemetry payload fields the ordinary runtime does not emit (probe-only), so live ordinary
  evidence is UNAVAILABLE for those; the checks are exercised by clearly-labelled synthetic fixtures.

## Consequences

- New research-owned `dvd/runtime/uav_surface_registry.json` + `dvd/runtime/uav_consistency.py`
  (not an overlay of upstream); contract tests N2H-01..22; comparison report gitignored under
  `artifacts/evaluation/`.
- Live matched MD1/HD1 baseline PASS: comparable modeled surfaces, no semantic fails, network
  timeouts separated, no identity leak, no indistinguishability claim.
- N2-7 (Honeytoken → target-value change → ranking/selection/plan revision) is measured **against**
  this control; the consistency validator flags a later deceptive node's inconsistencies without
  reinterpreting network loss.
