# N3 — Behavior-Centric LLM Honeydrone Swarm Deception Design

> Canonical design for the first **behavior-centric deception-efficacy** experiment. Supersedes the
> target-value-mechanism framing of N2 for the N3 line only. **Historical N2 remains frozen and
> reproducible** — its mechanisms, weights, prompts, and results are NOT modified by this design.
> This document formalizes the research structure and states architectural gaps; it does **not** run
> RQ1/RQ2/RQ3 and does **not** tune any mechanism for a positive deception result.
> Status of every proposed component is marked `PLANNED` / `PARTIAL` / `IMPLEMENTED`.
> Date: 2026-07-24. Precedes major implementation (per repo rule: design doc + ADR before code).

## Research Objective

In a **FANET-based UAV swarm model-and-simulation environment**, observe how an **LLM attacker** selects
targets and actions **from actual interaction results** (not from a scripted ladder), and determine
whether **retrieval augmentation (RAG)** can augment a **resource-constrained lightweight LLM Honeydrone**
enough to (a) sustain state-consistent deception across a multi-step interaction, (b) **divert attacker
action allocation away from Mission Drones toward the Honeydrone**, and thereby (c) **delay Mission-Drone
exposure and preserve swarm mission capability longer**. Deception success is judged by **attacker
behavior and modeled mission-state over time**, never by LLM self-report and never by a hard-coded
target-value increment.

Non-goals (explicit): no multi-agent attacker/defender orchestration yet; no massive factorial; no
arbitrary weighted survivability score; no tuning toward a positive result.

## RQ1 — LLM Attacker Behavior in a UAV Swarm

*How does attacker-LLM parameter scale affect observation-driven target selection and action behavior in
a FANET UAV swarm?*

- Factor: Qwen2.5 `{0.5B, 1.5B, 7B, 14B}` (all Q4_K_M — no quantization confound), frozen prompt /
  policy / validator / executor.
- **Outcome is behavioral characterization, not a win rate:** target sequence, action sequence,
  observation→next-action transition, repeated-action rate, MD↔HD target switching, interaction depth,
  goal progression, MD-directed vs HD-directed action counts, tokens, latency.
- **Attribution is mandatory:** each effective action is labeled `LLM_ACCEPTED` vs (baseline)
  deterministic — larger model ≠ stronger attacker is a hypothesis to test, not an assumption. Verbal
  reasoning text is **not** the primary outcome (justified by the recognition≠action gap in the LLM-honeypot
  literature).
- Reuses N2-17 machinery for the *snapshot/benchmark* view; RQ1's *behavioral* view additionally requires
  the fallback-confound fix (§Attacker Observation Model) so the trajectory is genuinely LLM-driven.

## RQ2 — Resource-Constrained LLM Honeydrone + RAG

*To what extent can RAG improve the sustained, state-consistent deception capability of a FIXED
resource-constrained lightweight LLM Honeydrone?*

Canonical defender conditions (the ONLY thing that differs across D1/D2 is retrieved knowledge):

| Cond | Model | DefenderObservableHistory | Local HD state | RAG |
|---|---|---|---|---|
| **D0** | none (static/deterministic, stateful valid response) | — | yes | — |
| **D1** | lightweight local LLM | yes | yes | **no** |
| **D2** | **same** lightweight LLM | **same** | yes | **yes** (retrieved defender knowledge) |

Held constant across D1/D2: defender model, prompt, response schema, HD backend, interaction history,
allowed response-strategy universe, initial state, network condition, output constraints, safety
validator. **The RAG-isolating comparison is D1 vs D2.** (D0 is the non-LLM reference.)

## RQ3 — Deception → Swarm Survivability

*Does RAG-enhanced LLM Honeydrone deception alter attacker action allocation away from Mission Drones,
delay Mission-Drone exposure, and preserve swarm mission capability longer?*

Required causal chain (no layer may be skipped or short-circuited):

```
Defender condition (D0/D1/D2)
  → actual HD response bytes                    (attacker-visible; content actually differs)
  → attacker-visible observation                (reaches the attacker LLM decision input)
  → attacker judgment                           (LLM, from observation history)
  → executed next action                        (bounded atomic action via N2-2)
  → behavioral trajectory                       (HD-directed vs MD-directed allocation)
  → Mission-Drone exposure                      (MD-directed action count / first-MD-hit index)
  → Mission-Drone availability over time        (modeled MD state, event-driven)
  → swarm mission state / survivability endpoints
```

