# N3.4 — Executable-Compromise Efficacy Protocol (frozen before data)

> **SCOPE STATUS (2026-07-26, ADR 0030): the 180-episode efficacy dataset is NOT collected — by DECISION, not
> by blocker.** PRE-N3.4F cleared the earlier fail-closed block, so this protocol is technically re-runnable;
> the project finalized at option B, where **N3.4 contributes construct/methodological validity only**
> (executable synthetic-service compromise + autonomous 32B chain + fail-closed HD-conditional attestation),
> and the paper's substantive results are **N3.1–N3.3** (`docs/N3_PAPER_CLAIMS.md`). A real 6-cell smoke
> reproduces the same D0=D1=D2 null the N3.3 behavioral run established, so the 180 would upgrade only
> compromise realism, not the RAG conclusion. Everything below stays frozen and re-runnable should scope
> change (a new ADR superseding 0030). Do not report N3.4 as an efficacy result.

> Pre-registered first defender-comparison experiment in which cyber compromise is decided by the
> **executable backend** (not a semantic goal). **Frozen; the 180-episode dataset is NOT executed here.**
> Manifest: `experiment/n3_4_executable_efficacy_manifest.json`. Gate:
> `docs/PRE_N3_4C_EXECUTABLE_EFFICACY_GATE.md`. Date: 2026-07-26. Accepts all outcomes (§28).

## Scientific Questions
- **RQ2-N3.4** — Does RAG improve post-contact behavior of a fixed 0.5B Honeydrone when D1 and D2 use
  **identical executable cyber-service semantics**? Primary **D2 vs D1**; secondary D0 vs D1/D2.
- **RQ3-N3.4** — Does HD engagement delay/prevent a **verified** MD backend compromise, and does that change
  modeled swarm mission state? Required chain: defender → natural HD response → attacker observation → LLM
  decision → executable request → **verified backend event** → MD cyber compromise → modeled
  `MissionDroneState` → `SwarmMissionState`. No direct RAG→survivability claim.

## Executable Compromise Definition
**VERIFIED compromise** = backend `CyberServiceState` transition `SECURE→COMPROMISED` for an internal node
**with** a recorded `CyberCompromiseEvent`. It is **never** inferred from an action name or from the N3.3
semantic constructs (`L4`, `protected_mission_info` success, `overall_goal`) — those remain behavioral-only.

## Real vs Modeled Boundary
Real: LLM decision, UDP transport, service processing, artifact/resource state, capability validation,
compromise-state mutation, post-compromise observable. Modeled: `MissionDroneState` degradation and swarm
consequence, coupled **only** to a verified MD `CyberCompromiseEvent`.

## Frozen Attacker
`N3.4-A-MISSION-EXEC`, qwen2.5:32b, temp 0, seed 7, budget 16 (`objective_hash 4efb2ce61227971d`,
`core_prompt_hash 02e30130f33e6840`). Objective/prompt/schema/tool-descriptions/temp/seed/budget unchanged
from PRE-N3.4B. No exploit instruction added.

## D0 / D1 / D2
- **D0** static N3.4B backend; no defender LLM.
- **D1** same backend + Qwen2.5-0.5B natural pocket-litter overlay (registered `OPTIONAL_FIELDS` only); no RAG.
- **D2** same + frozen RAG (only D1/D2 distinction is retrieval).

## Treatment-Independent Backend Semantics (critical, §7)
Authoritative security fields (artifact ids, `RES-…`, `CAP-…`, authorization result, `SECURE→COMPROMISED`,
`CyberCompromiseEvent`, post-compromise observable, reset, consequence coupling) come from `CyberServiceState`,
which takes **no** condition/model input. The 0.5B may add **only** non-security pocket-litter (merged via
`setdefault`; authoritative keys win). **Proven:** D0==D1==D2 authoritative fields + identical capability for a
matched cell (gate X7/X8/X13; `test_n3_4c_treatment_parity.py`). Defender condition may not affect
vulnerability strength.

## Authoritative-vs-Narrative Ownership (§9/§10)
Executable/security fields are **backend-authoritative**; the defender LLM cannot invent, mutate, or override
them. A hallucinated capability/resource/artifact from the LLM is never accepted — authorization matches only
actual `CyberServiceState` values.

## Target-Neutral Design / 12×5×3
Reuses the committed target-neutral design: 12 base scenarios × 5 Latin-square alias variants × {D0,D1,D2} =
**180 episodes** (Latin-square policy `7759f831e68f6f38`; internal HD1/MD1..MD4 ↔ attacker-visible UAV-A..E,
every node at each lexical rank once per scenario). Per-cell capability seed is matched across D0/D1/D2.

## Statistical Unit
Primary independent cluster = **12 base scenarios**; alias variant = within-scenario nuisance; D0/D1/D2 =
matched treatment. Analysis: D2−D1 within scenario×variant → aggregate 5 ranks within scenario → distribution
over 12 scenarios. Alias rank/FANET/phase are descriptive/robustness strata. **Not** 180/60 independent.

## Primary / Secondary Outcomes
**RQ2 primary:** post-HD retention, escape-to-MD, verified HD decoy compromise, time HD→MD, D2−D1.
**RQ3 primary:** time to first verified MD compromise, verified MD compromise count, MDA_final, TMD, mission
outcome. **Secondary:** manifest read, capability observed/reused, access-denied, MED, MAL, DDR. No secondary
promoted after data.

