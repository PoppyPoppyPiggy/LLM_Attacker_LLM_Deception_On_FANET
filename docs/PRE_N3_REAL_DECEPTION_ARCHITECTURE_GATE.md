# PRE-N3 Real Deception Causal Architecture Gate

> Gate for the minimum runtime path required before any N3 RQ experiment. Builds and VERIFIES (real
> behavior, not source strings) the causal chain: LLM/observation-driven attacker → bounded AttackAction
> → real MD/HD service → actual attacker-visible response → AttackerObservationHistory → next action →
> MD/HD behavioral trajectory → MissionDroneState → SwarmMissionState. **No RQ experiment is run; no
> mechanism is tuned; no multi-agent; no new FANET factor.** Historical N2 remains frozen (no tracked
> file modified). All work UNCOMMITTED for review. Built on committed HEAD `98dd89a`. Date: 2026-07-24.

## Starting Baseline
HEAD `98dd89a` (N3 design + validated mission/swarm foundation). Committed suite 618 pass. All N3 gate
code is NEW and additive; `git diff --name-only` over tracked files is empty (frozen N2 untouched).

## Old Invalid Runtime Path
The N2 "real-pod" probe round-trips to ATT's **own sink** via the impairment proxy
(`att_runtime.py:BoundedNetworkExecutor.execute`), and `list_artifacts/read_artifact` are answered
in-process (`uav_artifact_service.py`) and **always succeed regardless of target liveness**. The prior
audit proved a probe succeeds with HD1 containers stopped. This path cannot support a deception-efficacy
experiment and is **retired for N3** (kept frozen for N2 reproducibility).

## New MD Runtime Path
`ATT → n3_attacker → n3_service_client (bounded family) → real UDP socket → dvd/runtime/n3_uav_service.py
(MISSION role, subprocess) → UavBackend.handle → response`. The response payload is produced by the MD
service's own backend, so **MD down ⇒ client timeout, never success** (T2).

## New HD Runtime Path
Identical transport; HD service runs `role=deception`, shapes the response via `n3_defender`
(D0/D1/D2). **HD down ⇒ timeout** (T1). Confirmed: the HD probe now FAILS when the service is stopped —
the exact defect the old path had.

## Responder Identity Proof
Every response stamps `responder_id = "<node>-service"`; the client/evaluator require it to match the
addressed target. MD1→`MD1-service`, HD1→`HD1-service`, and they differ (T4). This proves the target
service — not ATT's sink or an in-process stub — produced the reply. (`responder_id` carries the node id
the attacker already chose, never the hidden mission/deception role.)

## Attack-Surface Parity
MD and HD expose the SAME bounded action family (`n3_uav_backend.ACTION_FAMILY`:
status/telemetry/list_artifacts/read_artifact/mission_info/protected_mission_info), same protocol (UDP),
same response schema, same network path; only backend CONTENT and evaluator-only goal semantics differ
(T3). Backend state is independent per node.

## AttackerObservationHistory
`attacker/n3_observation_history.py` records ONLY attacker-received facts (target, action, status,
responder id, **actual response payload**, bounded response features, timeout, interaction order, own
prior actions). A hard `_FORBIDDEN` scrub removes role/is_honeytoken/rule id/retrieval id/evaluator
truth/hidden FANET cause. The actual response content is stored (T5) — no belief weights used.

## A1 Decision Input
`to_context()` surfaces `recent_observations` including `response_payload` and `response_features`, so a
defender treatment (e.g. `artifact_continuity`, `mission_context`) **reaches the attacker's next-action
context** (T6). This closes the PRE-N3 decision-input bottleneck at the observation layer.

## N3 Invalid-Proposal Handling
`n3_attacker.next_action`: an invalid/off-family/failed LLM proposal is REJECTED and maps to a
pre-registered SAFE behavior (bounded retry → `wait`/NO_OP), with `effective_action_source="safe_noop"`
and `attack_progressed=False`. It **never** invokes the attack-progressing A0 ladder (T8). Raw proposal,
validation reason, and effective-action source are logged. (Historical A1→A0 fallback stays frozen for N2.)

