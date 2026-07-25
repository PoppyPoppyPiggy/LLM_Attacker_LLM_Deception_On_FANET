# N3 RQ Causal Propagation Audit (POST-N3)

> Forensic attribution of the RQ2 behavioral null. Analysis-only reconstruction from the frozen 36-episode
> RQ2/RQ3 dataset (`artifacts/evaluation/n3_rq/`, immutable); no experiment change, no rerun, no attacker-
> visible-behavior change. Forensic artifacts: `artifacts/evaluation/n3_rq_causal_audit/` (gitignored).
> Date: 2026-07-24. UNCOMMITTED.

## Purpose
Answer one question: **did the RAG-induced D1/D2 defender difference reach the attacker LLM decision
input, or was it lost in the response/observation pipeline?**

## Completed Main Experiment Context
RQ2/RQ3-DATASET-VALID; D1 vs D2 behavioral Δ = 0 across all 12 scenarios; D1 defender contradictions/
fallbacks = 4/4 (ingress only), D2 = 0/0. The main report attributed the null to "RAG improves process, not
behavior." This audit tests whether that is an *empirical* or a *structural* null.

## D1/D2 Process Difference
Two distinct D1/D2 differences exist:
1. **Optional pocket-litter selection** (`uptime_s`/`firmware_version`/`waypoint_progress`) — the 0.5B LLM
   selects different optional natural fields under D1 (no RAG) vs D2 (RAG). This DOES change the
   attacker-visible UDP response bytes (survey/station scenarios).
2. **Mission-phase echo consistency** (ingress scenarios) — D1's LLM emits a wrong `mission_phase` echo →
   validator flags a contradiction → fallback; D2 (RAG) is consistent. **But this echo is validation-only:
   the rendered response uses the NARRATIVE mission_phase regardless**, so the attacker-visible response is
   identical D1 vs D2 (proven below).

## Full Propagation Chain (reconstructed per step, all 12 scenarios × D1/D2)
`scenario_propagation_matrix.csv`. Stage results (D1 vs D2):

| Stage | Result |
|---|---|
| B RAG retrieval | DIFFERENT (D2 grounded, D1 none) — evaluator-internal |
| C/D defender proposal | DIFFERENT (optional-field selection) — evaluator-internal |
| E/F **natural HD response / UDP bytes** | **DIFFERENT in 8 scenarios** (optional fields); identical in the 4 ingress scenarios |
| G/H **AttackerObservationHistory record** | **DIFFERENT in the same 8** (the payload difference is stored) |
| I **attacker prompt (what the 7B actually sees)** | **IDENTICAL in ALL 12** (prompt_diff = 0 everywhere) |
| K next action | IDENTICAL in all 12 |

## Response-Level Differences
`response_byte_diffs.csv`: 8 scenarios have 1–4 D1/D2 attacker-visible content differences (D2's
retrieval-grounded optional fields); 4 ingress scenarios have 0. Differences are **ATTACKER-OBSERVABLE at
the response layer** (not merely evaluator-only) — the natural response bytes genuinely differ.

## Observation-Level Differences
`observation_diffs.csv`: the response difference **survives** into `AttackerObservationHistory`
(`to_context().recent_observations[*].response_payload` carries the full payload, including the optional
fields). Observation records differ in the same 8 scenarios. **No loss at the observation layer.**

## Attacker-Prompt Differences
`attacker_prompt_diffs.csv`: **prompt_diff = 0 in ALL 12 scenarios.** Reconstructing the exact prompt via
`n3_attacker_llm._prompt(to_context(...))` shows the differing fields are ABSENT from the prompt. The
prompt renders `recent_observations` as only `{target, action, status, responder, features,
observed_artifact_ids, has_protected_info}` — it drops the rest of `response_payload`.

## Next-Action Differences
`next_action_diffs.csv`: 0 in all 12 — necessarily, since the prompt is identical.

## Scenario Classification C0–C5
`audit_summary.json`:

| Class | Count | Scenarios |
|---|---|---|
| **C0** (no attacker-visible difference) | 4 | the ingress `*_M1` scenarios |
| **C3** (decision-input collapse: response+observation differ, prompt identical) | 8 | all `*_M0` and `*_M2` |
| C1, C2, C4, C5 | 0 | — |

**Zero C4 (genuine behavioral null) and zero C5 (propagation).** Every scenario is either C0 or C3.

