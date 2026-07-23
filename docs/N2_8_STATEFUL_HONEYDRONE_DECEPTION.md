# N2-8 — Stateful Honeydrone Deception (bounded, still pre-LLM)

**Status:** PASS-COMMITTED. Implementation + deterministic contract validation complete, **and** both
live gates executed on real MD1/HD1 pods: D1 (clean sequential) PASS and D2 (real M1-derived I2 FANET
partition) PASS — see §12. One honest caveat is recorded: the committed M1-derived I2 schedule
partitions the ATT→MD1 probe path (M1 mobility produced no ATT→HD1 partition), so the real FANET
timeout in D2 is induced on ATT→MD1. Parent phase: N2-7 (`d5ed718`,
`docs/N2_7_HONEYTOKEN_TARGET_VALUE.md`). Primary ADR: `docs/adr/0022-stateful-rule-based-deception-before-rag-llm.md`.
Acceptance namespace: **N2S**. Main test: `tests/integration/test_stateful_honeydrone_contract.py`.

## 1. Purpose

Move from the N2-7 **static** honeytoken to a **deterministic stateful** Honeydrone that changes what
it exposes **in response to the attacker's own observed interactions**, so the research can study a
*reactive* (not adaptive/learned) defender and its coherence under sequential active probing.

## 2. Scope

A single, finite, pre-registered deception state machine on HD1: artifact lifecycle
`UNSEEN → LISTED → READ` and deception phase `UNVISITED → PROBED → TOKEN_TAKEN`; a state-gated
pre-authored synthetic follow-on observable; retry/idempotency; episode/run/target isolation;
network-confound separation; the N2-7 leakage invariant preserved in its N2-8 form.

## 3. Explicit Non-Scope

No LLM, no RAG, no belief-aware/adaptive deception, no target-ranking-aware response, no Decoy GCS,
no identity blinding, no learned defender/RL. No indistinguishability / undetectability /
survivability / mission-protection claim.

## 4. Preconditions / Prior Phase

N2-7 committed (`d5ed718`): controlled honeytoken, `_visible()` boundary, pre-registered manifest,
H0/H1/H2cf/H2 live invariants. Frozen attacker stack N2-1..N2-5; ordinary baseline N2-6. Repository
continuity contract committed (`2bdebb9`).

## 5. Architecture

```
ATT reads honeytoken on HD1 (N2-7 exposure)
 -> HoneydroneController.observe(...) advances phase UNVISITED->PROBED->TOKEN_TAKEN  [evaluator-side]
 -> next list_artifacts(HD1) exposes DECOY-MISSION-SUMMARY-001 (state-gated, attacker-visible)
 -> ATT reads follow-on -> artifact_observed EvidenceRecord -> sustained HD1 retention (via evidence only)
```

- **Single state owner:** `dvd/runtime/honeydrone_state.py` (`HoneydroneController`) owns and mutates
  all deception state; `observe(...)` is the only mutation entry point.
- **Read-only consumer:** `dvd/runtime/uav_artifact_service.py` reads `followons()` to gate exposure;
  it never mutates state. With `deception=None` its behaviour is byte-identical to N2-7.
- **Loop-driven advance:** the experiment/test loop calls `observe(...)` after each processed
  modeled-surface interaction — the service stays a pure reader, strengthening the single-owner rule.

## 6. Data / State Boundaries

ArduPilot/SITL remains the sole physical flight authority (position/mode/battery); N2-8 fabricates no
second physical authority. Stateful deception applies only to the modeled artifact surface. The
deception phase / `is_honeytoken` / `_state_required` / `policy_rule_id` / role labels are
**evaluator-side only** and are stripped by the `_visible()` whitelist before any attacker-visible
result. `route_available` / `impairment_active` stay `null` in evidence (ATT cannot observe hidden
network cause).

## 7. Schemas / Policies / Registries

- Policy: `dvd/runtime/honeydrone_deception_policy.json` (`n2-8-stateful-deception-1.0`) — transition
  table, follow-on observables, retry/reset rules. Single source of executable deception constants.
- State schema: `docs/schemas/honeydrone_state.schema.json`.
- Registry: `dvd/runtime/uav_artifact_registry.json` is **unchanged** (v1.0 hash `74e05cedb80ba356`
  preserved so the N2-7 manifest stays valid); follow-on observables live in the deception policy.
- Reused unchanged: `attacker/belief_policy.json` (v1.1), `attacker/decision_policy.json`,
  `attacker/action_registry.json`.

## 8. Implementation

