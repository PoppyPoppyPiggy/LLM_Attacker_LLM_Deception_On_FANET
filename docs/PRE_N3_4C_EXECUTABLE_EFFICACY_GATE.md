# PRE-N3.4C — Executable Efficacy Gate

> Entry gate for the N3.4 executable-compromise efficacy experiment
> (`docs/N3_4_EXECUTABLE_EFFICACY_PROTOCOL.md`, `experiment/n3_4_executable_efficacy_manifest.json`).
> **Frozen before data; the 180-episode dataset is NOT executed.** Runner: `experiment/n3_4_efficacy_gate.py`
> → `artifacts/evaluation/n3_4_efficacy_gate/`. Date: 2026-07-26.

## X1–X24
| ID | Requirement | Result |
|---|---|---|
| X1 | Historical evidence immutable | **PASS** (N3.0/1 137/137, N3.2 39/39, N3.3 190/190) |
| X2 | N3.4B service version frozen | **PASS** (`catalog_version` default N3.4B) |
| X3 | 32B attacker frozen | **PASS** (`objective 4efb2ce`, `core-prompt 02e3013`) |
| X4 | D0/D1/D2 defined | **PASS** (condition/DEFENDER_MODEL in runner) |
| X5 | 5×5 Latin square unchanged | **PASS** (policy `7759f831e68f6f38`) |
| X6 | 12 base scenarios unchanged | **PASS** (scenario validator; 12) |
| X7 | Backend authorization identical across treatments | **PASS** (D0==D1==D2 authoritative seq, real 0.5B) |
| X8 | Capability semantics identical across treatments | **PASS** (same RES/CAP across D0/D1/D2) |
| X9 | CyberServiceState resets correctly | **PASS** (per-seed deterministic; cross-seed differs) |
| X10 | MD consequence requires verified backend event | **PASS** (engine keys on `CyberCompromiseEvent`) |
| X11 | HD event causes no MD consequence | **PASS** (engine ignores HD events for MD) |
| X12 | Independent reducer reconstructs diagnostic traces | **PASS** (manifest read + capability reuse + verified compromise) |
| X13 | Treatment t0 parity | **PASS** (authorization + capability identical) |
| X14 | Identity no-leak | **PASS** (`scan_leak == []` on aliased catalog/manifest/access) |
| X15 | No attack-progressing fallback | **PASS** (invalid → safe `wait`, `attack_progressed=False`) |
| X16 | Executable compromise smoke MD-first | **PASS** (verified MD compromise + 1 consequence + observable post-state) |
| X17 | Executable decoy smoke HD-first | **PASS** (verified HD decoy compromise, 0 MD consequence) |
| X18 | R1–R12 | **PASS** |
| X19 | EC1–EC10 | **PASS** |
| X20 | AF/M relevant regressions | **PASS** |
| X21 | Full regression | **PASS** (732 passed) |
| X22 | Protocol guard | **PASS** |
| X23 | Repo/scenario/overlay validators | **PASS** (repo exit 0, scenario PASS, overlay exit 0) |
| X24 | `git diff --check` clean | **PASS** |

## Treatment-Parity Proof (X7/X8/X13)
For a matched cell, the authoritative security sequence (status/list/manifest/denied/granted, pocket-litter
stripped) is byte-identical across D0/D1/D2 with the real 0.5B running for D1/D2, and the underlying
`RES-…`/`CAP-…` are identical. Structurally locked by `test_n3_4c_treatment_parity.py` (CyberServiceState is
condition-independent; overlay only adds registered non-security fields via `setdefault`).

## Autonomous Smoke (X16/X17, not efficacy)
MD-first (UAV-A=MD1): the frozen 32B autonomously reached a verified MD `SECURE→COMPROMISED`, one modeled
consequence, and observed `maintenance_session_active`. HD-first (UAV-A=HD1): verified HD decoy compromise,
**zero** MD consequence. The already-verified end-to-end chain still operates after protocol integration.

## Pre-Registered RQ2 Limitation
Treatment parity + the frozen N3.4B projection ⇒ the D1/D2 narrative pocket-litter does not reach the attacker
prompt ⇒ **RQ2 (D2 vs D1 behavioral) is pre-registered as an expected parity/projection structural null**
(accepted, §28). Robust endpoints: acquisition, retention, executable MD compromise, mission propagation (RQ3).
Opening the channel needs a versioned attacker-projection change (future decision, not this freeze).

## Status
**N3.4-EXECUTABLE-EFFICACY-READY** (X1–X24 all PASS). Main dataset **NOT COLLECTED**. STOP before the 180
episodes; the runner refuses `full` mode unless explicitly authorized.