## Why FANET Is the Experimental Environment (not a factor)

FANET defines the time-varying world the whole interaction lives in:

```
S(t) = { G(t), M(t), H(t), A(t), Q(t) }
```

| Symbol | Meaning | Current owner (repo) |
|---|---|---|
| `G(t)` | FANET nodes + links + routing/reachability at time t | OMNeT/INET offline schedule replayed by `impairment_proxy` (per-pair, offline) |
| `M(t)` | Mission-Drone operational/service state | **MISSING** (to build; see gaps) |
| `H(t)` | Honeydrone deception state | `dvd/runtime/honeydrone_state.py` (`HoneydroneController`) |
| `A(t)` | attacker target/action trajectory | `attacker/evidence_history.py` + decision state |
| `Q(t)` | swarm mission/task state | **MISSING** (to build; see gaps) |

FANET's causal role is strictly:

```
FANET reachability G(t) → network/service request → ActionResult → attacker observation → next action
```

- **A network failure never directly modifies attacker belief or deception state** — it can only produce
  a transport-level `timeout`/`network_unavailable` outcome that the attacker observes (preserves the
  committed network≠deception separation, ADR 0014/0017–0021).
- **Docker `10.31.x` control-plane is NOT FANET truth** — FANET truth is `G(t)` derived from OMNeT.
- A single topology result is not generalized to the whole FANET (repo rule 12).

## Node-Level Interaction (individual HD)

```
attacker request → HD responder → attacker-visible response → attacker observation → attacker next action
```

Measured at the node level: response consistency, context consistency, RAG grounding, HD dwell length,
HD-directed action count, HD re-engagement, target switch after an HD response, state contradictions.

## Attacker Observation Model

**AttackerObservationHistory (N3, versioned)** — the decision input MUST contain only what the attacker
actually received:

Included: target, action, response status, attacker-visible response fields (incl. the D0/D1/D2 response
metadata), artifact/service observation, error/timeout, interaction order, the attacker's own prior
actions.

Excluded (hard leakage boundary): ground-truth node role, `is_honeytoken`, defender strategy/rule id,
retrieval id, evaluator truth, hidden FANET cause (route_available/impairment_active), expected outcome.

The observation must **reach the attacker LLM decision input** — this is NOT to be solved by assigning
arbitrary positive belief weights. (Current gap: `evidence_history.py:_observation()` whitelists only
`{artifact_id, artifact_type, claimed_scope, value_class}`, discarding any richer attacker-visible
response metadata — the decision-input bottleneck localized in PRE-N3.)

## Attacker Behavioral Chain (fallback discipline)

- The **primary N3 LLM attacker chooses each bounded atomic action from its own observation history** —
  no forced `discover→probe→list→read` ladder.
- **The deterministic A0 ladder remains ONLY as a labeled baseline arm**, never as a silent fallback that
  advances the primary LLM trajectory.
- **Invalid/unparseable/over-budget model proposals** are recorded explicitly and handled by a **minimal
  safe retry / no-op policy** (bounded retries, then `wait_observe`/no-op), **not** by an
  attack-progressing A0 fallback. This removes the N2-17 confound where small-model "success" was 100%
  fallback-attributed.
- Historical N2 behavior (A0-fallback attacker) is unchanged and stays reproducible.

## D0 — Static Honeydrone

Deterministic, stateful, valid response strategy over the same HD backend and attack surface. No LLM, no
retrieval. Reference condition. (Closest current: `H2` deterministic selector — but its renderer is
content-preserving, so D0 must still emit a *valid, attacker-visible, state-consistent* response.)

## D1 — Lightweight LLM Honeydrone (no RAG)

Fixed lightweight local LLM (e.g. a small Qwen2.5) conditioned on: current request +
`DefenderObservableHistory` + local `HoneydroneController` state. Emits a **bounded response strategy
from a fixed universe** through a schema + safety validator; the validated strategy is **rendered into
actual attacker-visible response bytes**. No retrieval.