- `dvd/runtime/honeydrone_state.py` — deterministic controller; `observe`, `followons` (read-only),
  `snapshot`, `reset_episode`, `trajectory`; evaluator-only transition log
  (`artifacts/honeydrone/state_transitions.jsonl`).
- `dvd/runtime/honeydrone_deception_policy.json` — transition table + follow-on catalogue.
- `dvd/runtime/uav_artifact_service.py` — extended additively to consume the controller (read-only);
  `_EVALUATOR_ONLY` extended with `_state_required`/`follow_on_of`/`deception_phase`/`policy_rule_id`.
- `attacker/evidence_history.py` — `_observation` additively records the attacker-visible
  `artifact_id` for artifact evidence (needed for continuity).
- `dvd/runtime/uav_consistency.py` — extended with `check_artifact_continuity` (PASS/FAIL/
  UNAVAILABLE), added to `validate_target`.

**Evidence-semantics decision (continuity-audit debt, §19 of the task):** N2-8 reuses the existing
`artifact_observed` evidence type/weight for the follow-on read — **no new evidence policy and no
N2-3/N2-4 refactor** were introduced. Adding `artifact_id` to the observation is an additive field,
not a new classification constant.

## 9. Experiment Design

Manifest `experiment/n2_8_stateful_deception_manifest.json` (frozen first). Conditions: **D0**
non-stateful control, **D1** stateful clean (I0), **D2** stateful FANET-retry (I2 M1-derived). Runner
`experiment/n2_8_live_experiment.py` (real pods + N1-3 proxy; reachability real, artifact surface
modeled). Behavior-affecting hashes cover deception policy, artifact registry, action registry,
belief policy, decision policy, plus probe-sequence and initial-state hashes.

## 10. Validation Method

Hermetic deterministic contract tests (stub transport, in-process modeled surface) for every
invariant; synthetic fixtures for the consistency dimensions; deterministic replay comparison via
`trajectory()`. Live D1/D2 add only *real transport reachability* (probe over the proxy) — the
stateful mechanism itself is fully exercised hermetically.

## 11. Results

- **N2-8 contract suite: 37 tests PASS** (`test_stateful_honeydrone_contract.py`, N2S-01..42 mapped).
- **Full repo suite: 378 tests PASS** (was 341), 0 failures. Repo validator + overlay verifier PASS;
  `git diff --check` clean; upstream pristine (`d757a31…`).
- Demonstrated hermetically: lifecycle `UNSEEN→LISTED→READ`; phase `UNVISITED→PROBED→TOKEN_TAKEN`;
  follow-on exposed only after TOKEN_TAKEN; follow-on read → `artifact_observed` → HD1 target_value
  ≥ 0.30 (sustained retention through evidence only); duplicate delivery → no double transition;
  unprocessed/timeout → no advance; episode/run/target isolation; no evaluator leakage; deterministic
  replay; ≥ 20 meaningful interactions with 0 unexplained semantic/temporal/cross-surface/continuity
  failures.

## 12. Live D1/D2 results (real MD1/HD1 pods)

Executed on real pods (`stack_generator/podctl.sh up md1|hd1`; FC/companion/simulator running,
restarts=0; bridge gateways `10.31.1.1`/`10.31.5.1`). Reachability is real (probe_endpoint round-trips
over the N1-3 impairment proxy); the artifact/deception surface is the in-process modeled surface.
Result artifact: `artifacts/attacker/n2_8_live_result.json`; evaluator summary
`artifacts/evaluation/N2_8_live_validation_summary.json`; transition log
`artifacts/honeydrone/state_transitions.jsonl` (all gitignored).

**D1 — clean sequential (I0): PASS.** Real probe reachable; 20 meaningful interactions (22 actions);
lifecycle UNSEEN→LISTED→READ and phase UNVISITED→PROBED→TOKEN_TAKEN; follow-on `DECOY-MISSION-SUMMARY-001`
exposed only after TOKEN_TAKEN and read; 4 monotonic state transitions (state_version 0→4);
semantic/temporal/cross-surface/artifact-continuity/identity-leak fails = 0; ground-truth leak = 0.

**D2 — real M1-derived I2 FANET partition: PASS.** Schedule `artifacts/impairment/A4_I2.json`
(`schedule_id=A4_I2`, variant I2, `T3-M1-AODV-DVD-seed0`, seed 0), partition window
`route_available=false, loss_probability=1.0` at t≈15.5–16.0 s. Dense probing across the window
induced a **real FANET timeout** (`timeouts=1`) on the ATT→MD1 probe path while the HD1 stateful
sequence ran (49 meaningful HD1 interactions + repeated already-READ honeytoken reads):
`state_version_before_impairment = state_version_after_impairment = 2` (the network timeout did **not**
advance the HD1 deception state), `duplicate_transition_count = 0`, no semantic FAIL from the timeout,
ATT→MD1 reachability recovered post-window, identity/ground-truth leak = 0. All 10 live invariants
PASS (`all_invariants_pass=true`).

