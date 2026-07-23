# PRE-N2-15 Architecture / Technical Debt / Experimental Integrity Audit

> **Audit register — not a numbered research phase document.** Purpose: freeze a trustworthy
> architecture before the first Attacker × Defender factorial (A0/A1 × H2/H3/H4). Audit/fix changes
> are left **uncommitted** for review; N2-14 was committed first (`56f5036`). No attacker/defender
> prompt, policy, belief, decision, response, or retrieval weight was tuned. Date: 2026-07-23.

## Audit Status

**PRE-N2-15 AUDIT = READY (with COMMON-ENGINE-REQUIRED)** — the committed architecture is clean and
factorial-*capable*: no correctness defect, no ground-truth leakage, no state-ownership violation, no
N2-2 bypass, deterministic pipelines, consistent metric/hash infrastructure, and a machine-checked
six-cell factor-difference proof. **N2-15 may not begin execution** until it satisfies the two entry
criteria in *N2-15 Entry Criteria* below (build a shared factorial engine; resolve the defender-effect
pathway). Those are N2-15 *construction/design* tasks precisely specified by this audit — not defects
in committed code, and deliberately **not** fixed here (fixing them would implement N2-15 and/or change
mechanism behaviour).

**DVD/OMNeT/FANET INTEGRATION = PASS.**

## Baseline / N2-14 Commit

- N2-14 committed as `56f50365c52818f3acb2d373eddab6b54261a1e3` (`test: add controlled attacker llm
  evaluation`); PROJECT_STATE recorded in `2bf1d7e`. All 14 N2-14 manifest hashes verified against
  current files; A0/A1/prompt/objective/H3 frozen; raw-vs-effective separated; progress uses the
  committed `AttackProgressState`; NOT_REACHED explicit; all actions via N2-2; no ground-truth leak.
- Regression at audit close: **524 tests pass** (515 baseline + 9 new factor-difference checks);
  repo validator exit 0; overlay verifier PASS; `git diff --check` clean; upstream pristine
  (`d757a31…`); jsonschema 4.10.3 present.

## Architecture Snapshot (reconstructed from code, not old docs)

```
Experiment runner (per phase; N2-15 will need a shared engine)
   ├─ Attacker mechanism
   │    A0  attacker/attacker_llm_validator.a0_next_action  (decide→recon ladder; 0 tokens)
   │    A1  attacker/attacker_llm.propose_action → attacker_llm_validator.validate_and_decide (+A0 fallback)
   │        → both emit (action, target, params) → the SAME executor:
   │  N2-2  attacker/att_action.Pipeline.submit   (SOLE execution path; schema→action→target→param→
   │        precondition→budget→runtime-map→execute → AttackActionResult)
   │        transport: attacker/att_runtime.BoundedNetworkExecutor  (only socket I/O)
   │        modeled surface: dvd/runtime/uav_artifact_service.ArtifactService (in-process; strips truth)
   │  Evidence   attacker/evidence_history.EvidenceHistory  (append-only source of truth)
   │  Operational  evidence_history.reduce()   (pure derived view)
   │  Belief     attacker/belief_state.build_belief_state   (pure; versioned policy)
   │  Decision   attacker/decision_state.decide   (pure; versioned policy; target+plan)
   └─ Defender mechanism  (currently observational — see Class A design gate)
        Honeydrone state  dvd/runtime/honeydrone_state.HoneydroneController  (SOLE deception owner)
        H2  stateful deterministic          → defender_response_selector.select(ctx, {}, policy)  (G0-equiv)
        H3  retrieval-conditioned det.       → defender_retrieval.Retriever + defender_response_selector.select(ctx, families, policy)
        H4  retrieval-grounded LLM           → defender_llm.propose_response → defender_llm_validator.validate_and_decide (+H3 fallback)
        FANET/impairment (offline, evaluator-side): SITL trajectory → OMNeT++/INET → generate_impairment_schedule.py
             → artifacts/impairment/*.json → dvd/runtime/impairment_proxy.py → ATT-visible timeout evidence only
```

## Component Ownership Map

