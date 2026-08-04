# PRE_REFREEZE_14B — attacker-model provenance marker (2026-08-01)

Status: **PRESERVED / EXPLORATORY. Do NOT delete. Do NOT merge with or directly compare
against the 7B main experiment.**

On 2026-08-01 the primary-experiment attacker model was refrozen from `qwen2.5:14b` to
`qwen2.5:7b` (`docs/spec/EXPERIMENT_FREEZE.md`, `config/experiment/experiment_freeze.json`
`manifest.refreeze_history`). Every LLM-driven result below was produced with the **14b**
attacker (either recorded explicitly or via the pre-refreeze code default
`src/fanet_honeydrone/deception/attacker.py:40` / `scripts/deception/campaign_attacker.py:39`,
which both defaulted to `qwen2.5:14b`). These results are retained for exploratory reference
only and are **excluded from the 7B main experiment's statistics, comparisons, and
conclusions**. They are not deleted or modified by the refreeze.

## Attacker-model-dependent results (PRE_REFREEZE_14B / EXPLORATORY)
- `results/component_eval/` — attacker bench explicitly records `qwen2.5:14b`
  (`results/component_eval/manifest.json`, `attacker_component_results.csv`).
- `results/dvd_stage2d/` — System B frozen 75-episode campaign (in-process oracle; 14b
  attacker by code default). Already secondary per the freeze; also 14b-provenance.
- `results/runs/PILOT2-*`, `results/runs/PILOT-*`, `results/runs/DEMO-*` — System A real-DVD
  pilots (14b attacker by code default).
- `results/runs/CAMP-*`, `results/runs/DVD2D-*` — System B campaign runs (14b by default).
- `results/debug_runs/`, `results/native_demo/` — development/demo runs (14b-era).

## NOT attacker-model-dependent (unaffected by this refreeze)
- `results/fanet_baseline/`, `results/fanet_environment/`, `results/fanet_stage0/`,
  `results/fanet_stage0r/`, `results/_retired_n_series/`, `results/dvd_stage1/`,
  `results/dvd_stage2a/`, `results/dvd_stage2b/` — FANET/mission feasibility and static
  audit artifacts with **no attacker LLM**. (Any "14b" substring in their logs is
  coincidental, e.g. mission-message IDs, not the model tag.)

## Rule
The 7B main experiment must not include, merge, or directly compare any result listed under
"attacker-model-dependent" above as if it were a same-condition repeat of a 7B run.
