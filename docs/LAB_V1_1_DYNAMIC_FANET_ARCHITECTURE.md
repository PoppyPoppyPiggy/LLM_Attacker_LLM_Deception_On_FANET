# LAB-V1.1 — DYNAMIC FANET PROFILES + CANDIDATE REGISTRY: ARCHITECTURE & ARCHAEOLOGY

Increment H. Defines the dynamic FANET profiles (N0–N3), the mission-phase construct, and the 24-candidate
registry plan, grounded in prior validated work. Base: `feat/a3-multi-uav` @ `531dfb5`. No efficacy episodes.

## 0. Status clarification (no history rewrite)

The previous phase's verdict `LAB-V1-INTEGRATED-FANET-HONEYDRONE-READY` is clarified (not rewritten) to:

> **LAB-V1-CORE-INTEGRATED-SUBSTRATE-READY** — the end-to-end executable core (OMNeT→trace→adapter→DVD→real
> LLMs→lure→modeled MD/swarm→correlated evidence) was validated live. **Full experimental-environment readiness
> is deferred to LAB-V1.1**, which completes the dynamic FANET profiles and the 24-candidate scenario registry
> (LAB-67..69). The N0-only executability and the missing registry were stated as gaps in that same report.

Old commits are unchanged; this document is the clarification.

## 1. Mission-phase construct (§22) — VALID (not label-only)

`mission_phase ∈ {ingress, survey_active, station_keeping}` is a genuine differentiated pre-treatment
**mission-context** variable, evidenced in committed code:

| What differs by phase | Where | Values |
|---|---|---|
| `waypoint_progress` (grounded pocket-litter, attacker-visible, in the defender AllowedFactSet) | `dvd/runtime/r1b_honeydrone_defender.py:56` `_WAYPOINT_BY_PHASE` | ingress `1/6`, survey_active `3/6`, station_keeping `5/6` |
| RAG `interaction_phase` matching | `dvd/runtime/defender_retrieval.py:128` | phase-conditioned retrieval eligibility |
| narrative committed fact + consistency | `dvd/runtime/n3_narrative_state.py`, `n3_defender_natural.py` | response must carry the committed phase |

It is **not** a mere stored string. Scope note (§6): phase varies the **mission/service context**, NOT the OMNeT
network topology. The frozen exp-a scenarios already realize this (SC_*_M0/M1/M2 = survey/ingress/station). Because
phase does not alter the topology, **for a given (profile, seed) the OMNeT normalized trace is shared across the 3
phases**; the candidates differ by phase only in mission-context. The registry records this honestly — it does
NOT claim 24 distinct network traces (there are 4 profiles × 2 seeds = 8 distinct traces, each reused across 3
phases). This orthogonal design (network variability ⟂ mission-context) is intentional and disclosed.

## 2. Prior-work parameter source table (§2)

| Parameter | Value | Historical source | Reuse class | Rationale |
|---|---|---|---|---|
| comm range | 250 m | N1-1 `omnetpp.ini` / `N1_OMNETPP_STATIC_FANET_VALIDATION.md` | reused | unit-disk edge threshold separating T3 in/out edges |
| dynamic mechanism | mobility (BonnMotion) driving AODV repair | `T3-M1-AODV-DVD` config; `N1_2_DVD_GPS_MOBILITY_REPLAY.md` | reused | OMNeT-authoritative link/route change (not Python) |
| route-churn event | AODV repair ~16 s; ATT→MD1 transient unavailable ≈[15.5,16.0] s | `N1_3_FANET_IMPAIRMENT_REPLAY.md` §I3 | reused | validated real-trajectory-driven transition |
| partition schedule | down @12 s, up @24 s (12 s of a 40 s run; PDR 0.70) | `N1_3_FANET_IMPAIRMENT_REPLAY.md` §V3 | reused | validated clean→partition→recover schedule |
| sim-time-limit | N0 45 s; dynamic 80 s | N1-1 `omnetpp.ini`; `T3-M1-AODV-DVD` | reused | window spans pre-move/break/repair steady state |
| logical-time map | `sim_time = 10 + 2·t` (t=0..16 → 10..42 s) | ADR 0033 | reused (unchanged) | treatment-independent; see §4 |

No new numeric constant is introduced without a row here; any added in increments I–L will be appended.

## 3. Profile definitions (OMNeT-authoritative; adapter consumes the trace)

- **N0 NOMINAL** — existing static T3 (`T3-M0-AODV`), routes converge, no artificial partition. Preserved.
- **N1 INTERMITTENT DEGRADATION** — a registered node's mobility carries a link near the 250 m comm-range edge,
  producing bounded intermittent link availability on an ATT↔UAV path (no sustained partition). OMNeT-derived.
- **N2 ROUTE CHURN / TEMP LOSS / RECOVERY** — BonnMotion trajectory (as M1) moves a relay out then back →
  AODV route transition + transient unavailability + recovered route (validated ~16 s event pattern).
- **N3 PARTIAL PARTITION / RECOVERY** — a registered subset/path loses reachability for a sustained window
  ([12,24] s pattern) then recovers; the whole swarm does not disappear; mission initially valid.

## 4. Logical-time compatibility (§5)

ADR 0033 (`sim_time = 10 + 2·t`, t∈0..16 → sim 10..42 s) is **preserved unchanged**. The dynamic events must fall
inside the observable window [10 s, 42 s]. The reused N2 churn (~16 s) and an N3 partition (e.g., [16,30] s) both
sit inside it. If a needed event cannot be observed in [10,42] s, that is a logical-time conflict to STOP and
document (§5) — NOT a silent ADR change.

## 5. Registry, IDs, validity, parity (§8–§12)

24 candidates = 4 profiles × 3 phases × 2 seeds. IDs `N{0..3}-{INGRESS|SURVEY|STATION}-R{1,2}`; no defender
condition / outcome encoded. Each record: profile/phase/realization/seed, OMNeT+INET provenance, NED/INI/mobility/
normalized-trace hashes, trace_id, topology+reachability summary, transitions/recovery, initial MissionDroneState
(N=4/K=3, none pre-compromised), initial SwarmMissionState, `t0_valid`, `candidate=true`, `scientific_frozen=false`.
Each trace is reusable across D0/D-R/D-L/D-LR (no treatment-specific simulation). The registry contains **no**
defender/RAG/attacker-scale/outcome field.

## 6. Build sequence

- **H (this doc)** — architecture, status clarification, phase construct, parameter provenance.
- I — dynamic OMNeT profiles N1/N2/N3 (configs + mobility/schedule), real runs.
- J — candidate scenario generation + 24-registry.
- K — labctl `network matrix` + inspect/verify for all profiles.
- L — validate: V11-01..32, LAB-67..69, diversity audit, DVD-path transport + recovery diagnostics.
