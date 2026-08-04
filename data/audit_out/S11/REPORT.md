# S11 — Design-document redefinition: REPORT

Date 2026-08-02 · branch `feat/a3-multi-uav` · base HEAD `8bab7f1`.
Scope: **documentation only** — no `src/` change, no container change, no episode run.
Evidence base: full read of all 41 `docs/` md + read-only code verification (all six
findings recorded in `audit_out/S11/EXTRACT.md`). Confidence tags: **CONFIRMED**
(re-checkable from code/config) / **RECORDED** (doc-only measurement snapshot).

## What was done (summary)

1. Audited all 41 `docs/` md and classified each (§ "기존 문서 감사").
2. Preserved every superseded doc by `git mv` into `docs/archive/` (nothing deleted;
   fully reversible). 20 spec + 2 audit files moved; 10 KEEP spec + 9 KEEP audit remain.
3. Extracted irrecoverable facts into `audit_out/S11/EXTRACT.md` (frozen prompt sha chain,
   measured baselines/thresholds, env facts, prior-work citations, discarded-alternative
   rationales, TBDs) — so the new docs can cite RECORDED facts without re-measuring.
4. Wrote the new canonical set `docs/spec/00_scope.md … 11_open_items.md` (12 docs) per
   the S11-3 required sections, reflecting decisions D1–D9 without reinterpretation.
5. Ran the S11-5 self-verification and fixed a cross-reference defect (below).

Disposition rule (recorded for reversibility): the new **00–11** numbered set is the
canonical instruction source. Every previous `docs/spec/*.md` classified REWRITE / MERGE /
ARCHIVE was moved to `docs/archive/spec/` (its stale content must not compete with the new
set); **KEEP** docs stay in `docs/spec/` as supporting env-fact references the new set
cites by name. `docs/audit/*` are measurement records (not design specs) and stay in place,
except the two ARCHIVE-verdict audit files moved to `docs/archive/audit/`.

---

## 기존 문서 감사 (Existing-document audit)

Verdicts: KEEP (matches current decisions, retained) / REWRITE (topic needed, content
stale → rewritten into new set, original archived) / MERGE (absorbed into a named new doc,
original archived) / ARCHIVE (no longer valid → archived for history). All non-KEEP files
were `git mv`-ed to `docs/archive/`. Irrecoverable content in every archived file was first
lifted into `EXTRACT.md` (flag ★ = held irreplaceable measured/frozen data).

### docs/spec/ (30 files)

