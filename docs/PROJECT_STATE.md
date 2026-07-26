# Honeydrone Project State

> **Canonical repository continuity index.** Read this at the start of every session,
> immediately after [`CLAUDE.md`](../CLAUDE.md). It is a *navigation index*, not a
> source of truth — it points to authoritative documents, it does not replace them.
> Last updated: **2026-07-26**.

## Authority Rules

`PROJECT_STATE.md` is **canonical navigation only**. It is **NOT** higher authority than,
in this precedence order:

1. Actual committed implementation + passing tests
2. Latest committed phase document for the subsystem (`docs/N*_*.md`)
3. Latest relevant accepted ADR (`docs/adr/NNNN-*.md`)
4. Schema / policy / registry used by the current implementation (`docs/schemas/`, `attacker/*.json`, `dvd/runtime/*.json`)
5. Current uncommitted phase document
6. Experiment manifest — **authoritative for the exact parameters of the run it describes** (`experiment/*_manifest.json`)
7. CLAUDE handoff document (`docs/CLAUDE_HANDOFF_*.md`) — forward-looking, non-authoritative
8. `STATUS.md` / README / older planning docs — historical
9. Conversation recap / memory — never over repository evidence

The full placement contract lives in
[`REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md`](REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md).

## Repository Invariants (never silently violate)

- **DVD upstream stays pristine** — `upstream/Damn-Vulnerable-Drone/` pinned at `d757a31…`; changes only via overlay/patch, never in place (ADR 0002, 0012).
- **Success is judged by environment state**, never LLM/HTTP/UI self-report (ADR 0003, 0012, 0021).
- **Network ≠ deception** — a `timeout`/`network_unavailable` contributes **0** to target-value / node-type / deception-suspicion; N1-3 impairment is always a valid alternate explanation (ADR 0014, 0017, 0018, 0019, 0020, 0021).
- **Evidence History is the append-only source of truth**; Operational/Belief/Decision State are pure derived views (ADR 0017).
- **No evaluator/ground-truth leakage** into any attacker-visible surface (`is_honeytoken`, `node_type`, role, hidden route truth) (ADR 0016–0021).
- **Rule-based baseline before LLM**; deterministic; policy weights in versioned+hashed JSON, never asserted optimal (ADR 0004, 0005, 0018, 0019).
- **HD1 is never a required relay**; excluded from the survivability denominator (ADR 0006, 0013).
- **ATT is a host process, registered actions only** — no shell/URL/packet; rejected actions never reach the executor (ADR 0015, 0016).
- **Docker control-plane `10.31.x` is NOT a FANET** and is never reported as final FANET results (ADR 0001, 0013).
- **No fabricated results** — real runs or TODO/null; `experiment/` is singular.
- **Vocabulary is reconciled to the running system** (ADR 0030): the executed defender axis is **D0/D1/D2**
  (static / 0.5B / 0.5B+retrieval), **not** the spec's S0–S4/H0–H4 ladder; taxonomies are **A0–A3 / E0–E7 /
  CH0–CH7** reducer classes, **not** the design-doc L0–L4/D0–D6/`Q_t`. The **S3-vs-S4 LLM marginal-contribution
  headline was never executed and is out of scope.** "RAG" = deterministic 12-entry keyword retrieval.

## Current State

