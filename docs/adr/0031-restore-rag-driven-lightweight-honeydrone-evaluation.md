# 0031 — Restore RAG-Driven Lightweight Honeydrone Evaluation Architecture

Status: Accepted (2026-07-26)

Supersedes the *scope* of ADR 0030 (does not rewrite it). ADR 0030 remains historically valid for the
previous reduced N3 scope; this ADR records a researcher-approved realignment to the original TIIS research
question. No historical dataset, result, or commit is rewritten or rolled back.

## Context

ADR 0030 finalized the paper at N3.1–N3.3 (behavioral + modeled mission) with N3.4 as construct validity,
and reduced the defender axis to **D0/D1/D2** (static / 0.5B-no-RAG / 0.5B-RAG). A subsequent git-archaeology
audit established that this reduction **dropped the rule-based context-aware baseline (S3/H3)** that the spec
(`DVD_FANET_HONEYDRONE_SPEC.md` §21.2; `BASELINE_AND_ABLATION_MATRIX.md` — `S2=H2, S3=H3, S4=H4`) makes
mandatory for isolating an LLM-defender contribution (CLAUDE.md rule #2). The richer H2/H3/H4 defender — a
stateful controller, a retrieval-conditioned deterministic response-rule selector, and a bounded LLM behind a
validator — **was actually implemented, tested, and experimentally executed at N2-8…N2-15 and still exists in
the current tree** (`dvd/runtime/defender_{effect,response_selector,knowledge_consumer,llm,llm_validator}.py`,
`defender_response_policy.json`, `defender_corpus/` K1–K12). N3 replaced this with `n3_defender_natural.py`,
an optional-field (uptime/firmware/waypoint) selector, collapsing RAG's role from tactic/consistency guidance
to three pocket-litter fields.

The authoritative research question the project is realigning to is:

> 자원이 제한된 FANET 환경에서 경량 LLM Honeydrone이 공격자의 실제 행동을 관찰하고, RAG를 이용해 상황에 맞는
> 단계적 기만을 수행했을 때, 공격자의 행동을 Honeydrone으로 유도·유지하여 Mission Drone 노출과 임무 손실을 줄일
> 수 있는가?
> *(Can a resource-constrained lightweight LLM Honeydrone, observing the attacker's actual behavior and using
> retrieval-augmented, context-adaptive progressive deception, attract and retain the attacker so as to reduce
> Mission Drone exposure and mission loss?)*

## Decision

1. **Realign to the target RQ.** The paper is **not** "Acquisition-Limited Honeydrone Deception"; acquisition
   is an explanatory factor inside Experiment B, not the whole question.
2. **Forward-port, do not roll back.** The final system = **historical rich defender (H2/H3/H4 lineage) +
   current N3 validity infrastructure (identity boundary, executable CAP/RES backend, attestation, reducer,
   FANET-aware swarm)**. CURRENT HEAD (`166142d`) is the implementation base.
3. **Freeze a four-condition defender treatment matrix** that separates the questions D0/D1/D2 conflated:
   - **D0** — static/stateful baseline (no LLM, no RAG).
   - **D-R** — rule-based context-aware + RAG (H3 lineage; no LLM).
   - **D-L** — lightweight 0.5B LLM, **no** retrieval.
   - **D-LR** — same 0.5B LLM **+** retrieval.
   Primary clean RAG ablation = **D-L vs D-LR**; rule-vs-LLM contextual = **D-R vs D-LR**.
4. **Two-level methodology:** Experiment A (controlled post-contact engagement) isolates defender quality with
   acquisition removed as a confound; Experiment B (open target-neutral FANET) tests whether post-contact
   deception quality translates into MD-exposure/mission protection. The N3.3 acquisition-limited finding is
   **retained** and re-enters Experiment B as an explanatory result, not a contradiction.
5. **Executable compromise (N3.4) remains the authoritative cyber endpoint** — never L4/action-name/modeled
   goal. **Fail-closed defender attestation (PRE-N3.4E/F) is generalized to the four conditions.**
6. **0.5B is a target configuration, not a validated rich defender.** N2-17 showed small-model "success" was
   fallback-mediated. A dedicated **R1A Lightweight Rich-Decision Feasibility Gate** is mandatory before any
   efficacy data; a required-but-failing 0.5B decision must **fail closed** (never silently count as a valid
   D-R/D0 episode).

## Scope / Non-actions

- **No repository rollback, no history rewrite, no checkout/reset to historical commits.**
- **N3.1–N3.4 raw datasets and committed results remain immutable.** ADR 0030 is preserved unedited.
- This ADR and its companion PRE-R0 documents are **documentation only** — no scientific code, runner, test,
  scenario, or artifact is modified, and **no efficacy data is generated**.
- New final experiments constitute a **new restored study line (R-series)** built forward on HEAD.

## Consequences

- The forward implementation sequence is **R1A (0.5B feasibility gate) → R1B (rich-defender forward-port) →
  R2 (clean RAG ablation) → R3 (progressive integration) → R4 (executable-backend parity) → R5 (Experiment A
  gate) → R6 (Experiment B gate) → R7 (protocol freeze + data)**. None are implemented by this ADR.
- Companion documents: `docs/PRE_R0_TIIS_ARCHITECTURE_FREEZE.md` (frozen architecture + AR1–AR24 gate),
  `docs/TIIS_RESTORED_EXPERIMENT_DESIGN.md` (Experiment A/B design). `PROJECT_STATE.md` points to PRE-R0 as the
  current next phase.
- The S3-vs-S4 (rule-vs-LLM) contribution question, absent since N3, is **back in scope** via D-R vs D-LR.