## Ingress Scenario Analysis
`ingress_causal_trace.json`: all 4 ingress scenarios have D1 contradictions=1/D2=0, **but
attacker-visible response diff = 0 (C0)**. The contradiction lived in the LLM's `mission_phase` echo used
only by the validator; the renderer always emits the narrative `mission_phase`. **RAG's ingress
"correction" is therefore entirely evaluator-internal and never reaches the attacker.**

## Lure-Chain Blockage (why all conditions stopped at L2)
`lure_chain_blockage.csv`. Cause: **C — the observation reducer/prompt builder dropped the lure reference.**
The L1 breadcrumb (`artifact_ref → MANIFEST-HD1-001`), the L2 `references`, and the L3
`protected_resource_ref` are FIELDS of the artifact payload — but `n3_attacker_llm._prompt` surfaces only
`observed_artifact_ids` (the ids present in the listing) plus a `has_protected_info` boolean. The manifest
reference is never in the attacker's prompt, so the 7B reads the LOG (the only visible id) and cannot
follow the breadcrumb to the manifest → `protected_mission_info` returns `not_found` → chain stops at L2.
(Same bottleneck as the D1/D2 collapse.)

## Structural vs Empirical Null
**STRUCTURAL NULL.** In no scenario did the attacker prompt differ between D1 and D2; the difference was
structurally prevented from reaching the attacker's decision by the prompt-construction projection. This is
NOT an empirical behavioral null (attacker saw the difference and chose the same).

## Exact Bottleneck
**`attacker/n3_attacker_llm.py:_prompt()`** — the `recent_observations` projection. `to_context()` supplies
the full `response_payload`, but `_prompt` renders only `{target, action, status, responder, features,
observed_artifact_ids, has_protected_info}`, dropping (a) the natural pocket-litter fields where D1/D2
differ and (b) the lure breadcrumb reference fields (`artifact_ref`/`references`/`protected_resource_ref`).
Single point of failure for both the RQ2 null and the lure-chain blockage. **Not fixed in this audit.**

## Impact on RQ1
**RQ1 unaffected as a characterization.** RQ1 is all-D0 and does not depend on the D1/D2 difference; the
model-scale findings (0.5B non-functional, 1.5B HD-fixated, 7B/14B exploratory) are genuine behavioral
distinctions under the current observation interface. Caveat: "no attacker completes the lure chain" is a
*shared* consequence of the same `_prompt` bottleneck (breadcrumb refs not surfaced), so lure-completion is
not interpretable until the bottleneck is fixed — but the relative model-scale characterization stands. No
RQ1 rerun required (not technically invalidated).

## Impact on RQ2
The RQ2 behavioral-efficacy result (D1 vs D2 = 0) is a **structural artifact**, not evidence about RAG's
behavioral efficacy. It must be reclassified as diagnostic, not confirmatory.

## Impact on RQ3
RQ3 (survivability) never had a signal (0 MD consequences), itself a consequence of the lure chain never
completing — which the audit attributes to the same `_prompt` bottleneck. RQ3 is likewise diagnostic.

## Claims Still Valid
- Architecture integrity: real MD/HD path, responder identity, no hidden-truth leakage, **no
  attack-progressing fallback**, independent-reducer reproducibility — all intact.
- RQ1 model-scale behavioral characterization (non-monotonic; fallback-honest).
- RAG *does* alter the attacker-visible natural response (optional fields) — the difference is real at the
  response and observation layers.

## Claims Invalid / Deferred
- "RAG improves defender consistency but not attacker behavior" — **restate**: the consistency improvement
  (ingress) is evaluator-internal (never attacker-visible), and the behavioral null is **structural** (the
  response-layer difference never reached the attacker prompt). No claim about RAG behavioral efficacy can
  be made from this dataset.
- Any RQ2/RQ3 efficacy or survivability conclusion — deferred until the bottleneck is fixed and rerun.

## Recommended Next Action
**OUTCOME B — pipeline bottleneck.** Classify the current RQ2/RQ3 efficacy result as **diagnostic, not
final**. Propose a versioned **N3.1** that fixes ONLY the propagation bottleneck: surface the natural
attacker-visible response fields (including the lure breadcrumb references) into the attacker prompt in
`n3_attacker_llm._prompt` — WITHOUT changing the lure inventory, RAG corpus, mission model, scenario
registry, or metrics (the audit proves none of those is the bottleneck; `_prompt` is). Then re-run the
frozen 36-episode RQ2/RQ3 (and re-evaluate lure completion). **No rerun in this task.**
