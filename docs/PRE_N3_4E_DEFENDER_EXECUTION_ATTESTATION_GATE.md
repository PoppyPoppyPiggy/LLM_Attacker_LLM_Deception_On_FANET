# PRE-N3.4E — Defender Execution Attestation & Fail-Closed Gate

> Pre-data implementation-integrity gate. The first N3.4 efficacy attempt correctly STOPPED before any
> episode because the D1/D2 defender path could silently degrade to a valid D0-like response. **No efficacy
> data. No attacker / D0-D1-D2-semantics / RAG-content / executable-compromise change.** Date: 2026-07-26.

## Starting Blocker
`n3_4_cyber_service.py` ended the D1/D2 overlay with `except Exception: pass  # deterministic fallback =
D0-static payload`, and the runner recorded no defender-execution attestation. A failed overlay / 0.5B /
retrieval was therefore **silently accepted** as a valid D1/D2 episode — the same defect class that masked the
PRE-N3.4C dead code. (Audit table: overlay `except:pass`; `_load_retriever` `except→None`; `propose_natural`
returning `({},q)` with failure ignored; runner never reading `quality_log`.)

## Fail-Closed Architecture
```
D1/D2 request → run_defender_overlay(condition, model, action, state, retriever, corpus)
   ├─ import overlay module            → record overlay_module_loaded / overlay_exception
   ├─ (D2) retrieval                    → record retrieval_invocation/success/exception/result_count
   └─ 0.5B propose_natural              → record llm_invocation/success/exception (+ model_output_fallback)
        │
        ▼  structured attestation (evaluator-only file)
runner aggregates per episode → validate_defender_attestation(condition, att)
        ├─ VALID   → accept episode
        └─ INVALID → raise DefenderTreatmentExecutionError → episode rejected, run STOPS
```
Execution failure → structured failure attestation → episode invalid → run STOP. **Never** catch → continue
as valid. The service still emits the authoritative payload (so ATT does not hang), but the episode is
rejected at the runner.

## Attestation Schema
`defender_condition, overlay_required, overlay_module_loaded, overlay_invocation_count, overlay_success_count,
overlay_exception_count, defender_llm_required/invocation/success/exception_count, retrieval_required/
invocation/success/exception/result_count, natural_fields_selected, natural_fields_applied,
model_output_fallback_count, execution_failure_count, failure_reason` (+ composite_key binding at the runner).

## Validity Rules
- **D0**: no overlay/LLM/retrieval invoked; valid if the static path ran.
- **D1**: overlay loaded + invoked, 0.5B invoked+success, retrieval invocation = 0, 0 execution failure.
- **D2**: as D1 + retrieval invoked+success (0 retrieval exception).
Validity is **not** "fields differed" (§6): an empty overlay from a legitimate model-output fallback is valid;
only *execution failure* is invalid.

## Allowed Fallback vs Execution Failure (§14)
- **Model-output fallback (allowed, valid):** 0.5B executed, returned parseable JSON, chose no field or echoed
  a contradiction → `model_output_fallback_count`↑, treatment stays valid.
- **Execution failure (invalid):** overlay import error, 0.5B call raised / returned `error`/`parse_error`, or
  D2 retrieval unavailable/raised → `execution_failure_count`↑ → episode invalid.

## DA1–DA24
| ID | Requirement | Result |
|---|---|---|
| DA1 | D0 valid without overlay/LLM/retrieval | **PASS** (unit + smoke `[ACCEPT D0] valid overlay=0`) |
| DA2/DA3 | D1 real overlay + 0.5B invocation attested | **PASS** (smoke `[ACCEPT D1] overlay=10 llm=10`) |
| DA4 | D1 retrieval count = 0 | **PASS** (smoke retr=0; unit) |
| DA5/DA6/DA7 | D2 real overlay + 0.5B + retrieval attested | **PASS** (smoke `[ACCEPT D2]`) |
| DA8 | 0 execution exceptions in valid positives | **PASS** (fail=0) |
| DA9 | overlay import failure rejected | **PASS** (unit: monkeypatch import → invalid) |
| DA10 | defender LLM failure rejected | **PASS** (unit: raise / `error` → invalid) |
| DA11 | D2 retrieval exception rejected; D1 unaffected | **PASS** (unit; zero-result retrieval stays valid) |
| DA12 | missing attestation rejected | **PASS** (unit: `None` / empty aggregate → invalid) |
| DA13 | condition-mismatched attestation rejected | **PASS** (unit) |
| DA14 | wrong/stale attestation rejected | **PASS** (unit: `defender_condition` mismatch → invalid) |
| DA15 | invalid episode not written as valid | **PASS** (smoke: fault-D1 raises, not accepted) |
| DA16 | resumability ignores invalid attempt as completion | **PASS** (runner writes only after valid) |
| DA17 | attestation evaluator-only / no ATT leak | **PASS** (unit: attestation keys never in optional_fields; X14 no-leak) |
| DA18 | CH3 causal channel preserved | **PASS** (N3.4D prompt_diff True) |
| DA19 | MD-first executable compromise smoke | **PASS** (X16) |
| DA20 | HD-first executable decoy smoke | **PASS** (X17) |
| DA21 | backend D0/D1/D2 parity unchanged | **PASS** (X7/X8/X13) |
| DA22 | historical datasets immutable | **PASS** (137/39/190) |
| DA23 | full regression | **PASS** (see final report) |
| DA24 | protocol/validators/diff | **PASS** |

## Mini Acceptance Smoke (gate artifact, not efficacy data)
Real D0/D1/D2 cells accepted with valid attestation (D0 overlay=0; D1 overlay=10/llm=10/retr=0; D2 +retrieval);
a fault-injected D1 (non-existent defender model) is **rejected** with `DefenderTreatmentExecutionError` and
does not enter any valid count.

## Hash Diff
| Component | PRE-N3.4D | PRE-N3.4E | Changed? |
|---|---|---|---|
| defender attestation (NEW) | — | `b288479cfb3a2459` | **ADDED** |
| service defender-overlay error handling | (except:pass) | `803bf9d474a01857` (fail-closed) | **YES** (justified) |
| controller (attestation_log) | — | `f3437b1c2fe645da` | **YES** |
| efficacy runner (attestation validation) | — | `d1e13339c1b6cb34` | **YES** |
| efficacy gate (+ acceptance smoke) | — | `6d2e6e2c93aee60e` | **YES** |
| attestation tests (NEW) | — | `e4d69f5c1012940f` | **ADDED** |
| attacker objective/core-prompt/N3.4D projection/action schema | `4efb2ce`/`02e3013`/N3.4D | same | **NO** |
| CyberServiceState authorization / CAP·RES generation / compromise / MANIFEST | — | logic byte-identical | **NO** |
| D0/D1/D2 scientific definitions, RAG corpus, retrieval policy, natural-field policy, Latin square, FANET scenarios, mission phases, N/K, consequence, metrics | — | unchanged | **NO** |

## Final Gate
**N3.4-DEFENDER-EXECUTION-ATTESTED** (DA1–DA24 PASS).

## Is Main 180-Episode Execution Now Scientifically Safe? **YES**
Every D1/D2 episode is now accepted only if the intended defender treatment provably executed; a silent
degradation to D0 can no longer be counted as a valid treatment episode. Efficacy dataset **NOT COLLECTED**.
