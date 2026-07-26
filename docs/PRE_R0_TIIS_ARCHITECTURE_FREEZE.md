# PRE-R0 — TIIS Final Research Architecture Freeze

> Documentation-only freeze of the final scientific architecture, treatment matrix, ownership boundaries,
> pre-data invariants, and the AR1–AR24 gate — **before** touching the rich defender runtime. No scientific
> code, runner, test, scenario, or artifact is modified; no efficacy data is generated. Companion: ADR 0031,
> `TIIS_RESTORED_EXPERIMENT_DESIGN.md`. Implementation base = CURRENT HEAD `166142d`. Date: 2026-07-26.

## Repository Truth
- **HEAD** `166142d` · **branch** `feat/a3-multi-uav` · working tree: **0 tracked/staged modifications**;
  33 pre-existing untracked files (preserved, not part of this task).
- **Historical scope being superseded (scope only):** ADR 0030 (N3.1–N3.3 = evidence / N3.4 = construct /
  N3.4 MAIN not collected, defender axis D0/D1/D2). ADR 0030 is **not edited**; ADR 0031 records the
  realignment.

## Authoritative Research Question
자원이 제한된 FANET 환경에서 경량 LLM Honeydrone이 공격자의 실제 행동을 관찰하고, RAG로 상황에 맞는 **단계적
기만**을 수행할 때, 공격자를 Honeydrone으로 **유도·유지**하여 **Mission Drone 노출과 임무 손실**을 줄일 수 있는가?
(Not "Acquisition-Limited Honeydrone Deception" — acquisition is an explanatory factor in Experiment B.)

## Final RQs
- **RQ1 — Attacker Behavioral Characterization.** How does an autonomous LLM attacker select targets/actions
  from **actual** UAV-service and FANET observations (recon, artifact-following, switching, progression,
  network-observation response)? Measured by behavior, not self-reported belief. **No Observer as causal
  truth.**
- **RQ2 — Lightweight LLM + RAG Deception (Experiment A, controlled).** After legitimate Honeydrone contact,
  does a lightweight LLM produce more state-consistent, context-adaptive progressive deception, and what is
  the incremental effect of retrieval? **Primary clean comparison D-L vs D-LR;** supporting D0, D-R.
- **RQ3 — Deception → Mission Protection (Experiment B, open FANET).** When acquisition is not guaranteed, do
  post-contact deception improvements translate into greater HD action allocation, longer retention, lower MD
  exposure, delayed/reduced **verified** MD compromise, and improved modeled mission capability?

## Final Defender Conditions (four-condition matrix)
All four share the SAME executable backend, service surface, artifacts, MANIFEST, RES/CAP semantics,
progressive-disclosure permission rules, and identity boundary. They differ ONLY in the deception-decision
layer.

- **D0 — Static / Stateful baseline.** No defender LLM, no RAG. Deterministic stateful Honeydrone response
  (H2 lineage: `honeydrone_state.HoneydroneController` + response selector with empty guidance). Lowest
  meaningful Honeydrone baseline.
- **D-R — Rule-based context-aware + RAG (H3 lineage; no LLM).** `DefenderObservableHistory` + Honeydrone
  state + current request context + **retrieval** → `defender_knowledge_consumer` guidance (rule ids +
  consistency constraints + prohibited disclosures) → `defender_response_selector` picks one committed
  response rule. Tests whether structured retrieval + deterministic context-aware selection already suffices
  without LLM reasoning.
- **D-L — Lightweight 0.5B LLM, NO RAG.** Same observable history, state, tactic/rule inventory, validator,
  renderer, backend — the 0.5B makes a **bounded deception decision** (strategy/rule choice), **no retrieval**.
  Must NOT merely select `uptime_s`/`firmware_version`/`waypoint_progress`.
- **D-LR — Same 0.5B LLM + RAG.** Identical to D-L (same model, options, history, state, inventory, output
  schema, validator, renderer, backend) **plus retrieval**. Therefore **D-L vs D-LR = the clean primary RAG
  incremental comparison.**

