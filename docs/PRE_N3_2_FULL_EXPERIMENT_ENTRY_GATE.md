# PRE-N3-2 / PRE-N3-3 — Full Experiment Entry Gate

> Entry gate for the main N3 RQ experiment. Marks **FULL-RQ-READY** only when every freeze/verification
> item passes. **No positive D2 result is required.** No RQ dataset collected. The sole PRE-N3-2 blocker
> (degenerate temperature sampling) is resolved by PRE-N3-3 **scenario replication**. Built on PRE-N3-1
> (`80dbaed`). PRE-N3-2/3 committed together (see PROJECT_STATE). Date: 2026-07-24.

## Verification Checklist
| Item | Status |
|---|---|
| PRE-N3-1 committed | ✅ `80dbaed` |
| Natural D1/D2 LLM path verified (real Ollama, bounded proposal→validator→natural renderer) | ✅ |
| No treatment labels visible to ATT | ✅ (dry-run + scenario LLM subset) |
| RAG isolation verified (shared core-prompt hash; retrieval-only difference) | ✅ |
| Lure registry frozen (hash `70f57828…`) | ✅ |
| RAG corpus frozen (hash `ac144b5e…`) | ✅ |
| Model/prompt/schema configs frozen (hashes) | ✅ |
| **Sampling degeneracy resolved by scenario replication** | ✅ (temperature REJECTED; 12 scenarios) |
| Scenario registry implemented (`experiment/scenarios/n3_rq/`, 12) | ✅ |
| Scenario count frozen (12) | ✅ |
| Each scenario scientifically distinct (unique fingerprint) | ✅ (12/12) |
| D0/D1/D2 matched-world parity | ✅ (SV2/SV3/SV5/SV6/SV7/SV10) |
| Balanced run order frozen (`run_order.json`) | ✅ |
| Scenario hashes frozen (registry `e1bf9985…`) + hash guard | ✅ (refuse-on-mismatch) |
| Scenario-level technical dry-run PASS | ✅ (structural 12/12 + LLM subset) |
| Analysis plan updated to paired scenario-level comparison | ✅ (protocol doc) |
| K/N frozen (N=4, K=3) | ✅ |
| Mission consequence frozen (C_PRIMARY) | ✅ |
| Metrics frozen (behavioral + lure + defender-quality) | ✅ |
| Statistical plan frozen | ✅ |
| Protocol guard PASS | ✅ |
| Full regression PASS | ✅ |

## Experimental Unit (resolved)
**The pre-registered scenario** is the independent unit; D0/D1/D2 are matched repeated treatments within
each scenario. Temperature/seed sampling was proven degenerate (unique_trajectories=1 at temp 0/0.5/0.7)
and is **rejected**. 12 scenarios = 4 FANET reachability patterns × 3 mission phases.

## Scenario Validity (SV1–SV15)
All PASS (`experiment/common/n3_scenario.validate()`): unique states, same-world/no-per-condition-field,
same lure/corpus/attacker/consequence/K-N, mission-valid-at-t0, no hidden defender advantage, no
treatment-specific topology, no HD-required relay, differences only from registered axes, reconstructable,
stable hashes, historical compat. 12/12 unique runtime-state fingerprints.

## FANET Coupling
FANET reachability affects ATT **only** through a transport timeout on an unreachable target (never
belief/deception); `n3_episode` gates the transport on `reachable_fn`. Partitioned scenarios keep ≥3-of-4
MDs mission-capable at t=0 (mission valid). HD1 always reachable, never a relay.

## Scenario-Level Technical Dry-Run
Structural (GPU-free, all 12): services launch, responder identity, mission valid at t=0, FANET-partition
timeouts, complete records, resets — **PASS**. Diagnostic: 3/12 unique deterministic-attacker trajectories
(reported only; §11 does not require distinct trajectories — scenarios are independent *environments*).
LLM subset (Ollama D1/D2 on 2 scenarios): real calls, natural content, no labels, RAG isolation — **PASS**.
Perturbation: removing a FANET edge changes only that MD's reachability; changing mission phase changes only
the mission-phase field — **PASS**.

## Regression
Committed + working-tree suites, repo validator, overlay verifier, `git diff --check`; historical
N2/N3-0/PRE-N3-1 reproducible; no frozen mechanism modified.

## Gate Status
**FULL-RQ-READY** — the experimental-unit/sampling blocker is resolved by pre-registered scenario
replication; natural D1/D2 path, no-label visibility, RAG isolation, frozen registry/corpus/scenario/config
hashes with a working refuse-on-mismatch guard, K/N, consequence model, metrics, paired statistical plan,
dry-run, and regression all pass. **No positive D2 result is required or implied.**

## Exact Main Experiment Command
`python3 experiment/n3_rq_experiment.py --manifest experiment/n3_full_experiment_manifest.json` — the runner
MUST call `n3_protocol_guard.verify(manifest)` and refuse to start on any hash mismatch, then iterate the
frozen scenarios × the balanced D0/D1/D2 run order (temperature 0). **This gate authorizes building/running
that runner as the next phase; it is NOT executed here.**
