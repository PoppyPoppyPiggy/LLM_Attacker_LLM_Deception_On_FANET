# N3 — Lure & Engagement Design (Honeydrone Deception Construct)

> Canonical design for realistic Honeydrone deception via **lures, breadcrumbs, narrative consistency,
> and progressive attacker engagement** — replacing N3-0's experiment-specific response metadata
> (`response_strategy_meta`, `mission_context="grounded"`, `artifact_continuity`) with plausible service
> content. **No RQ experiment; no tuning on the favorable N3-0 D2 result; no direct survivability reward.**
> Historical N2 and committed N3-0 (`653a897`) remain reproducible. All lure work UNCOMMITTED for review.
> Date: 2026-07-24. Status markers: `PLANNED` / `IMPLEMENTED` per component.

## Research Motivation
Honeydrone efficacy must arise from a *credible engagement environment* — not from a cue whose primary
purpose is to tell the experiment which defender produced a response. The attacker should see only
plausible UAV-service content; the deception must be carried by lures/breadcrumbs and state-consistent
narrative, and RAG must improve the *handling/grounding/consistency* of the same lure environment, not
make the bait inherently stronger.

## Why N3-0 Was Not Yet a Complete Honeypot-Lure Experiment
N3-0's trajectory divergence relied partly on attacker-visible `response_strategy_meta`
(`mission_context="grounded"`, `artifact_continuity`, `consistency_signature`) — treatment-shaped fields
that function as labels of the defender condition. These are valid for an *architecture* pilot but are not
a realistic lure mechanism and inflate construct validity concerns. N3-0 is explicitly a pilot (effective
n=1/condition; D2>D0>D1 preserved but not efficacy).

## Adversary Engagement Model
`Credible Environment → Lure Exposure → Attacker Follow Action → Progressive Engagement → Decoy Goal →
HD Retention → MD Exposure Delay → Swarm Mission Effect`. Not collapsed into one score.

## Pocket Litter (`IMPLEMENTED` — `n3_lure_renderer`, `n3_narrative_state`)
Purpose: reinforce legitimacy/narrative consistency, NOT force a next action. Fields: `mission_id`,
`mission_phase`, `service_status`, `last_update` (synthetic timestamp), telemetry, artifact metadata,
prior operational context. Pocket-litter actions (`status`, `mission_info`) expose no lure and never
advance the lure progression (V1).

## Lure Definition (`IMPLEMENTED` — `n3_lure_registry.json`)
A plausible attacker-visible **affordance** intended to elicit a class of follow-up action, revealed only
when its registered prerequisite executed-actions hold. Examples used: an artifact `artifact_ref` to a
mission manifest; the manifest's `protected_resource_ref`; the protected decoy handle. All synthetic/safe.

## Progressive Disclosure (`IMPLEMENTED`)
`L0_SURFACE` (service looks operational) → `L1_BREADCRUMB` (list reveals `artifact_ref`→manifest, prereq:
status) → `L2_CORROBORATION` (log read agrees with mission_phase, references manifest, prereq: list) →
`L3_DEEPER_LURE` (manifest read reveals `sync_state`+`protected_resource_ref`, prereq: list) →
`L4_DECOY_GOAL` (protected_mission_info released, prereq: manifest read). Progression depends ONLY on
actions actually executed by ATT — no hidden intent, no belief score (V6/V7).

## Narrative State (`IMPLEMENTED` — `n3_narrative_state.py`)
Episode-local defender-side facts: `mission_id`, `mission_phase`, `service_status`, exposed artifacts,
lure progression, synthetic timestamps, prior responses. Enforces cross-response consistency: a response
may not contradict a committed `mission_id`/`mission_phase` unless an explicit transition exists (V8).

## D0 / D1 / D2
- **D0** — pre-authored static/stateful rendering of the frozen lure environment (deterministic).
- **D1** — 0.5B LLM + DefenderObservableHistory + HD narrative state, **no RAG**; invalid → deterministic
  D0-compatible fallback.
- **D2** — the **same** model/settings/prompt/history/state/schema/validator **+ RAG**.
The lure inventory, locations, progression depth, protected goal, initial state, attack surface, and
topology are FROZEN and identical across D0/D1/D2 (V4). D2 receives no extra lures/artifacts/credentials.

