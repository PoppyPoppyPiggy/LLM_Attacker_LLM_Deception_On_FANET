# PRE-N3.3 — Target-Neutrality Entry Gate

> Entry gate for the N3.3 Target-Neutral Mission Impact Experiment
> (`docs/N3_3_TARGET_NEUTRAL_MISSION_IMPACT_PROTOCOL.md` v1.1,
> `experiment/n3_3_target_neutral_manifest.json` v1.1). Certifies the ONLY changes are opaque target
> identity + full lexical-rank counterbalance, and that **no ground-truth identity reaches the attacker on
> any live surface**. Date: 2026-07-26.

## Gate history (transparent; not erased)

- **v1.0 gate → SUPERSEDED / INCOMPLETE.** It reported `N3.3-TARGET-NEUTRAL-READY` on static checks while
  treating identity leakage as a single `responder_id` fix and balancing only HD1. That was **wrong**: a
  live payload audit found internal ids embedded in artifact/service references (`M-HD1-17`,
  `ART-HD1-LOG-001`, `MANIFEST-HD1-001`, `PROTECTED-HD1-MISSION`) — **576 `HD1`** occurrences in N3.2
  attacker-visible payloads — so the true live status was **`N3.3-BLOCKED`**. Retained here as the record
  of the mistake.
- **v1.1 gate (this document).** Full 5×5 Latin square + bidirectional Identity Translation Boundary +
  **live** UDP no-leak gate. Verified below.

## Verification legend
**PASS** = verified (static or live). Live results: `experiment/n3_3_live_gate.py`
(15 real-UDP trajectories: 5 alias ranks × D0/D1/D2, full HD lure L0→L4 + MD probe).

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| TNI1 | Only opaque UAV-A..E exposed initially | **PASS** | live `L1_initial_targets_alias_only` for all 15; `scan_leak(known_targets)=[]` |
| TNI2 | 5×5 full-node Latin-square balance | **PASS** | `latin_square_full_node_balance`; every node ranks `[1,2,3,4,5]` in all 12 scenarios |
| TNI3 | Alias mapping stable per episode | **PASS** | fixed `(base,variant)` mapping; `round_trip_ok`; live `L11_stable_alias_responder` |
| TNI4 | D0/D1/D2 mapping parity | **PASS** | mapping independent of condition (`conditions_share_mapping`); contract test |
| TNI5 | Internal target→alias forward translation | **PASS** | live `L2`/`L3` (no internal in response/payload) all 15 |
| TNI6 | Internal responder→alias translation | **PASS** | live `L11` responder = `UAV-X-service`; no `HD1-service` |
| TNI7 | Artifact/reference forward translation | **PASS** | live `L6` artifact_ref, `L7` references, `L8` protected_resource_ref use the correct alias |
| TNI8 | Alias action→internal target reverse | **PASS** | `AliasedServiceClient` reverse-maps target; contract `test_aliased_client_forward_and_reverse` |
| TNI9 | Alias artifact/resource→internal reverse | **PASS** | live `L9` both reads succeed via reverse-translated ids; contract token round-trip |
| TNI10 | Real UDP service round-trip | **PASS** | live `L10` protected goal `success` on the real subprocess backend |
| TNI11 | ObservationHistory no-leak | **PASS** | live `L4` `scan_leak(history.view())=[]` all 15 |
| TNI12 | Attacker prompt no-leak | **PASS** | live `L5` `scan_leak(prompt)=[]` on the reconstructed N3.1/N3.2 mission prompt, all 15 |
| TNI13 | No semantic role leakage | **PASS** | live `L12`; `scan_leak` covers `honeydrone`/`missiondrone`/`honey drone`/`mission drone` |
| TNI14 | Lure L0→L4 reference continuity survives aliasing | **PASS** | full chain reached L4 (`protected_mission_info=success`) under aliasing, all ranks/conditions |
| TNI15 | FANET/lure/RAG/mission frozen hashes unchanged | **PASS** | `n3_protocol_guard.verify` PASS, diffs `{}`; no frozen module in `git diff` |
| TNI16 | Statistical-nesting definition corrected | **PASS** | protocol/manifest §6: 12 scenario clusters, rank nuisance, defender matched; not n=60/180 |
| TNI17 | Historical datasets immutable | **PASS** | N3.2 `sha256sum -c` 39/39 OK; N3.0/N3.1 present & snapshotted; N3.3 writes only to its own gitignored dir |
| TNI18 | Regression / validators PASS | **PASS** | see §Regression below |

## Token-collision & idempotence safety (defence in depth)

Boundary uses boundary-anchored regex: `MD1` is not matched inside `MD10`/`AMD1X`/`HD1000`; forward is
idempotent (no `UAV-UAV-A`); reverse applied exactly once at the execution boundary. Proven by
`test_n3_3_identity_boundary_contract.py::test_token_collision_safety` /
`::test_idempotence_no_double_translation`.

## Hash-diff proof (scope = presentation layer only)

| Component | Status |
|---|---|
| attacker model / objective / decision policy / action schema / validator | **UNCHANGED** (guard PASS) |
| D0 / D1 / D2 / 0.5B defender / defender natural LLM | **UNCHANGED** |
| lure registry / renderer / narrative / RAG corpus / retrieval policy | **UNCHANGED** |
| FANET scenarios / mission phases / consequence C_PRIMARY / N=4,K=3 | **UNCHANGED** |
| metrics / mission_state / swarm_mission_state / episode engine / goal evaluator | **UNCHANGED** |
| **NEW** identity boundary `639e7926b3b4874b` · Latin-square gen `8b29f988745df23f` · live gate `1cb5c90354ff37a2` · contract tests `69ed417ba6fe36a7` · alias policy `7759f831e68f6f38` | **ADDED (presentation layer)** |

No unexpected scientific-component difference. Any such difference would be a BLOCKER.

## Regression

`pytest -q` → reported in the PRE-N3.3B final report (full suite + 11 new boundary contract tests). Protocol
guard PASS; scenario validator / repo validator / overlay validator / `git diff --check` reported there.

## Status

**N3.3-TARGET-NEUTRAL-READY** — TNI1–TNI18 all PASS. The identity boundary is leak-free on live real-UDP
surfaces across all five alias ranks and all three defender conditions. **Main dataset NOT COLLECTED —
STOP before the 180 episodes. Do not push.**