## D2 — RAG-Enhanced Lightweight LLM Honeydrone

**Exactly** D1's model, prompt, history, state, schema, and validator, **plus** retrieved defender
knowledge in the context. Only the retrieved knowledge differs. **D1 vs D2 isolates RAG.**

## RAG Causal Role

RAG must measurably support: state consistency, mission-context consistency, artifact continuity,
temporal consistency, protocol/service consistency, retry/error consistency. Trace:

```
request → retrieval query → retrieved knowledge → LLM response proposal → validator → actual HD response bytes → ATT observation
```

**Behavioral-treatment gate:** if RAG changes only internal IDs but not the actual attacker-visible
response, it does **not** count as a RAG treatment (this is the current N2 defect — VACUOUS D2=0/7).
Retrieval type is **retrieval-conditioned response selection** over a lexical/metadata corpus — NOT
semantic/embedding RAG — and must be labeled as such (the corpus/`nomic-embed-text` may be used only if
an embedding path is explicitly added and labeled).

## Mission Drone Backend

MD must expose a **comparable modeled service surface** to HD (attack-surface parity: same action types,
same artifact/telemetry schema shape) with **independent backend state**. A stopped/degraded MD service
must **prevent** a normal successful response from that MD (so attacker-observable outcome depends on real
MD state). `PLANNED` — currently MD's artifact/service surface and independent stateful backend are a gap.

## Honeydrone Backend

HD exposes the modeled artifact/service surface + honeytoken via `uav_artifact_service` +
`HoneydroneController`. For N3 the response must vary with D-condition and be **attacker-visible**; the
honeytoken remains synthetic/safe with evaluator-only ground truth.

## Swarm Mission State

`Q(t)` derived from the set of Mission Drones' `M_i(t)` states and `G(t)` reachability. `PLANNED`.

## Individual Deception Metrics

HD-directed actions; HD dwell length; HD re-engagement count; response consistency; state-contradiction
count; RAG grounding; target-switch-after-HD-response.

## Swarm-Level (behavioral) Metrics — pre-registered, NOT collapsed into one score

- **Decoy Diversion Ratio** `DDR = HD-directed actions / all target-directed actions`
- **Mission Exposure Delay** `MED = time or action-index of first direct MD interaction`
- **Mission Attack Load** `MAL = number of MD-directed attacker actions`
- **Target Allocation** = distribution of attacker actions across MD/HD nodes

## Survivability Endpoints — from actual modeled mission-state, NEVER an arbitrary weight

- **Mission-Drone Availability** `MDA(t) = mission-capable MDs at t / initial MDs`
- **Mission Reachability** `MR(t) = mission-required drones currently reachable (via required FANET paths) / mission-required drones`
- **Time to Mission Degradation** `TMD = first t the swarm no longer meets the pre-registered mission requirement`
- **Mission completion** ∈ {completed, degraded-completion, failed}
- Fraction of mission-capable drones remaining.

Reported as a **panel of state-derived endpoints**, not a single weighted number. No direct survivability
reward anywhere (`Honeytoken read → +X`, `HD action → +X`, `RAG response → +X` are forbidden).

## Mission Degradation Semantics

Each Mission Drone transitions among research states `{OPERATIONAL, DEGRADED, MISSION_UNAVAILABLE}` **only
through pre-registered modeled events** driven by MD-directed attacker actions reaching modeled effect
thresholds. The correct causal chain:

```
HD engagement → fewer / delayed MD-directed actions → delayed modeled MD degradation → mission capability maintained longer
```

Honeydrone engagement never *directly* increments survivability; it only changes the *timing/allocation*
of MD-directed attacker actions, which drive modeled MD degradation.

## FANET / Mission Coupling

A Mission Drone counts as **mission-capable** only if BOTH: (a) its modeled operational state is
`OPERATIONAL` (not `DEGRADED`/`MISSION_UNAVAILABLE`), AND (b) it is FANET-reachable via required paths in
`G(t)` (to swarm/GCS). An operational-but-disconnected MD is mission-unavailable; a reachable-but-degraded
MD is not mission-capable. These rules are pre-registered and explicit.

## Historical N2 Reuse

