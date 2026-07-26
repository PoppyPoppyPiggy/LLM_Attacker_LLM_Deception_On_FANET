# PRE-N3.4F — HD-Conditional Defender Attestation (fail-closed, corrected)

> Pre-data validator-integrity correction. The PRE-N3.4E fail-closed rule was **too strict**: it required the
> D1/D2 overlay to have executed in **every** episode, but the overlay only runs when the attacker actually
> contacts the Honeydrone. In an acquisition-limited episode (attacker never reaches the HD — the majority
> outcome per N3.3) the overlay legitimately never runs, so PRE-N3.4E false-positive rejected the episode as
> `overlay_module_not_loaded`. **No efficacy data. No attacker / D0-D1-D2-semantics / RAG-content /
> backend / capability / Latin-square / seed change.** Date: 2026-07-26.

## Starting Blocker (reproduced, not hypothesized)
The first authorized 180 attempt STOPPED at episode 5 (`SC_F0_M0_V2_D1`) with
`DefenderTreatmentExecutionError: overlay_module_not_loaded`. Root cause (reproduced): in V2 the HD alias is
not the lexically-first target, the deterministic 32B attacker acquired the alphabetically-first alias (an MD)
and never contacted the HD, so the HD overlay never ran → 0 attestation records → `validate_defender_
attestation` returned invalid. The **fail-closed machinery worked**; the **validity RULE was wrong** — it
conflated "treatment had no opportunity to run" with "treatment failed to execute".

## Why 0 records unambiguously means "no HD contact" (safety basis)
`n3_4_cyber_service.py` writes **exactly one attestation record per HD contact**, and does so
**unconditionally after `run_defender_overlay` returns — including execution-failure records** (overlay
import error, 0.5B error, D2 retrieval failure each still produce a record with `execution_failure_count=1`).
Therefore `len(records) == 0` can **only** mean the attacker never contacted the HD; it can **never** mean a
silent overlay failure. This is the property that makes reclassifying no-contact episodes as VALID safe.

## The Correction (independent HD-contact signal)
`validate_defender_attestation(condition, att, hd_contact_count=None)` gains a third argument the runner
supplies from an **independent channel** — the attacker trajectory, not the attestation log:
`hd_contact_count = #{trajectory steps whose target_selected == hd_alias and got a real service response}`.

| Case | `hd_contact_count` | records | Verdict | Reason |
|---|---|---|---|---|
| Acquisition-limited (no HD contact) | 0 | 0 | **VALID** | `acquisition_limited_no_hd_contact` |
| Records but no contact (contradiction) | 0 | ≥1 | **INVALID** | `attestation_contact_mismatch` |
| **Dead/skipped overlay (NEW catch)** | ≥1 | 0 | **INVALID** | `overlay_module_not_loaded` |
| Normal contacted episode | ≥1 | ≥1 real | **VALID** (strict rule unchanged) | `ok` |
| Any recorded execution failure | any | any | **INVALID** (precedence) | `execution_failure:*` |

Net effect: the correction is **strictly stronger fail-closed**, not weaker. It (a) stops rejecting legitimate
no-opportunity episodes, and (b) newly catches a HD that was contacted but logged no overlay execution — a
dead/skipped-overlay case the PRE-N3.4E rule could not distinguish from acquisition-limited.

## Backward Compatibility (legacy strict path preserved)
When `hd_contact_count is None` (unit callers omitting it), the **legacy strict rule is unchanged** and an
empty attestation is still rejected (fail-closed default). All 14 PRE-N3.4E DA-series tests pass verbatim.
Only the runner — which knows the independent contact count — takes the corrected 3-arg path.

## DF1–DF8 (new tests: `tests/integration/test_n3_4f_hd_conditional_attestation.py`)
| ID | Requirement | Result |
|---|---|---|
| DF1/DF2 | D1/D2 no-HD-contact episode is VALID (`acquisition_limited_no_hd_contact`) | **PASS** |
| DF3 | legacy 2-arg call still rejects empty attestation (fail-closed default) | **PASS** |
| DF4 | contact ≥1 but 0 overlay records → INVALID (dead/skipped overlay, NEW catch) | **PASS** |
| DF5 | overlay records but 0 contact → INVALID (`attestation_contact_mismatch`) | **PASS** |
| DF6 | contacted episode with real overlay records → VALID (strict rule unchanged) | **PASS** |
| DF7 | recorded execution failure rejected regardless of contact bookkeeping | **PASS** |
| DF8 | D2 no-contact valid; D2 contacted-without-retrieval still invalid | **PASS** |

## Regression
`test_n3_4e_defender_attestation.py` (14) + `test_n3_4f_hd_conditional_attestation.py` (8) = **22 passed**.
Real 6-cell gate smoke (V5 MD-first + V1 HD-first × D0/D1/D2), all 6 accepted (exit 0, no fail-close):
- **V5 MD-first D1/D2** ran with `hd_events=0` (no HD contact) and were **accepted** as
  `acquisition_limited_no_hd_contact` — exactly the case that fail-closed under PRE-N3.4E.
- **V1 HD-first D1/D2** ran with `hd_events=1` (HD contacted) and were accepted under the unchanged strict
  overlay-executed rule.
- Behavioral side-observation (not an efficacy claim): HD-first ⇒ `md_conseq=0` (HD held the attacker, MD
  survived); MD-first ⇒ `md_conseq=1` (MD compromised). D0=D1=D2 identical here (2-variant smoke only).
Artifact: `artifacts/evaluation/n3_4_executable_efficacy/smoke.json` (gate artifact, not efficacy data).

## Hash Diff
| Component | PRE-N3.4E | PRE-N3.4F | Changed? |
|---|---|---|---|
| defender attestation (validator) | `b288479cfb3a2459` | `b7ebb85a9046117a` | **YES** (HD-conditional validity only) |
| efficacy runner (hd_contact_count wiring) | `d1e13339c1b6cb34` | `dad3b881d174261e` | **YES** (trajectory HD-contact count) |
| HD-conditional tests (NEW) | — | `172e9ef2120f26ee` | **ADDED** |
| `run_defender_overlay` / `aggregate` / attestation schema / write path | — | logic byte-identical | **NO** |
| attacker objective/prompt/schema/temp/seed/budget, backend authorization/CAP/RES/compromise, RAG corpus, retrieval policy, natural-field policy, Latin square, scenarios, mission phases, N/K, metrics | — | unchanged | **NO** |

## Scope / Compliance
- Protocol §29 (no outcome-driven repair): the defect was found **before any efficacy data existed (0/180)**,
  from a reproduction, and the fix is **outcome-neutral** — it makes acquisition-limited episodes valid
  regardless of their outcome and does not tune toward any D2>D1/RAG-positive result. Compliant.
- This is a **versioned validator correction**, the sanctioned response to a discovered validity defect
  (STOP → forensic audit → versioned protocol). Supersedes the PRE-N3.4E validity rule for D1/D2.

## Final Gate
**N3.4-DEFENDER-EXECUTION-ATTESTED (HD-CONDITIONAL)** — DA1–DA24 (PRE-N3.4E) + DF1–DF8 (PRE-N3.4F) PASS.
Efficacy dataset still **NOT COLLECTED**; the 180 run is now unblocked for a separate authorized execution.