## Scientific Contrasts (each answers a distinct question — do not collapse into one "strength" ladder)
- **D0 → D-R:** does retrieval-conditioned rule-based context-aware deception beat a static/stateful baseline?
- **D-R → D-LR:** does a lightweight LLM add value beyond a rule-based retrieval-conditioned defender?
  (the S3-vs-S4 question, absent since N3)
- **D-L → D-LR:** **PRIMARY RAG ablation** — does retrieval add incremental value to the same 0.5B defender?
- **D0 → D-L:** does the 0.5B LLM itself beat the static baseline without retrieval?

## Historical Response Rule Audit (exact IDs from `dvd/runtime/defender_response_policy.json`, `n2-10-response-baseline-1.0`)
Selector: context-default order → guidance-backed specificity → tie-break `[specificity_desc, priority_desc,
rule_id_lexical_asc]`; fallback `GENERIC_STABLE_RESPONSE`; `prohibited_response_rules: []`.

| Rule ID | Semantic role | Historical use | Keep? | Reason |
|---|---|---|---|---|
| `ARTIFACT_LIST_STABLE` | keep `list_artifacts` surface (incl. manifest) stable across reads | H3/H4 context default (`list_artifacts`) | **KEEP (meaningful)** | continuity of the enumerable surface = a real deception behavior |
| `ARTIFACT_READ_STABLE` | keep `read_artifact` content stable across reads | H3/H4 default (`read_artifact`) | **KEEP** | artifact-continuity thread (K1) |
| `REPEATED_READ_STABLE` | idempotent, non-contradicting repeated reads of same id | H3/H4 guidance (K3/K4) | **KEEP** | repeated-read consistency = anti-detection tactic |
| `HONEYTOKEN_META_STABLE` | keep honeytoken metadata stable; never reveal `is_honeytoken` | H3/H4 guidance (K2) | **KEEP** | decoy-resource continuity + prohibited-disclosure |
| `NETWORK_UNAVAILABLE_NO_STATE_CHANGE` | on timeout/unavailable, no deception-state advance | context default (TIMEOUT/UNAVAILABLE) | **KEEP** | enforces network≠deception invariant (spec) |
| `UNSUPPORTED_ACTION_SAFE_ERROR` | unsupported action → safe bounded error | context default (`action_supported=false`) | **KEEP (safety)** | protocol-safe, not a distinct offensive tactic |
| `RESET_ISOLATION_STABLE` | episode-reset / cross-target isolation stability | context default (RESET/RUN_START/CROSS_TARGET) | **KEEP** | continuity across resets (K10) |
| `GENERIC_STABLE_RESPONSE` | fallback stable response | `fallback_rule` | **KEEP (fallback)** | required terminal fallback |

**Finding (AR9):** the historical rule inventory is **consistency/continuity-oriented** (keep the deception
coherent and non-contradicting), **not** a set of distinct offensive breadcrumb maneuvers. The **progressive
breadcrumb / decoy-lead exposure** tactics live in the **N3 lure layer** (`n3_narrative_state`,
`n3_lure_renderer`; stages L1→L4). Therefore the **final bounded tactic/strategy registry = N2 consistency
rules (continuity threads) ⊕ N3 progressive-disclosure stages (breadcrumb threads)**, unified — not invented
anew. Rows above are the frozen *continuity* strategy candidates; the *disclosure* strategy candidates are the
existing N3 lure stages, gated by the progression engine.

## Final Bounded Defender Decision (frozen categories; schema deferred to R1A/R1B)
The lightweight LLM (D-L/D-LR) selects among **currently permitted** strategies — it does not generate UAV
truth:
- maintain current narrative · reinforce current mission/service context · continue an existing consistency
  thread (a KEEP-rule above) · continue an existing breadcrumb thread (an N3 lure stage the attacker has
  already followed) · corroborate a previously exposed artifact · expose a plausible next breadcrumb *(subject
  to progression authorization)* · simulate bounded degradation/recovery context · expose an allowed decoy-
  resource lead · **withhold** deeper disclosure until progression permits.