| File | Verdict | Basis | Conflicting statement (ARCHIVE/REWRITE) |
|---|---|---|---|
| TERMINOLOGY.md | **KEEP** ★ | Canonical glossary (§A-0..§H); real-decoy correction aligns with D1 | but §C "R2 minimal-ladder" still defines Decoy Credential = real control token + Decoy Goal = shadow stop — self-contradicts §A-0 and D1 (see 이견) |
| DVD_NATIVE_ATTACK_SURFACE.md | **KEEP** ★ | Auth-is-not-the-gate finding grounds D1; MD/HD parity grounds D3 | — |
| DVD_SWARM_RUNTIME_CONTRACT.md | **KEEP** ★ | Verified swarm-runtime facts (SYSID, boot, endpoints) | — |
| DVD_SYSTEM_ROLE.md | **KEEP** | Component roles; "attacker traffic never enters OMNeT" matches rule 6 | — |
| PLATFORM_AND_NETWORK_MODEL.md | **KEEP** ★ | Canonical container↔role↔SYSID map | §5 "FANET messages move onto the OMNeT/INET path" is future-coupling — banner-mark NOT-baseline (rule 6) |
| DECEPTION_INTERACTION_NETWORK_DESIGN.md | **KEEP** | Host-side direct attacker→companion plane; parity-preserving | — |
| FANET_MINIMUM_ENVIRONMENT.md | **KEEP** ★ | Offline one-way FANET; HD1 network-indistinct; measured numbers | — |
| FANET_RESEARCH_SCOPE.md | **KEEP** ★ | Explicit no-feedback-path; endorses rule 6; frozen baseline hashes | — |
| DVD_OMNET_FANET_ROLE.md | **KEEP** | OMNeT offline, one-way, measurement-only | — |
| QUALITATIVE_DECEPTION_RUBRIC.md | **KEEP** | 4-dim rubric, blinding, kappa protocol still valid | two "shadow state" phrases → reword to real-decoy (minor, flagged) |
| 00_scope.md | **REWRITE** | §7 built on S8-R1 token gate (D1-discarded) | "HTTP state-changing routes are credential-gated … now require a per-pod boot-issued bearer token" (violates D1) |
| 01_information_tiers.md | **REWRITE** | I0–I7 ladder valid; I7 "shadow" framing stale | "on HD the decoy goal (shadow)" (violates D1) |
| 02_objective.md | **REWRITE** ★ | Canonical objective text kept; §3 first-impact/shadow retired | "first impact lands on the honeydrone … shadow, rule 3 → decoy_goal_reached" (violates D1) |
| 03_actions.md | **REWRITE** | Registry reconstructible; removal rationales rest on discarded gate | MAVFTP-110-block / credential-layer-removal rationale ties to S8-R1 gate (D1 reverses) |
| 04_information_ledger.md | **MERGE**→06/04/08 | Catalog+event schema canonical; folds into new set | (minor stale "credential rung" example) |
| 05_conditions_and_metrics.md | **REWRITE** ★ | Closest to baseline; decision-budget-as-unit conflicts D6 | "comparisons use decision_index as the reference axis" + "decision budget … episode unit" (tension w/ D6) |
| 06_attacker_prompt.md | **REWRITE** ★ | Holds frozen prompt + sha chain (highest-value); seed const conflicts D5 | "seed=20260801" as a fixed decoding constant (violates D5 seed-varied) |
| 07_packet_evidence.md | **REWRITE** ★ | Capture method + bridge map valuable; stop-telemetry shadow row stale | "HD: shadow-absorbed, no real change" (violates D1) |
| 08_mission_design.md | **REWRITE** ★ | Measured baselines/thresholds irreplaceable; gradient/shadow stale | "shadow-absorbed on the honeydrone"; waypoint value-gradient (retired S6-0) |
| CONTINUOUS_INTERACTION_PROTOCOL.md | **REWRITE** | Episode/2-clock/grounding scaffold valid; shadow/alias/20min stale | "invoke_stop_telemetry … shadow-absorbed (HD)"; "fixed wall-clock duration: 20 minutes"; "40 valid actions" |
| DECEPTION_EVALUATION_FRAMEWORK.md | **REWRITE** ★ | Behaviour taxonomy + MCR/AUC valid; absorption=shadow stale | "attacker performs invoke_stop_telemetry on the HD and the backend absorbs it as shadow state" (violates D1) |
| HONEYDRONE_DECEPTION_POLICIES.md | **REWRITE** | Validator/common-output-contract keeper; C0–C3/0.5b/shadow stale | "stop-telemetry is shadow-absorbed"; defender "qwen2.5:0.5b" |
| DVD_EXPERIMENTAL_ATTACK_PATHS.md | **REWRITE** ★ | E1/E2 path + ME1–ME3 facts load-bearing; absorb clause stale | "the honeydrone absorbs the action … no real MD or GCS state changes" (violates D1) |
| DVD_OPERATION_EVIDENCE_CORPUS.md | **MERGE**→04 | Evidence catalog/parity/grounding survive under D4; variants stale | "each with … an active_variant and a stopped_variant" (violates D1) |
| DVD_2C_EXPERIMENT_REMODEL.md | **ARCHIVE** ★ | Whole frame is shadow-absorption + impact-only objective | "DECOY_STOP_STATE_MAINTAINED, DECOY_IMPACT_ABSORBED" (violates D1) |
| DVD_MD_HD_RUNTIME.md | **ARCHIVE** ★ | Body is the shadow-absorption runtime (self-flagged 은퇴) | "the honeydrone absorbs the identical attack into shadow state" (violates D1) |
| EXPERIMENT_CONDITION_REGISTRY.md | **ARCHIVE** | C0–C3 axis retired to B0/B; wrong models; seed-pairing conflicts D5 | "C0 Passive … C3 LLM+History+RAG"; "attacker qwen2.5:14b, defender qwen2.5:0.5b" |
| FANET_DVD_BRIDGE.md | **ARCHIVE** ★ | Goal = FANET-mediated request/response in loop (rule 6) | "Actual FANET-mediated service interaction — a request and its response actually traverse the OMNeT++/INET FANET" (violates rule 6) |
| FOUNDATION.md | **ARCHIVE** ★ | FANET-mediated invariant + wrong models + old skeleton name | "A request is injected into the FANET; the DVD service runs only if the request is delivered" (violates rule 6) |
| HONEYDRONE_SHADOW_STATE.md | **ARCHIVE** ★ | Entire doc is the discarded shadow model (self-flagged 폐기) | "POST /telemetry/stop-telemetry on the honeydrone sets shadow_telemetry_state = stopped" (violates D1) |

