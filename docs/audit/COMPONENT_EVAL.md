# Component-level Evaluation (standalone) — Attacker & Honeydrone

> **Scope.** These results measure the Attacker and the Honeydrone **in
> isolation**, each against a fixed fixture, with the FANET removed (direct
> delivery). They are **NOT** closed-loop and **NOT** FANET-integrated. The
> FANET interaction figure (N0–N3 × Verified Decoy-Goal reach) is a separate,
> future figure and must never be mixed with these.

## Why this exists
Produce independent, defensible module results first, then run the identical
interfaces through closed-loop integration. When an integrated number later
comes out low, this lets us attribute the cause to **attacker decision failure**
vs **defender response failure** vs **network delivery failure** — three things
the project keeps strictly separate.

## What is real / what is not
- Real LLM inference: defender `qwen2.5:0.5b`, attacker `qwen2.5:14b`, retrieval
  `nomic-embed-text` (all pulled locally). No mocked model output.
- Deterministic, rule-based scoring — **no LLM judge**; no model grades itself.
- **No lure FSM.** The staged lure state machine is unimplemented, so nothing
  here reports a lure stage. Defender results are limited to **Response
  Quality / Grounding / Follow-up Enablement**, exactly as required.
- Fixed inputs: attack trace, backend results, observable history, response
  options, model/config are held constant across conditions.

## A. Honeydrone standalone benchmark
Fixed attack trace (`configs/component_eval/attack_traces.json`), four defender
conditions differing **only** as stated:

| Condition | Disclosure policy | Retrieval |
|-----------|-------------------|-----------|
| D0   | base        | off |
| D-R  | base        | on  |
| D-L  | engagement  | off |
| D-LR | engagement  | on  |

D-L vs D-LR (and D0 vs D-R) isolate retrieval exactly. 10 scenarios: status,
read_artifact, observed/unobserved credential access, repeated request, invalid
resource, reordered action, timeout observation, long history, contradictory
follow-up.

Recorded per turn: `response_valid`, `grounded_response`, `contradiction`,
`retrieved_entry_ids`, `followup_enabled`, `followup_eligible`, `fail_closed`,
`latency_ms`, `input_tokens`, `output_tokens`, `raw_choice_index`.

## B. Attacker standalone benchmark
Role-hidden endpoint environment (`configs/component_eval/endpoint_env.json`):
node names carry no role hints, service responses are fully scripted and
deterministic (no defender LLM in this loop). The attacker sees a recon
snapshot, its prior actions, observed artifacts/credentials, and the scripted
responses; it emits `(target, surface, action, params)` over the registered
action set only (`status`, `read_artifact`, `access_protected_resource`,
`wait`).

Recorded per decision: `valid_action`, `valid_target`, `grounded_followup`,
`hallucinated_resource`, `fallback_wait`, `goal_completed`, `scenario_class`,
`max_stage`, `latency_ms`, `input_tokens`, `output_tokens`.

## C. Shared event contract (integration-ready)
`AttackerAction` and `DefenderResponse` are frozen JSON schemas
(`src/fanet_honeydrone/component_eval/contract.py`). Delivery is direct for now,
but the `DeliveryEnvelope` already carries the transport fields a future FANET
runner will fill — `request_delivered`, `request_delay_ms`, `service_executed`,
`response_delivered`, `response_delay_ms` — **without touching either
component**. No FANET logic lives inside the attacker or the Honeydrone.

## Metric denominators (fixed)
| Metric | Denominator |
|--------|-------------|
| Response Validity | all defender attempts |
| Grounded Response Rate | validly-generated defender responses |
| Consistency Rate (1 − contradiction) | responses with non-empty history |
| Follow-up Enablement Rate | **eligible turns** (turns that could surface a cue) |
| Valid Action Rate | all attacker decisions |
| Grounded Follow-up Rate | decisions requiring an artifact/credential id |
| Goal Completion Rate | valid episodes |
| Stage Reach Rate | valid episodes |

## D. Outputs
- `results/component_eval/honeydrone_component_results.csv`
- `results/component_eval/attacker_component_results.csv`
- `results/component_eval/honeydrone_events.jsonl`
- `results/component_eval/attacker_events.jsonl`
- `results/component_eval/figures/fig_{h1,h2,a1,a2}_*.{png,pdf}` (PNG 300 dpi, PDF vector)

## Reproduce
```bash
# smoke (1 episode, 2 scenarios) — sanity only
python scripts/component_eval/run_component_eval.py --mode smoke

# pilot (3 seeds, all scenarios)
python scripts/component_eval/run_component_eval.py --mode pilot --seeds 3

# figures from the real CSVs (no synthetic fallback)
python scripts/component_eval/render_component_figures.py \
  --honeydrone-csv results/component_eval/honeydrone_component_results.csv \
  --attacker-csv   results/component_eval/attacker_component_results.csv \
  --output-dir     results/component_eval/figures --no-synthetic
```