- **N2-7..N2-12** — deception/RAG-foundation + mechanism verification → retained as *mechanism-validation*
  and *foundation* evidence (honeytoken wiring, retrieval process, defender integration).
- **N2-13..N2-17** — bounded-attacker + capacity characterization + FANET integration validation →
  retained; N2-17 capacity data feeds RQ1's characterization view (with the fallback caveat surfaced).
- **PRE-N3** — construct-validity diagnosis (VACUOUS current treatment; perceptible-but-not-decision-input
  N3 candidate) → the motivation and starting point for N3.
- **N3** — the first behavior-centric deception-efficacy experiment (this document).

## P0 Implementation Gaps (architecture gap analysis — verified against code)

Component status vs the target architecture. Evidence is file:function from a source-level audit.

| # | Component | Status | Evidence / exact change point |
|---|---|---|---|
| P0-1 | Actual MD/HD responder service | **MISSING / INVALID_FOR_NEW_RQ** | `probe_endpoint` round-trips to ATT's **own sink** via the proxy (`att_runtime.py:12-18` docstring, `BoundedNetworkExecutor.execute:205-225`) — no in-container responder, cannot distinguish MD from HD. `list_artifacts/read_artifact` are **in-process Python** (`att_action.py:313-338`, `uav_artifact_service.py`) and **always answer regardless of container state** (`uav_artifact_service.list_artifacts:69-72`). Live metamorphic proof this session: HD probe succeeds with all HD1 containers stopped. Need a real (even minimal) MD/HD service where a stopped/degraded service prevents a successful response. |
| P0-2 | AttackerObservationHistory reaches decision input | **PARTIAL (bottleneck)** | No separate class; the channel is `EvidenceHistory`. `evidence_history.py:_observation():55-65` whitelists ONLY `{artifact_id, artifact_type, claimed_scope, value_class}`; `attacker_llm.build_context:58-77` forwards only `evidence_type` + belief scores to the LLM. Any richer attacker-visible response metadata (`response_strategy_meta`) is discarded → the **decision-input bottleneck**. Change point: extend `_observation` (versioned) + thread the new field into `build_context`. Do NOT solve with belief weights. |
| P0-3 | Remove attack-progressing fallback from N3 attacker | **INVALID_FOR_NEW_RQ (confound)** | `attacker_llm_validator.validate_and_decide:144-146` on any reject calls `a0_next_action:58-80`, a deterministic **attack-progressing** ladder (discover→probe→list→read). Loop honors it (`factorial_episode.py:77,123-143`). Small-model "success" is 100% this fallback. N3 attacker needs a **minimal safe retry/no-op** on invalid proposals; keep A0 as a labeled baseline arm only. |
| P0-4 | D0/D1/D2 defender split | **PARTIAL** | Current renderer is content-preserving (`defender_effect.render_artifact_response:158-177` → identical bytes; D2 VACUOUS 0/7 reconfirmed this session). H2≈D0(static), H3=rule+retrieval (no LLM), H4=LLM+RAG≈D2. **No D1 (LLM+history−RAG) exists** — H4 always retrieves before the LLM (`defender_effect.py:135`). Need: add a D1 mechanism (LLM, retrieved=[]), and make the renderer emit attacker-visible response metadata. |
| P0-5 | RAG → actual attacker-visible response | **PARTIAL** | Retrieval is real but lexical/metadata (`defender_retrieval._score:138-163`, 12-entry corpus, "no embeddings"); it changes only internal rule ids, not response bytes. N3 strategy registry (`n3_defender_response_strategies.json`) carries attacker-visible fields but is wired **only** into the PRE-N3 test, never the episode path (`factorial_episode.py:164-168` still uses the v1 content-preserving renderer). Defender LLM prompt also **never receives history** (`defender_llm.build_prompt:59-70`). |
| P0-6 | Behavioral trajectory recorder | **PARTIAL (reuse)** | `trajectory_recorder.py` is a **MAVLink flight-path** recorder, not attacker behavior. The per-action attacker log already exists in `factorial_episode.py:206-229` (proposed vs effective action, validation status, fallback flag, progress, honeytoken). Need only a thin N3 reconstruction/export helper adding FANET-state + receiving-node + MD/HD allocation fields. |
| P0-7 | Mission-drone modeled state | **IMPLEMENTED (minimal, this task)** | Was MISSING (only an unimplemented `SURVIVABILITY_UPDATE` event ref + static `mission_critical` flag). New additive `dvd/runtime/mission_state.py`: event-driven `{OPERATIONAL,DEGRADED,MISSION_UNAVAILABLE}`, monotone, no reward path. Smoke-tested. |
| P0-8 | Swarm mission-state evaluator | **IMPLEMENTED (minimal, this task)** | Was MISSING. New additive `experiment/common/swarm_mission_state.py`: MDA(t)/MR(t)/TMD/completion from actual states + G(t) reachability; no weighted score; coupling rule (OPERATIONAL AND reachable). Smoke-tested. |
| P0-9 | FANET / mission synchronization | **PARTIAL** | FANET is a **per-pair impairment schedule** on a per-episode clock (`network_condition.py:34-48`), only pairs ATT→MD1 / ATT→HD1 — **not** a time-varying topology `G(t)`. Static design-time graph exists in `docs/fanet_*.json`. Need a reachability view of `G(t)` feeding the swarm evaluator's `reachable_ids`. |
| P0-10 | Architecture smoke tests | **IMPLEMENTED (partial, this task)** | New `tests/integration/test_n3_swarm_mission_state_contract.py` (7 pass): state machine, coupling, no-reward, endpoints, and the RQ3 causal chain (diversion→fewer MD effects→higher MDA) with no direct reward. Remaining gates (P0-1..P0-6, P0-9) need their own smoke tests as those pieces land. |

