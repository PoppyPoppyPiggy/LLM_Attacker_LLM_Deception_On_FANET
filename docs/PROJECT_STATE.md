# Honeydrone Project State

> **Canonical repository continuity index.** Read this at the start of every session,
> immediately after [`CLAUDE.md`](../CLAUDE.md). It is a *navigation index*, not a
> source of truth — it points to authoritative documents, it does not replace them.
> Last updated: **2026-07-23**.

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

## Current State

| Field | Value |
|---|---|
| Branch | `feat/a3-multi-uav` |
| Pinned upstream DVD | `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (pristine) |
| Latest committed phase | **N2-16** (FANET Robustness Factor) — `2b843e052f0a01d98f9f95906c3a90ac1caa463c` — **PASS-COMMITTED** (12 cells A0/A1 × H2/H3/H4 × I0/I2 over the byte-identical N2-15 engine + network adapter; hermetic + real-model + real-pod 12-cell matrix all invariants pass; network **VALID-BUT-INDIRECT** — I2 impairs ATT→MD1, attacker pursues HD1 → ~null ITT, 1/18 I2 episodes exposed, A0 cells I0==I2 byte-identical) |
| Prior PASS-COMMITTED phase | **N2-15** — `788674a` (controlled attacker × defender factorial, ADR 0027) |
| PRE-N2-15 audit | **COMMITTED** `b6f92e6` — READY; `docs/PRE_N2_15_TECHNICAL_DEBT_AUDIT.md` |
| PRE-N2-16 OMNeT/FANET gate | **PASS-COMMITTED** `1e67c49` — READY; `docs/PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md` (OMNeT++ 6.0.3/INET 4.5 executed, same-seed reproducible, converter deterministic, fresh I2 = A4_I2 on ATT:MD1 [15.5,16.0], no ATT:HD1 partition; VALID-BUT-INDIRECT) |
| Current activity | **N2-17 — Attacker Model Capacity Factor** — Qwen2.5 parameter-scale factor (0.5B/1.5B/7B/14B) under the same frozen A1 planner/prompt/validator, fixed defender H3 + network I0; tests whether the 7B conservatism is parameter-scale-sensitive. Namespace **N2M** |
| Next planned phase | **N2-18** — Final Factor Decision (synthesis vs one final factor) — `PLANNED`; `docs/CLAUDE_HANDOFF_N2_18_FINAL_FACTOR_DECISION.md` |
| Repo tests | 586 pass (0 fail); repo validator exit 0; overlay drift clean |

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
| N2-17 (attacker model capacity) | PLANNED | — | `N2_17_ATTACKER_MODEL_CAPACITY.md` *(planned)* | — (eval) *(planned)* | `test_attacker_model_capacity_contract` *(planned)* | **N2M** (N2C is taken by N2-2) |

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

**N2-16 PASS-COMMITTED (`2b843e0`); PRE-N2-16 gate PASS-COMMITTED (`1e67c49`).** The active phase is
**N2-17 — Attacker Model Capacity Factor**: hold the frozen A1 bounded planner (prompt/policy/validator/
A0 fallback), defender **H3** (deterministic full retrieval), and network **I0** clean fixed, and vary
ONLY the Qwen2.5 parameter scale (0.5B / 1.5B / 7B / 14B) to test whether the observed 7B conservatism
is parameter-scale-sensitive. No prompt/mechanism tuning; quantization audited and any confound flagged.
**Namespace N2M** (the task suggested N2C, but N2C is already the committed N2-2 action-contract
namespace — reusing it would collide, so N2M is used). After N2-17, **N2-18 — Final Factor Decision**
(synthesis vs one final factor; do not auto-add a factor) per
`docs/CLAUDE_HANDOFF_N2_18_FINAL_FACTOR_DECISION.md`.

## Cross-links

- [`CLAUDE.md`](../CLAUDE.md) — permanent project rules & agent guidance
- [`REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md`](REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md) — full file-placement contract
- [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) — single source of truth (v2.1)
- Current phase doc: [`N2_15_ATTACKER_DEFENDER_FACTORIAL.md`](N2_15_ATTACKER_DEFENDER_FACTORIAL.md); current gate: [`PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md`](PRE_N2_16_OMNET_FANET_EXECUTION_GATE.md)
- Next handoff: [`CLAUDE_HANDOFF_N2_16_FANET_ROBUSTNESS_FACTOR.md`](CLAUDE_HANDOFF_N2_16_FANET_ROBUSTNESS_FACTOR.md)