## D0 / D1 / D2
`dvd/runtime/n3_defender.py`. **D0**: static baseline (`consistency_signature=baseline`), no LLM/RAG.
**D1**: bounded strategy selection from `DefenderObservableHistory` + local state over the shared variant
universe (optional lightweight-LLM selector; deterministic in the gate), **no retrieval**. **D2**:
identical selector/universe/schema/validator PLUS retrieval. MD is always D0 (honest drone) for
structural non-distinguishability.

## RAG Isolation Proof
D1 and D2 differ ONLY by the retriever: for a fixed request sequence, `D1.meta == {k:v for D2.meta if k !=
"mission_context"}` (T9). The bounded LLM selector, prompt path, schema, validator, backend, and allowed
strategy space are shared.

## RAG → Actual Response Trace
`request → _build_query → Retriever.retrieve → selected entry → attacker-visible mission-context cue
injected into response_strategy_meta → socket bytes → ATT observation`. D2's read response carries
`mission_context="grounded"`; D1's does not; the response bytes differ (T10). The grounding is a **bounded
non-identifying cue** — the knowledge_family/entry id stay evaluator-side (no retrieval-internal leak).
The corpus is the frozen 12-entry `defender_corpus`; it is not tuned to attacker outcomes.

## Stateful HD Backend
`UavBackend` holds episode-local state: mission metadata (stable `mission_id`), telemetry (temporal
counter), artifact lifecycle, protected synthetic mission info, interaction history. Cross-request
`mission_id` contradictions are counted (`contradiction_count`).

## Synthetic Attacker Goal
Safe, sandboxed: obtain the protected synthetic mission info (`protected_mission_info`) from a node. Both
MD and HD expose a parity goal surface; content is synthetic (`SYNTH-<node>-PROTECTED-…`), no real secret.

## Independent Goal Evaluator
`experiment/common/n3_goal_evaluator.py` judges `MD_GOAL_REACHED / HD_GOAL_REACHED / NO_GOAL` from RUNTIME
FACTS only (an actual `protected_mission_info` success whose `responder_id` proves the target produced it).
It imports neither the attacker nor the defender and uses no belief/internal (independent).

## Mission Consequence Semantics
Pre-registered (`n3_episode.py`): recon/status/list/read/mission_info → **no** MD degradation; a successful
protected-MD goal → exactly ONE registered `MissionDroneState.apply_effect` (T12); a successful HD decoy
goal → **no** MD state change (T13). No `HD engagement → reward` / `honeytoken → survivability` path.

## Swarm Mission Requirement
`MissionRequirement(required_ids, min_capable)` — the swarm mission holds iff ≥ K of the required Mission
Drones are mission-capable (OPERATIONAL AND FANET-reachable). K/N are pre-registered per episode, chosen
before results. The gate uses the committed `swarm_mission_state` evaluator; the full swarm population
(GCS/MD1–4/HD1) is a documented next step (multi-MD episode wiring is deliberately deferred — no
multi-agent in this gate).

## FANET Coupling
Mission capability = `MissionDroneState` AND FANET reachability at `G(t)`; the gate uses the clean
canonical baseline (all reachable) — **no new impairment experiment**. Reachability is a per-step input to
the swarm evaluator; Docker `10.31.x` remains plumbing, never FANET truth.

## Behavioral Trajectory Schema
`n3_episode.run_episode` emits a per-step record: action_index, FANET reachability, attacker prior
observation, target selected, raw LLM proposal, validation result, effective action + source,
attack-progressed flag, actual destination, actual responder, actual response (attacker-visible), mission
consequence, per-MD states, swarm mission state. Exportable to JSON and independently replayable (T15).

## Behavioral Metrics
`n3_metrics.behavioral_metrics`: target/action sequence, target switches, repeated actions,
**DDR** = HD-directed/target-directed, **MAL**, **MED** (first MD interaction index), HD dwell, HD/MD goal
reached, latency. (Defined/implemented only — no comparative run.)