**Honest caveat (not hidden):** the committed M1-derived I2 schedule partitions **ATT→MD1**, not
ATT→HD1 — M1 mobility produced no ATT→HD1 partition, and fabricating one is forbidden (no arbitrary
outage window). D2 therefore validates the network↔deception separation, retry idempotency, and
recovery against a **real** M1-derived FANET timeout on the ATT→MD1 probe path; the HD1 deception
state (in-process, network-immune by design) remained coherent throughout. A HD1-path FANET partition
would require a different mobility/scenario and is out of scope here.

Hermetic equivalents (N2S-31/32) are reported separately in §13 as PASS and are **not** blurred with
this real-pod live validation.

## 13. Acceptance Matrix (N2S)

| ID | Check | Result |
|---|---|---|
| N2S-01..04 | policy/state-schema valid; single owner; deterministic init | PASS (hermetic) |
| N2S-05..07,24 | lifecycle UNSEEN→LISTED→READ; repeated read stable; semantics stable | PASS |
| N2S-08,09,23 | duplicate delivery no double transition | PASS |
| N2S-10,11,12 | episode reset / run isolation / target isolation | PASS |
| N2S-13,14,25,35 | evaluator truth absent from result/evidence; follow-on no leak | PASS |
| N2S-15,28 | deterministic replay; no adaptive/belief-aware logic | PASS |
| N2S-16,17,18 | semantic/temporal/cross-surface contradiction detected (fixtures) | PASS |
| N2S-19,20,21 | timeout UNAVAILABLE; unprocessed no mutate; processed+lost single transition | PASS |
| N2S-26,27 | belief unchanged if follow-on unobserved; retention only via evidence | PASS |
| N2S-29,30 | manifest behavior-input coverage; hashes match files | PASS |
| N2S-31,32 | hermetic D1 clean / D2 FANET-retry | PASS (hermetic) |
| N2S-33,34 | ≥20 interactions, no unexplained semantic/temporal failures | PASS |
| N2S-36 | prior evidence dedup preserved | PASS |
| N2S-41,42 | live runner wires real I2 for D2; probe timeout advances no state | PASS |
| N2S-37..40 | validator / overlay / diff-check / upstream | PASS (run report) |
| **D1 live** clean sequential (real pods) | real ATT + MD1/HD1, I0 | **PASS** |
| **D2 live** FANET retry (real pods, real M1 I2) | real ATT + MD1/HD1, I2 A4 (partition on ATT→MD1) | **PASS** (with pair caveat, §12) |

## 14. Limitations / Honest Boundary

Reactive, deterministic, rule-based — NOT adaptive/learned. Single topology, single attacker policy,
single episode structure. Live D1/D2 executed on real pods; the D2 real FANET partition falls on the
ATT→MD1 probe path (M1 mobility produced no ATT→HD1 partition — §12 caveat), and the deception surface
is in-process (network-immune by design), so live validation adds real transport reachability +
a real network timeout, not a network-impaired deception surface. Strongest supportable statement:

> The deterministic stateful Honeydrone maintained coherent observable artifact state across repeated
> sequential attacker interactions on real pods under the implemented probe set. A real M1-derived
> FANET timeout was separated from semantic inconsistency (it did not advance the deception state and
> was not read as deception), and post-recovery retries preserved state continuity without duplicate
> state transitions.

No indistinguishability / undetectability / successful-intelligent-deception / mission-survivability
claim is made.

## 15. Repository Integrity

Upstream pristine (`d757a31…`); overlay verifier PASS; repo validator PASS; `git diff --check` clean;
N2-7 registry hash preserved. N2-8 promoted to **PASS-COMMITTED** after both live gates (D1 clean,
D2 real M1-derived FANET partition) executed on real pods and passed (§12), with the ATT→MD1 partition
caveat documented. Implementation committed `0f3a27a`; runner fix `f22f8f2`; live closure this commit.

## 16. Generated Artifacts

`artifacts/honeydrone/state_transitions.jsonl` (evaluator-only), `artifacts/attacker/n2_8_live_result.json`
(when live runs), `artifacts/evaluation/…` — all under `artifacts/**`, gitignored.

## 17. Next Phase

**N2-9 — Defender Knowledge / RAG Foundation.** See
`docs/CLAUDE_HANDOFF_N2_9_DEFENDER_RAG_FOUNDATION.md`.