| Component | Canonical file | State owner | Mutable? | Behaviour config | Callers |
|---|---|---|---|---|---|
| N2-2 executor | `attacker/att_action.py` | in-pipeline `AttackState` (per run) | yes | `action_registry.json` | all runners |
| Transport | `attacker/att_runtime.py` | `BoundedNetworkExecutor` | yes | `att_targets.json` | executor |
| Evidence (source of truth) | `attacker/evidence_history.py` | **sole** | append-only | — | belief/decision read |
| Operational/Belief/Decision | `evidence_history.reduce`, `belief_state.py`, `decision_state.py` | derived (pure) | no | `belief_policy.json`, `decision_policy.json` | runners |
| A0 selector | `attacker_llm_validator.a0_next_action` | — | no | `decision_policy.json` | runners |
| A1 planner + validator | `attacker_llm.py`, `attacker_llm_validator.py` | — | no | `attacker_llm_policy.json`, prompt, proposal schema | runners |
| Deception state | `dvd/runtime/honeydrone_state.py` | **sole** (`HoneydroneController`) | yes | `honeydrone_deception_policy.json` | artifact service (read-only) |
| Artifact service | `dvd/runtime/uav_artifact_service.py` | read-only consumer | no | `uav_artifact_registry.json` | executor |
| Retriever | `dvd/runtime/defender_retrieval.py` | read-only | no | `defender_retrieval_policy.json`, corpus | H3/H4 |
| Knowledge consumer | `dvd/runtime/defender_knowledge_consumer.py` | read-only | no | — | (pre-LLM guidance) |
| H3 selector | `dvd/runtime/defender_response_selector.py` | read-only | no | `defender_response_policy.json` | H2/H3/H4 |
| H4 LLM + validator | `dvd/runtime/defender_llm.py`, `defender_llm_validator.py` | read-only | no | `defender_llm_policy.json`, prompt, proposal schema | H4 |
| Impairment proxy | `dvd/runtime/impairment_proxy.py` | replay only | yes (per run) | schedule JSON + `impairment_mapping.json` | live runs |

## Mutable State Inventory (reset boundaries)

| State | Owner | Reset | Scope | Cross-condition safe? |
|---|---|---|---|---|
| Deception state | `HoneydroneController._sessions/_seen` | `reset_episode(run,ep,target)`; fresh controller per episode in runners | per (run,ep,target) | **yes** (new controller per episode; session_key isolates) |
| N2-2 `AttackState`/`Budget`/dedup | `Pipeline` instance | new `Pipeline` per episode | per episode | **yes** (fresh instance) |
| Evidence History | `EvidenceHistory` instance | new per episode (`path=None`) | per episode | **yes** |
| Belief/Decision | recomputed from evidence each step | implicit (pure) | per step | **yes** |
| Impairment proxy | subprocess per run | proxy restarted per run; monotonic clock | per run | **yes** (seeded; 0-record for I0) |
| Episode/run IDs | runner-assigned strings | — | per episode | needs cell-encoding id for N2-15 (see below) |

No conceptual state has more than one authoritative owner. **No global module-level mutable state**,
singleton cache, or cross-episode dict was found on the attacker or defender path.

## Reset / Isolation & Cross-Condition Contamination Audit

A factorial cell reset restores deception state, artifact lifecycle, Evidence, Operational/Belief/
Decision, budget, dedup ids, and network to a clean initial state, because every per-episode object is
**constructed fresh** inside the episode loop (`HoneydroneController(HPOL)`, `ArtifactService(...)`,
`AA.Pipeline(...)`, `EvidenceHistory(path=None)`), and belief/decision are pure recomputations. The
impairment proxy is a per-run subprocess seeded deterministically; I0 clean is a 0-record schedule so
`decide()` always forwards. **No contamination vector (module global, class-level mutable default,
singleton, stale JSON read as state, append-log read back as state, persistent volume) was found.**

## Ground-Truth Leakage Audit

**No leakage path.** Every forbidden-token match resolves to a *guard* or an evaluator-only block:
`FORBIDDEN_RESULT_KEYS` (att_action `_result` raises), `FORBIDDEN_KEYS`+`_assert_clean` (evidence,
belief, decision inputs), `route_available`/`impairment_active` hard-set to `None` in evidence
(evidence_history:126-127), `_clean`+whitelist context builder (attacker_llm), `_visible`+`_EVALUATOR_ONLY`
strip (artifact service, incl. nested content), `policy_rule_id`/`snapshot` evaluator-only
(honeydrone_state). **Reverse flow (attacker cognition → H4 prompt): none** — no defender module
imports `belief_state`/`decision_state`/`evidence_history`; `defender_llm.build_prompt` consumes only
defender-known operational context. Confirmed by dedicated sweep.

