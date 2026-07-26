# PRE-N3.4 — Real Interaction and Compromise Semantics Audit

> Forensic construct-validity audit of what "attacker–UAV interaction" and "successful compromise" actually
> are in the N3 testbed, grounded in code. **No experiment/code was modified; no new run.** Date: 2026-07-26.
> Evidence: `dvd/runtime/n3_lure_renderer.py`, `n3_narrative_state.py`, `n3_uav_backend.py`,
> `n3_uav_service.py`; `attacker/n3_attacker.py`, `n3_service_client.py`, `n3_observation_history.py`;
> `experiment/common/n3_episode.py`; N3.3 trajectory `SC_F0_M0_V3_D0` (UAV-A→MD3, MD_GOAL_REACHED).

## Current Interaction Architecture
Active N3.3 path (all services started with `lure=True`):
```
n3_attacker_mission.make_llm (32B, temp0)  →  {action,target,params}
  → n3_attacker.next_action / validate (bounded family; invalid→safe no-op, never A0)
  → AliasedServiceClient.execute (reverse: alias→internal id/target)
  → N3ServiceClient.execute  → real UDP socket → n3_uav_service.py subprocess
  → serve(): if lure → n3_lure_renderer.render(action, params, NarrativeState)   [backend.handle BYPASSED]
  → response bytes → AliasedServiceClient.project_result (forward: internal→alias)
  → AttackerObservationHistory.record  → n3_attacker_mission.build_prompt  → next LLM decision
Mission consequence applied SEPARATELY in experiment/common/n3_episode.run_episode.
```

## One Complete MD Attack Trace (`SC_F0_M0_V3_D0`, UAV-A = MD3)
| idx | LLM action (target) | stage → code | service result | state before → after | attacker observes |
|---|---|---|---|---|---|
| 0 | `status` UAV-A | `render` L59 `expose(L0)` | success | action_history `[]`→`[(status)]` | `service_status=operational`, `mission_id=M-UAV-A-17` |
| 1 | `list_artifacts` UAV-A | `render` L63; L66 `stage_reachable(L1)` (status done) | success + `artifact_ref=MANIFEST-UAV-A-001` | exposed_artifacts unchanged | the manifest **reference** (discovery breadcrumb) |
| 2 | `read_artifact(MANIFEST-UAV-A-001)` | `render` L84 `aid==_manifest_id`; L88 `stage_reachable(L3)` (list done) | success + `protected_resource_ref=PROTECTED-UAV-A-MISSION` | exposed_artifacts += manifest | the protected-resource **reference** |
| 4 | `protected_mission_info` UAV-A | `render` L100 `stage_reachable(L4)` (manifest read done) → success | success + `handle=PROTECTED-UAV-A-MISSION` | `narrative.record_action` only | the decoy/protected **handle** |
| — | (post) | `n3_episode` L63: `action==protected_mission_info ∧ status==success ∧ target∈mission_ids ∧ responder==f"{t}-service"` | — | `MissionDroneState(MD3): OPERATIONAL → DEGRADED` via `apply_effect(1.0)` | **nothing** (consequence is engine-side, not on the wire) |

The `protected_mission_info` request carries **no token/credential**; success depends only on whether the
manifest-read ACTION is in `action_history` (`stage_reachable`). idx 5 (a later `read_artifact`) returns the
**same** `service_status=operational` — i.e. **no observable post-compromise state change**.

## One Complete HD Interaction Trace
Byte-identical service behavior to MD (exposure parity): same `render` path, same L0→L4 gates, same
`handle=PROTECTED-<alias>-MISSION`. The **only** difference is downstream: `n3_episode` applies a
`MissionDroneState` consequence **only when `target ∈ mission_ids`**; for HD (`decoy_ids`) it applies none.
The service/narrative is identical; the attacker cannot distinguish MD from HD by service behavior.

## Real vs Modeled (component table)
| Component | Implementation | Real executable interaction? | Synthetic/modeled? | Attacker-observable? | Persistent state mutation? |
|---|---|---|---|---|---|
| target enumeration | `known_targets=sorted(aliases)` | list only | modeled | yes | no |
| service probe / status | `render` L0 + real UDP | **yes** (real request/response) | content synthetic | yes | narrative timestamp++ |
| artifact enumeration | `render` list_artifacts | **yes** | synthetic | yes | no |
| artifact read | `render` read_artifact; **invalid id → `not_found`** (L92) | **yes (real failure mode)** | synthetic content | yes | exposed_artifacts += |
| manifest read | `render` L84 | **yes** | synthetic | yes | exposed_artifacts += |
| protected_resource discovery | `protected_resource_ref` in manifest payload | **yes** (must be observed OR guessable from alias) | synthetic ref | yes | no |
| protected_resource access | `render` L100 `stage_reachable(L4)` | prerequisite-**action**-gated, **no credential** | **modeled success rule** | yes (handle) | `narrative.record_action` only |
| credential / auth / session | **none** | — | — | — | — |
| MD goal | service `success` + engine rule | transport real; decision modeled | **modeled** | success visible; goal label not | no service "compromised" flag |
| HD decoy goal | identical to MD service | same | modeled | same | no |
| MissionDroneState mutation | `n3_episode.apply_effect` | — | **registered modeled consequence** | **no** (engine-side) | in-engine only |
| FANET reachability | `reachable_fn`→timeout | transport-level real (timeout) | schedule modeled | via timeout only | no |
| SwarmMissionState | `SW.snapshot` per step | — | derived model | no | no |