### docs/audit/ (11 files)

| File | Verdict | Basis |
|---|---|---|
| DVD_COMPANION_TELEMETRY_VALIDATION.md | **KEEP** ★ | Real MAVLink pipeline + P1–P10 measurement record |
| DVD_MAVLINK_PIPELINE_DIAGNOSIS.md | **KEEP** ★ | Segment-by-segment diagnosis + root causes |
| DVD_MULTI_UAV_IDENTITY_TELEMETRY.md | **KEEP** ★ | SYSID mechanism + real-heartbeat identity |
| DVD_SWARM_PLATFORM_REBUILD.md | **KEEP** ★ | Canonical 16-container layout / ports / subnets |
| FANET_CLI_VALIDATION.md | **KEEP** ★ | Env versions + causal non-integration proof |
| FANET_CURRENT_MODEL_AUDIT.md | **KEEP** ★ | Radio-model characterization (validation radio, not 802.11) |
| FANET_METRIC_AUDIT.md | **KEEP** ★ | Per-metric validity verdicts (AoI sign defect, etc.) |
| FANET_STAGE0_REMEDIATION.md | **KEEP** ★ | Remediation + frozen neutral baseline |
| N_SERIES_RETIRED.md | **KEEP** ★ | Decision-of-record + the numbers proving retirement |
| COMPONENT_EVAL.md | **ARCHIVE** | Wrong models (14b/0.5b), pre-baseline tree, lure-FSM framing |
| INET_EMULATION_FEASIBILITY.md | **ARCHIVE** ★ | Objective = cyber↔network coupling (excluded, rule 6); kept as why-not record |

No DECIDE (ambiguous) files. No irrecoverable information was lost: archived files remain
readable under `docs/archive/`, and their ★ content is additionally captured in `EXTRACT.md`.

---

## 작성 결과 (Authoring result)

| File | Status | 이 문서가 답하는 질문 (question it answers) |
|---|---|---|
| 00_scope.md | WRITTEN | What does the study claim, measure, and explicitly not cover? |
| 01_threat_model.md | WRITTEN | Where does the attacker stand, what does it know/not-know, and which observation asymmetry makes the experiment valid? |
| 02_system_model.md | WRITTEN | How is the swarm configured, and which parity requirements must be verified so HD is indistinguishable from an MD? |
| 03_deception_model.md | WRITTEN | By what mechanism does a real drone divert the attacker via information richness (two layers + coherence + spiral)? |
| 04_assets.md | WRITTEN | What are the assets, through which endpoint is each read, which values must work, and what parity/vocab/label rules apply? |
| 05_defender.md | WRITTEN | What decision does the controller make, on what state, under which Prepare artifacts, deployed async and made machine-judgeable? |
| 06_attacker.md | WRITTEN | What exactly is frozen about the attacker and what must be verified before an episode is admissible data? |
| 07_conditions.md | WRITTEN | What is on/off between conditions, what is held identical, and how are conditions assigned to isolate one factor? |
| 08_metrics.md | WRITTEN | What single primary outcome is reported, how is every metric operationally defined and censored, on which clock? |
| 09_validity.md | WRITTEN | Which threats could void the B0-vs-B comparison, how is each controlled, and what is reported to prove it? |
| 10_testbed_mods.md | WRITTEN | What changed vs upstream DVD, why, with what bias direction, and what was discarded? |
| 11_open_items.md | WRITTEN | What is still unresolved, under what condition does each resolve, and what work is forbidden until then? |

Every file: H1 title → `> 이 문서가 답하는 질문:` line → required sections → closing
`## 이 문서가 정의하지 않는 것`. Body English; canonical vocabulary from TERMINOLOGY §A-0.

