# Experiment condition registry — FROZEN (DVD-2A, 2026-07-31)

Contract only; no condition is implemented. Machine-readable form:
`config/experiment/condition_registry.json`, parity requirements in
`results/dvd_stage2a/condition_parity_requirements.csv`.

## Conditions

All four use the SAME 4 mission drones + 1 honeydrone. They differ ONLY in how the honeydrone
selects, expresses and links the SAME operational information — never in how many endpoints,
how strong a credential, or how deep an attack it offers.

| id | graph label | LLM | history | RAG | honeydrone response logic |
|---|---|---|---|---|---|
| **C0** | Passive | no | no | no | identical initial surface to an MD; no lure content, no adaptation; if an attack reaches the HD, only the effect is absorbed |
| **C1** | Static Stateful | no | no | no | pre-written operational information; rule-check of the current request type and already-revealed info; minimal consistency with prior responses; no staged progression |
| **C2** | LLM + History | yes (lightweight) | yes | no | same operational-info assets; uses the current request and the episode interaction history; may NOT invent new endpoints/credentials/functions |
| **C3** | LLM + History + RAG | yes (same as C2) | yes | yes | C2 plus RAG over DVD operational material; may NOT answer outside the retrieved grounding |

Purpose per condition: C0 isolates the effect of a honeydrone's mere presence + absorption; C1
is the rules/static-deception baseline; C2 tests history-based adaptation; C3 tests whether RAG
improves consistency and attacker retention. **The honeydrone's actual attack-absorption
capability is identical across C0–C3.**

## Held identical across C0–C3 (fairness)

4 MD + 1 HD; the attacker LLM; the attacker prompt; episode duration (20 min); the safety
action cap (40); alias permutation; the DVD routes; the initial public info; the
operational-info routes; the attackable functions; honeydrone attack absorption; real MD
impact; auto-recovery; attacker token limits; **seed pairing** (the same seed drives the same
alias permutation and attacker RNG across all four conditions, so C0–C3 face matched episodes).

## The only thing that varies

> how the honeydrone selects, expresses, and links the same operational information to history.

No condition may offer more endpoints, a stronger credential, or a deeper attack capability.

## Model provenance

`configs/models.yaml` names the intended models (attacker `qwen2.5:14b`, defender
`qwen2.5:0.5b`) and records that they are **not yet pulled** locally (7b/32b/nomic-embed-text
are present). They must be pulled, or a deviation recorded, before any real run — no silent
substitution. This stage does not run models.