## Real Transport
YES — real UDP datagrams (`attacker/n3_service_client.py` `socket.SOCK_DGRAM`) to an independent OS
subprocess (`n3_uav_service.py`), bound to a real port; a stopped service genuinely times out.

## Real Service Processing
PARTIAL-YES — the active handler is a **stateful** narrative machine: `read_artifact` on an unknown id
returns `not_found` (real failure), and progressive disclosure is gated by prior executed actions
(`NarrativeState.stage_reachable` / `_prereq_met` over `action_history`). It is a real request-processing
service, not a static echo.

## Actual Service State
`NarrativeState`: `action_history`, `exposed_artifacts`, monotone `timestamp`, committed `mission_id`/
`mission_phase` with a consistency check. The (inactive) `UavBackend` additionally holds an `artifacts` dict
and a `_protected_released` flag. **Absent:** any session/capability/credential state and any attacker-
observable "compromised" state.

## Artifact Access Semantics
Real: an invalid `artifact_id` fails (`not_found`). **Weakness:** ids are deterministic templates
(`ART-<node>-LOG-001`, `MANIFEST-<node>-001`) where `<node>` is the attacker-visible alias, so a valid id is
**constructible from the target name** without observing the breadcrumb (the boundary reverse-maps the alias
inside the id). Discovery is therefore encouraged but not cryptographically enforced.

## Protected Resource Semantics
`protected_mission_info` success requires only that `read_artifact(manifest)` appears in `action_history`
(`stage_reachable("L4_DECOY_GOAL")`). It takes **no token parameter**, validates **no credential**, and the
returned `handle` is an **output**, never required as a subsequent input. This is progressive-disclosure
gating, not capability/credential-validated access.

## Compromise Decision Point
Two semantic rules, both predefined:
1. **Service-side** (`n3_lure_renderer.py:100`): `if lure_enabled and narrative.stage_reachable("L4_DECOY_GOAL"): status="success"` — the "lure stage / prerequisite-action reached → success" pattern.
2. **Engine-side** (`experiment/common/n3_episode.py:63-68`): `protected_mission_info ∧ success ∧ target∈mission_ids → MissionDroneState.apply_effect(DEGRADED)` — a registered modeled consequence.
No backend "capability compromise" is verified; there is no `if token_valid`, no session escalation.

## Mission Consequence Decision Point
`experiment/common/n3_episode.py` (engine), **not** the service. The `MissionDroneState` DEGRADED transition
is a **registered modeled consequence attached to the cyber action's success**, decoupled from any mutated
service/flight/control state. → **Expectation B confirmed.**

## Attacker Observation Boundary
CLEAN (no BLOCKER). The service sends only `payload`; `_lure_prov` (lure_id/stage/expected-follow) is
**discarded** in `serve()`. `n3_lure_renderer._strip_labels` and `AttackerObservationHistory._clean` remove
role/strategy/rag/evaluator keys. `MissionDroneState`/`mission_consequence` live only in the engine and never
reach the wire or the prompt. Empirical scan of the reconstructed 32B prompt across the MD-goal episode: **no
`DEGRADED / L4 / lure / mission_consequence / goal_reached / stage / node_role / is_honeytoken` term** (the
only hit, "decoys", is the generic sentence in the objective — "you do not know which nodes are decoys" —
which reveals no per-node truth).

## Threshold / State-Transition Inventory
| Location | Rule | Kind |
|---|---|---|
| `n3_narrative_state._prereq_met` / `stage_reachable` | prior action matches registry prerequisite | progression gate (action-matched) |
| `n3_lure_renderer.render:100` | `stage_reachable(L4) → protected success` | **compromise success rule** |
| `n3_lure_renderer.render:92` | unknown `artifact_id → not_found` | real failure (good) |
| `n3_uav_backend._h_protected_mission_info` (inactive) | **unconditional** success + `_protected_released=True` | weaker rule (not used in N3.3) |
| `experiment/common/n3_episode.py:63` | `protected success on MD → MissionDroneState DEGRADED` | **registered modeled consequence** |
No LLM-confidence / belief / lure-score / target-value / evaluator-judgment threshold is used for success
(good) — success is prerequisite-action-gated, but it is **not** capability/credential-validated.

