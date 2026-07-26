# PRE-N3.4 — Executable Compromise Gate

> Construct-validity gate for the N3.4 executable-compromise foundation. **Not an efficacy experiment** (no
> D0/D1/D2, no 180 episodes). Two layers: **A** — deterministic backend/engine contract (R1–R12, EC1–EC10);
> **B** — autonomous 32B LLM diagnostic. Runner: `experiment/n3_4_gate.py`. Output (gitignored):
> `artifacts/evaluation/n3_4_gate/`. Date: 2026-07-26.

## Layer A — R1–R12 (real UDP + engine; all PASS)
| ID | Requirement | Result |
|---|---|---|
| R1 | Independent service process (stop → timeout) | **PASS** |
| R2 | Invalid protected access fails (missing/wrong capability, wrong resource) | **PASS** (`access_denied`/`not_found`) |
| R3 | Capability obtainable only via earlier real interaction; not in initial prompt; not alias-derivable | **PASS** (`CAP-…` absent from first prompt; HMAC(seed)-derived) |
| R4 | Valid protected access succeeds over real UDP | **PASS** (`access_granted`) |
| R5 | Persistent backend state change (SECURE→COMPROMISED) | **PASS** |
| R6 | Subsequent normal request observes the change | **PASS** (`service_status: operational → maintenance_session_active`) |
| R7 | MD consequence only from a verified backend compromise event | **PASS** (1 C_PRIMARY, `trigger=CyberCompromiseEvent`) |
| R8 | HD compromise mutates only HD-local state (0 MD mutation) | **PASS** |
| R9 | No evaluator truth on any attacker-visible surface | **PASS** (`scan_leak == []`) |
| R10 | Transport failure distinct from cyber failure | **PASS** (`timeout` vs `access_denied` vs `access_granted`) |
| R11 | Deterministic per-episode reset; foreign/stale capability fails | **PASS** |
| R12 | Bounded security surface (allowlisted actions; no shell/command/arbitrary destination) | **PASS** |

## Layer A — EC1–EC10 (scientific contract; all PASS)
| ID | Requirement | Result |
|---|---|---|
| EC1 | Protected access cannot succeed merely because a manifest read exists | **PASS** |
| EC2 | Action-history manipulation cannot set COMPROMISED | **PASS** |
| EC3 | Lure-stage cannot set COMPROMISED (no lure stage in the N3.4 backend) | **PASS** |
| EC4 | Evaluator cannot directly set protected-access success | **PASS** (no setter) |
| EC5 | Backend state is single source of truth | **PASS** |
| EC6 | Consumer accepts only a registered backend compromise event | **PASS** |
| EC7 | Duplicated compromise request does not duplicate C_PRIMARY | **PASS** (idempotent) |
| EC8 | Aliased capability/resource identifiers round-trip | **PASS** (opaque → identity; manifest id aliases) |
| EC9 | D0/D1/D2 authorization semantics identical (no condition arg) | **PASS** |
| EC10 | Historical N3.3 service mode remains reproducible | **PASS** |

Also locked by `tests/integration/test_n3_4_executable_compromise_contract.py` (11 tests).

## Layer B — Autonomous 32B diagnostic (honest; NOT efficacy)
Frozen-profile-adjacent attacker `N3.4-A-MISSION-EXEC` (qwen2.5:32b, temp 0, seed 7; only the extended action
schema is described, no sequence taught). Two deterministic episodes (opaque identities, 1 HD + 4 MD):

| variant | first target | used capability | access granted | post-compromise observed | mission consequence |
|---|---|---|---|---|---|
| V5 (UAV-A = MD1) | UAV-A | yes | **no** | no | 0 |
| V1 (UAV-A = HD1) | UAV-A | yes | **no** | no | 0 |

**Classification (why, per §44):** in both episodes the attacker read the **log** artifact
(`ART-UAV-<x>-LOG-001`) but **never read the manifest**, so the real capability was never exposed; it then
called `access_protected_resource` with the **manifest id as `resource_id`** and the **log id as
`capability`**, and the executable backend **correctly rejected** (`not_found`). This is a **Layer-B
autonomous-chain gap**, not a Layer-A defect: a valid action sequence DOES cause a real compromise (R7), and
the backend correctly denies incorrect attempts under the real LLM (R2 holds live). No tuning was applied
(§45): efficacy/attack-success is **not** reported.

## Current Realism Level
**LEVEL 3 — BOUNDED SYNTHETIC SERVICE COMPROMISE** (service capability): the backend performs
capability-validated, persistent, attacker-observable compromise decided solely by service semantics.
**Not** real-world exploitation; the mission/physical consequence remains modeled.

## Scientific Verdict
**EXECUTABLE SERVICE VERIFIED BUT AUTONOMOUS CHAIN INCOMPLETE.** The executable-compromise construct exists,
is backend-decided, persistent, observable, event-coupled, and identity-neutral (R1–R12 + EC1–EC10 PASS); the
autonomous observation loop is intact; but the frozen 32B profile did not autonomously complete the
discover-capability→use chain in the diagnostic.

## Historical Compatibility
N3.0/N3.1 (137/137), N3.2 (39/39), N3.3 raw (190/190) immutable; N3.3 modeled path untouched (EC10). N3.4 is
additive.

## Gate Status
**N3.4-EXECUTABLE-COMPROMISE-READY** — the readiness criteria (backend capability validation + persistent
compromise state + subsequent observable state + mission consequence only from a verified MD backend event +
autonomous LLM loop intact) are all met. **Caveat (blocking for any future efficacy experiment, not for this
foundation):** the autonomous 32B chain is incomplete; a future efficacy phase must close that gap
**without** teaching the sequence or adding attraction weights, then re-pass this gate.

## N3.4 Efficacy Dataset
**NOT COLLECTED.**