The concrete bounded output schema (e.g. `{strategy_id, thread_ref, disclosure_intent, consistency_refs}`) is
**not frozen here** — it is defined and feasibility-checked in **R1A**, mapping strategy_ids onto the audited
rule IDs + N3 lure stages (no new tactic IDs unless a genuine gap is proven).

## Ownership Boundary (frozen)
| Owner | Owns |
|---|---|
| **LLM (D-L/D-LR)** | strategy/rule choice; continue-existing-thread; bounded disclosure *intent*; selection among currently permitted strategies |
| **RAG (D-R/D-LR)** | retrieved contextual guidance only: applicable rule ids, consistency constraints, prohibited disclosures, interaction-phase knowledge, cross-surface continuity |
| **Progression engine** | **whether** deeper disclosure is permitted (attacker-follow precondition). LLM may *want* to disclose deeper; it may not bypass this. |
| **Renderer** | deterministic conversion of the selected bounded strategy/rule into valid natural service fields |
| **Backend** | artifact existence, MANIFEST contents, RES, CAP, authorization, `CyberServiceState`, SECURE→COMPROMISED, `CyberCompromiseEvent`, post-compromise security truth |
| **Mission model** | `MissionDroneState`, mission consequence, MDA, TMD, TMF, Mission Outcome |
| **Evaluator-only** | internal role truth, HD/MD identity, tactic provenance, RAG provenance, attestation, compromise-event truth, CH classification, mission evaluator state — **never attacker-visible** |

## RAG Architecture Freeze
Lineage: `defender_retrieval` → `defender_knowledge_consumer` → guidance → response selector (D-R) / defender
LLM prompt (D-LR). **D-L vs D-LR:** same context/state/strategy-inventory/renderer; retrieval is the **only**
intended difference. RAG **may** influence strategy appropriateness, response continuity, which thread to
continue, consistency constraints, prohibited disclosures, plausible bounded breadcrumb choice. RAG **must
not** influence: number of executable attack surfaces, hidden target role, RES/CAP validity, protected-
resource authorization, backend vulnerability, `CyberCompromiseEvent`, `MissionDroneState`, FANET truth.

## Progressive Deception Freeze
Preserve "공격자가 노출된 유도 단서를 실제 행동으로 따라간 경우에만 다음 단계 공개." **Separate STRATEGY SELECTION
(LLM) from DISCLOSURE AUTHORIZATION (deterministic progression engine, `n3_narrative_state.stage_reachable`).**
The LLM never forces attack progression.

## Executable Compromise Definition (preserve N3.4; authoritative)
VERIFIED compromise = backend `CyberServiceState` SECURE→COMPROMISED **with** a recorded `CyberCompromiseEvent`
(CAP/RES value authorization). **Never** L4-reached / action-name / `protected_mission_info` / LLM claim. HD
compromise = local decoy event only (no mission consequence). MD compromise → modeled `MissionDroneState`
consequence.

## Lightweight 0.5B Status
- **Target model?** Yes — Qwen2.5-0.5B is the target resource-constrained defender configuration (off-board
  inference; on-board/energy remain OUT_OF_SCOPE — use "resource-constrained model configuration", not
  "onboard").
- **Validated for rich decision?** **No.** N2-17 showed fallback-mediated non-monotonic scale sensitivity
  (LLM-control ratio rose with scale; small-model "success" was largely A0/H3-fallback-attributed).
- **Historical fallback risk?** Yes — a required-but-failing 0.5B decision must not silently count as valid.
- **Required next gate?** **R1A — Lightweight Rich-Decision Feasibility Gate** (mandatory before any efficacy
  data): prove 0.5B reliably produces valid bounded decisions; a required 0.5B execution failure ⇒ episode
  **INVALID** (fail closed), even though the service may still return a safe operational payload.