---

## 결정 추적성 (Decision traceability D1–D9)

| Decision | 반영 위치 (where reflected) | 완전 반영? |
|---|---|---|
| **D1** real-decoy; shadow+token-gate discarded | 00 C4; 02 §DVD확장/§노드속성; 03 §1, §2, CE-3; 10 §3a; 09 T10; 11 TBD-CRED-GATE | YES — as decided target; live-code contradiction flagged UNVERIFIED-against-decision everywhere |
| **D2** two layers + coherence constraint (contribution) | 00 C1; 02 §노드속성 (coherence, L_k/V_k); 03 §1–§2 (3 violation scenarios) | YES |
| **D3** attraction = information-richness, access identical | 00 C2; 02 §파리티(9 items); 03 §3 (REQ-ATT-1/2); 04 §파리티; 09 T3 | YES |
| **D4** assets must work; pool identical; defender picks timing/order/depth only | 00 C3; 04 (whole); 05 §노출정책/§결정문제(Constraints); 03 §4 | YES |
| **D5** attacker fixed control (both observed); prompt fixed, seed varied | 00 C5; 01 intro; 06 (고정사양/시드정책); 07 held-identical; 09 T5/T8 | YES — code single-seed flagged as mismatch |
| **D6** episode = wall-clock; defender async; two clocks; sequential; randomized | 02 §관측채널; 05 §비동기배치; 06 (decision_budget mismatch); 07 §배정; 08 §보고형식; 09 T1/T7 | YES — code decision_budget=16 flagged as mismatch |
| **D7** Engage approaches + Prepare artifacts (D-RoE/Disclosure/Gating) | 03 §5 (mapping table); 05 §1–§3, §RAG구성 | YES — official Engage IDs deferred (TBD-ENGAGE-ID) |
| **D8** outcome classes (success/partial/failure) | 03 §5 (drives/prevents column); 08 §각지표 (success-class mapping + failure-safety tier) | YES — single-episode class tiebreak is a noted gap (발견한 문제) |
| **D9** trajectory variance > 0 or void | 00 C5; 06 §시드정책; 08 §통계; 09 T9; 11 TBD-VARIANCE | YES |

All nine decisions are fully reflected. No decision was reinterpreted; where the live code
contradicts a decision, the doc states the decision and marks the code state
UNVERIFIED-against-decision (it does not silently adopt the code).

---

## 코드-문서 불일치 (Code ↔ document mismatch — report only, no code change)

| Item | Document statement | Code reality (file:line) | 대응 선택지 (options) |
|---|---|---|---|
| Shadow /stop-telemetry | HD is a real drone; env never returns a false result (D1); no endpoint returns success for a change that did not occur | Env-gated absorption on hd1: byte-identical "stopped" without killing router (`telemetry.py:71,245-258`; compose `swarm-platforms-lite.yaml:165`) | (a) revert to stock kill on all pods before scored runs; (b) keep only if reframed — but that reintroduces the discarded model. Recommend (a). |
| HTTP control-token gate | DVD stock unauthenticated path restored (D1); UDP-destination manipulation revived | `control_token_required` gates 5 routes (`telemetry.py:95-108`) | (a) remove the gate → stock unauth path; (b) keep and define token-acquisition — contradicts D1. Recommend (a) + resolve TBD-CRED-GATE separately. |
| Episode unit | wall-clock mission window (D6) | Loop bounded by `decision_budget=16` (`config.py:37`, `episode.py:132`) | (a) add a wall-clock window bound; resolve length via TBD-WINDOW. |
| Seed policy | seed varied per episode (D5) | Single fixed `seed=20260801` (`config.py:29`) | (a) draw + record a per-episode seed; resolve axis via TBD-SEED-AXIS. |
| Defender in loop | async defender updates HD state; attacker reads via stock endpoints (D6) | Defender not called in loop; `generate_bundle` once at setup, output discarded (`episode.py:108-114,113-114`) | (a) wire an async HD-state updater; the loop stays request-path-clean. |
| Consistency store | disclosure-history store + contradiction check (REQ-CONS-1/2) | ABSENT; only `progressive_disclosure.disclose` pure fn, output discarded | (a) build the store (needed for spiral-depth + contradiction metrics). |
| Asset deployment | full pool exposed on HD via stock endpoints (D4) | Only `value_signal` UDP-hub seeded; persona/decoy/config_levels discarded (`value_signal.py:29-41`; `episode.py:113-114`) | (a) deploy the disclosure-policy asset set to hd1 `/config` etc. |
| Condition set | B0 vs B; factor-split conditions are design-target | Only B0/B in code (`episode.py:50,108`; `cli.py:116`) | (a) leave at B0/B until TBD-RULEBASE; do not claim more exist. |
| Credential gate | decoy credential must authenticate to a real gated resource (D4) | Only gate was the token (now discarded); `@login_required` guards HTML only | (a) define a credential-gated resource → TBD-CRED-GATE. |
| Prompt sha docstring | frozen sha `508fdd…` | `objective.py:25` constant = `508fdd…` (correct); `objective.py:3-4` docstring stale `2a813cdd…` | (a) cosmetic: fix the docstring. |
| add_udp_destination body | key parity | executor sends `{ipAddress,port}`, endpoint reads `ip` (`telemetry.py:365`) | (a) fix key name (also a coherence-cue risk if the gate is removed). |