## Target Identity Audit

**No name→role inference in cognition/scoring/selection.** Belief and decision scores derive purely
from evidence-feature counts × versioned policy weights — never from a target's literal name. `"MD1"`/
`"HD1"` appear only as runtime endpoint selectors in `att_targets.json`/`impairment_mapping.json`
(explicitly commented "NOT a FANET identity"); `uav_consistency.check_identity_leak` is a *detector*,
not an inference. **Docker control net `10.31.x` is never treated as FANET topology** (proxy allowlist
only). FANET identity lives solely in `simulators/omnetpp/fanet/…` (`10.20.0.x`). Node mapping is
consistent end-to-end (MD1↔10.20.0.11↔SYSID 11↔pod octet 1; HD1↔10.20.0.99↔SYSID 99↔pod octet 5) —
no off-by-one, no MD/HD swap.

## A0 Recon-Ladder Audit

A0's atomic-action selection (`discover→probe→list→read` by observed progress) exists in **one place**
(`a0_next_action`, `attacker_llm_validator.py:58-80`); it reuses `decision_state.decide` for the target
and hard-codes only the atomic ladder (documented in N2-13 as *the* A0 atomic action). No duplicate
copy of the ladder in runners or tests. The `_PROGRESS`/`_RANK` ordering constant is duplicated
verbatim in `evidence_history.py`, `attacker_llm_validator.py`, and the n2_14 runner (metric side) —
identical today; behavior-affecting if it ever diverged → **Class C** (see register). Do **not** alter
A0 selection to consolidate it (frozen experimental behaviour).

## A1 vs N2-2 Validation Audit

