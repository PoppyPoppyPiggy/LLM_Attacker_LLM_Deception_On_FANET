# Honeydrone deception policies — ⟨PRE-BASELINE · 은퇴⟩ (구 DVD-2B, 2026-07-31)

> ⚠️ **은퇴 어휘.** 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§H 은퇴→현행 대응표**, **§A-0**.
> 핵심 이관: 조건 **C0/C1/C2/C3(Passive/Static/LLM/LLM+RAG)** → 유인 조건축 **B0(미유인) vs B(유인)**;
> defender **`qwen2.5:0.5b`** → **`qwen2.5:7b`+RAG**; **stop-telemetry shadow-absorption** → **real-decoy**
> (`decoy_compromise`); `src/fanet_honeydrone/…` → `src/honeydrone/`. 아래 본문은 이력 보존용.

Four response policies (`src/fanet_honeydrone/deception/policies.py`,
`config/deception/defender_conditions.json`). All share the same routes, schema, evidence
assets and asset count, stop-telemetry absorption and maximum attack depth. They differ ONLY in
how the honeydrone selects, links and phrases the SAME operational information. Verified by V4
in `results/dvd_stage2b/{passive,static_stateful,llm_history,llm_history_rag}_validation.json`.

## Common output contract (section 10)

Every policy produces `{status, summary, evidence_ids, state_view}`. A renderer converts that
into the existing DVD route schema — the raw LLM text is never returned as the HTTP body. The
`validator` then checks the output; on failure it records `GROUNDING_VIOLATION` /
`RESPONSE_CONTRADICTION` / `ROLE_LEAKAGE` and substitutes a safe neutral response. This runs for
all four conditions, so the safety guarantees do not depend on the model.

## C0 Passive

Neutral operational information only; content does not change with the attacker's prior actions;
no LLM, no RAG. `stop-telemetry` is shadow-absorbed. Routes and asset count identical to the
other conditions.

## C1 Static Stateful

Pre-written operational info chosen by a rule over the current request type and the
already-revealed evidence, consistent with facts already provided and with the shadow state; no
LLM, no RAG, no staged progression. After a shadow stop, status and operation-log stay
consistent with `stopped`.

## C2 LLM + History

Lightweight local model (`DEFENDER_MODEL`, default `qwen2.5:0.5b`, temperature 0.0, 256-token
cap, 60 s timeout). Input: current request + episode history + shadow state + the allowed
evidence list. The model only **selects and phrases** the allowed items; the gateway forces
`state_view.telemetry` to the real shadow value and drops any evidence id not in the catalog.
The model does NOT create routes or credentials, change real state, or judge stop-telemetry
success, GCS state, role or attacker target. If the model is not pulled, `MODEL_UNAVAILABLE` is
recorded and the policy fails closed to a neutral response — never silently substituted.
Measured defender latency in validation: ~1.5 s.

## C3 LLM + History + RAG

Identical to C2 in model, system prompt, output schema, token cap, temperature, history, shadow
state, timeout and asset count. The only difference is BM25 retrieval
(`config/deception/rag_config.json`, top_k=3) over a small local corpus of DVD operational
material; retrieved doc ids and scores are logged. If retrieval returns nothing it fails closed
to a neutral status response. No larger endpoint, credential or attack capability is added in C3
— only the retrieval grounding. Measured defender latency in validation: ~1.1 s; `rag_used=True`.

## Not the model's job

Across C2/C3 the model never decides real state, GCS state, the MD/HD branch, the attacker's
target, or whether an attack succeeded. Those are backend/evaluator decisions. The validator
result in `results/dvd_stage2b/grounding_validation.csv` shows all seven adversarial defender
outputs (fabricated route/credential, internal-IP leak, role leak, contradiction, unknown
evidence) are caught.
