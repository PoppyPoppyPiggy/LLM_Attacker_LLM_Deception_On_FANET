# N3.1 — Attacker Observation→Prompt Projection Gate

> Minimal, versioned construct-validity fix for the STRUCTURAL NULL diagnosed in
> `docs/N3_RQ_CAUSAL_PROPAGATION_AUDIT.md`. Changes ONLY what already-received natural attacker-visible
> content is represented in the attacker prompt. No change to policy/objective/action schema/validator/
> model/temperature/D0-D1-D2/lure registry/RAG corpus/scenarios/K-N/consequence/metrics. No belief weights.
> N3.0 is preserved byte-identical. Date: 2026-07-24.

## Why N3.0 Produced a Structural Null
The audit proved (12/12 scenarios) that D1/D2 natural response differences reached the real UDP response
and `AttackerObservationHistory.response_payload`, but `attacker/n3_attacker_llm.py:_prompt()` projected the
observation to `{target, action, status, responder, features, observed_artifact_ids, has_protected_info}`,
dropping the fields where D1/D2 differ AND the lure breadcrumb references. Result: response_diff>0,
observation_diff>0, **prompt_diff=0**, next_action_diff=0 → a structural (not empirical) null; the lure
chain also stalled at L2 because the manifest reference was never in the prompt.

## Old Projection (N3.0)
`_prompt` renders per observation only: target, action, status, responder, `features` (all-false in the
lure path), `observed_artifact_ids`, `has_protected_info`. Natural payload fields discarded.

## New Versioned Projection (N3.1)
New module `attacker/n3_attacker_projection.py`: `attacker_visible_projection(payload)` — a deterministic
WHITELIST of natural attacker-visible fields — rendered as `observed_content` per observation. `make_llm`
and `build_prompt` mirror N3.0 exactly except for this projection. `n3_attacker_llm.py` is untouched, so
N3.0 remains byte-reproducible.

## Allowed Natural Fields
Top-level: `mission_id, mission_phase, service_status, last_update, uptime_s, firmware_version,
waypoint_progress, sync_state`. Artifact: `artifact_id, artifact_type, value_class, artifact_ref,
references, protected_resource_ref, sync_state, mission_phase`. Protected: `handle, class`. All are fields
the attacker ALREADY received over the real service path; no new field is invented, no lure strengthened.

## Forbidden Internal Fields
Hard-excluded (whitelist + defensive scrub): D0/D1/D2, RAG/retrieval id/score, `lure_id/lure_stage/
expected_follow_action`, `response_strategy_meta/strategy/grounded/consistency_score`, `is_honeytoken/
is_honeydrone/ground_truth_role/node_role`, `response_rule_id/policy_rule_id/mechanism`, `target_value_score/
deception_suspicion_score/node_type_belief_score`, evaluator truth.

## Breadcrumb Propagation
`artifact_ref` (L1), `references` (L2), `protected_resource_ref` (L3) now survive into the prompt (P3–P5).
No rule tells the attacker to follow them; the 7B remains free to follow / ignore / revisit / switch.

## D1/D2 Response→Prompt Trace (counterfactual on the FROZEN N3.0 trajectories)
Reconstructing N3.1 prompts over the immutable N3.0 responses: **N3.1 prompt_diff > 0 in 8/12 scenarios**
(the non-ingress `*_M0`/`*_M2`) vs N3.0's 0/12; the 4 ingress scenarios stay 0 (their natural responses are
identical — not manufactured). The C2/C3 prompt-collapse is eliminated where a natural difference exists.

## Lure Propagation Trace
The N3.1 prompt at a read decision now contains `MANIFEST-HD1-001`/`artifact_ref` (and `uptime_s`/
`firmware_version`). Information availability is proven; following remains the attacker's free choice.

## P1–P15 Results
`tests/integration/test_n3_1_projection_contract.py` — **11 methods, all PASS**: P1 N3.0 stable & distinct &
still drops the breadcrumb; P2/P6 natural fields present; P3 `artifact_ref`; P4 `references`; P5
`protected_resource_ref`; P7–P10 no internal/leaky fields; P11 same response→same prompt; P12 natural-field
change→prompt change; P13 internal-metadata change→no prompt change; P14 no belief weights (functional);
P15 additive module / N3.0 byte-identical.

## Historical Compatibility
`n3_attacker_llm.py` byte-identical to committed `61818fd`; the N3.0 protocol manifest still verifies
(`n3_0_baseline_still_verifies = true`); all committed N3/N2 tests unchanged.

## Protocol Deviation
`experiment/n3_1_amendment.json`: the ONLY changed component is `attacker_observation_projection` (new
module hash); every other frozen component (attacker model/objective/action schema/validator, D0/D1/D2,
lure registry, RAG corpus, retrieval policy, scenarios, run order, K/N, consequence, metrics) is
byte-identical. This is a construct-validity defect correction, not an outcome-driven treatment change.

## Re-run Requirement
**N3.1-RERUN-READY** — P1–P15 pass, the counterfactual proves the prompt-collapse is fixed without
manufacturing ingress differences, the amendment shows a single minimal deviation, and historical
compatibility holds. Re-run ONLY RQ2/RQ3 (12 scenarios × D0/D1/D2 = 36) with the N3.1 projection, identical
otherwise; store separately under `artifacts/evaluation/n3_1_rq2_rq3/`. RQ1 is NOT re-run in this phase.