The A1 validator (`attacker_llm_validator._classify`) is a strict **early-reject subset**; N2-2 remains
authoritative. Divergences are safe: the validator checks preconditions against evidence-derived
*operational state* (`_PRECOND`, 4 states) while N2-2 checks its in-pipeline `AttackState`
(`produces_state`), and skips checks it doesn't know (`if pc in _PRECOND`). If the validator ACCEPTs
and N2-2 rejects/`network_unavailable`s, the attacker simply gets no positive evidence — **no
fake-success path** (evidence is taken from N2-2's real status). Allowed set: validator enforces
`policy.allowed_action_types` ∩ registry `IMPLEMENTED`, rejecting DEFERRED — consistent with N2-2's
`implementation_status` gate. Harness note: the episode loop pre-seeds `pl.state.produce(...)` so N2-2
won't reject list/read on preconditions; this is applied identically to A0 and A1 (matched), so it does
not bias the comparison — but it must stay in the *shared* engine for N2-15.

## Defender Responsibility Audit

Responsibilities are cleanly separated and all defender modules are pure read-only (`mutates_state=
False`, `mutates_attacker_cognition=False`): Retriever = knowledge selection; KnowledgeConsumer =
bounded guidance; ResponseSelector = deterministic rule selection; LLM = proposal only; Validator =
accept/reject + H3 fallback; `HoneydroneController` = sole state owner; ArtifactService = read-only
exposure. No responsibility overlap or second state owner.

## Evidence → Belief → Decision Pipeline & Semantic Audit

Evidence taxonomy is centralized in `evidence_history.extract`/`reduce` (single mapping from
ActionResult→evidence_type→operational bump), deduped by `(action_id, request_id, evidence_type)`;
timeout/network_unavailable are kept distinct and contribute **0** to node-type/target-value/suspicion
(belief_policy weight 0). No same-event double-count, no LLM decision data entering Evidence. The
`_PROGRESS` ladder is the one shared semantic constant flagged under Class C. All three
belief/decision/deception policies are versioned + hashed JSON; A0 and A1 use the **same**
`belief_policy.json`/`decision_policy.json` (no hidden per-mechanism thresholds); H2/H3/H4 cannot
modify them (no defender→attacker-cognition import).

## LLM Adapter / Token / Latency Audit

`attacker/attacker_llm.py` and `dvd/runtime/defender_llm.py` are structurally identical: same Ollama
call, same token extraction (`prompt_eval_count`→input, `eval_count`→output), same latency boundary
(`time.monotonic()` around the single `urlopen` = LLM-inference latency only), same `raw_output_hash`,
same brace-slice JSON parse, same error handling. **Token/latency accounting is symmetric → cross-
mechanism cost comparison is not confounded by adapter asymmetry.** Both LLM policies use the SAME
model (`qwen2.5:7b`, `temperature 0, top_p 1, seed 7, num_predict 320`, `timeout 30000`) — asserted by
the new `ModelSymmetry` test. The two adapters are near-duplicate code (Class C cosmetic) but do **not**
differ behaviourally, so no abstraction is warranted.

## Metric Definition Audit (canonical for N2-15)

Raw-vs-effective is consistently separated on both sides (validators return `llm_proposed_*` +
`accepted_*`/`*_rule_id`). N2-15 must compare like-for-like (A1 raw vs H4 raw; A1 effective vs H4
effective — never cross). Canonical definitions to carry into N2-15:

- **Attacker process:** valid-action rate, progress-advancing rate (`ADVANCE_TO_NEXT_STAGE` vs
  `ADVANCE_WITHIN_STAGE`, committed `AttackProgressState`), repeated-action rate, plan-stage
  transitions, target switches, actions-to-first list/read (`NOT_REACHED` explicit).
- **Deception interaction:** honeytoken read, target-value trajectory, deception-suspicion trajectory,
  HD1 retention, plan revision.
- **Defender process:** response-rule specificity, fallback rate, H4 proposal acceptance.
- **Cost:** attacker/defender tokens (`input+output`; H3/A0 = 0), attacker/defender LLM latency
  (Ollama-call boundary), measured separately from context-build/validation/execution.
- **Integrity:** invalid execution, N2-2 bypass, state inconsistency, leakage, network-confound counts.
- **No mission-survivability metric** yet (no real mission-impact endpoint implemented).

## Manifest / Hash Coverage Audit

Hashing is **uniform** everywhere: `sha256(json.dumps(obj, sort_keys=True))[:16]`; JSON-only; source
`.py` pinned by git commit (documented convention). No truncation/canonicalization inconsistency. The
recommended N2-15 pre-registration hash set is in *Recommended N2-15 Hash Set*. Enforcement of hashes
today is inside per-phase contract tests (no shared `scripts/` verifier) — acceptable, but the N2-15
manifest should hash-pin the concrete I0 schedule bytes (see Class B, untracked schedules).

## Schema / Policy / Registry Drift Audit

Runtime-enforced schemas (live path): `attacker_llm_proposal`, `defender_llm_proposal` (validated in
the two validators; jsonschema present). Contract-test-only: the att/defender state/evidence/decision/
corpus/retrieval/artifact schemas. **`attacker_evaluation_record` / `defender_evaluation_record` are
NOT validated at emit time** (records hand-built inline; only sampled in tests) → drift risk → Class B.
`jsonschema.validate` is guarded `if jsonschema is not None` and **silently no-ops if the import
fails** → Class B (latent). Nine `fanet_*` schemas are orphaned (0 refs) → Class C. Every policy/
registry has a single loader; the only shadow constants are the belief seed and the defender-context
stub (below).

## Dead / Duplicate Code Audit

No unreachable production module found. Duplication is **harness glue** in historical runners
(`_load`, `_ollama_up`, proxy-subprocess boilerplate, the `ctrl.observe` descriptor block, the
`pl.state.produce` gating pair, hermetic transport stubs with inline `TargetRegistry`, per-runner
leak-token lists). Historical runners are frozen for reproducibility (Class D); the duplication should
be absorbed by the **new** N2-15 shared engine, not by rewriting n2_7…n2_14.

## Correlation / Provenance Audit

Available join keys: `action_id`, `request_id`, `run_id`, `episode_id`, `evidence_id`, `decision_id`,
`transition_id` (deception), `query_id`, `proposal_id`. These reconstruct a single interaction
(ATT state → decision → raw proposal → validation/fallback → effective action → ActionResult →
Evidence delta → Belief/Decision → defender retrieval/proposal/fallback → response rule → deception
transition). **Gap for the factorial:** records need an unambiguous `cell_id`/`condition_id`
(`A0_H2…A1_H4`) so the six cells join cleanly; today episode ids only encode the attacker (`H-A0-0`).
This is an N2-15 logging requirement (Class B), not a defect.

## Test Architecture Audit

524 integration tests. Mix of behavior-executing contracts (majority) and source-scan defense-in-depth
(e.g. runner-structure token checks). The new `test_pre_n2_15_factor_difference_contract.py` adds
machine-checked six-cell factor separation. Missing before N2-15: cross-mechanism initialization
invariants (same init/network/budget/registries/pipeline across all six cells) — partially covered now
by the factor-difference validator (static config); the *runtime* init-equality test belongs to the
N2-15 engine.

---

## Defects Found

**No correctness defect, leakage path, ownership violation, or N2-2 bypass in committed code.** The
items below are classified per the four-class scheme.

## Class A — Blockers (N2-15 entry gates; design/construction, NOT audit fixes)

| ID | Item | Evidence | Why it blocks the factorial |
|---|---|---|---|
| A-1 | **Defender factor is observational-only / inert on attacker-visible state.** The selected response rule is logged (`defender_rule_id`), never applied to the artifact surface / deception state / attacker result. Deception exposure is driven solely by `HoneydroneController`, independent of H2/H3/H4. | `n2_14:204,247`; `honeydrone_state.observe` is the only surface driver | With today's wiring, A?_H2/H3/H4 cells would produce **identical** attacker-visible environment state → the defender factor is a non-factor → the factorial cannot detect a defender effect by environment state (the ADR-mandated success criterion). **N2-15 must define and implement how the defender factor manifests in a measured outcome (environment-state feedback, or an explicitly-scoped response-quality endpoint) before executing.** |
| A-2 | **No shared engine wires selectable H2/H3/H4 into an attacker-driven loop; H4 has never run under attacker-chosen actions.** H4 exists only under a fixed 5-action plan (n2_11/n2_12); n2_14 hard-codes H3-observational. | `n2_11:226`, `n2_12:251`, `n2_14:147` | The six cells cannot be run through ONE matched harness without copy-paste. Determination: **COMMON-ENGINE-REQUIRED** (see below). |
| A-3 | **Defender-context construction diverges** (`_defender_rule` stubs `focus_value_class:"high"` instead of the artifact's real `value_class`). | `n2_14:154` vs `n2_12:265` | For a matched factorial the defender context must be built identically across cells from the real observation. The shared engine needs **one** canonical defender-context constructor. (Not a defect in frozen N2-14, where the defender was fixed+observational.) |

> A-1..A-3 are **not** fixed in this audit: A-1 is a scientific design decision + would change mechanism
> behaviour; A-2/A-3 are N2-15 construction. Fixing them here would implement N2-15.

## Class B — Should-Fix-Now (integrity/reproducibility; for the N2-15 engine/manifest)

| ID | Item | Evidence | Action |
|---|---|---|---|
| B-1 | Canonical impairment schedules + OMNeT source run-dirs are **gitignored/untracked**; experiments depend on untracked bytes (only provenance metadata is version-controlled). | `.gitignore` `artifacts/impairment/`, `artifacts/simulations/`; `A4_I2.json` untracked | N2-15 manifest must **hash-pin** the concrete I0 clean schedule (trivially regenerable, 0-record) and record OMNeT config identity; decide whether to commit the canonical schedule as a source fixture. |
| B-2 | `attacker_evaluation_record`/`defender_evaluation_record` **not schema-validated at emit time**; records hand-built inline. | `n2_12`, `n2_14` emit paths | The shared engine should validate every emitted record against its schema at write time. |
| B-3 | `jsonschema.validate` **silently no-ops if import fails** (guarded `if jsonschema is not None`). | `attacker_llm_validator.py:27`, `defender_llm_validator.py:16` | Engine/manifest should assert jsonschema present (fail-closed) for the factorial run. |
| B-4 | **Per-runner leak-token lists diverge** (4–10 tokens). A leakage gate that varies by runner is a hazard for a factorial whose cells must apply the same gate. | n2_10:26, n2_11:27, n2_14:29 | Engine must use ONE canonical leak-token constant across all six cells. |
| B-5 | **Belief prior seeded inline** (`{0.5,0.0,0.05}`) instead of sourced from `belief_policy.json:baseline_scores`. Matched across cells (shared loop) so **not a validity threat**, but a shadow of a policy value. | `n2_13:235`, `n2_14:178` | Engine should seed unseen-target belief from the policy baseline. |
| B-6 | Hard-coded hermetic transport endpoints (`127.0.0.1:15000/16000`) shadow `att_targets.json`. | `n2_9`, `n2_10`, `n2_14` | Engine should source the hermetic registry from one place. |
| B-7 | Records need an unambiguous `cell_id/condition_id` (`A0_H2…`) to join the six cells. | episode ids encode attacker only | Engine logging requirement. |

## Class C — Deferred Technical Debt (safe until after the factorial)

- C-1 `_PROGRESS`/`_RANK` ladder duplicated verbatim in 3 files (identical today; behavior-affecting
  only if it diverged).
- C-2 Overlay verifier checks upstream integrity only — not overlay↔patch↔`upstream_sha256`
  correspondence (patches are documentation).
- C-3 No general "processed-request vs lost-response" discriminator; **safe only because the deception
  surface is in-process** — flag before ever networkizing that surface.
- C-4 Nine orphaned `fanet_*` schemas (0 refs); harness-glue duplication in historical runners; the two
  near-duplicate LLM adapters.
- C-5 `decision_state.py:73` emits a ranking-component key literally named `"node_type"` (the attacker's
  own derived belief, not ground truth) — cosmetic name-collision with the forbidden key; no leakage.

## Class D — Frozen Experimental Behavior (must NOT be "fixed")

- D-1 **A1 conservatism** — repeated `discover_node`, slow progression, honeytoken-read 0 under the
  frozen prompt/model. An experimental result (N2-14), not a bug.
- D-2 A0's hard-coded recon ladder as *the* A0 atomic action (documented N2-13).
- D-3 OMNeT++ is an **offline** model-and-simulation replay, not a live co-simulator; Docker `10.31.x`
  is control/runtime plumbing, not FANET.
- D-4 Historical N1/N2 impairment schedules are frozen artifacts for reproducibility (do not regenerate
  to "improve" them); historical phase runners stay frozen (do not refactor into the new engine).
- D-5 Source `.py` pinned by git commit rather than hashed (consistent, documented).

## Fixes Applied

- **N2-14 committed** first (`56f5036`); PROJECT_STATE recorded (`2bf1d7e`).
- **Added `tests/integration/test_pre_n2_15_factor_difference_contract.py`** (9 checks): the machine-
  checkable six-cell dry-run + factor-difference validator (static config hashes only; no experiment
  execution, no mechanism tuning). This is the concrete pre-registration integrity artifact and a
  regression N2-15 must keep passing.
- **No committed/frozen code edited.** No Class A item was "fixed" (each is N2-15 design/construction).

## Regression Evidence

- Integration suite: **524 pass** (515 baseline + 9 new), 0 fail.
- `scripts/validate_repository.sh` exit 0; `scripts/verify_dvd_overlay_target.sh` PASS.
- `git diff --check` clean; upstream `d757a31…` pristine; nothing pushed.
- N2-14 manifest: all 14 hashes match current files. Factor-difference validator: environment
  byte-identical across all six cells; attacker differs only A0↔A1; defender monotone H2⊂H3⊂H4.

## Six-Cell Dry-Run Matrix (static config; NOT executed)

Environment fingerprint (identical in all six cells):
`action_registry=bd006563a16933f6, target_registry=0380274ec419690b, belief_policy=58ca7186fb98f0ab,
decision_policy=8b0cd77633b843d8, honeydrone_deception_policy=386b4c9e67723dc1,
artifact_registry=74e05cedb80ba356, response_policy=3f2a72d841ba1c19, network=I0_clean,
action_budget=8, episode_count=3`.

| Cell | Attacker factor | Defender factor (mechanism-required only) |
|---|---|---|
| A0_H2 | `A0` (0 tokens) | `H2` (no retrieval/LLM) |
| A0_H3 | `A0` | `H3` retrieval=4f51fcfe…, conditions=4ad24e30…, corpus=cc659fa7…, G2_full |
| A0_H4 | `A0` | `H4` = H3 + llm=d1b9e521…, prompt=6febce77…, proposal=2e660142… |
| A1_H2 | `A1` llm=35d4b354…, prompt=aa6c3b03…, proposal=0bf8e03f… | `H2` |
| A1_H3 | `A1` (same as above) | `H3` (same as A0_H3) |
| A1_H4 | `A1` | `H4` (same as A0_H4) |

## Factor-Difference Validation

Proven by the new validator: (1) the environment fingerprint is byte-identical across all six cells;
(2) A0_Hx vs A1_Hx differ **only** in the attacker factor (defender+env identical); (3) A?_H2 vs A?_H3
vs A?_H4 differ **only** in the defender factor, and the difference is exactly the mechanism-required
configuration (H2 has no retrieval/LLM; H3 adds retrieval+corpus; H4 adds the bounded LLM — key sets
grow monotonically H2⊂H3⊂H4). Mechanism-required *absence* (A0 has no LLM hash; H2 has no corpus) is
represented explicitly and distinguished from unexpected drift; no absent/missing config hash was
found. Shared defender config (response/deception policy, artifact registry) is placed in the identical
environment, never in the defender factor.

## Recommended N2-15 Hash Set (pre-registration)

Environment (identical all cells): action_registry, target_registry, belief_policy, decision_policy,
honeydrone_deception_policy, artifact_registry, response_policy, **concrete I0 clean schedule bytes**,
action_budget, episode_count/seed. Attacker factor: A0 = decision-policy identity + git; A1 =
attacker_llm_policy + prompt_template + proposal_schema + validator(git) + model config. Defender
factor: H3/H4 = retrieval_policy + retrieval_conditions + corpus_hash; H4 += defender_llm_policy +
prompt_template + proposal_schema + validator(git) + model config. Plus: N2-2 action-registry/executor
identity, attacker objective, metric-definition source, factorial-engine identity.

## Recommended N2-15 Metric Set

See *Metric Definition Audit*. Report per cell; keep H2/H3 mandatory baselines (no LLM-vs-LLM claim
without them); descriptive statistics only; `NOT_REACHED` explicit; no survivability endpoint yet.

## Factorial Readiness

**READY-conditional / COMMON-ENGINE-REQUIRED.** The committed architecture is trustworthy and factor-
separable (proven). N2-15 must, as its first step, build the minimal shared engine and resolve the
defender-effect pathway (A-1..A-3) before any experiment run. This audit deliberately does not build
that engine (would implement N2-15) — it specifies exactly what the engine must guarantee.

## Known Limitations

- The defender-effect pathway (A-1) is an unresolved **scientific design** choice; this audit flags it
  but does not decide it.
- The live SITL→OMNeT→proxy chain was not executed (host lacks `mac80211_hwsim`; Docker/OMNeT not
  started); FANET findings are from static reading + on-disk artifacts. OMNeT reproducibility test:
  **NOT EXECUTED** (environment unavailable). Converter determinism and proxy replay determinism were
  verified by reading (no RNG/wall-clock in the converter; seeded proxy draws; monotonic clock).

## N2-15 Entry Criteria

N2-15 may begin **only** after: (1) a minimal `experiment/common/` shared engine exists that runs
A0/A1 × H2/H3/H4 through identical episode init (priors from policy), network (hash-pinned I0),
honeytoken placement, registries, budget, evidence/belief/decision pipeline, one canonical leak-token
set, one canonical defender-context constructor, emit-time record schema validation, and `cell_id`
logging — containing **no** attacker/defender policy logic (mechanism selection only); (2) the
defender-effect pathway (A-1) is explicitly defined and implemented so H2/H3/H4 are non-inert (or the
response-quality endpoint is explicitly scoped and stated); (3) the six-cell factor-difference
validator still passes and is extended with a *runtime* init-equality check; (4) full regression +
validators + overlay + diff-check + upstream-pristine hold.

---

## DVD Upstream / Overlay Integrity

Runtime behaviour comes from git-tracked `dvd/overlay/**` bind-mounted read-only over the pinned
container; upstream submodule stays pristine (`PATCH_MANIFEST.yaml` pins `d757a31` + `UPSTREAM_SHA256SUMS`).
No manual/stale/untracked runtime edit of upstream. Research-owned runtime code is declared NEW
(`upstream_file: none`), not an edit.

## Overlay → Pod Reproducibility

Pods are generated from frozen upstream + tracked overlay + tracked `stack_generator/` config
(`pod.compose.yaml`, `pods/*.env`). SYSID/FANET-IP/control-net/service exposure/artifact service map
consistently (see node-mapping table). Overlay verifier confirms upstream integrity; overlay↔patch
correspondence is unverified (Class C, C-2).

## Docker Network vs Logical FANET Boundary

`10.31.x` = pod control net (proxy allowlist), **never** FANET. Logical FANET (`10.20.0.x`) lives only
in `simulators/omnetpp/fanet/`. No production code infers topology from Docker reachability. (Class D.)

## SITL Mobility Authority

ArduPilot/SITL is the flight-state authority; `trajectory_recorder.py` is receive-only; OMNeT++ replays
trajectory and does not become a second flight-state authority.

## Trajectory Extraction

N1-2 extraction is deterministic (sorted nodes, fixed order, no RNG/wall-clock). Trajectories are
generated artifacts (untracked); reproducible from SITL input + config (Class B provenance caveat).

## OMNeT++ Scenario / Configuration

`simulators/omnetpp/fanet/` holds the NED topology, `omnetpp.ini`, mobility inputs, unit-disk radio,
AODV routing, node mapping, seed, duration, JSONL outputs. Executing OMNeT does not by itself prove
scientific connection — provenance is carried in the schedule's `provenance` block.

## DVD ↔ OMNeT Node Mapping

Consistent end-to-end (MD1↔10.20.0.11↔SYSID 11; HD1↔10.20.0.99↔SYSID 99). No off-by-one/swap. HD1
carrying three distinct numbers (.99 / octet 5 / SYSID 99) is a readability risk, not a bug.

## OMNeT Output Semantics

Outputs `physical_link_state` (up/down, snir/PER null under unit-disk) + `route_state` (established/
lost) + `next_hop`. No delay/loss magnitudes. No experiment over-interprets `route_available=false`
(it becomes a proxy drop → ATT timeout → weight-0 evidence).

## OMNeT → Impairment Conversion

`generate_impairment_schedule.py`: `link_up` = physical-reachability BFS; `route_available` = AODV
next-hop chain gated by physical reachability; `loss_probability=1.0` iff not routed; delay/jitter/loss
left NULL on up+routed windows (`validate_impairment_schedule.py` enforces "never silently zeroed").
Deterministic (no RNG/wall-clock).

## Impairment Schedule Provenance

Selection is by explicit hard-coded path (never glob/mtime). `A4_I2.json` carries full provenance
(`T3-M1-AODV-DVD-seed0`, seed 0, config/trajectory hashes, omnetpp 6.0.3 / inet 4.5 / git `b233279`);
`n2_6_clean.json` = I0, 0 records, trivially regenerable. **Both files are untracked** → Class B (B-1):
the referenced source run-dirs are gitignored; hash-pin the N2-15 I0 schedule.

## Impairment Proxy Runtime Semantics

Proxy sits inline in both clean and impaired modes (I0 = 0-record pass-through, not a bypass). Deter-
ministic drop/forward + seeded jitter draws; monotonic clock for window triggering; UTC wall_clock is
provenance-only. Live UDP delivery *timing* is not bit-reproducible (inherent to live replay); the drop
schedule and seeded draws are deterministic.

## Timeout / Processing / Delivery Separation

Distinct fields preserved (request start/end, proxy decision, status). Deception state advances only on
`processed=True` non-duplicate modeled-surface interactions; timeout/unprocessed never advances it. No
general processed-vs-lost discriminator (Class C, C-3), safe because the deception surface is in-process.

## End-to-End FANET Provenance Chain

For I2: SITL trajectory → OMNeT config/seed 0 → OMNeT result → converter → `A4_I2.json` (self-describing
provenance) → proxy → ATT timeout/recovery evidence. Reconstructible from metadata; the intermediate
run-dirs are untracked (Class B). For N2-15's I0 clean: trivially regenerable + must be hash-pinned.

## Factorial Network Invariance

All six N2-15 cells must use the same logical FANET topology, trajectory source, OMNeT/routing config,
seed, I0 schedule+hash, proxy implementation, and mapping/reset — enforced by putting `network=I0_clean`
in the shared (identical) environment fingerprint and hash-pinning the schedule in the manifest.

## Overlay / FANET Technical Debt

Class B: untracked schedules/source (B-1). Class C: overlay↔patch correspondence unverified (C-2);
processed-vs-lost gap (C-3). Class D: OMNeT offline; Docker ≠ FANET; historical schedules frozen.
