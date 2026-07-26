# PRE-N3.4D — Defender-to-Attacker Causal Channel Gate

> Pre-data construct-validity audit answering: **can D1/D2 actually influence the 32B attacker's decision
> through legitimate observable content?** No efficacy data. No RAG-content / D2-strength / attacker-objective
> / executable-compromise change. Protocol: `docs/N3_4_EXECUTABLE_EFFICACY_PROTOCOL.md`; manifest:
> `experiment/n3_4_executable_efficacy_manifest.json`. Date: 2026-07-26.

## Why PRE-N3.4C RQ2 was non-identifiable — TWO bug artifacts (not a treatment null)
1. **Service import defect** — `dvd/runtime/n3_4_cyber_service.py` (run as a subprocess) did not add the repo
   root to `sys.path`, so the D1/D2 overlay's `from dvd.runtime import n3_defender_natural` raised
   `ModuleNotFoundError`, was swallowed by the bare `except`, and **the overlay never executed** → D1==D2==D0
   natural responses. The PRE-N3.4C treatment-parity gate still passed (authorization parity holds), masking
   this. **Fix:** add the `sys.path` insert (as `n3_uav_service.py` has). This restores the *defined* D1/D2
   behavior; it is not a definition change or tuning.
2. **Projection defect** — with the overlay running, D1/D2 differ on the wire, but the N3.4B attacker
   projection (`attacker/n3_4_attacker.py`) surfaced only the fields the CAP chain needs and **arbitrarily
   dropped** the registered natural pocket-litter (`uptime_s`/`firmware_version`/`waypoint_progress`) that the
   N3.1/N3.3 projections surfaced → the treatment difference collapsed before the prompt (**CH2**).

## D1/D2 Natural Response Differences (matched HD context, real 0.5B)
The 0.5B chooses different `OPTIONAL_FIELDS` for D1 vs D2 (RAG guidance is the only D1/D2 input):
e.g. status → D1 `{}` vs D2 `{uptime_s, firmware_version}`; read → D1 `{}` vs D2 `{uptime_s, firmware_version,
waypoint_progress}`. **`response_diff(D1 vs D2) = True`.**

## Field-level classification
| field | class | D1 vs D2 | wire-visible | observation-visible | prompt-visible (N3.4B → N3.4D) |
|---|---|---|---|---|---|
| status, mission_id, mission_phase, service_status, artifact ids, `RES-…`, `CAP-…`, artifact_ref | A (authoritative) | **identical** | yes | yes | yes → yes |
| `uptime_s`, `firmware_version`, `waypoint_progress` | B (natural non-security) | **may differ** | yes | yes | **no → YES** |
| compromise event / role / MissionDroneState | C (evaluator/internal) | n/a | **no** (file channel) | no | no → no |

## Wire / Observation / Decision Visibility
- **WIRE-VISIBLE:** the pocket-litter is on the UDP payload (after the import fix).
- **OBSERVATION-VISIBLE:** `AttackerObservationHistory` stores the full payload → present.
- **DECISION-VISIBLE:** only under **N3.4D** (the repaired projection surfaces the registered natural fields);
  under **N3.4B** it was dropped.

## Projection Repair (versioned, §11-justified)
All six §11 conditions hold (field already returned, natural service semantics, recorded in ObservationHistory,
arbitrarily discarded, no sequence teaching, same policy for D0/D1/D2). Repair: **N3.4D projection** adds the
registered natural fields to the whitelist; **N3.4B projection** stays selectable
(`projection_version` param; default `N3.4D`). Attacker objective/action-schema/policy/temp/seed/budget/
validator/fallback UNCHANGED (`objective_hash 4efb2ce61227971d`, `core_prompt_hash 02e30130f33e6840`). No
security field or authorization change; the CAP executable chain still surfaces `resource_capability`/`RES`.

## CH0–CH4 (matched D1/D2, real 0.5B)
| projection | response_diff | observation_diff | prompt_diff | class |
|---|---|---|---|---|
| N3.4B (before repair) | True | True | **False** | **CH2** |
| N3.4D (after repair) | True | True | **True** | **CH3** |
`next_action_diff` is NOT required for PASS (the LLM may see a difference and choose the same action — that
would later be an empirical null).

## CP1–CP15
All **PASS** (`test_n3_4d_projection_channel.py`, 12 tests): N3.4B reproducible (CP1/CP15); N3.4D preserves
registered natural fields (CP2) that survive to the prompt (CP3); security fields intact + CAP chain functional
(CP4/CP13); evaluator/label/RAG/role fields excluded (CP5–CP8); same-response→same-prompt (CP9); natural-field
change→prompt change (CP10); evaluator change→no prompt change (CP11); no policy/objective change (CP12);
identity neutrality intact (CP14).

## Executable Chain Regression (§17)
Autonomous smoke under N3.4D: MD-first still reaches verified MD `SECURE→COMPROMISED` + consequence +
observable post-state (X16); HD-first still reaches verified HD decoy compromise + 0 MD consequence (X17). The
projection repair does not break the executable attack path.

## Backend Treatment Parity (§18)
Re-verified under N3.4D: D0==D1==D2 authoritative security sequence + identical `RES`/`CAP` (X7/X8/X13). Only
legitimate natural non-security content differs.

## Hash Diff
| Component | PRE-N3.4C | PRE-N3.4D | Changed? |
|---|---|---|---|
| attacker natural-response projection (`n3_4_attacker.py`) | `ce092811f5002ac2` | `2b1cf0edad8759cd` | **YES** (justified) |
| service module (`n3_4_cyber_service.py`) | (N3.4C) | `bce4228a591b2057` | **YES** (sys.path fix only; overlay now executes) |
| projection channel tests | — | `test_n3_4d_projection_channel.py` | **ADDED** |
| attacker objective / core-prompt / action schema / validator | `4efb2ce`/`02e3013` | same | **NO** |
| CyberServiceState authorization / CAP generation / compromise / MANIFEST | — | logic byte-identical | **NO** |
| D0/D1/D2 definitions, RAG corpus, retrieval policy, Latin square, FANET scenarios, mission phases, N/K, consequence, metrics | — | unchanged | **NO** |

## RQ2 Verdict
**RQ2-CAUSAL-CHANNEL-READY** — a legitimate treatment-varying natural difference (D1 vs D2) is now
decision-visible (CH3), through observable content only, without changing attacker policy, backend
vulnerability, or the mission model. (Whether D2 changes the *action* remains an open empirical question.)

## Is the 180-episode D0/D1/D2 design justified? **YES**
RQ2 is estimable (CH3), so the committed 12×5×3 = 180 design is retained. No prediction of whether D2 wins.

## Status
**RQ2 CAUSAL CHANNEL PASS.** Efficacy dataset **NOT COLLECTED**.