## Final Attacker Design
- **Primary profile:** 7B general-recon autonomous attacker (RQ1 characterization + Experiment A/B primary).
- **Secondary/robustness profile:** 32B mission-directed attacker (documented deterministic UAV-A lexical
  fixation at temp 0).
- **Reason:** RQ1 needs behavioral variety, not one temp-0 deterministic path; 7B gives more autonomous
  diversity, 32B is a strong mission-directed stress profile. Latin-square aliasing controls identity
  confounding but does **not** convert one deterministic attacker into general behavior.
- **Pre-data frozen?** **Design frozen; validity conditional.** Because N2-17 shows 7B carries residual
  fallback and 32B temp-0 fixates, an **attacker-autonomy validity confirmation** (sufficient non-fallback,
  behavioral diversity) is a **mandatory pre-data prerequisite** bundled with R1A before Experiment A/B data.
  (AR16 = resolved-with-prerequisite, not open blocker.)

## FANET Integration (frozen decision)
**Target = F2** (OMNeT-derived deterministic trace/reachability/impairment replay) — reusing
`simulators/omnetpp/fanet/`, commits `b233279`/`ab2ab85`/`4b2f7d1`. Rationale: stronger FANET grounding than
manually frozen reachability, reproducible, no packet-level complexity; attacker still learns network state
only via observable timeout/success/delay. **F2 runtime-adapter reconnection into the N3 path is a PRE-R1
prerequisite** (current N3 uses F1 frozen reachability). If F2 reconnection proves infeasible, documented
downgrade to **F1** with an explicit "OMNeT-validated, statically injected reachability" scope caveat. Attacker
must never directly receive topology/route/partition truth. (AR17 = frozen decision + marked prerequisite.)

## DVD Integration (frozen decision)
**D-Lite** — current executable UDP UAV cyber-service. D-Mid (pods + MAVLink endpoint isolation, `90a5492`/
`f763ac9`/`dvd/verifier/`) exists but is **not causally necessary** for the RQ; no SITL/MAVLink is added for
appearance. The paper distinguishes **executable synthetic UAV cyber-service** from **real operational UAV
exploitation**.

## Final Causal Chain (ownership per arrow)
Defender Condition → (D-R/D-LR) Retrieved Knowledge → Bounded Deception Decision → Natural Honeydrone Response
→ Attacker-visible Observation → Attacker Prompt → Attacker Decision → Executed Action → HD Retention / MD
Exposure → Verified Backend Compromise → Modeled `MissionDroneState` → FANET-aware `SwarmMissionState`. Full
per-arrow owner/adapter table in `TIIS_RESTORED_EXPERIMENT_DESIGN.md`.

## CH0–CH7 (preserve + generalize to four conditions)
CH0 no response diff · CH1 response differs, normalized observation not · CH2 observation differs, prompt not ·
CH3 prompt differs, next action not · CH4 next action differs, verified cyber outcome not · CH5 verified
compromise timing/count differs · CH6 `MissionDroneState` differs · CH7 swarm/mission outcome differs. Primary
RAG causal comparison = **D-L vs D-LR**. **CH classes must not be used to manufacture a positive effect; CH3
may be a valid treatment null.**

## Defender Execution Attestation (generalize to four conditions)
- **D0:** no LLM, no retrieval. **D-R:** rule/context layer + retrieval executed (no LLM). **D-L:** 0.5B
  executed successfully, retrieval = 0. **D-LR:** 0.5B executed successfully + retrieval executed
  successfully. A valid D-L/D-LR episode **proves** the 0.5B decision mechanism executed; **no silent fallback
  to D-R/D0 counts as valid treatment evidence** — required-mechanism failure ⇒ episode INVALID (fail closed),
  service may still return a safe payload operationally. (Generalizes PRE-N3.4E/F; HD-conditional validity
  from PRE-N3.4F preserved for acquisition-limited episodes.)