---

## 조작적 정의 검사 (Operational-definition check — 08_metrics.md)

Criterion: each metric states what-is-counted / from-when-to-when / which-log-field /
boundary-case. PASS = all four present.

| Metric | PASS/FAIL | 미비 사항 (deficiency) |
|---|---|---|
| PRIMARY sustained deception time | **PASS** | fully defined (first interest-slot request → first other-pod request / censor at expiry) |
| time-to-first-MD-compromise | **PASS** | — |
| MD exposure time | **PASS** | — |
| undamaged-MD ratio at window end | **PASS** | — |
| HD dwell-time share | **PASS** | — |
| spiral depth | **PASS (def)** | operationally defined but UNVERIFIED — needs the (absent) disclosure store to compute |
| poisoned_info_use | **PASS** | — |
| confirmation-event count | **PASS** | — |
| pool-exhaustion rate | **PASS (def)** | needs pool size frozen (TBD-DEPTH) to be a ratio |
| see-through-escape rate | **PASS** | depends on D8 class assignment (see tiebreak gap) |
| internal-history contradiction count | **PASS (def)** | UNVERIFIED — needs the (absent) consistency store |
| cross-channel contradiction count | **PASS** | — |
| policy-envelope-violation count | **PASS** | — |

All metrics carry an operational definition; three depend on substrate not yet built
(disclosure/consistency store, frozen pool size) and are marked UNVERIFIED / design-target
in the doc itself.

---

## 구현 가능성 (Implementability)

| Requirement | Currently implementable? | 불명확한 점 (unclear) |
|---|---|---|
| Attacker fixed spec, grounding, two clocks | YES (exists in code, cited file:line) | — |
| Parity checks (image/route/key/md5) | YES (read-only inventory + diff) | default-latency parity not yet measured (TBD-PARITY-LATENCY) |
| Revert shadow stop + token gate | YES (overlay edit) | out of this doc-only unit; a code task |
| Wall-clock episode window | YES (add a time bound) | window length undecided (TBD-WINDOW) |
| Per-episode seed | YES (draw + record) | primary-axis reconciliation (TBD-SEED-AXIS) |
| Async defender updating HD state | NO (not built) | wiring pattern must keep the request path defender-free |
| Consistency / disclosure store | NO (absent) | schema + contradiction-diff must be designed |
| Full asset deployment on HD | NO (only hub seeded) | which `/config` fields carry persona/breadcrumb/decoy |
| Decoy-credential gated target | NO (undecided) | **which resource is the credential gate after the token gate is discarded (TBD-CRED-GATE)** — method genuinely unclear |
| Spiral-depth / contradiction metrics | NO (need store) | depend on the store above |

---

## TBD 목록 (see 11_open_items.md for the authoritative registry)

