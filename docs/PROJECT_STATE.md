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
| Latest committed phase | **N2-8** (Stateful Honeydrone Deception) — `a8fa2691c9302038e190be41ebcc165145650347` — **IMPLEMENTED-COMMITTED / LIVE-VALIDATION-PENDING** (committed; **not** experimentally PASS — real-pod D1/D2 pending) |
| Last PASS-COMMITTED phase | **N2-7** (Controlled Honeytoken) — `9dd6323d7c5e8edf866025017711c5929c8a3b09` |
| Current uncommitted phase | none — `docs/CLAUDE_HANDOFF_N2_9_DEFENDER_RAG_FOUNDATION.md` remains uncommitted scratch (non-authoritative) |
| Next planned phase | **N2-9** — Defender Knowledge / RAG Foundation (still pre-LLM-generation) — `PLANNED` |
| Repo tests | 376 pass (0 fail); repo validator exit 0; overlay drift clean |

> **Status note:** `IMPLEMENTED-COMMITTED / LIVE-VALIDATION-PENDING` = the implementation + deterministic contract validation are committed, but real-pod D1/D2 live experiments remain an open gate before promotion to `PASS-COMMITTED`.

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
| N2-7 (controlled honeytoken) | PASS-COMMITTED | `9dd6323` | `N2_7_HONEYTOKEN_TARGET_VALUE.md` | 0021 | `test_honeytoken_target_value_contract` | N2T |
| **N2-8 (stateful honeydrone)** | **IMPLEMENTED-COMMITTED / LIVE-VALIDATION-PENDING** | `a8fa269` | `N2_8_STATEFUL_HONEYDRONE_DECEPTION.md` | 0022 | `test_stateful_honeydrone_contract` | N2S |
| N2-9 (defender RAG foundation) | PLANNED | — | `N2_9_DEFENDER_RAG_FOUNDATION.md` *(planned)* | 0023 *(planned)* | `test_defender_retrieval_contract` *(planned)* | N2R |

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

N2-7 committed (`9dd6323`); continuity contract committed (`ec878a3`); **N2-8 committed** (`a8fa269`) as `IMPLEMENTED-COMMITTED / LIVE-VALIDATION-PENDING` — 376 tests pass, validator/overlay PASS, but **not** experimentally PASS. The next required scientific operation is the open validation gate, before N2-9: (1) restore/start the real project pod environment; (2) execute N2-8 D1 clean live validation; (3) execute N2-8 D2 FANET-conditioned retry validation; (4) fold actual results into `N2_8_STATEFUL_HONEYDRONE_DECEPTION.md`; (5) only then promote N2-8 to `PASS-COMMITTED`. N2-9 (`docs/CLAUDE_HANDOFF_N2_9_DEFENDER_RAG_FOUNDATION.md`, namespace **N2R**) may be designed later, but real D1/D2 remain an explicit open gate.

## Cross-links

- [`CLAUDE.md`](../CLAUDE.md) — permanent project rules & agent guidance
- [`REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md`](REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md) — full file-placement contract
- [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) — single source of truth (v2.1)
- Current phase doc: [`N2_7_HONEYTOKEN_TARGET_VALUE.md`](N2_7_HONEYTOKEN_TARGET_VALUE.md)
- Next handoff: [`CLAUDE_HANDOFF_N2_8_STATEFUL_HONEYDRONE_DECEPTION.md`](CLAUDE_HANDOFF_N2_8_STATEFUL_HONEYDRONE_DECEPTION.md)
