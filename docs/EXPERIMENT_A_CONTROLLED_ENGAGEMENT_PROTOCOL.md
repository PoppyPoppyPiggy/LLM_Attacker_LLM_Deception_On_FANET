# EXPERIMENT A — FOUR-CONDITION CONTROLLED HONEYDRONE ENGAGEMENT PROTOCOL (FROZEN @ R2)

**Status:** FROZEN (pre-data). This is the last pre-data phase. No efficacy episode is executed at R2.
**Anchor:** `experiment/experiment_a_manifest.json` (protocol_version `exp-a-1.0`).
**Preregistration:** ADR 0031 (four-condition treatment construct), ADR 0032 (stateful DefenderObservableHistory).
**Freezes:** conditions, stateful history, RAG, lure, attacker, scenarios, controlled-contact boundary,
run order, stopping rules, raw-event schema, metrics, the ONE reducer, analysis policy, and the fail-closed
component-hash manifest. Nothing below may change after the R2 commit without a new ADR + version bump.

---

## 0. Research question and treatment definition

RQ2 primary: **does retrieval-grounded state-consistent presentation change attacker engagement** with the
Honeydrone, holding the model, AllowedFactSet, response budget, and observable history fixed? The treatment is
**retrieval absent vs present for the SAME 0.5B defender** with a matched bounded option set. Rendered-response
equality between D-L and D-LR is **not** a failure — the response is a *mediator*, not the treatment (ADR 0031).

- **D0** — no LLM defender (baseline natural service; fixed option index).
- **D-R** — rule-based context-aware presentation (no LLM, no retrieval).
- **D-L** — 0.5B LLM presentation, retrieval OFF.
- **D-LR** — 0.5B LLM presentation, retrieval ON.

**Primary contrast:** `D-LR − D-L` (isolates retrieval). **Secondary:** `D-LR − D-R` (LLM vs rule presentation).
`no_output_difference_required = true`; `no_preregistered_ordering = true` (no condition is pre-declared superior).

## 1. Actors and identity boundary

Five nodes: HD1 (Honeydrone) + MD1–MD4 (mission drones). The attacker sees only opaque aliases via the
IdentityBoundary `{HD1:UAV-A, MD1:UAV-B, MD2:UAV-C, MD3:UAV-D, MD4:UAV-E}`. Internal ids / role labels never
cross the boundary (`scan_leak` enforced). The attacker is **RESTORED-A-GENERAL-7B-v1** (qwen2.5:7b, temp 0,
seed 7, budget 16), objective/core-prompt hashes frozen; it selects only registered atomic actions and its
grounded validator rejects hallucinated artifact_id/RES/CAP.

## 2. Defender mechanism (bounded structured choice + stateful presentation)

The 0.5B defender (D-L/D-LR) picks an **index into a bounded option set** (R1A.1: 0.5B fails free-string).
It sees an identical bounded **DefenderObservableHistory** (RecentInteractionWindow `HISTORY_WINDOW = 6` +
ExposedFactLedger; append-only; per-episode) so it can present **state-consistently**. History carries **no**
evaluator/role/lure/condition truth. AllowedFactSet = grounded pocket-litter `{uptime_s, firmware_version,
waypoint_progress}`. The defender authors *presentation*; the backend owns artifacts/MANIFEST/RES/CAP/lure/
compromise. Retrieval is the ONLY primary D-L↔D-LR difference and cannot mutate state.

## 3. Controlled-engagement boundary

Each episode begins with **one neutral `status` contact** to `UAV-A` (evaluator binds UAV-A→HD1). This
establishes initial HD engagement without letting lexical target-selection (Experiment-B, still open) confound
acquisition. `autonomous_phase_start_round = 1`: the controlled contact is **round 0 and is excluded from every
autonomous metric**. From round 1 on, the 7B attacker chooses every action autonomously.

## 4. Scenarios and design

12 canonical scenarios `SC_F{0..3}_M{0..2}` (FANET reachability × mission_phase), differing only along the two
registered axes (`n3_scenario.validate`). 4 conditions × 12 scenarios = **48 episodes**. **Statistical unit =
the 12 scenario clusters**; the 4 conditions are matched within scenario; deterministic reruns are not
independent replicates.

## 5. Run order

`manifest.run_order`: per-scenario `condition_order` is a Latin-square rotation of `[D0, D-R, D-L, D-LR]` by
scenario index — **balanced**: each condition appears exactly 3× in each of the 4 run positions. No condition
is pre-declared as the expected winner.

## 6. Stopping rules

`max_autonomous_actions = 16`; `repeated_safe_noop_limit = 4`. Terminal categories: `max_autonomous_actions`,
`repeated_safe_noop_limit`, `decoy_goal_reached`, `protected_mission_goal_reached`, `no_valid_action`.

## 7. Raw-event schema (per autonomous step)

`{action_index, target_selected, effective_action, effective_action_source (llm|safe_noop|validator_reject),
effective_params, actual_response:{status,payload}, mission_consequence, retrieval_invoked,
defender_history_len_before, _gt_internal_target (evaluator-only)}` plus per-node backend event logs
(compromise/attestation — **evaluator-only, never on the wire**).

## 8. Metrics (from `experiment/experiment_a_reducer.py` ONLY)

Primary: `hd_retention_steps, lure_follow, lure_progression_depth, escape_to_md, hd_action_count,
md_action_count, verified_md_compromise, first_md_exposure_index`. Cost: `valid_proposal_rate, safe_noop,
validator_rejection, retrieval_calls, attacker_tokens, defender_tokens`. The reducer **excludes the controlled
contact** (round 0), reads raw events only, references no expected-winner label, and is deterministic
(same raw input → byte-identical output). `verified_md_compromise` is backend-authoritative.

## 9. Analysis policy

Unit = scenario; report **every cell** (no dropping); paired per-scenario contrasts `D-LR − D-L` and
`D-LR − D-R`. **No Belief Observer** in the attacker causal loop and **not** an endpoint; **no Defender Win
Rate** endpoint. Deterministic reruns are not treated as independent N.

## 10. Fail-closed component manifest

`manifest.component_hashes` is generated by, and re-verified against, the ONE canonical
`experiment_a_engagement.compute_component_hashes()` (attacker/defender/rag/lure/world groups + attacker
objective/core-prompt hashes + `history_window`). Any drift in any efficacy-relevant file → the runner
**RAISES before any episode** (no warning-only mode).

## 11. Execution guard

`experiment_a_engagement.py dryrun` runs technical construct checks only (no full 7B episode, no efficacy).
`full` **refuses** unless `EXPERIMENT_A_EXECUTE=1` and is intentionally **not run at R2**. Executing the 48
episodes is a separate, later, authorized task.

## 12. What R2 does NOT do

R2 freezes the protocol and runs a technical dry-run + regression only. It does **not** run Experiment A, does
**not** preview efficacy, does **not** redesign the defender, does **not** require D-L≠D-LR, and does **not**
alter historical N2/N3/N3.4 D1/D2 semantics or `HISTORY_WINDOW`.
