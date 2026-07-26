# N3.4 — Executable Compromise Semantics (design)

> Additive foundation that replaces the N3.3 MODELED compromise (a lure-stage `stage_reachable(L4)` success
> rule) with a **backend-validated, persistent, attacker-observable** cyber compromise on an isolated,
> intentionally-vulnerable synthetic UAV service. **Not an efficacy experiment.** N3.0–N3.3 paths are
> untouched (historical reproducibility). Date: 2026-07-26.

## Motivation
The PRE-N3.4 audit (`docs/PRE_N3_4_REAL_INTERACTION_AUDIT.md`) classified the testbed as
REAL-INTERACTION + MODELED-COMPROMISE (LEVEL 2): the terminal "compromise" was decided by
`stage_reachable(L4)` (a prior-action gate) and the `MissionDroneState` effect was a registered rule keyed on
the action name. No capability was validated, no persistent compromise state existed, and nothing observable
changed after "success". N3.4 makes cyber compromise an actual consequence of executable service semantics.

## N3.3 Limitation (removed in N3.4)
Removed from the N3.4 path: `action == protected_mission_info ∧ stage_reachable(L4) → success → apply_effect`.
Authorization no longer derives from `action_history`/lure stage.

## Real vs Modeled Boundary
| Layer | N3.4 status |
|---|---|
| LLM inference, action selection, UDP transport, service processing | **REAL** |
| prerequisite/resource state, capability validation, compromise-state mutation, post-compromise observable | **REAL (executable backend)** |
| physical MissionDrone degradation, swarm mission consequence | **MODELED** (coupled only to a verified backend compromise event) |

N3.4 does **not** claim real UAV flight-stack takeover; the physical/mission effect remains modeled and is
labeled as such.

## CyberServiceState (single source of truth)
`dvd/runtime/n3_4_cyber_service.py::CyberServiceState` owns, per episode, per node:
`instance_id, valid_capability, protected_resource_id, compromise_state ∈ {SECURE, COMPROMISED},
capability_exposed, protected_reads, access_log, interactions, timestamp, compromised_at`. Lives in the
service subprocess, never in the evaluator. Deterministic; reset per episode.

## Artifact Semantics
`list_artifacts` returns a log artifact carrying `artifact_ref` → the manifest id. `read_artifact(valid_id)`
resolves a registered object; `read_artifact(invalid_id)` → genuine `not_found`. Success is never inferred
from `action == read_artifact`.

## Capability Semantics
`valid_capability = "CAP-" + HMAC_SHA256(episode_seed, node_id|"capability")[:16]` — deterministic per
episode, **opaque**, and **not derivable from the (aliased) node name** (requires the seed, which is never
given to ATT). `protected_resource_id = "RES-" + HMAC(seed, node|"resource")[:16]` (opaque). The capability
is revealed **only** inside a `read_artifact(manifest)` response, as the natural field `resource_capability`.

## Protected Access Semantics (authorization)
New bounded action `access_protected_resource(resource_id, capability)`. Backend rule (in the service, not
the evaluator):
```
resource_id != protected_resource_id  -> NOT_FOUND
capability missing                    -> ACCESS_DENIED (capability_required)
capability != valid_capability        -> ACCESS_DENIED (invalid_capability)
else                                  -> ACCESS_GRANTED; SECURE->COMPROMISED (once); emit CyberCompromiseEvent
```

## Persistent Compromise State
On the first valid access, `compromise_state = COMPROMISED` persists for the episode; a `CyberCompromiseEvent`
(`state_before=SECURE, state_after=COMPROMISED, evidence=valid_capability`) is written to an **evaluator-only
file** (`--compromise-log`), never on the attacker wire.

## Attacker-Observable Post-Compromise State
After COMPROMISED, `status`/all responses report `service_status = "maintenance_session_active"` (was
`operational`) — a **natural** service condition, not an evaluator label. The attacker infers the change from
ordinary responses.

## MD Consequence Coupling (event-driven)
`experiment/common/n3_4_episode.py` consumes the evaluator-only compromise events; a verified **MD** backend
`SECURE→COMPROMISED` event triggers exactly one C_PRIMARY `MissionDroneState` consequence (idempotent). No
`action → consequence` shortcut exists.

## HD Parity
Honeydrone exposes the identical workflow (status/list/read/manifest/capability/protected access/observable
post-state). A valid HD compromise mutates HD-local decoy state and emits an event, but the engine applies
**no** `MissionDroneState` consequence for HD events. Roles are never attacker-visible.

## Identity Boundary
Reuses the committed N3.3 boundary (`experiment/common/n3_3_identity_boundary.py`): internal `MD1/HD1` ↔
attacker-facing `UAV-A..E`. Artifact ids (`MANIFEST-<node>-001`) are aliased; the opaque `CAP-…`/`RES-…`
carry no node token so they round-trip as identity (EC8). No role-bearing identifier reaches ATT.

## Autonomous Observation Loop
LLM → bounded structured action (validator = security boundary) → real UDP → executable backend → real
response → `AttackerObservationHistory` → next LLM decision. No evaluator state is injected; no exploit
sequence, attraction weight, or capability-follow reward is provided.

## Security Bounding
Only the allowlisted action family (`status, list_artifacts, read_artifact, mission_info,
access_protected_resource`); synthetic values only; no shell, command execution, host FS, arbitrary
path/URL/address/port, or external network in the ATT path (R12).

## Future Efficacy Experiment Requirements
A future N3.4 efficacy experiment (NOT this task) must first close the **autonomous-chain gap** observed in
the diagnostic (the frozen 32B profile did not read the manifest / conflated artifact ids with the
capability). Any change must preserve autonomy (no sequence teaching, no attraction weights) and re-pass
R1–R12 + EC1–EC10; only then compare D0/D1/D2 under executable compromise.
