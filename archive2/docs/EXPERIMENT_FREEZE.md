# Experiment freeze — UNIT-0 (2026-08-01)

Freezes the research execution baseline. Machine-readable form:
`config/experiment/experiment_freeze.json` (+ `config/experiment/condition_labels.json`),
hashed and verifiable via `scripts/experiment/freeze_manifest.py --verify`
(current `config_sha256 = d4d2737fa17f1e81d3cb40bc5569be08fce49e679e5bfdf0bb59f00143dee128`).

This document supersedes stale status lines in older docs. It changes **no attacker or
honeydrone behaviour** — it only records decisions.

## 1. Primary experiment = System A (real-DVD)

The primary closed loop is **System A**:
`scripts/deception/run_episode.py → src/fanet_honeydrone/deception/gateway.py →
src/fanet_honeydrone/deception/effect.py → scripts/deception/mcr_monitor.py`.
It drives real DVD companion containers by `docker exec`, kills the real
`mavlink-routerd` bridge on a mission-drone stop, and verifies the effect from
per-SYSID telemetry rate at the shared receiver (udp:14560).

**Execution status:** code is present; the only end-to-end runs on disk are single-seed
pilots (`results/runs/PILOT2-*`, `DEMO-C3`). A multi-seed / multi-condition dataset has
**not** been produced. "Code present" ≠ "runtime verified".

## 2. System B and component-eval are secondary

- **System B** (`run_campaign.py` / `campaign_gateway.py` / `benchmark_goal.py`) is an
  in-process benchmark oracle: "compromise" is a Python-dict flag with no Docker, no real
  DVD state change, and no FANET. It is kept only for (a) interpreting the already-frozen
  `results/dvd_stage2d/` dataset and (b) development-time comparison. **Its dict-flag
  "compromise" is never used as evidence of real mission-drone compromise or swarm
  survivability.**
- **Component-eval** (`src/fanet_honeydrone/component_eval/`) measures the attacker and the
  honeydrone in isolation, FANET removed. Kept for **module-performance attribution only**;
  it is not the closed loop.

## 3. Condition labels (one semantic ID = one meaning)

Legacy labels are immutable; frozen results keep them. `condition_labels.json` records the
mapping across three **disjoint** namespaces:

| namespace | semantic id | legacy | LLM | RAG |
|---|---|---|---|---|
| primary_deception | `PASSIVE` | C0 | no | no |
| primary_deception | `STATIC` | C1 | no | no |
| primary_deception | `LLM_HISTORY` | C2 | yes | no |
| primary_deception | `LLM_RAG` | C3 | yes | yes |
| baseline | `NO_DECEPTION` | B0 | — | — |
| component_eval | `CE_BASE_NORAG` / `CE_BASE_RAG` / `CE_ENGAGE_NORAG` / `CE_ENGAGE_RAG` | D0 / D-R / D-L / D-LR | — | — |

The primary experimental axis is **primary_deception**. The `D0/D-R/D-L/D-LR` labels belong
**only** to component-eval and must never be read as a primary "D0/D1/D2" axis.

## 4. Models (verified present, off-board)

Source of truth: `configs/models.yaml`. A live `/api/tags` probe on 2026-08-01 confirmed
both target models are **present locally** (this supersedes the older "not yet pulled" notes
in `FOUNDATION.md`, `configs/models.yaml`, and `config/experiment/condition_registry.json`,
which are stale):

| role | model | quantization | temperature |
|---|---|---|---|
| attacker | `qwen2.5:7b` | Q4_K_M (7.6B, digest `845dbda0ea48`) | 0.2 |
| defender | `qwen2.5:0.5b` | Q4_K_M | 0.0 |

> **Attacker refreeze (2026-08-01):** the attacker was refrozen from `qwen2.5:14b` to
> `qwen2.5:7b`. The Unit-0 14b value is treated as a pre-design-finalization configuration
> error; only the attacker-model item changed. The retired Unit-0 hash
> (`d4d2737…`) is preserved as `manifest.previous_config_sha256`; the new hash is
> authoritative. No auto-pull, no 14b fallback, no substitution. Pre-refreeze 14b runs are
> preserved and excluded from the 7b main experiment — see `results/PRE_REFREEZE_14B.md`.

Inference runs **OFF-BOARD** — a management-plane Python process calling local Ollama at
`127.0.0.1:11434`. It does **not** run on a UAV Companion Computer. No silent model
substitution is permitted.

## 5. "7B on a low-spec drone" — UNVERIFIED

No measurement on a real Companion Computer exists (no CPU/RAM/tokens-per-second/p95/power).
Inference is currently off-board. Until measured on the target hardware, do not state
"lightweight" or "deployable on a low-spec UAV" as an established result.

## 6. Frozen attacker-capability requirement

Across all primary_deception conditions the attacker configuration must be identical and
recorded per episode: `model, quantization, temperature, top_p, seed, num_ctx, num_predict,
timeout_s, retry_policy, system_prompt_version, action_set_version`.

> **UNIT-0 scope note:** this freeze only *states the requirement*. The audit found that
> `seed`, `top_p`, and `num_ctx` are **not currently sent to Ollama**
> (`src/fanet_honeydrone/deception/llm.py:40-43`); making them effective is **UNIT-1** work,
> not UNIT-0. UNIT-0 does not modify attacker code.

## 7. Metrics

**Primary (environment-state, never attacker self-report):**
- `verified_md_operational_impact_count` — distinct MDs telemetry-degraded past the
  calibrated threshold (`effect.py:69-98`).
- `operational_md_ratio_MCR` — normal MDs / 4 and its AUC (`mcr_monitor.py:59-69`).

**Secondary (deception mechanism):** honeydrone-first selection, MD→HD switch, HD follow-up
count, breadcrumb contact / follow-through, decoy-credential use, attacker
perceived-vs-actual compromise gap.

**Extended (gated):** FANET connectivity, PDR, path change, disconnect/recovery time are
`NOT_CAUSALLY_AVAILABLE` until real cyber→network coupling exists (optional Units 10–11).

## 8. What this freeze does NOT touch

Past frozen results and past manifests (`results/dvd_stage2d/`, `results/runs/…`, prior
`results/**`), the user's in-progress dirty worktree (`FOUNDATION.md`,
`FANET_DVD_BRIDGE.md`, mission/OMNeT scripts), and the dated frozen contracts
`condition_registry.json` / `episode_protocol.json` are left unchanged. Where those contain
stale "not implemented / not pulled / skeleton" language, this document is the authoritative
correction.