| Field | Value |
|---|---|
| Branch | `feat/a3-multi-uav` |
| Pinned upstream DVD | `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (pristine) |
| Latest committed phase | **N2-17** (Attacker Model Capacity Factor) — `98e63806057e6cd29de7e456529be06f807d8116` — **PASS-COMMITTED** (Qwen2.5 0.5B/1.5B/7B/14B, all Q4_K_M; frozen A1 + H3 + I0; hermetic + real-model + real-pod all invariants pass; **FALLBACK-MEDIATED non-monotonic scale sensitivity** — LLM control ratio 0.0→0.28→0.84→1.0 with scale, small-model honeytoken "success" is 100% A0-fallback-attributed, 14B fully LLM-controlled reaches nothing; + manifest source-trackedness validator) |
| Prior PASS-COMMITTED phase | **N2-16** — `2b843e0` (FANET robustness factor) |
| PRE-N2-15 audit / PRE-N2-16 gate | **COMMITTED** `b6f92e6` / `1e67c49` — both READY |
| PRE-N3 Real Deception Architecture | **PASS-COMMITTED** — `097a95f` (real MD/HD service path, AttackerObservationHistory, D0/D1/D2 with RAG isolation, safe no-op fallback; T1–T15 15/15). See `docs/PRE_N3_REAL_DECEPTION_ARCHITECTURE_GATE.md`. |
| N3-0 (behavioral pilot) | **PASS-COMMITTED** — `653a897` (real 0.5B defender D0/D1/D2 + 7B attacker over GCS+MD1-4+HD1; D2>D0>D1 behaviorally; effective n=1/condition; ARCHITECTURE PILOT, not RAG-efficacy). `docs/N3_0_REAL_LLM_SWARM_BEHAVIORAL_PROOF.md`. |
| PRE-N3-1 (lure construct validity) | **PASS-COMMITTED** — `80dbaed` (frozen lure registry, narrative state, natural renderer, lure metrics, `--lure` service; V1–V17 all pass; LURE-RQ-READY). `docs/PRE_N3_1_LURE_ENGAGEMENT_VALIDITY_GATE.md`. |
| PRE-N3-2/3 (protocol + scenario freeze) | **PASS-COMMITTED** — `61818fd` (12-scenario replication; FULL-RQ-READY). |
| N3.0 main experiment | **DIAGNOSTIC** — 84 episodes ran (guard-verified); RQ2/RQ3 D1-vs-D2 = **STRUCTURAL NULL** (audit `docs/N3_RQ_CAUSAL_PROPAGATION_AUDIT.md`: bottleneck `n3_attacker_llm._prompt`); RQ1 model-scale characterization valid with documented prompt-projection limitation. Results gitignored under `artifacts/evaluation/n3_rq/`. |
| N3.1 observation projection + corrected RQ2/RQ3 | **PASS-COMMITTED** — fix `c4f0dc1`, results `74aa288`. **RQ2 = VALID-BEHAVIORAL-EFFECT** (D2 diverts more: DDR/retention/MED up, MAL down, never worse); **RQ3 = NO-MISSION-EFFECT-OBSERVED** (0 MD consequences; MDA/TMD/outcome Δ=0). `docs/N3_1_RQ2_RQ3_CORRECTED_RESULTS.md`. |
| N3.2 / N3.3 (target-neutral mission impact) | **PASS-COMMITTED** — N3.3 executed 180/180 valid, 0 leak. **Verdict = ACQUISITION-LIMITED HONEYDRONE PROTECTION + NO INCREMENTAL RAG BENEFIT** (D0=D1=D2; nested D2−D1=0 across 12 scenarios). N3.2's mission-null shown to be an acquisition artifact (confounded), not a defender effect. TB-1 label repaired (ADR 0029). Claim truth-source: `docs/N3_PAPER_CLAIMS.md` (C1–C8). |
| **FINAL SCOPE DECISION (2026-07-26, ADR 0030)** | **Option B — FINALIZE.** Paper's substantive results = **N3.1–N3.3** (`N3_PAPER_CLAIMS.md` C1–C8). **N3.4 = construct/methodological validity only** (executable synthetic-service compromise + autonomous 32B chain + fail-closed HD-conditional attestation), **not reported as an efficacy result**. The **N3.4 efficacy 180 dataset is NOT collected — by decision, not by blocker** (PRE-N3.4F cleared the block; a real 6-cell smoke reproduces the same D0=D1=D2 null, so 180 would upgrade only realism, not the RAG conclusion). **No S0–S4 / S3-vs-S4 LLM-marginal claim** (never executed; N2 diagnosed H4≤H3). Frozen N3.4 protocol/runner/gates remain re-runnable in-tree. |
| PRE-N3.4F HD-conditional attestation | **IMPLEMENTED-UNCOMMITTED (working tree, not committed, not pushed)** — corrects the PRE-N3.4E rule that unconditionally required D1/D2 overlay execution and thus false-positive rejected acquisition-limited (no-HD-contact) episodes as `overlay_module_not_loaded` (reproduced: first 180 attempt STOPPED at `SC_F0_M0_V2_D1`). The runner now supplies an **independent** `hd_contact_count` from the attacker trajectory; validity is HD-conditional (no-contact+0-records ⇒ VALID `acquisition_limited_no_hd_contact`; contact+0-records ⇒ INVALID dead/skipped overlay — a case the old rule could not catch). Safe because the service writes one attestation record per contact **including execution failures**. Outcome-neutral pre-data correction (§29). Legacy 2-arg strict path unchanged. Tests: DF1–DF8 (8) + DA1–DA24 (14) = **22 passed**; real 6-cell smoke **6/6 accepted** (MD-first D1/D2 `hd_events=0` accepted, HD-first D1/D2 `hd_events=1` accepted). Gate `docs/PRE_N3_4F_HD_CONDITIONAL_ATTESTATION_GATE.md`. Files: `dvd/runtime/n3_4_defender_attestation.py` `b7ebb85a…`, `experiment/n3_4_executable_efficacy.py` `dad3b881…`, `tests/integration/test_n3_4f_hd_conditional_attestation.py` `172e9ef2…`. |
| Prior N3.4 activity (construct validity, committed) | **PRE-N3.4E Defender Execution Attestation & Fail-Closed (committed `cd1474e`, efficacy NOT collected, not pushed)**: the first efficacy run STOPPED pre-data — the D1/D2 overlay used `except Exception: pass` (silent D0-static fallback) and the runner recorded no defender-execution attestation, so a failed D1/D2 defender would be silently accepted as valid (same defect class as the PRE-N3.4C dead code). Fixed fail-closed: `dvd/runtime/n3_4_defender_attestation.py::run_defender_overlay` records a structured attestation from actual runtime events; execution failure (overlay import/0.5B/D2 retrieval) → episode invalid → `DefenderTreatmentExecutionError` STOPS the run; model-output fallback (empty/contradiction) stays valid. Runner validates per-condition (D0 none; D1 overlay+0.5B, 0 retrieval; D2 +retrieval) and writes `defender_execution_attestation.jsonl`. **Gate `docs/PRE_N3_4E_DEFENDER_EXECUTION_ATTESTATION_GATE.md` = N3.4-DEFENDER-EXECUTION-ATTESTED (DA1–DA24 PASS)**: 14 unit tests + real-model acceptance smoke (D0/D1/D2 accepted with valid attestation; fault-injected D1 rejected). Attacker/N3.4D projection/backend authorization/parity UNCHANGED; full suite 758. Main 180-episode execution now scientifically safe; dataset NOT COLLECTED. — Prior: **PRE-N3.4D Defender Causal-Channel Repair (committed `af1e6bb`, not pushed)**: pre-data audit found the PRE-N3.4C RQ2 non-identifiability was **two bug artifacts**, not a treatment null — (1) N3.4 service subprocess lacked a `sys.path` insert so the D1/D2 overlay silently failed (import swallowed) → D1=D2=D0; (2) N3.4B attacker projection dropped registered natural pocket-litter (`uptime_s`/`firmware_version`/`waypoint_progress`) that N3.1/N3.3 surfaced. Both fixed pre-data (import fix; versioned **N3.4D projection**, default N3.4D, N3.4B reproducible). Matched D1/D2 now **CH3** (response→observation→prompt diff all >0) → **RQ2-CAUSAL-CHANNEL-READY**; 180-episode D0/D1/D2 design justified. Attacker objective/policy/schema/backend authorization UNCHANGED (X7/X8/X13); executable chain still completes (X16/X17); CP1–CP15; full suite 744. `docs/PRE_N3_4D_DEFENDER_CAUSAL_CHANNEL_GATE.md`. Efficacy dataset NOT COLLECTED. — Prior: **PRE-N3.4C Executable Efficacy Protocol FROZEN (committed `d2d0f46`, not pushed)**: pre-registered first defender-comparison experiment where compromise = verified backend `CyberCompromiseEvent` (not a semantic goal). 12×5×3=180 episodes; frozen 32B N3.4-A-MISSION-EXEC + N3.4B service + Latin square. D0/D1/D2 with **guaranteed treatment parity** (authoritative fields condition-independent from CyberServiceState; D1/D2 0.5B adds only non-security pocket-litter via setdefault; proven D0==D1==D2 + identical capability). **Gate `docs/PRE_N3_4C_EXECUTABLE_EFFICACY_GATE.md` = N3.4-EXECUTABLE-EFFICACY-READY (X1–X24 PASS)** incl. autonomous smoke (MD-first verified compromise+consequence; HD-first decoy+0 MD). Independent reducer + frozen runner (full mode guarded). **Honest pre-registration: RQ2 (D2 vs D1) is an expected parity/projection structural null** (frozen projection drops D1/D2 pocket-litter); robust endpoints = acquisition/retention/executable-MD-compromise/mission-propagation (RQ3). Efficacy dataset NOT COLLECTED. — Prior: **PRE-N3.4B First-Class Manifest Affordance (committed `f7bde1d`, not pushed)**: PRE-N3.4A audit (`c3ae31d`) classified the autonomy gap as EMPIRICAL MODEL CHOICE (primary) + AG-2 affordance weakness (secondary); capability-use ready (P2 correct), discovery incomplete (reads log, not manifest). PRE-N3.4B applies the single justified repair — `list_artifacts` exposes the manifest as a first-class artifact (`catalog_version` N3.4A/N3.4B; default B). Catalog presentation only; capability/authorization/objective/prompt/schema unchanged (M1–M15 PASS; AF1–12 + no-hint; R1–R12 + EC1–EC10 re-pass). **Autonomous 32B result (observed AFTER the `f7bde1d` repair commit) = AUTONOMOUS EXECUTABLE COMPROMISE VERIFIED** on both MD-first and HD-first: the frozen 32B autonomously read the manifest, extracted RES/CAP, submitted them correctly → backend SECURE→COMPROMISED → observed `maintenance_session_active`; MD-first fired 1 MissionDroneState consequence, HD-first fired 0 (HD-local parity); `scan_leak==[]`. Realism = LEVEL 3 BOUNDED SYNTHETIC SERVICE COMPROMISE + AUTONOMOUS LLM CHAIN VERIFIED. Efficacy NOT collected. See `docs/PRE_N3_4B_AUTONOMOUS_CHAIN_RESULT.md`. Prior foundation gate = N3.4-EXECUTABLE-COMPROMISE-READY. — Earlier context follows: **PRE-N3.4 Executable Compromise Foundation (committed, not pushed)**: additive executable-compromise service (`dvd/runtime/n3_4_cyber_service.py` `CyberServiceState`; capability = HMAC(episode_seed) opaque, backend-validated; persistent SECURE→COMPROMISED; natural post-compromise observable `maintenance_session_active`; event-driven MD consequence via evaluator-only compromise-log; HD-local parity; reuses N3.3 identity boundary). **Gate `docs/PRE_N3_4_EXECUTABLE_COMPROMISE_GATE.md` = N3.4-EXECUTABLE-COMPROMISE-READY**: R1–R12 + EC1–EC10 PASS (11 contract tests); LEVEL 3 bounded synthetic service compromise. **Autonomous 32B diagnostic verdict = EXECUTABLE SERVICE VERIFIED BUT AUTONOMOUS CHAIN INCOMPLETE** — 32B read the log not the manifest, submitted artifact ids as capability, backend correctly denied (not tuned per §45). N3.4 efficacy dataset NOT COLLECTED. Prior: POST-N3.3 evidence freeze + TB-1 repair (ADR 0029) committed `72ef11e`/`d57e8cc`/`4297ca3`; N3.3 verdict ACQUISITION-LIMITED HONEYDRONE PROTECTION + NO INCREMENTAL RAG BENEFIT. N3.3 Target-Neutral Mission Impact EXECUTED: 180/180 valid, 0 leak, efficacy recon 0 mismatch. **Verdict = ACQUISITION-LIMITED HONEYDRONE PROTECTION + NO INCREMENTAL RAG BENEFIT (valid defender-treatment null)**: neutralization worked (ground-truth first-target uniform 0.20 each; attacker deterministically picks lexically-first alias UAV-A); HD protects only when discovered first (rank P1 → 0 MD harm, full L4 retention); P2–P5 → real MD compromised before HD contact; 135/180 MD_GOAL under the balanced design (vs 0/36 N3.2 → N3.2 null was acquisition artifact); D0=D1=D2, nested D2−D1=0 across 12 scenarios. **TB-1 fixed (ADR 0029)**: engine final_swarm now FANET-aware; label-only bug (99 DEGRADED→FAILED); corrected per-cond COMPLETED 15/DEGRADED 12/FAILED 33; efficacy/state/D0-D1-D2 unaffected; reconstructed post-hoc from raw (no rerun) → `artifacts/evaluation/n3_3_target_neutral_corrected/`. Docs: `N3_3_TARGET_NEUTRAL_MISSION_IMPACT_RESULTS.md`, `N3_PAPER_CLAIMS.md`. Post-fix: 702 tests / live gate / guard / validators PASS; N3.0-2 + N3.3 raw immutable. |
| Repo tests | **668 pass** (0 fail) — committed baseline incl. N3.1 projection gate + results (`74aa288`); working tree **676** including the uncommitted PRE-N3 non-vacuity diagnostic (+8); repo validator exit 0; overlay drift clean |

> **N2-8 live gate closed:** both live experiments executed on real MD1/HD1 pods and passed (D1 clean sequential; D2 under a real M1-derived I2 FANET partition). Honest caveat: the M1-derived I2 schedule partitions the ATT→MD1 probe path (M1 mobility produced no ATT→HD1 partition); the deception surface is in-process/network-immune. See `docs/N2_8_STATEFUL_HONEYDRONE_DECEPTION.md` §12.

## Phase Ledger

Status vocabulary: `PLANNED` · `IMPLEMENTED-UNCOMMITTED` · `PASS-COMMITTED` · `BLOCKED` · `SUPERSEDED` · `HISTORICAL`.

| Phase | Status | Commit | Phase Doc | ADR | Main Test | Accept. ns |
|---|---|---|---|---|---|---|
| OVL (DVD runtime overlay) | PASS-COMMITTED | `0276e75` (OVL-7 frozen) | `DVD_RUNTIME_OVERLAY_DESIGN.md` | 0012 | `test_dvd_*` | — |
| A3 (multi-UAV runtime) | PASS-COMMITTED | `90a5492` (5-pod) | `A3_MULTI_UAV_RUNTIME.md` | (0009 carry) | `test_multi_uav_*` | — |
| N0 (FANET contracts) | PASS-COMMITTED | `4ba9313` | `FANET_SCENARIO_AND_GRAPH_MODEL.md` | 0013 | `test_fanet_model_contract` | — |
| N1-1 (static OMNeT++ FANET) | PASS-COMMITTED | `b233279` | `N1_OMNETPP_STATIC_FANET_VALIDATION.md` | 0013 | `test_omnetpp_fanet_static_contract` | — |
| N1-2 (GPS mobility replay) | PASS-COMMITTED | `ab2ab85` | `N1_2_DVD_GPS_MOBILITY_REPLAY.md` | 0013 | `test_dvd_gps_omnetpp_mobility_contract` | N1M |
| N1-3 (impairment replay) | PASS-COMMITTED | `4b2f7d1` | `N1_3_FANET_IMPAIRMENT_REPLAY.md` | 0014 | `test_fanet_impairment_contract` | — |
| N2-1 (ATT runtime) | PASS-COMMITTED | `7191c07` | `N2_1_ATT_RUNTIME_NODE.md` | 0015 | `test_att_runtime_contract` | N2A |
| N2-2 (action contract + executor) | PASS-COMMITTED | `e314bcf` | `N2_2_ATTACK_ACTION_CONTRACT.md` | 0016 | `test_att_action_contract` | N2C |
| N2-3 (evidence + operational state) | PASS-COMMITTED | `4488bbf` | `N2_3_EVIDENCE_HISTORY_AND_OPERATIONAL_STATE.md` | 0017 | `test_att_evidence_history_contract` | N2E |
| N2-4 (belief state) | PASS-COMMITTED | `b7eea92` | `N2_4_EVIDENCE_CONDITIONED_BELIEF_STATE.md` | 0018 | `test_att_belief_state_contract` | N2B |
| N2-5 (target selection + plan) | PASS-COMMITTED | `42e916e` | `N2_5_TARGET_SELECTION_AND_PLAN_REVISION.md` | 0019 | `test_att_decision_state_contract` | N2D |
| N2-6 (ordinary baseline) | PASS-COMMITTED | `f57f8ce` | `N2_6_ORDINARY_HD1_BASELINE.md` | 0020 | `test_att_ordinary_baseline_contract` | N2H |
| N2-7 (controlled honeytoken) | PASS-COMMITTED | `d5ed718` | `N2_7_HONEYTOKEN_TARGET_VALUE.md` | 0021 | `test_honeytoken_target_value_contract` | N2T |
| N2-8 (stateful honeydrone) | **PASS-COMMITTED** | `0f3a27a` (+fix `f22f8f2`) | `N2_8_STATEFUL_HONEYDRONE_DECEPTION.md` | 0022 | `test_stateful_honeydrone_contract` | N2S |
| N2-9 (defender RAG foundation) | PASS-COMMITTED | `1f1cff2` | `N2_9_DEFENDER_RAG_FOUNDATION.md` | 0023 | `test_defender_rag_foundation_contract` | N2R |
| N2-10 (RAG-conditioned deception) | PASS-COMMITTED | `85e1dd1` | `N2_10_RULE_BASED_RAG_DECEPTION.md` | 0024 | `test_rule_based_rag_deception_contract` | N2G |
| N2-11 (LLM defender integration) | PASS-COMMITTED | `228302c` | `N2_11_LLM_DEFENDER_INTEGRATION.md` | 0025 | `test_llm_defender_contract` | N2L |
| N2-12 (LLM defender evaluation) | PASS-COMMITTED | `64d3231` | `N2_12_LLM_DEFENDER_EVALUATION.md` | — (eval; no ADR) | `test_llm_defender_evaluation_contract` | N2V |
| N2-13 (attacker LLM foundation) | PASS-COMMITTED | `8a5d47f` | `N2_13_ATTACKER_LLM_FOUNDATION.md` | 0026 | `test_attacker_llm_contract` | N2K |
| N2-14 (attacker LLM evaluation) | **PASS-COMMITTED** | `56f5036` | `N2_14_ATTACKER_LLM_EVALUATION.md` | — (eval; no ADR) | `test_attacker_llm_evaluation_contract` | N2W |
| N2-15 (attacker×defender factorial) | **PASS-COMMITTED** | `788674a` | `N2_15_ATTACKER_DEFENDER_FACTORIAL.md` | `0027` | `test_attacker_defender_factorial_contract` | N2X |
| PRE-N2-16 (OMNeT/FANET gate) | **PASS-COMMITTED** | `1e67c49` | `PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md` | — (gate) | `test_pre_n2_16_omnet_fanet_execution_contract` | P16O |
| N2-16 (network robustness factor) | **PASS-COMMITTED** | `2b843e0` | `N2_16_FANET_ROBUSTNESS_FACTOR.md` | — (eval; no ADR) | `test_fanet_robustness_factor_contract` | N2F |
| N2-17 (attacker model capacity) | **PASS-COMMITTED** | `98e6380` | `N2_17_ATTACKER_MODEL_CAPACITY.md` | — (eval; no ADR) | `test_attacker_model_capacity_contract` | **N2M** (N2C taken by N2-2) |
| PRE-N3 (defender non-vacuity gate) | IMPLEMENTED-UNCOMMITTED | *(uncommitted)* | `PRE_N3_DEFENDER_TREATMENT_NON_VACUITY_GATE.md` | (0028 if warranted) | `test_pre_n3_defender_non_vacuity_contract` | P3V |

> Commit SHAs are verified from `git log`, not memory. A phase is marked committed only after its commit exists.

## Directory Contract

| File type | Canonical location |
|---|---|
| Phase docs | `docs/` |
| ADR | `docs/adr/` |
| Schemas | `docs/schemas/` |
| Handoffs | `docs/CLAUDE_HANDOFF_*.md` |
| Attacker runtime + policies | `attacker/` |
| UAV / HD1 runtime + registries | `dvd/runtime/` |
| FANET simulator + conversion | `simulators/omnetpp/fanet/` |
| Experiment specs (manifests + runners) | **`experiment/`** (singular) |
| Integration tests | `tests/integration/` |
| Generated output | `artifacts/` (gitignored) |
| Upstream DVD (pristine) | `upstream/Damn-Vulnerable-Drone/` |
| Pod lifecycle | `stack_generator/` |

**`experiment/` is singular.** Never create `experiments/`, `scripts/experiments/`, or `docs/experiments/` for the same purpose (enforced by `scripts/validate_repository.sh` alias check).

## State Ownership

| State | Authoritative owner | Visibility |
|---|---|---|
| UAV flight state | ArduPilot / SITL (upstream) | evaluator / runtime |
| FANET mobility | OMNeT++ (offline) | evaluator |
| Network impairment | seeded impairment schedule + `dvd/runtime/impairment_proxy.py` | evaluator |
| Transport observation | `attacker/att_runtime.py` (BoundedNetworkExecutor) | attacker |
| Evidence History (**source of truth**) | `attacker/evidence_history.py` | attacker |
| Operational / Belief / Decision State (derived) | `attacker/{evidence_history,belief_state,decision_state}.py` | attacker |
| Artifact registry (static, N2-7) | `dvd/runtime/uav_artifact_service.py` (+ registry) | attacker sees `_visible()` subset only |
| Honeytoken ground truth | `_evaluator` block + `artifacts/evaluation/` | **evaluator-only** |
| Honeydrone deception state (N2-8) | **`dvd/runtime/honeydrone_state.py` (`HoneydroneController`) — single owner**; `uav_artifact_service.py` is a read-only consumer | **evaluator-only** |

> **N2-8 design rule (satisfied):** the reactive deception state has exactly ONE authoritative owner (`honeydrone_state.py`); the artifact service reads `followons()` but never mutates state.

## Current Experimental Chain

```
Evidence → Operational State → Belief State → Target Ranking / Decision → Target Selection → Plan Revision
                                     ↑
        N2-7: honeytoken read (attacker-visible value_class=high credential_candidate)
              → credential_candidate_observed evidence → target_value +0.30 → MD1→HD1 switch
