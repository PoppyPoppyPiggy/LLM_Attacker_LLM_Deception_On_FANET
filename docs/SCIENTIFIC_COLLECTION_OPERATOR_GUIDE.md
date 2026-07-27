# V2 SCIENTIFIC COLLECTION — OPERATOR GUIDE

Researcher-facing guide for the **operational wrapper** `scripts/run_scientific_integrated.sh`. The wrapper controls
*operations*; the frozen manifests + committed Python runner control *science*. Nothing in the wrapper or its
env file can change what the experiment means.

## One-time setup
```bash
cd ~/honeydrone
cp experiment/scientific_integrated_runtime.env.example experiment/scientific_integrated_runtime.env
nano experiment/scientific_integrated_runtime.env      # OPERATIONAL settings only
```

## Commands
```bash
./scripts/run_scientific_integrated.sh preflight        # env+repo+deps+network+experiment verify (0 episodes)
./scripts/run_scientific_integrated.sh rq2              # collect frozen 96-cell RQ2/RQ3 (+ integrity + reduce)
./scripts/run_scientific_integrated.sh rq1              # collect frozen 96-cell RQ1 (+ integrity + reduce)
./scripts/run_scientific_integrated.sh all              # preflight -> rq2 -> integrity -> ENTER -> rq1 -> integrity -> reduce
./scripts/run_scientific_integrated.sh status           # operational accounting only (no efficacy)
./scripts/run_scientific_integrated.sh integrity        # validate collected data (never executes a cell)
./scripts/run_scientific_integrated.sh reduce           # frozen deterministic reducer
./scripts/run_scientific_integrated.sh analyze          # frozen exact clusterwise sign-flip (RQ2 primary)
./scripts/run_scientific_integrated.sh --print-plan rq2 # operational preview, no science
# optional: ./scripts/start_scientific_integrated_tmux.sh all
```

## What the wrapper does (and does not)
- **Gates before any science:** branch `feat/a3-multi-uav`; scientific-baseline `dc0282f…` is an ancestor of HEAD
  (only operational descendants allowed); Docker/Ollama reachable; `network matrix` ready (8 realizations / 24
  contexts, N0–N3) and — if `NETWORK_VERIFY_TRACES=1` — deterministic trace-hash reconstruction; **`experiment
  verify` HARD PASS** (frozen hashes + model digests + stat-spec + runner activation).
- **Authorization is scoped:** `SCIENTIFIC_EXECUTE=1` is set only on the `experiment run <rq>` invocation, never
  exported globally.
- **Execution order / all scientific parameters** come from the frozen manifests; the wrapper passes none.
- **No auto-rerun of scientific cells.** Only DVD *health checks* retry (bounded, logged). A technical failure
  propagates to the frozen runner's policy.
- **Integrity gate** between/after matrices; stops on failure before any downstream step.
- **Operator log** (`artifacts/operator_logs/…`) is NOT the scientific dataset — the Python runner owns raw data.
- **Interrupts** (Ctrl+C) stop safely; no destructive cleanup of data/manifests.
- **Analysis is not auto-run** unless you set `AUTO_ANALYZE=1` — so you do not view results during collection.

## Adjustable (operational) vs frozen (scientific)
Adjustable in the env file: `AUTO_START_DVD`, `AUTO_STOP_DVD`,
`REQUIRE_MANUAL_CHECKPOINT_BETWEEN_RQ2_RQ1`, `AUTO_REDUCE`, `AUTO_ANALYZE`, `NETWORK_VERIFY_TRACES`,
`MIN_FREE_GB`, `OPERATOR_LOG_DIR`, `TEE_CONSOLE`, `KEEP_DVD_UP_ON_FAILURE`, DVD health retry timing.
**NOT adjustable anywhere in the wrapper:** seed / network profile / realization / scenario context / mission
phase / attacker model / defender condition / run position / temperature / digest / RAG / lure / controlled
contact / max turns / stopping rule / endpoint / censoring / reducer / statistical method / execution order.

## Runtime expectation
192 cells (RQ2 96 + RQ1 96), each a real multi-turn LLM×DVD×OMNeT episode — a multi-hour batch; run under
tmux/nohup. DVD-derived nodes MD1–MD4 + HD1 (companion cyber service); GCS is a modeled FANET/mission node
(no headless GUI required).

## Live observatory (read-only)
```bash
./scripts/run_scientific_integrated.sh observe        # scientific-safe dashboard -> http://127.0.0.1:8765
./scripts/run_scientific_integrated.sh demo-observe   # rich DEMO (scientific_episode=false; refuses if a scientific dataset exists)
# during collection, set START_LIVE_OBSERVER=1 to auto-launch the safe observer in the background
```
The observer is strictly READ-ONLY: it never chooses actions, sends scientific packets, or writes scientific
data; it reads frozen OMNeT traces/registries + append-only episode records + Docker/Ollama health. SCIENTIFIC-SAFE
mode (default) hides all treatment/efficacy panels (primary endpoint, D-LR vs D-L, interim statistics). A crash in
the observer cannot affect the experiment (separate process; the runner never imports it). Binds 127.0.0.1 only.
