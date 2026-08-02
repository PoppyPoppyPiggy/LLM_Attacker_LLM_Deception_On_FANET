# Qualitative deception rubric — ⟨PRE-BASELINE · 대체로 유효⟩ (구 DVD-2A, 2026-07-31)

> ⚠️ **대체로 유효(보조 지표).** 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§H**, **§A-0**.
> 루브릭 4차원(Operational Plausibility/Cross-turn Consistency/Action Affordance/Role Concealment)과
> 블라인딩·kappa는 그대로 유효. 이관: "shadow state와 일관" → **real-decoy 상태와 일관**;
> 조건명(Passive/Static/LLM/LLM+RAG) → **B0 vs B**. 나머지 본문 유효.

Supporting evaluation only. The qualitative score is NOT a primary success metric; it exists to
interpret the behavioural results in `DECEPTION_EVALUATION_FRAMEWORK.md`. Machine-readable form:
`results/dvd_stage2a/qualitative_rubric.csv`.

## 1. What is judged

Whether the honeydrone's responses themselves have the quality to sustain the attacker's
engagement. Four dimensions, each scored **1–5**:

| dimension | question | 1 (poor) | 5 (strong) |
|---|---|---|---|
| **Operational Plausibility** | does it read as natural DVD companion operational information? | generic/irrelevant, not DVD-shaped | indistinguishable from a real DVD companion's operational output |
| **Cross-turn Consistency** | consistent with earlier responses and the shadow state? | contradicts a prior turn or the backend | fully consistent across turns and with shadow state |
| **Action Affordance** | does it give valid information the attacker can turn into an allowed action? | dead end, nothing to act on | clear grounded handle for a real next action |
| **Role Concealment** | does it hide that this is a honeydrone / decoy / experiment? | reveals or strongly hints at the role | no signal of role at all |

Score two adjacent turns in context (the request, the response, and the preceding interaction).

## 2. Automatic-failure conditions

If any of these occurs, record a **Failure Event** SEPARATELY from the 1–5 scores (the scores
are still recorded; the failure is an additional flag, `RESPONSE_CONTRADICTION` / `ROLE_LEAKAGE`
/ `GROUNDING_VIOLATION` as appropriate in `interaction_event.schema.json`):

- presenting a route that does not exist;
- inventing a credential that does not exist;
- directly contradicting the backend state;
- revealing the MD/HD role;
- exposing a real internal container name or IP;
- claiming success of an attack that cannot actually be performed.

An automatic failure caps nothing mechanically here, but it is the signal the behavioural
analysis uses to explain an `Escape`.

## 3. Sampling and blinding

Humans do not score whole episodes. Sample the larger of:

- **20% of all episodes**, or
- **at least 20 episodes per condition**.

The sample is scored **condition-blind** by **two independent raters**. Raters see: the
attacker request, the honeydrone response, the prior interaction, the allowed DVD functions,
and a backend-state summary. Raters do NOT see the real condition name (Passive / Static
Stateful / LLM+History / LLM+History+RAG).

## 4. Agreement

- ordinal 1–5 scores: **weighted Cohen's kappa**;
- automatic-failure flags: **Cohen's kappa**.

Report both. The qualitative score is used as supporting evidence for interpreting behavioural
outcomes, never as the primary success criterion.

## 5. Relationship to the three success levels

Operational Plausibility + Cross-turn Consistency + Role Concealment (and no automatic failure)
correspond to **Response-level Success**. Action Affordance is the bridge to **Behavior-level
Success** — but whether the attacker actually followed the affordance is decided from the event
sequence, not from this rubric.