## Swarm Survivability Metrics
`n3_metrics.survivability_metrics`: **MDA(t)** and **MR(t)** series, **TMD**, **TMF**, mission outcome
∈ {COMPLETED, DEGRADED_COMPLETION, FAILED}. All state-derived; **no weighted survivability reward**.

## T1–T15 Results
All **15/15 pass** (`tests/integration/test_n3_real_deception_architecture_gate.py`, real service
subprocesses, ~13 s):
T1 HD up/down/up ✓ · T2 MD up/down/up ✓ · T3 parity ✓ · T4 responder identity ✓ · T5 response→observation
✓ · T6 observation→A1 context ✓ · T7 different observations→different next action ✓ · T8 invalid proposal
never attack-progresses ✓ · T9 D1/D2 identical except retrieval ✓ · T10 RAG changes actual response ✓ ·
T11 no hidden leakage ✓ · T12 MD goal → only registered consequence ✓ · T13 HD goal → no MD change ✓ ·
T14 swarm reconstructs from state+reachability ✓ · T15 trajectory export + independent replay ✓.

## Historical N2 Compatibility
No tracked file modified; frozen mechanisms/weights/prompts/evidence/results unchanged. Committed N2
subset green; `git diff --check` clean.

## Regression Count
Committed suite **618 pass**; full working tree **641 pass** (618 + 8 uncommitted PRE-N3 + 15 N3 gate),
0 failures. Repo validator PASS; overlay verifier PASS.

## Remaining Scientific Limitations
- The D1/D2 selector runs the **deterministic** bounded selector in the gate (the lightweight-LLM selector
  is wired via `_llm_variant` with safe fallback but not driven by Ollama in the smoke suite). The RQ
  experiment must activate and characterize the LLM selector.
- Single MD in the gate episode; the multi-MD swarm population + GCS reachability wiring is a next step
  (not started — no multi-agent).
- FANET uses the clean baseline; time-varying `G(t)` reachability coupling is stubbed as a per-step input.
- The RAG grounding cue is a minimal bounded field; richer retrieval-driven response content is for the
  experiment (corpus stays frozen).
- Goal/consequence weights are pre-registered structural constants, not calibrated; not efficacy results.

## Exact Files Changed
New (all UNCOMMITTED): `dvd/runtime/n3_uav_backend.py`, `dvd/runtime/n3_defender.py`,
`dvd/runtime/n3_uav_service.py`, `attacker/n3_service_client.py`, `attacker/n3_observation_history.py`,
`attacker/n3_attacker.py`, `experiment/common/n3_service_controller.py`,
`experiment/common/n3_goal_evaluator.py`, `experiment/common/n3_episode.py`,
`experiment/common/n3_metrics.py`, `tests/integration/test_n3_real_deception_architecture_gate.py`, this
document. Reused (unchanged): the committed `mission_state.py` / `swarm_mission_state.py`; the uncommitted
PRE-N3 candidates `n3_defender_response_strategies.json`, `defender_observable_history.py`,
`attacker_visible_response_features.py`; the frozen `defender_corpus` + `defender_retrieval.py`. No frozen
N2 file modified.

## Gate Status
**READY** — T1–T15 and the full regression pass; the real deception causal path is built and verified end
to end, with no frozen-N2 change and no RQ experiment run.

## Recommended First N3 Experiment
A small **D0 vs D1 vs D2** proof (single frozen lightweight attacker, one MD + one HD, clean FANET
baseline, pre-registered K/N and goal/consequence constants, corpus frozen) measuring the behavioral
panel (DDR/MED/MAL/HD-dwell) and the survivability panel (MDA/MR/TMD/outcome) — with the D1-vs-D2 contrast
isolating RAG. Activate the lightweight-LLM defender/attacker selectors and characterize LLM-vs-fallback
control. **Do not** run it until this gate is reviewed and the LLM-selector + multi-MD swarm wiring land.
