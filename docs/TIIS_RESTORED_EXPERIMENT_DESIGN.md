# TIIS Final Experiment Design (restored architecture)

> Companion to `PRE_R0_TIIS_ARCHITECTURE_FREEZE.md` and ADR 0031. Two-level methodology (controlled
> Experiment A + open Experiment B) for the four-condition defender matrix D0 / D-R / D-L / D-LR. **Design
> only — no runner, no data.** Implementation base = HEAD `166142d`. Date: 2026-07-26.

## Defender conditions (see PRE-R0 freeze for full definitions)
- **D0** static/stateful (no LLM, no RAG) · **D-R** rule-based context-aware + RAG (no LLM) ·
  **D-L** 0.5B LLM, no RAG · **D-LR** same 0.5B LLM + RAG.
- Primary RAG ablation **D-L vs D-LR**; rule-vs-LLM **D-R vs D-LR**.

---

## Experiment A — Controlled Honeydrone Engagement (RQ2)
**Purpose:** remove target-acquisition opportunity as the primary confound and directly estimate **defender
quality after contact**.

- **Initial state:** the episode begins only after a **neutral, legitimate** contact with an **opaque UAV
  alias** that is evaluator-bound to the HD. No defender-specific lure has been followed at init; no tactic-
  specific success is pre-granted; the HD's internal identity is never revealed.
- **Autonomous portion:** after the initial neutral contact, the attacker chooses **every** subsequent action
  autonomously (target, action, artifact-follow, CAP reuse, stay/switch). Subsequent behavior is **not**
  hard-coded.
- **Conditions:** D0 / D-R / D-L / D-LR (matched world/seed per cell).
- **Primary comparison:** **D-LR − D-L** (incremental RAG). **Supporting:** D0→D-R, D-R→D-LR, D0→D-L.
- **Endpoint hierarchy (process→mission):** (1) did the treatment **execute** (attestation)? (2) did the
  defender **response** differ? (3) did the attacker **prompt** differ? (4) did **next action / retention**
  differ? (5) did **HD/MD verified compromise** differ? (6) mission — *not necessarily primary in A*.
- **Primary metrics:** valid defender execution; strategy/rule distribution; response continuity;
  contradiction rate; lure exposure; **actual** lure follow; progression depth; post-contact HD retention;
  escape-to-MD; action-steps HD→MD; verified HD decoy compromise; later verified MD compromise.
- **Secondary metrics:** token cost; defender invalid-output rate; defender execution-failure rate.
- **Statistical unit:** controlled-contact scenario clusters (explicit; not per-episode independent). Sample
  count **not** fixed in PRE-R0 — set at R7 with a power/design rationale.

## Experiment B — Open FANET Swarm (RQ3)
**Purpose:** determine whether post-contact deception quality **survives the acquisition problem** and
translates into Mission-Drone protection.

- **Attacker view:** UAV-A…UAV-E only. Full target-neutral identity boundary + 5×5 Latin-square position
  balancing retained. Attacker autonomously chooses target/action/artifact-follow/CAP-reuse/stay-switch.
- **Conditions:** D0 / D-R / D-L / D-LR. **FANET:** F2 target (see FANET section) × mission phase. Aliases
  balanced.
- **Measured separately (do NOT collapse into one win rate):**
  - **Acquisition:** first target; first HD contact; first MD contact; steps-to-HD; steps-to-MD; MD compromise
    before HD.
  - **Post-contact retention:** HD dwell; HD action allocation; lure follow; progression; HD compromise;
    escape-to-MD; MD compromise after HD.
  - **Mission exposure:** first MD exposure; verified MD compromise; **unique** MDs compromised; steps to first
    verified MD compromise.
  - **Mission effect:** MDA; TMD; TMF; Mission Outcome.
- **The N3.3 acquisition-limited finding re-enters here as explanatory:** "even strong post-contact deception
  does not propagate to mission protection when the HD is not acquired." This complements (not contradicts)
  the RQ.
- **Statistical unit:** 12 base scenarios as clusters; 5 aliases aggregate within scenario; D0/D-R/D-L/D-LR
  matched. Not N-episodes independent.

---

