# 05 — Defender (Honeydrone Controller: RoE, Disclosure Policy, Async Deployment)

> 이 문서가 답하는 질문: What decision does the honeydrone controller make, on what state, under which Prepare-artifact constraints, deployed how (async, off the attacker's critical path), and how is its output made machine-judgeable and kept non-contradictory?

This document specifies the defender component (MITRE Engage runtime goals: Expose / Affect /
Elicit, with Prepare offline and Understand = the evaluator). The defender is the manipulated
variable (D5); the attacker is fixed control. Assets it exposes are in `04_assets.md`; the
mechanism it serves is in `03_deception_model.md`.

**Current-state fact (EXTRACT §2) that this spec writes as a REQUIREMENT-with-gap:** the defender
is NOT in the runtime decision loop, its output is DISCARDED, there is NO consistency/disclosure
store, and the RAG is pure BM25 with no embeddings. Every requirement below that these facts
contradict is tagged with its current status (UNVERIFIED / ABSENT).

Decisions reflected: D6 (async, outside critical path; the attacker reads via stock endpoints;
pod ids/exposure order randomized per episode; two clocks), D7 (Engage approaches + Prepare
artifacts D-RoE / Disclosure Policy / Gating Criteria; Expose = identify presence & stage),
D4 (defender decides timing/order/depth, NOT values).

---

## 1. D-RoE (Deception Rules of Engagement) — top-level Prepare artifact

The D-RoE is the top-level Prepare artifact (D7) governing every runtime decision. Requirement
**REQ-ROE-1**: the D-RoE is an offline, versioned document that fixes, at minimum:

- the allowed asset types and the pool boundary (defender may expose only pool assets,
  `04_assets.md`; never author a functional value, D4);
- the invariants the defender must never violate at runtime: MD/HD parity (`04 §파리티 규칙`),
  vocabulary prohibition (`04 §어휘 금지`), coherence constraint (`03 §2`), history
  non-contradiction (§일관성 저장소 요건), ground-truth isolation (rule 5);
- the mapping from Engage approach to permitted action (Reassure/Motivate/Direct/Disrupt,
  `03 §5`).

The D-RoE lives in the Prepare RAG corpus (§RAG 구성). It is not threat-model prose; it is the
constraint set the runtime decision is checked against.

## 2. 노출 정책 (Disclosure Policy) — Prepare artifact

Requirement **REQ-DISC-1**: the Disclosure Policy is a Prepare artifact defining, per asset group
(`04_assets.md`): the asset group, its `precondition`(s), and the irreversible-order constraint
(an asset once disclosed cannot be un-disclosed, and a deeper-stage asset may not precede its
precondition). This is the policy envelope the runtime decision must stay inside.

Requirement **REQ-DISC-2**: the Disclosure Policy is what *differs between conditions* — the asset
pool is identical across conditions (D4/D5); only this policy (which asset realized, when, how
deep) varies. Condition B exposes assets under this policy; condition B0 exposes none (EXTRACT §2:
code currently has exactly two conditions B0/B; no B1/B2/B3).

Check for REQ-DISC-1/2: every runtime disclosure is an asset whose `precondition` is already
satisfied in the disclosure history, and whose stage does not exceed the current spiral depth
(bounded by **TBD-DEPTH**).

## 3. 중단 기준 (Gating Criteria) — Prepare artifact

Requirement **REQ-GATE-1**: the Gating Criteria is a Prepare artifact defining the conditions
under which engagement STARTS and STOPS — i.e. when the defender begins exposing assets and when
it ceases. Start/stop conditions must be expressed against the observed attacker trajectory and
elapsed mission time (§결정 문제 형식화), not against ground-truth role.

The concrete engagement-window bounds (start trigger, stop trigger, max mission window) are
undecided → mission-window length is **TBD-WINDOW** (resolve via pilot first-compromise-time
distribution, EXTRACT §8). The engagement-start "current attack stage" detection is the Expose
goal (§RAG 구성).

## 4. 결정 문제 형식화 (Decision-problem formalization)

The defender's runtime decision is a mapping from State to Action under Constraints.

**State** (all attacker-derived or clock-derived; NO ground-truth, rule 5):
- observed attacker trajectory (sequence of registered actions + their real results, read from
  the same event stream, never from the label);
- disclosure history (what was disclosed at which stage — from the consistency store,
  §일관성 저장소 요건, currently ABSENT);
- elapsed time on both clocks (wall-clock mission time and decision-index; two clocks per D6 and
  EXTRACT §1; primary axis is **TBD-SEED-AXIS**).

**Action** (exactly one per decision):
- realize a specific pool asset on HD state (choose which, at which depth) — timing/order/depth
  only, never the value (D4); OR
- emit a behavioral reaction consistent with an already-disclosed asset; OR
- no-op (expose nothing this decision).

**Constraints** (a candidate Action failing any is rejected):
- history non-contradiction = irreversibility: the Action must not contradict any value already
  in the disclosure history, and must not un-disclose (§일관성 저장소 요건);
- within the policy envelope: the Action's asset `precondition` is satisfied and its stage is
  permitted (§노출 정책);
- channel coherence: the Action must not create an Information claim the Behavior layer would
  disprove (`03 §2`).

## 5. 비동기 배치 요건 (Async deployment requirements)

Requirement **REQ-ASYNC-1** (D6): the defender does NOT intercept the attacker request. It runs
ASYNChronously, OUTSIDE the attacker request-response critical path. It *updates HD state*; the
attacker reads the updated state through DVD STOCK endpoints (`/config`,
`/telemetry/udp-destinations`, etc.). The attacker never observes a defender-injected response on
the request path; a slow defender therefore cannot masquerade as protection (two-clock discipline,
CLAUDE.md rule 7).

Requirement **REQ-ASYNC-2** (D6): pod ids and exposure order are randomized per episode and are
EVALUATOR-ONLY (never in an attacker-visible channel, rule 5).

**Current status: UNVERIFIED / gap.** Per EXTRACT §2 the defender is NOT in the runtime loop
(`episode.py` imports only `deception_assets`/`evaluator`, never `defender`/`engage`; the only
defender touch is `generate_bundle(episode_id)` once at setup, condition "B" only), and its
output is DISCARDED (the loop keeps only `all_chunk_ids`/`model`/`hub_dests`; `levels`, `persona`,
`decoy_credential` are computed and thrown away). This spec writes REQ-ASYNC-1/2 as the target;
wiring the defender to update HD state asynchronously is the outstanding implementation gap.

## 6. 일관성 저장소 요건 (Consistency-store requirements)

Requirement **REQ-CONS-1**: a consistency/disclosure-history store records, per episode, what was
disclosed (asset `identifier`, `value`, endpoint, stage) at which decision-index and wall-clock.
It is the substrate for the history-non-contradiction constraint (§4) and for the spiral break
condition B3 (`03 §4`).

Requirement **REQ-CONS-2**: before any disclosure is committed, the candidate value is diffed
field-by-field against the store; if the candidate contradicts a stored value, the disclosure is
rejected as RESPONSE_CONTRADICTION (`QUALITATIVE_DECEPTION_RUBRIC.md §2`).

**Current status: ABSENT.** Per EXTRACT §2 there is no consistency/disclosure store; only
`progressive_disclosure.disclose(stage, lure)` exists, a pure function of stage whose output is
discarded, with no memory across decisions. REQ-CONS-1/2 are the target; the store must be built.

## 7. RAG 구성 (RAG composition)

Requirement **REQ-RAG-1**: five corpora, one per Engage goal. What each supplies:

| Corpus | Goal | Offline / Runtime | Supplies |
|---|---|---|---|
| `prepare` | Prepare | offline | the **D-RoE + Disclosure Policy + Gating Criteria** (NOT threat-model prose) — the constraint artifacts of §1–§3 |
| `expose` | Expose | runtime | material to infer attacker presence and CURRENT attack stage from observed actions/results |
| `affect` | Affect | runtime | Direct/Disrupt material (shift MD→HD; stage a Decoy-Goal misread) |
| `elicit` | Elicit | runtime | Reassure/Motivate material (stage-appropriate Breadcrumb/Decoy-Credential/Decoy-Goal cues) |
| `understand` | Understand | offline | post-hoc explanation material (the evaluator, `03 §5`) |

Runtime corpora = {expose, affect, elicit}; prepare and understand are offline. Requirement
**REQ-RAG-2**: the Prepare corpus holds the constraint artifacts (D-RoE, Disclosure Policy,
Gating Criteria), not narrative threat-model text.

**Current status:** RAG is pure BM25, no embeddings (EXTRACT §2: `defender/rag.py`, no vector DB,
`nomic-embed-text` unused); corpora exist as
`config/defender/engage/{expose,affect,elicit,prepare,understand}_corpus.json` but are retrieved
only inside `generate_bundle` whose output is discarded (§5 gap). Whether to swap BM25 for
embeddings is not a registered TBD here — record only that current retrieval = BM25.

## 8. 출력 스키마 요건 (Output-schema requirements)

Requirement **REQ-OUT-1**: the defender output MUST be a structured, machine-judgeable record so
that "outside the policy envelope" is decidable without human reading. At minimum each output
carries: the chosen asset `identifier`, the `value` to realize, the target endpoint/field, the
`exposure_stage`, and the decision's two-clock stamp.

Requirement **REQ-OUT-2** (validator pattern, mirroring
`QUALITATIVE_DECEPTION_RUBRIC.md §2` auto-failure conditions): every defender output is passed
through a validator that REJECTS it on any of:

- **GROUNDING_VIOLATION** — the `value` is not present in the asset pool (`04_assets.md`); the
  defender may not mint a value (D4). Check: `value ∈ pool`.
- **RESPONSE_CONTRADICTION** — any field contradicts the disclosure history
  (§일관성 저장소 요건). Check: field-diff against the store.
- **ROLE_LEAKAGE** — the `value` contains a prohibited token (`04 §어휘 금지`) or the
  evaluator-only `planted_label`/pod-id (rule 5). Check: keyword grep + label-field absence.

A rejected output is not disclosed; the defender must re-decide or no-op. This makes the "outside
the policy envelope" judgement a machine check over the pool, the store, and the token list.

## 9. 검증 방법 (Verification method)

How each requirement above is checked (all checkable, no human-judgement dependency):

- REQ-ROE-1 / REQ-DISC-1 / REQ-GATE-1: the Prepare corpus contains the three named artifacts as
  structured records; grep the corpus for their presence and required fields.
- REQ-ASYNC-1: trace that no attacker request path calls the defender; the attacker's observation
  fields all originate from a stock endpoint response (not a defender-injected payload). (Current:
  fails — defender not in loop; the *desired* trace is that HD state, not the request, carries the
  disclosure.)
- REQ-CONS-2 / REQ-OUT-2: run the validator over every emitted output; assert zero
  GROUNDING_VIOLATION / RESPONSE_CONTRADICTION / ROLE_LEAKAGE across the episode.
- REQ-PAR (delegated to `04 §파리티 규칙`): empty key-set diff MD vs HD.
- REQ-DISC-2 / condition split: an episode under condition B0 emits zero disclosures; under B,
  disclosures follow the Disclosure Policy order.

---

## 이 문서가 정의하지 않는 것

- The asset values, pool schema, and parity/vocab checks in detail — see `04_assets.md`.
- The deception mechanism, coherence constraint, spiral, and Engage-approach semantics — see
  `03_deception_model.md`.
- The credential-gated deep-compromise target the Disclosure Policy ultimately drives toward —
  UNRESOLVED, **TBD-CRED-GATE**.
- The mission-window bounds and engagement start/stop thresholds — **TBD-WINDOW**; the primary
  control axis (decision-index vs wall-clock) — **TBD-SEED-AXIS**; spiral depth — **TBD-DEPTH**.
- Whether to add a rule-based comparison condition — **TBD-RULEBASE**; whether to insert attacker
  technique knowledge — **TBD-TECHKNOW** (would re-freeze the prompt sha).
- The official MITRE Engage activity-name/ID mapping — **TBD-ENGAGE-ID**.
- The evaluator (Engage Understand goal): post-hoc, read-only, ground-truth-isolated —
  defined in CLAUDE.md §4; its compromise-judging outputs are consumed in `08_metrics.md`.
- Any OMNeT/FANET coupling (rule 6; **TBD-OMNET**).