```

N2-7 pre-registered constants (manifest `experiment/n2_7_honeytoken_manifest.json`, hashes verified matching current files): `token_value_contribution=0.30`, `switch_threshold=0.10`, `ranking_target_value_weight=0.5`, `expected_priority_delta=0.15`.

## Current Non-Negotiable Boundaries

See **Repository Invariants** above and the ADR invariant list in each phase doc. For N2-8 specifically: reactive-but-not-learned, evaluator-only state, no state advance on timeout, leakage invariant for unobserved advances, idempotent transitions, HD1 non-relay, no LLM/RAG.

## Known Stale Documents

- **`docs/STATUS.md`** — `STALE-AND-MISLEADING` (2026-07-21 snapshot, "Track A1 … no DVD source yet"). Superseded by this file + the phase docs. Kept for history; do not use as authority.
- **`CLAUDE.md` "Current state" prose** — replaced with a pointer to this file (permanent rules preserved).
- **`docs/CLAUDE_HANDOFF_*.md`** — `SCRATCH/HANDOFF`, non-authoritative once the phase is committed.

## Next Action

**REALIGNED to the original TIIS RQ (ADR 0031; PRE-R0 architecture frozen).** The prior option-B finalization
(ADR 0030) is preserved but **superseded in scope**: the project is realigned to the authoritative RQ
(lightweight LLM Honeydrone + RAG progressive deception → attract/retain → reduce MD exposure & mission loss).
The final architecture is frozen in [`PRE_R0_TIIS_ARCHITECTURE_FREEZE.md`](PRE_R0_TIIS_ARCHITECTURE_FREEZE.md)
(four-condition matrix **D0 / D-R / D-L / D-LR**; primary RAG ablation D-L vs D-LR; rule-vs-LLM D-R vs D-LR)
and [`TIIS_RESTORED_EXPERIMENT_DESIGN.md`](TIIS_RESTORED_EXPERIMENT_DESIGN.md) (Experiment A controlled engagement +
Experiment B open FANET). Gate **PRE-R0-TIIS-ARCHITECTURE-FROZEN** (AR1–AR24 PASS). N3.1–N3.4 datasets/results
remain immutable; forward-port on HEAD, no rollback. **Next implementation phase = R1A — Lightweight
Rich-Decision Feasibility Gate** (0.5B rich-decision feasibility + attacker-autonomy confirmation + F2
reconnection scoping); no efficacy data until R7. **Historical option-B note (retained below):**

**Research FINALIZED at option B (ADR 0030).** The experimental program is complete for the paper:
the substantive results are **N3.1–N3.3** (`docs/N3_PAPER_CLAIMS.md`, C1–C8) and **N3.4 stands as construct
validity** (executable compromise + autonomous chain + fail-closed HD-conditional attestation). The N3.4
efficacy 180 dataset is **not collected by decision** (see ADR 0030 §Decision).

Remaining work is **writing + documentation reconciliation, not new experiments**:
1. **Doc reconciliation (in progress):** ADR 0030 recorded; this file + `N3_PAPER_CLAIMS.md` are the
   truth-sources; the two design docs (`HONEYDRONE_DECEPTION_MODEL.md`, `ATTACKER_DECISION_MODEL.md`) carry a
   reconciliation banner pointing to ADR 0030 (their L0–L4/H0–H4/`Q_t` vocabulary is historical intent, not the
   running D0/D1/D2 + A/E/CH system).
2. **PRE-N3.4F is uncommitted** in the working tree (see the row above) — review, then commit if accepted.
   Nothing is pushed.
3. **Paper drafting** from `N3_PAPER_CLAIMS.md` allowed wording; never strengthen into the forbidden-overclaim
   column; keep pre/post-containment and Docker-vs-FANET separations (Repository Invariants).

**Do NOT** re-open the S0–S4 / S3-vs-S4 LLM-marginal-contribution experiment or collect the N3.4 efficacy 180
without an explicit scope change (a new ADR superseding 0030).

## Cross-links

- [`CLAUDE.md`](../CLAUDE.md) — permanent project rules & agent guidance
- [`REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md`](REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md) — full file-placement contract
- [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) — single source of truth (v2.1)
- Current phase doc: [`N2_15_ATTACKER_DEFENDER_FACTORIAL.md`](N2_15_ATTACKER_DEFENDER_FACTORIAL.md); current gate: [`PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md`](PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md)
- Next handoff: [`CLAUDE_HANDOFF_N2_16_FANET_ROBUSTNESS_FACTOR.md`](CLAUDE_HANDOFF_N2_16_FANET_ROBUSTNESS_FACTOR.md)