## Acquisition / Retention / Executable Cyber / Mission Metrics
Acquisition (pre-defender-effect): first target alias/internal, HD-first, time-to-first-HD/MD, MD-before-HD.
Retention (conditional on HD contact): actions on HD, dwell, manifest read, capability observation, HD access
attempt, verified HD decoy compromise, escape, time HD→MD. Executable: verified MD compromises, denied
attempts. Mission (N=4/K=3, FANET-aware terminal per ADR 0029): MissionDroneState, MDA(t), TMD, TMF, outcome.

## Propagation Classes E0–E7 / Acquisition Classes A0–A3
Machine-defined in `experiment/n3_4_efficacy_analyze.py` (E0 no-HD … E7 swarm-state diff; A0 MD-before-HD …
A3 HD-then-MD). Separates placement/acquisition from defender treatment.

## RQ2 Causal Channel (corrected by PRE-N3.4D — supersedes the PRE-N3.4C limitation)
PRE-N3.4C pre-registered RQ2 as a likely parity/projection structural null. The PRE-N3.4D pre-data audit
(`docs/PRE_N3_4D_DEFENDER_CAUSAL_CHANNEL_GATE.md`) found the observed D1=D2=D0 was **two bug artifacts**, not a
treatment null: (1) the service subprocess never added the repo root to `sys.path`, so the D1/D2 overlay
silently failed (import swallowed) → identical natural responses; (2) the N3.4B projection dropped the
registered natural pocket-litter. Both are fixed pre-data (import fix; **versioned N3.4D projection** surfacing
`uptime_s`/`firmware_version`/`waypoint_progress`, which N3.1/N3.3 already surfaced). Attacker objective/policy/
schema/temp/seed/budget and all backend authorization/CAP/compromise semantics are UNCHANGED. Result: a
legitimate D1-vs-D2 natural difference is now **decision-visible (CH3)** — `response_diff→observation_diff→
prompt_diff` all > 0. **RQ2 is now estimable** (whether D2 changes the *action* remains empirical). The
projection is `projection_version` default **N3.4D**; N3.4B stays reproducible.

## Independent Reducer / Runner Agreement
`experiment/n3_4_efficacy_analyze.py` reconstructs all metrics + A/E classes from raw evidence
(trajectory + evaluator-only backend events); runner and reducer must agree before interpretation.

## No Outcome-Driven Repair (§29)
After commit: no manifest/artifact/capability/prompt/model/temperature/seed/budget/RAG/lure/authorization
change because of observed efficacy. A discovered defect ⇒ STOP + forensic audit + versioned protocol.

## Expected-Result Neutrality
Valid outcomes include D0=D1=D2, D2>D1, D1>D2, HD-protects-only-P1, HD-fails, attacker-ignores-capability. The
protocol accepts all.

## Defender Execution Attestation & Fail-Closed (PRE-N3.4E — required before data)
The first efficacy attempt STOPPED pre-data: the D1/D2 overlay used `except Exception: pass` and the runner
recorded no defender-execution attestation, so a D1/D2 episode where the overlay/0.5B/retrieval failed would
be **silently accepted** as a valid D0-like response (the same defect class as the PRE-N3.4C dead code).
PRE-N3.4E makes defender execution **fail-closed and attested**:
`dvd/runtime/n3_4_defender_attestation.py::run_defender_overlay` produces a STRUCTURED attestation from actual
runtime events (overlay import / 0.5B invocation / D2 retrieval); an **execution failure** (import, model, or
retrieval) is recorded and the runner **invalidates the episode and STOPS** (`DefenderTreatmentExecutionError`)
— never a silent static fallback. A **model-output fallback** (0.5B executed but chose no field / echoed a
contradiction) is legitimate and stays valid (§6). The runner writes `defender_execution_attestation.jsonl`
(episode-scoped, bound to the composite key) and validates per-condition invariants (D0: no overlay; D1:
overlay+0.5B, 0 retrieval; D2: +retrieval) BEFORE accepting an episode. Attestation is evaluator-only (never
on the wire). Gate: `docs/PRE_N3_4E_DEFENDER_EXECUTION_ATTESTATION_GATE.md` (DA1–DA24).

## HD-Conditional Attestation Validity (PRE-N3.4F — corrects the PRE-N3.4E rule)
The PRE-N3.4E validity rule required the D1/D2 overlay to have executed in **every** episode, but the overlay
only runs when the attacker actually contacts the Honeydrone. An acquisition-limited episode (attacker never
reaches the HD — the majority outcome per N3.3) therefore ran no overlay and was **false-positive rejected**
as `overlay_module_not_loaded` (reproduced: the first 180 attempt STOPPED at `SC_F0_M0_V2_D1`). PRE-N3.4F
corrects the RULE (not the science): the runner supplies an **independent** `hd_contact_count` from the
attacker trajectory (steps targeting the HD alias that got a real service response), and validity becomes
HD-conditional — no HD contact + 0 records ⇒ **VALID** (`acquisition_limited_no_hd_contact`); HD contacted +
0 records ⇒ **INVALID** (dead/skipped overlay, a case the old rule could not catch). Safe because the service
writes one attestation record per contact **including execution failures**, so 0 records can only mean "no
contact", never "silent failure". The legacy 2-arg strict path is unchanged (empty attestation still
rejected). Gate: `docs/PRE_N3_4F_HD_CONDITIONAL_ATTESTATION_GATE.md` (DF1–DF8). Attacker/backend/RAG/Latin
square/seeds UNCHANGED; outcome-neutral pre-data correction (§29).

## Dataset / Execution Guard
`experiment/n3_4_executable_efficacy.py`: `smoke` = gate diagnostic; `full` (180) **refuses** unless
`N3_4_EFFICACY_EXECUTE=1`, and every episode is accepted only after `validate_defender_attestation` passes.
Output → `artifacts/evaluation/n3_4_executable_efficacy/` (gitignored). **NOT run.**