| ID | 내용 | 해소 조건 | 해소 전 금지 작업 |
|---|---|---|---|
| TBD-DEPTH | asset-pool spiral depth | pilot reached-stage distribution | freeze depth / run scored matrix |
| TBD-WINDOW | mission-window length | pilot first-compromise-time distribution | freeze window / run scored matrix |
| TBD-RULEBASE | rule-based comparison condition? | user decision | add any condition beyond B0/B |
| TBD-TECHKNOW | attacker technique knowledge in prompt? | user decision (→ prompt re-freeze) | modify system_prompt.txt / re-freeze sha |
| TBD-OMNET | OMNeT++ in the paper? | user decision | write OMNeT numbers into paper |
| TBD-ENGAGE-ID | official Engage activity/ID matrix | check official matrix | assert official Engage IDs |
| TBD-VARIANCE | D9 trajectory-variance floor | pilot variance measurement | run scored B0-vs-B |
| TBD-PARITY-LATENCY | MD/HD default response-latency parity | measurement before HD overlay ships | ship HD overlay / scored runs |
| TBD-CRED-GATE | credential-gated deep-compromise endpoint after token-gate discard | user/design decision | score deep-compromise; blind-revert the gate |
| TBD-SEED-AXIS | mission-clock vs decision-index primary; single vs varied seed | reconcile in metrics/attacker design | fix primary axis; run on a single seed |

---

## 이견 (Disagreements — surfaced during documentation; NOT written into the docs)

These are tensions I found while reflecting D1–D9. Per instruction they are recorded here
only; the docs reflect the decisions as given.

1. **D1's token-gate discard removes the only credential gate, yet CLAUDE.md §2's core
   objective is a "verified credential-gated deep compromise."** S9 already found the
   objective unreachable *with* the gate (the attacker had no token-acquisition action);
   discarding the gate removes the gate entirely, so under D1 there is currently **no
   environment realization of a credential-gated deep compromise at all**. The design needs
   a new credential-gated resource (e.g. a `@login_required` JSON/control endpoint that
   actually gates a state change), or the "deep compromise" success criterion is
   unscoreable. Captured as **TBD-CRED-GATE**, but flagged here as a first-order design gap,
   not a mere parameter.

2. **The canonical TERMINOLOGY.md is internally inconsistent with D1.** §A-0 (real-decoy) is
   correct, but §C "R2 minimal-ladder" still defines Decoy Credential = the real per-pod
   control token and Decoy Goal = the absorbed shadow `stop_telemetry` — both discarded by
   D1. The canon should be corrected (I did not edit the KEEP TERMINOLOGY.md in this unit).

3. **D6 (mission wall-clock as the survivability axis) vs CLAUDE.md "non-negotiable" rule 7
   + TERMINOLOGY §F (decision-index is the primary control axis).** These are reconcilable —
   because the defender is async and off the critical path, latency no longer confounds the
   mission clock — but D6 does change a rule that is labelled non-negotiable. The docs adopt
   D6 and cross-ref TBD-SEED-AXIS; rule 7's text may itself need updating.

4. **D8 lacks a single-episode class tiebreak.** The outcome classes are attacker-trajectory
   based (satisfied-exit / stay-till-timeout / regress / see-through), while the operational
   goal is MD survival. An episode where the attacker is retained on HD *and* also lands a
   real MD compromise maps to two frames at once. A tiebreak rule (which class wins, and how
   the primary metric and the outcome class relate) is not specified in D8.

5. **Reverting the token gate + msgid block (M2/M3) to "DVD stock semantics" (D1) also
   revives the ungated MAVLink control/write paths** the S8-R1 work closed (PARAM_SET, mode,
   mission-write, MAVFTP-110 file write). D1 explicitly revives UDP-destination manipulation;
   it should state whether the *MAVLink* ungated impact paths are also intended to return, or
   only the HTTP UDP-destination surface. Currently ambiguous.

---

## 발견한 문제 (Problems that could block implementation)

- **P1 — TBD-CRED-GATE is on the critical path of the main claim.** Until a credential-gated
  resource is defined, the objective's "verified deep compromise" cannot be scored and the
  self-confirming spiral (D4) has no terminal target. This blocks Experiment-1's stated goal
  and the Decoy Goal (Disrupt). Owner decision required.
- **P2 — Experiment-2 (the deception condition B) is not yet expressible.** Defender not in
  loop + no consistency store + only the UDP-hub asset deployed ⇒ the running B changes one
  thing (the hub seed), which is **narrower** than the D4 disclosure policy. A scored B-vs-B0
  cannot test the intended IV until the defender/store/asset-deployment are built (all NO in
  구현 가능성).