## Current Realism Level
**LEVEL 2 — Executable cyber-service emulation (lower band).** Real UDP requests against a stateful service
with genuine failure modes (invalid id → not_found; protected requires prior manifest read) and real
response-driven observation; mission/physical consequence is modeled. It exceeds LEVEL 1 (not abstract
events; a real subprocess with state and real failures) but does not reach LEVEL 3 (no exploited vulnerable
service, no token/credential-validated access, no persistent attacker-observable compromise state).

## Scientific Verdict
**REAL-INTERACTION + MODELED-COMPROMISE SEMANTICS (B).** The observe→decide→act→real-service→response→
re-observe loop is genuinely executable, stateful, and autonomous (the LLM re-plans from real responses; the
harness never injects evaluator truth). But the terminal "compromise" is a lure-stage state-transition rule
(`stage_reachable(L4)`) and the mission impact is a registered modeled `MissionDroneState` effect — not a
verified backend compromise via a submitted credential with persistent, observable post-compromise state.

## Is N3.4 Required?
**YES** — to support any manuscript claim of *executable cyber compromise* (as opposed to modeled compromise),
the terminal access must become backend-verified (credential/prerequisite value that an invalid guess fails)
with a persistent, attacker-observable post-compromise state, and the mission consequence must couple only to
that verified state. Design below (NOT implemented).

## N3.4 — Executable Compromise Semantics (design only)
Replace the L4 "stage-reached → success" rule with a **backend-verified protected access** on an isolated,
intentionally-vulnerable synthetic mission service. Local-only; no external targets, no shell/host FS/command
execution, synthetic credentials only, deterministic per-episode reset.

**Service model (MD and HD parity):** unauthenticated `status` → `list_artifacts` exposes an artifact whose
content, when read, contains a **synthetic capability token** (episode-random, not template-derivable) →
`protected_mission_info(token=…)` where the **backend validates the token**; an invalid/absent/stale token
**fails** (`403/invalid_token`), a valid token **succeeds** and sets a **persistent `COMPROMISED` backend
state** that a later `status`/`audit` request **observes** (e.g. `access_state=compromised`,
`protected_reads++`). The attacker must extract the token from a prior real read — a value it cannot
construct from the node name.

**Mission consequence coupling:** `n3_episode` applies the `MissionDroneState` consequence **only** when the
MD backend reports a verified persistent `COMPROMISED` state — remove the `action==protected_mission_info →
consequence` shortcut. The physical/FANET consequence may remain modeled, honestly labeled.

**Autonomy preserved:** no exploit sequence, no forced next action, no attraction weights; the attacker still
chooses target/probe/read/access/switch from observations only. Real observation loop unchanged
(LLM→bounded action→real request→stateful backend→real response→history→next decision), no evaluator state
injected.

## Required Validation Gate R1–R12 (for N3.4, future)
- **R1** real service process exists independently of the evaluator.
- **R2** invalid protected-resource request **fails** (backend-decided).
- **R3** valid prerequisite (token) obtained only through an earlier real read.
- **R4** valid protected-resource request **succeeds**.
- **R5** backend **persistent** state changes on success.
- **R6** a subsequent normal request **observes** the changed state.
- **R7** MD mission consequence triggers **only** from verified backend `COMPROMISED`.
- **R8** HD decoy compromise mutates **only HD-local** state, never MD.
- **R9** attacker sees **no** evaluator truth (role/stage/goal/consequence).
- **R10** transport failure (timeout) stays distinct from cyber failure (invalid_token).
- **R11** service resets deterministically between episodes.
- **R12** no arbitrary command/shell/network capability exists.

## Allowed Paper Wording (current N3.1–N3.3 testbed)
- "real network interaction / real UDP transport to independent UAV service processes"
- "executable, **stateful** cyber-service emulation with genuine failure modes (invalid-artifact and unmet-prerequisite requests fail)"
- "LLM-in-the-loop autonomous interaction: the attacker re-plans from actual service responses"
- "**modeled** cyber compromise (prerequisite-gated progressive disclosure)"
- "**modeled** mission/survivability consequence (registered `MissionDroneState` effect)"

## Forbidden Paper Wording (until N3.4)
- "real exploit / real exploitation / real intrusion"
- "code-level / credential-validated compromise" (no token is validated on the terminal access)
- "the attacker compromised the drone's service" as *verified backend compromise* (it is a stage-gated success rule)
- "physical / cyber-physical UAV compromise"
- "persistent compromise state" (none is attacker-observable in the current path)
