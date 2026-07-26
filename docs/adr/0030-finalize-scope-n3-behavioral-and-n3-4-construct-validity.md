# 0030 — Finalize research scope at N3.1–N3.3 behavioral + N3.4 construct validity

Status: Accepted (2026-07-26)

## Context

The spec (`DVD_FANET_HONEYDRONE_SPEC.md` §21.2) frames the marquee experiment as a **five-condition defender
ladder S0–S4 / H0–H4** (S0 none · S1 static · S2 static-token · **S3 rule-based context-aware** · S4 LLM
context-aware), whose headline claim is the **S3-vs-S4 marginal contribution of the LLM defender over the
rule-based context-aware baseline**, evaluated on a real OMNeT++ FANET with mission/survivability endpoints.

What was actually built and executed diverges from that framing, and the divergence had accreted silently
across N2 → N3.4. This ADR records the divergence honestly and fixes the reported scope, rather than
continuing to imply the spec's marquee was executed.

### What the implemented system actually is (code-verified)

- The executed defender axis is **D0 / D1 / D2** — `static` / `Qwen2.5-0.5B natural overlay, no retrieval` /
  `0.5B + deterministic retrieval`. It is **not** the S0–S4 ladder. There is no executed S2 static-token vs
  S3 rule-based-context-aware vs S4 LLM contrast.
- The **S3-vs-S4 LLM marginal-contribution** claim was **never run as a main experiment**. The N2 factorial
  already diagnosed the LLM defender as attacker-visible **vacuous** (H4 ≤ H3; `SELF_REVIEW_AND_RESEARCH_
  VALIDITY_GAPS.md` V1), so an S3-vs-S4 headline is not supportable and is out of scope.
- "RAG" (D2) is a **deterministic, embedding-free 12-entry keyword retrieval** over
  `dvd/runtime/defender_corpus/` (`defender_retrieval.py`), not a learned retriever. The name is kept for
  continuity but its scope is narrowed here.
- FANET is applied as an **offline transport/reachability layer** (OMNeT++ replay + `swarm_mission_state.py`
  coupling), not a live wireless main experiment (Track C blocked: `mac80211_hwsim` absent on WSL2). Docker
  control-plane results are never reported as final FANET results (ADR 0001/0013).
- The design docs `HONEYDRONE_DECEPTION_MODEL.md` / `ATTACKER_DECISION_MODEL.md` (L0–L4 lure ladder, D0–D6
  success levels, H0–H4 baselines, utility `Q_t`) are stamped "PLANNED / docs-only, no code yet" — the
  running system implements a **different, later N3.4 vocabulary**. That "no code yet" framing is now stale.

### What is genuinely delivered (committed, honest)

- **N3.1–N3.3** behavioral + mission results, with an honest claim sheet (`N3_PAPER_CLAIMS.md`, C1–C8):
  target-identity neutralization (5×5 Latin square), **acquisition-limited Honeydrone protection**, complete
  static post-contact retention, **no incremental RAG benefit** (D0=D1=D2; nested D2−D1=0 across 12
  scenarios), N3.2's mission-null shown to be an acquisition artifact, FANET coupling via transport, mission
  consequence event-driven from verified compromise.
- **N3.4 executable-compromise construct**: compromise decided by a backend `CyberServiceState`
  (SECURE→COMPROMISED, HMAC-derived CAP/RES, value-based authorization, evaluator-only `CyberCompromiseEvent`);
  the frozen 32B attacker **autonomously** reads a first-class manifest, extracts CAP/RES, and drives a
  verified backend compromise; defender execution is **fail-closed and attested** (PRE-N3.4E) and
  **HD-conditional** (PRE-N3.4F). This is realism **LEVEL 3** methodological/construct validity.

## Decision

**Finalize the research at option B:**

1. The paper's **substantive results are N3.1–N3.3** as recorded in `N3_PAPER_CLAIMS.md` (C1–C8).
2. **N3.4 contributes construct/methodological validity only** — executable synthetic-service compromise +
   autonomous LLM chain + fail-closed HD-conditional attestation. It is **not** reported as an efficacy result.
3. The **N3.4 executable-efficacy 180-episode dataset is NOT collected — by decision, not by blocker.** The
   PRE-N3.4F HD-conditional attestation fix cleared the earlier fail-closed block, so the run is technically
   unblocked; it is deliberately not executed because a real 6-cell smoke reproduces the same D0=D1=D2 null
   the N3.3 behavioral run already established, so the 180 would upgrade only compromise realism, not the RAG
   conclusion. The frozen protocol/runner/gates remain in the tree, re-runnable, should scope change.
4. **No S0–S4 / S3-vs-S4 LLM-marginal-contribution claim is made.** Any such claim requires building and
   executing the S-ladder, which this project did not do.

## Vocabulary reconciliation (authoritative mapping)

| Spec / design-doc term (historical intent) | Implemented / reported term (running system) |
|---|---|
| S0–S4 / H0–H4 five-condition ladder; S3-vs-S4 headline | **D0 / D1 / D2** (static / 0.5B / 0.5B+retrieval), HD-only; **no S-ladder executed** |
| L0–L4 lure success ladder; D0–D6 success levels; `Q_t` utility | N3.4 lure breadcrumb stages + **A0–A3** acquisition / **E0–E7** propagation / **CH0–CH7** causal-channel reducer classes |
| "RAG guarantees realism" | deterministic 12-entry keyword retrieval that **supports protocol/state grounding** (name kept, scope narrowed) |
| live wireless FANET main experiment | offline OMNeT++ transport/reachability coupling (Track C blocked) |

## Consequences

- `PROJECT_STATE.md` current-state + next-action updated to reflect finalization; `N3_PAPER_CLAIMS.md` is the
  claim truth-source; the two design docs get a reconciliation banner pointing here.
- The LLM-defender marginal-contribution research question is explicitly **out of scope / future work**, not a
  result.
- N3.1–N3.3 raw datasets remain immutable; the N3.4 executable layer + gates (PRE-N3.4A…F) remain committed as
  construct validity; nothing is deleted.
- This is a **scope/reporting** decision; it changes no executed data and no code semantics. It supersedes any
  implication (in the spec prose or design docs) that the S0–S4 / S3-vs-S4 experiment was performed.