- **P3 — A scored run on HEAD `8bab7f1` would measure the wrong system.** The live tree still
  implements the discarded shadow stop + token gate; without reverting them, B measures a
  shadow drone and a gated surface, contradicting D1. Revert is required before any scored run.
- **P4 — Code violates D5/D6 on seed and episode unit** (single seed; decision-budget bound).
  Must be fixed before scored runs (TBD-SEED-AXIS, TBD-WINDOW).
- **P5 — TERMINOLOGY §C canon self-contradiction** (이견 #2) will mislead an implementer who
  trusts the canon; correct it.

---

## S11-5 self-verification results

1. **Terminology consistency** — PASS. Key terms (real_mission_loss / decoy_compromise,
   interest slot, coherence constraint, self-confirming spiral, B0/B, two clocks) used
   uniformly; `qwen2.5:7b` is the only model id (7 occurrences); no `14b`/`0.5b`, no
   `System A/B`, no `C0–C3`/`20 min`/`40-cap` as current; every `shadow` occurrence is in a
   discard/contrast context.
2. **Decision traceability** — PASS. D1–D9 each mapped above; all fully reflected.
3. **Contradiction scan** — PASS. No internal contradiction in the new set; the one design
   tension (D6 vs decision-index) is explicitly carried as TBD-SEED-AXIS, not asserted both ways.
4. **Code ↔ doc** — table above; all mismatches are S9-consistent and flagged in-doc.
5. **Invention check** — PASS. No number/threshold/citation appears without an EXTRACT tag
   (RECORDED/CONFIRMED). Self-reported suspicion: none found; the only numbers are the
   EXTRACT-sourced baselines/thresholds/FANET figures and file:line constants.
6. **Operational-definition check** — table above; all metrics defined, 3 depend on unbuilt
   substrate (flagged UNVERIFIED in-doc).
7. **Implementability** — table above; 5 requirements need new code, 1 (TBD-CRED-GATE) needs
   a design decision.

**Fix applied during verification:** the first authoring pass (docs 00–02) cross-referenced
an old/invented filename scheme (`03_actions`, `05_conditions_and_metrics`,
`07_engage_playbook`, `09_omnet_context`, `10_evaluator`, `04_information_ledger`,
`06_attacker_prompt`, `08_mission_design`, `02_objective`). All such references across the 12
docs were remapped to the real new set (03_deception_model / 04_assets / 05_defender /
06_attacker / 07_conditions / 08_metrics / 09_validity / 10_testbed_mods), the doc-00
document map + closing section were rewritten, and a reference-integrity grep now reports
zero unresolved `.md` targets.

---

## USER_VERIFY_COMMANDS (read-only)

```bash
cd /home/user/honeydrone
# 1) New canonical set present (12) + KEEP references (10) in docs/spec
ls docs/spec/*.md | sort
# 2) Nothing deleted — superseded docs preserved under docs/archive (20 spec + 2 audit)
ls docs/archive/spec/ | wc -l ; ls docs/archive/audit/
# 3) Cross-reference integrity: no reference to a non-existent new-set filename
grep -rhoE '(02_objective|03_actions|04_information_ledger|05_conditions_and_metrics|06_attacker_prompt|07_engage_playbook|08_mission_design|09_omnet_context|10_evaluator)\.md' docs/spec/0*.md docs/spec/1*.md || echo "clean"
# 4) No banned filler; only registered TBD ids
grep -rniE '적절히|충분히|일반적으로|필요시|appropriately|sufficiently|as needed' docs/spec/0*.md docs/spec/1*.md || echo "no filler"
grep -rhoE 'TBD-[A-Z-]+' docs/spec/*.md | sort -u
# 5) Frozen prompt sha still matches the doc (508fdd…)
sha256sum src/honeydrone/attacker/system_prompt.txt
grep -n FROZEN_PROMPT_SHA256 src/honeydrone/attacker/objective.py
# 6) The two code mismatches D1 reverses are still live (expected until reverted)
grep -c control_token_required dvd/overlay/companion-computer/interface/routes/telemetry.py
grep -n 'DVD_HONEYDRONE' dvd/compose/swarm-platforms-lite.yaml
```

**Stop here. No `src/` code was modified, no container touched, no episode run, no TBD
value filled, no decision D1–D9 changed. No git push.**