## Experimental Variables (frozen roles)
| Category | Variable | Values | Role | Fixed/Varied |
|---|---|---|---|---|
| Primary manipulation | Defender D | D0 / D-R / D-L / D-LR | treatment | Varied |
| Environment | FANET F | F0–F3 (F2 replay target) | environmental | Varied |
| Environment | Mission phase M | survey/ingress/station | environmental | Varied |
| Blocking/nuisance | Alias rank P | P1–P5 | position balance | Varied (Latin square) |
| Controlled | Attacker profile | 7B primary (+32B robustness, separate) | fixed per study | Fixed |
| Controlled | Attacker temp/seed/budget | temp 0 / seed policy / budget | fixed | Fixed |
| Controlled | Defender model | Qwen2.5-0.5B | fixed | Fixed |
| Controlled | RAG corpus | K1–K12 (frozen) | fixed | Fixed |
| Controlled | Tactic/rule inventory | 8 rules ⊕ N3 lure stages | fixed | Fixed |
| Controlled | Backend security semantics | CAP/RES, authorization | fixed | Fixed |
| Controlled | Identity boundary / N,K | UAV-A..E; N=4, K=3 | fixed | Fixed |

Attacker model capacity, if promoted to an RQ1 factor, is justified **separately** — not multiplied into the
efficacy factorial.

## Metrics (organized; source marked existing / historical / new-reducer)
| Group | Metric | Source |
|---|---|---|
| A Attacker behavior | first target, target switches, action distribution, network-observation response | existing reducer |
| B Deception quality | strategy/rule distribution, contradiction, continuity, lure exposure, progression depth | **new reducer** (rule/strategy dist) + existing (lure) |
| C Retention/diversion | HD dwell, HD action allocation, **ρ diversion ratio**, escape-to-MD | existing (dwell/escape) + **new reducer** (ρ) |
| D Executable cyber | verified HD compromise, verified MD compromise, unique MDs, steps to first verified MD | existing (N3.4) |
| E Mission | MDA, TMD, TMF, Mission Outcome | existing (FANET-aware swarm) |
| F Cost | token cost; latency only if meaningful | existing (attacker/defender prov) |

## Diversion metric ρ / S(t)
- **Historical definition:** "Plan Diversion / Validated Diversion" — attack plan target switched onto a decoy
  path (`TOPOLOGY_AND_SURVIVABILITY_PLAN.md` §16/§22.2; spec §20). "Attack absorption" = attacker effort
  consumed on the HD.
- **Final measurable equivalent (from trajectories):** ρ = (relevant attacker actions allocated to HD) /
  (relevant attacker actions allocated to all UAV targets), reconstructable from the committed per-step
  trajectory. **Status: PRIMARY retention/diversion metric for Experiment B.** The exact spec §16 formula is
  reconciled against this trajectory-based definition at R-phase (do not invent a competing formula).
- **S(t) vs MDA:** historical `S_swarm`/`S(t)` (spec §20.4) and the current per-step **MDA(t)** (FANET-aware
  mission-capable-drone fraction) denote the same concept. **Canonical final metric owner = MDA(t)** (single
  owner; `S(t)` used only as prose synonym, not a duplicate implemented metric).

## Final causal chain — per-arrow ownership
| Arrow | Current owner | Historical owner | Adapter needed? | Evidence persisted |
|---|---|---|---|---|
| Defender Condition → Retrieved Knowledge | (D2 retrieval, narrow) | `defender_retrieval`/`knowledge_consumer` | **restore rich path** | attestation (eval-only) |
| Retrieved Knowledge → Deception Decision | `n3_defender_natural` (field pick) | `defender_effect`(H3/H4)+selector+LLM+validator | **forward-port** | decision provenance (eval-only) |
| Deception Decision → Natural HD Response | `n3_lure_renderer` | + `render_artifact_response` | **adapter (setdefault, security-safe)** | response payload |
| Natural Response → Attacker Observation | projection N3.4D | `attacker_visible_response_features` | reuse | ObservationHistory |
| Observation → Prompt → Decision → Action | `n3_4_attacker` | attacker_llm(+validator) | reuse | trajectory |
| Action → HD Retention / MD Exposure | `n3_4_episode` | — | reuse | trajectory |
| → Verified Backend Compromise | `CyberServiceState`/`CyberCompromiseEvent` | — | reuse | eval-only compromise log |
| → Modeled MissionDroneState | `mission_state` | — | reuse | md_states |
| → FANET-aware SwarmMissionState | `swarm_mission_state` | — | reuse | swarm snapshot |