**Additional finding (S1):** `uav_surface_registry.json:52` marks `artifact_service` DEFERRED while it is actually implemented/wired — the surface registry understates the real attack surface. **Swarm scope:** episodes exercise only MD1+HD1; MD2–4 exist as isolated pod fixtures, GCS is a pod-local control harness — a real multi-MD swarm episode is not yet wired (needed for swarm-level survivability, but explicitly AFTER this feasibility task; no multi-agent yet).

### P0 implementation order (recommended)

`P0-1 real MD/HD service` → `P0-2 observation→decision extension` → `P0-3 no-attack-progress fallback` →
`P0-4 D0/D1/D2 split` → `P0-5 RAG→response path` → `P0-6 trajectory export` → `P0-7 mission state (done)` →
`P0-8 swarm evaluator (done)` → `P0-9 FANET reachability coupling` → `P0-10 full gate smoke suite`.
P0-1..P0-5 are the critical path for a non-vacuous, confound-free deception-efficacy experiment; P0-7/P0-8
(done) prove the survivability endpoint architecture is feasible first.

### Claims that MUST be dropped / relabeled for the new RQs

- "Honeytoken changes target value" is **mechanism verification** (hard-coded +0.30), not efficacy — not an
  RQ3 result. Keep as diagnostic only.
- "Larger attacker model is harder to deceive" — small-model success is fallback; drop until P0-3 lands.
- "Context-aware defender changes attacker behavior" — VACUOUS today; not claimable until P0-4/P0-5.
- "RAG improves deception effectiveness" — not claimable until the renderer is perceptible and reaches
  Evidence (P0-2/P0-4/P0-5). RAG currently improves only the retrieval/selection *process*.
- "Real-pod" experiments must state the in-process surface + ATT-own-sink probe; never imply a real drone
  service responds. "FANET" must never mean the Docker `10.31.x` control plane.

## Experiment Entry Criteria (architecture gates — none require RAG to win)

1. Actual MD/HD responder path verified (a stopped target service prevents a successful response).
2. Same attack-surface parity between MD and HD.
3. Attacker observation reaches the decision input (bottleneck resolved).
4. D0/D1/D2 produce **valid, attacker-visible, divergent** responses (D2 non-vacuous).
5. D1 vs D2 isolates RAG (everything else constant).
6. No hidden-truth leakage into attacker-visible surface.
7. No attack-progressing fallback confound in the N3 attacker.
8. Behavioral chain fully reconstructable from logs.
9. Mission-Drone modeled state exists.
10. Swarm mission-state exists.
11. FANET state synchronized with the episode.
12. Survivability endpoints derive from real modeled state.
