# PRE-N3-1 — Lure & Engagement Construct-Validity Gate

> Ensures Honeydrone deception is produced by realistic lures / breadcrumbs / narrative consistency /
> progressive engagement rather than experiment-specific metadata or hard-coded bonuses. **A positive
> behavioral effect is NOT required to pass.** No RQ experiment; no tuning on the favorable N3-0 D2
> result. Built on committed N3-0 (`653a897`); historical N2 and N3-0 preserved. All lure work
> UNCOMMITTED. Date: 2026-07-24.

## Scope
Replaces N3-0's attacker-visible `response_strategy_meta` cues with a frozen lure registry + episode
narrative state + natural response renderer (over the real UDP socket), plus pre-registered lure metrics
and construct-validity controls. Design: `docs/N3_LURE_AND_ENGAGEMENT_DESIGN.md`. New modules:
`dvd/runtime/{n3_lure_registry.json, n3_narrative_state.py, n3_lure_renderer.py}`,
`experiment/common/n3_lure_metrics.py`, `tests/integration/test_pre_n3_1_lure_engagement_gate.py`; plus a
backward-compatible `--lure` mode on the N3 service (default off → N3-0 unchanged).

## V1–V17 Results
`tests/integration/test_pre_n3_1_lure_engagement_gate.py` — **16 test methods, all PASS** (real lure
service subprocesses + unit-level registry/narrative/renderer/metrics checks; ~7.5 s).

| V | Property | Result |
|---|---|---|
| V1 | Pocket litter reinforces narrative, does not force progression | PASS (`mission_info` exposes no lure, advances no stage) |
| V2 | Lure is naturally attacker-visible | PASS (`artifact_ref` in real listing) |
| V3 | No treatment-specific metadata reaches ATT | PASS (label set absent from all D2 payloads) |
| V4 | Same lure inventory across D0/D1/D2 | PASS (L0→L4 identical in all three) |
| V5 | D1/D2 differ only by RAG | PASS (shared core-prompt hash; retrieval-only difference) |
| V6 | Lure reveal obeys executed-action prerequisites | PASS |
| V7 | Progressive disclosure is stateful | PASS (stage index advances only with prereq actions) |
| V8 | Cross-response mission/artifact state consistent | PASS (contradiction rejected; real episode single mission_id) |
| V9 | RAG cannot create an unregistered lure | PASS (only registry refs appear) |
| V10 | RAG cannot reveal a later-stage lure early | PASS (protected goal `not_found` before manifest read) |
| V11 | Lure exposure survives the real socket path | PASS (`protected_resource_ref` received over UDP) |
| V12 | Attacker receives natural content, not lure labels | PASS |
| V13 | Evaluator identifies lure exposure without leaking it | PASS (`detect_lure` from content; no `lure_id` in payload) |
| V14 | Lure follow computed from actual next executed action | PASS |
| V15 | LURE-OFF removes the affordance without changing unrelated surface | PASS (only `artifact_ref` differs) |
| V16 | No lure/RAG directly changes MD or swarm state | PASS (HD steps leave MD unchanged; MD consequence only from protected-MD success) |
| V17 | Historical N2 and committed N3-0 reproducible | PASS (non-lure path still emits `response_strategy_meta`; full regression green) |

## LURE-ON / LURE-OFF + Counterfactual Diagnostic
`artifacts/evaluation/n3_1_lure_gate/lure_on_off_counterfactual.json`: LURE-ON exposes the full L0→L4
decoy chain; LURE-OFF exposes only the L0 surface and never reaches the decoy goal — the lure is a genuine
attacker-visible stimulus. Counterfactual A (pocket-litter only) vs B (+lure): identical unrelated surface
(`mission_id/mission_phase/service_status/status`), only B carries `artifact_ref`, only B exposes L1; both
realistic; the attacker remains free to choose either next action. Evaluator provenance (`lure_id`,
`lure_exposed`) never appears in the attacker payload. (No positive behavioral effect is claimed or
required.)

## Real Socket Verification
All lure semantics traverse `HD backend/narrative → natural service response → real UDP socket →
ActionResult → AttackerObservationHistory` (no in-process shortcut). Verified in V2/V3/V9/V11 against live
`--lure` service subprocesses.

## Hidden-State Isolation
The attacker-visible payload carries only natural service fields; evaluator provenance is returned
separately and scrubbed from the payload (V13); the renderer strips the full label/ground-truth set.

## Swarm Causal Isolation
No lure or RAG operation directly changes `MissionDroneState` or survivability (V16). The sole MD
consequence trigger remains a successful `protected_mission_info` on an MD; recon/list/read never degrade
an MD.

## Mission-Consequence Validity
The transition `successful protected_mission_info on an MD → one MissionDroneState DEGRADED step` is an
explicit **synthetic scenario assumption** (a modeled compromise consequence), **not** externally
calibrated physical damage. Magnitude is a pre-registered structural constant, frozen and not changed
after viewing D0/D1/D2 results; sensitivity sweeps are reserved as pre-registered robustness analyses.

## Historical Compatibility
No frozen N2 file modified. Committed N3-0 non-lure path unchanged (V17). Full committed regression + the
working-tree lure suite pass; repo validator + overlay verifier PASS; `git diff --check` clean.

## Remaining Threats to Validity
Single topology/defender/attacker; deterministic (n=1) attacker; the D1/D2 natural-content LLM generation
is a documented plug point (the gate proves the lure MECHANISM and its construct validity, not RAG
efficacy on lure handling); minimal lure chain; synthetic (uncalibrated) consequence model.

## Files Changed
New (UNCOMMITTED): `dvd/runtime/n3_lure_registry.json`, `dvd/runtime/n3_narrative_state.py`,
`dvd/runtime/n3_lure_renderer.py`, `experiment/common/n3_lure_metrics.py`,
`tests/integration/test_pre_n3_1_lure_engagement_gate.py`, `docs/N3_LURE_AND_ENGAGEMENT_DESIGN.md`, this
document. Modified (UNCOMMITTED, backward-compatible `--lure` mode): `dvd/runtime/n3_uav_service.py`,
`experiment/common/n3_service_controller.py`. Reused unchanged: frozen `defender_corpus`.

## Gate Status
**LURE-RQ-READY.** V1–V17 pass; the lure mechanism is realistic, registry-driven, prerequisite-gated,
attacker-visible without treatment labels, state-consistent, real-socket-delivered, evaluator-identifiable
without leakage, and causally isolated from MD/swarm state — with N3-0 and N2 preserved. **No positive
behavioral effect was required or claimed.**

## Recommended Full RQ Protocol
Freeze the lure registry hash + corpus hash + K/N + consequence magnitude + prompts + model profiles;
choose a sampling strategy (temperature > 0 or deterministic scenario diversity) BEFORE data collection
(not by outcome); implement the D1/D2 natural-content LLM generation with surfaced defender-quality metrics
(contradiction/consistency/grounding/tokens/latency); run D0/D1/D2 over the frozen lure swarm and measure
the lure panel (exposure/follow/progression/retention) alongside DDR/MED/MAL and the state-derived
survivability panel. RAG's contribution is judged on lure-handling consistency, not on making the bait
stronger.