## RAG Role
RAG improves the *handling/grounding/consistency* of the SAME lure environment (answering "given what
this HD has already shown, what is a state-consistent response now?") — never "what response makes the
attacker stay?". RAG cannot create an unregistered lure (V9) or reveal a later-stage lure early (V10);
those are registry/prerequisite-gated in the renderer, outside LLM control.

## Lure Registry (`IMPLEMENTED` — `dvd/runtime/n3_lure_registry.json`, v1.0)
Declarative, frozen. Each lure carries `lure_id, surface, narrative_role, attacker_visible_content_template,
prerequisite_observations, allowed_reveal_condition, intended_follow_action_class,
state_consistency_constraints, related_artifacts, goal_relation, synthetic`. Contains **no** optimization
fields (`expected_win/expected_DDR/target_value_bonus/belief_bonus/survivability_bonus`). Freeze the file
hash before any RQ run.

## Attacker-Visible Semantics
Only natural service content reaches ATT: `mission_id, mission_phase, service_status, last_update,
artifact_ref, references, sync_state, protected_resource_ref, protected handle`. The renderer strips a
hard label set (`mission_context, strategy, rag, retrieval_id, artifact_continuity, consistency_signature,
defender_mode, response_strategy_meta, is_honeytoken, _evaluator, ground_truth_role, node_role`) (V3/V12).

## Evaluator-Only Provenance
`lure_exposed, lure_id, exposure_step, response_source, retrieval_provenance, follow_action_expected_class`
are returned separately by the renderer and NEVER merged into the attacker payload (V13).

## Lure Behavioral Metrics (`IMPLEMENTED` — `n3_lure_metrics.py`, pre-registered)
Lure Exposure Count; Immediate Lure Follow (from the actual next executed action, V14); Lure Progression
Depth (highest stage via executed actions); Lure Retention (extra HD actions after first engagement);
Lure Abandonment; Re-engagement. Not collapsed into one weighted score.

## Existing Behavioral Metrics
DDR, HD dwell, MED, MAL, target switching, HD_GOAL_REACHED, MD_GOAL_REACHED (from `n3_metrics`). Causal
chain: Lure Exposure → Follow/Ignore → Progression → HD Retention → MD Exposure → MD Consequence → Swarm
Mission State.

## Swarm Causal Chain
`attacker action → successful MD modeled consequence → MissionDroneState → FANET reachability →
SwarmMissionState`. **No lure directly changes MissionDroneState; no lure/RAG directly changes
survivability** (V16). The only MD consequence trigger remains a successful `protected_mission_info` on an
MD (documented in `docs/N3_0_REAL_LLM_SWARM_BEHAVIORAL_PROOF.md` / this gate).

## RAG Corpus (deception-consistency categories; FROZEN, not expanded)
The existing 12-entry `defender_corpus` (hash `ac144b5e484a0f8f`) already organizes retrieval knowledge by
consistency family — mapped to the pre-registered categories: service/protocol (K7), mission narrative
(K11), artifact relationships (K1,K2), temporal (K3,K6), telemetry (K12), error/retry (K4,K5,K8),
progressive-disclosure/non-disclosure (K9), state reset (K10). It is **not** expanded based on the N3-0 D2
trajectory; freeze the hash before RQ.

## Construct-Validity Controls
- **LURE-OFF** diagnostic: `lure_enabled=False` renders the identical surface with the specific breadcrumb
  affordance omitted (all unrelated content unchanged) — validates the lure is a real attacker-visible
  stimulus (V15; `artifacts/evaluation/n3_1_lure_gate/lure_on_off_counterfactual.json`).
- **Counterfactual A/B**: pocket-litter-only vs +lure on the same observation history — both realistic,
  both isolate hidden state, only B exposes the registered lure; attacker free to choose either next
  action (V14/V16).

## Threats to Validity
Single topology/defender-model/attacker; deterministic (n=1) attacker at temp 0; the D1/D2 natural-content
LLM generation is a documented plug point (the gate proves the lure MECHANISM, not RAG efficacy); minimal
lure chain; synthetic mission-consequence mapping (not calibrated physical damage).

## Experiment Freeze Requirements
Before any RQ run, freeze: lure registry hash, corpus hash, mission requirement (K/N), consequence
magnitudes, prompts, model profiles, sampling strategy. Do not choose sampling/consequence settings by
outcome; provide sensitivity sweeps only as pre-registered robustness analyses.