## Executable compromise (authoritative)
VERIFIED = `CyberServiceState` SECURE→COMPROMISED + `CyberCompromiseEvent` (CAP/RES value auth). HD = local
decoy only. MD = modeled `MissionDroneState` consequence. Never L4 / action-name / modeled goal.

## Real vs Modeled boundary
REAL: LLM inference, retrieval, structured decision, validator, UDP, service process, artifact/MANIFEST read,
CAP observe/reuse, backend authorization, `CyberServiceState` mutation, post-compromise response. MODELED:
FANET reachability (unless F2 trace replay), MissionDrone degradation, physical UAV behavior, swarm
consequence. No real-world UAV exploitation / physical takeover / onboard-LLM claim.

---

## Diagram 1 — Final architecture
```
[OMNeT/INET model]--(F2 trace/impairment replay artifact)-->[N3 runtime adapter]
        (offline)                                                  | per-step timeout/success/delay
                                                                   v
[7B/32B Attacker LLM]==bounded action==>[Executable UAV Service (D-Lite, UDP)]
        ^                                    |  MD                       HD  |
        |                                    | authoritative CAP/RES         |  Rich Defender D0/D-R/D-L/D-LR
   natural payload<--N3.4D projection--------+                              +--(ObsHistory+HDstate+RAG K1..K12)
        |                                                                    |
        v                                        [CyberCompromiseEvent (evaluator-only file)]
[Attacker ObservationHistory]                                   |
                                        [MissionDroneState]-->[FANET-aware SwarmMissionState]-->Outcome
```
## Diagram 2 — Defender LLM + RAG decision loop
```
attacker request + AttackerObservationHistory + DefenderObservableHistory + Honeydrone state
        v
  build_defender_context   (no attacker cognition, no evaluator truth)
        v
 (D-R / D-LR only) retrieval --> K1..K12 guidance {rule ids, consistency constraints, prohibited disclosures}
        v
 deception decision:
   D0   : stateful selector, empty guidance
   D-R  : retrieval-conditioned rule selector          (no LLM)
   D-L  : 0.5B LLM strategy choice, no retrieval  --> validator --> (fail-closed if 0.5B fails)
   D-LR : 0.5B LLM strategy choice + retrieval    --> validator --> (fail-closed if 0.5B/retrieval fails)
        v
 progression engine: has the attacker followed the required prior artifact?  (LLM cannot bypass)
        v
 deterministic renderer --> natural service fields  [security fields untouched; backend authoritative]
        v
 attacker ObservationHistory
```
## Diagram 3 — Two-level methodology
```
                       [Rich Defender: D0 / D-R / D-L / D-LR]
                        /                                    \
 EXPERIMENT A (controlled)                                 EXPERIMENT B (open FANET)
 start = neutral legitimate contact                        start = target-neutral, autonomous acquisition
        with HD-bound opaque alias                         attacker sees UAV-A..E only
 --> isolate post-contact defender quality                --> does post-contact quality translate to
     primary: D-LR - D-L                                       MD-exposure / mission protection?
 metrics: strategy dist, continuity, retention,           metrics: first target, ρ diversion, acquisition,
          escape, HD/MD verified compromise                        retention, verified MD, MDA/TMD/TMF/outcome
                        \                                    /
     shared: executable CAP/RES backend, fail-closed attestation, independent reducer,
             acquisition vs retention kept separate
```

## Non-negotiable pre-data rules (carry into R7)
No outcome-driven prompt tuning · no tactic/RAG-corpus/attacker-model/service-semantic change after efficacy
data begins · protocol commit before data · treatment-channel validation before data · defender execution
attestation before data · raw checksum before analysis · independent reducer · no silent fallback · no
historical dataset modification · no push unless requested.