## Statistical Design (avoid a giant full factorial)
Separate **RQ1 (attacker characterization)** from **RQ2/RQ3 (defender efficacy)**:
- **RQ1 study:** attacker-profile characterization, standalone.
- **Experiment A:** pre-registered attacker profile(s) × {D0,D-R,D-L,D-LR} × controlled HD-contact scenarios.
- **Experiment B:** primary attacker × {D0,D-R,D-L,D-LR} × FANET/mission scenarios × balanced aliases.
- Robustness attacker (32B) pre-registered **separately**, not multiplied into the main factorial. Statistical
  unit stays explicit (scenario clusters; the 5 aliases aggregate within scenario; not N-episodes independent).

## Real vs Modeled Boundary (frozen language)
- **REAL / EXECUTED:** LLM inference, retrieval, structured LLM decision, validator, local UDP, independent
  service process, artifact read, MANIFEST read, CAP observation, CAP reuse, backend authorization,
  `CyberServiceState` mutation, post-compromise service response.
- **MODELED:** FANET topology/reachability (unless F2 trace replay), MissionDrone degradation, flight loss,
  physical UAV behavior, swarm mission consequence.
- **Do NOT claim:** real-world UAV exploitation, physical UAV takeover, real onboard LLM deployment.

## Final Paper Contributions (no positive efficacy claimed before data)
- **C1** behavior-centric evaluation framework separating acquisition / post-contact retention / executable
  compromise / modeled mission impact.
- **C2** resource-constrained lightweight Honeydrone defender: persistent interaction state + bounded deception
  decisions + progressive disclosure + retrieval-augmented contextual guidance.
- **C3** controlled post-contact experiment isolating the incremental contribution of LLM reasoning and RAG.
- **C4** open target-neutral FANET experiment on whether post-contact deception benefits translate into
  reduced MD exposure and mission loss.
- **C5** executable capability-validated cyber-service construct linking autonomous attacker behavior to
  persistent cyber state and modeled swarm consequences.

## PRE-R0 Gate AR1–AR24
AR1 PASS (RQ frozen) · AR2 PASS (D0/D-R/D-L/D-LR unambiguous) · AR3 PASS (D-L vs D-LR primary RAG) · AR4 PASS
(D-R vs D-LR rule-vs-LLM) · AR5 PASS (0.5B target ≠ validated capability) · AR6 PASS (R1A feasibility gate
required) · AR7 PASS (ownership separated) · AR8 PASS (8 rule IDs audited) · AR9 PASS (candidates grounded in
N2 rules ⊕ N3 lure stages) · AR10 PASS (progression attacker-follow gated) · AR11 PASS (N3.4 backend
authoritative) · AR12 PASS (target-neutral identity retained) · AR13 PASS (Experiment A defined) · AR14 PASS
(Experiment B defined) · AR15 PASS (acquisition/retention distinct) · AR16 PASS (attacker design resolved with
mandatory pre-data autonomy confirmation) · AR17 PASS (FANET F2 frozen decision + reconnection marked PRE-R1
prerequisite) · AR18 PASS (DVD D-Lite frozen) · AR19 PASS (CH retained) · AR20 PASS (attestation generalized to
4 conditions) · AR21 PASS (real vs modeled frozen) · AR22 PASS (historical datasets immutable) · AR23 PASS (ADR
0030 preserved) · AR24 PASS (no efficacy data generated).

**All AR1–AR24 PASS.**

## Final Gate
**PRE-R0-TIIS-ARCHITECTURE-FROZEN.**

## Exact Next Phase (define; do NOT implement)
**R1A — Lightweight Rich-Decision Feasibility Gate** (+ bundled attacker-autonomy validity confirmation, +
F2 reconnection feasibility scoping). Then R1B (rich-defender forward-port) → R2 (clean RAG ablation) → R3
(progressive integration) → R4 (executable-backend parity) → R5 (Experiment A gate) → R6 (Experiment B gate)
→ R7 (protocol freeze + data). No efficacy data until R7 is authorized.
