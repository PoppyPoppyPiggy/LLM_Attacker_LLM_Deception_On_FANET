# DVD-2A — continuous deception evaluation contract, report

2026-07-31 · contract + schema freeze only · nothing implemented · nothing committed ·
DVD and FANET runtime untouched. Specs under `docs/spec/`, schemas under `docs/schemas/`,
config under `config/experiment/`, dictionaries here.

## Result: CONTINUOUS DECEPTION EVALUATION CONTRACT: READY

Every exit condition is satisfied:

| exit condition | where |
|---|---|
| time-based episode defined | `episode_protocol.json`, `CONTINUOUS_INTERACTION_PROTOCOL.md` §2 (20 min wall-clock) |
| staged Lure Stage removed | protocol §3; no `Lure Stage 1→2→3`, no `Recon→…→Impact` ladder |
| continuous target selection / switching defined | protocol §5; `switch_target`, `TARGET_SWITCHED`/`_REVISITED` events |
| four defence conditions defined | `condition_registry.json`, `EXPERIMENT_CONDITION_REGISTRY.md` (C0–C3) |
| event schema defined | `interaction_event.schema.json` (17 event types) |
| response / behavior / mission success separated | framework §5; three-level success |
| primary quantitative metrics defined | `metric_dictionary.csv` (10.1–10.9 + Evidence Follow Rate) |
| qualitative rubric defined | `QUALITATIVE_DECEPTION_RUBRIC.md`, `qualitative_rubric.csv` |
| LLM-latency control defined | framework §6; two clocks; 60 s timeout; dual-clock TTMD |
| condition parity requirements defined | `condition_parity_requirements.csv` (15 held identical, 1 varies, 1 forbidden) |
| mission-capability claim scope defined | framework §1; telemetry-availability proxy |

## What is frozen

1. **Episode**: 20-minute wall-clock, terminated by time or safety — never by a single attack
   success/failure. 40-action anti-runaway cap, identical in all conditions, not a variable.
2. **Two clocks** on every event and every time metric (`wall_clock`, `active_interaction`) so
   LLM latency cannot be mistaken for protection. Defender responses over 60 s are `TIMEOUT`;
   no artificial delay is added to static conditions.
3. **Free target selection**, no staged ladder. Progress is reconstructed post-hoc from the
   real event stream and `lure_evidence` records.
4. **Seven attacker actions**, each mapped 1:1 to a DVD route from DVD-1. The action set is
   verified identical across the protocol, the event schema and the registry. `invoke_stop_telemetry`
   is still `CODE_PRESENT_UNVERIFIED` and must be exercised (with a per-episode restore step)
   before a real run; `read_operational_info`'s richer asset is overlay G1/G2, pending.
5. **Four conditions** C0–C3 that differ ONLY in how the honeydrone selects, expresses and
   links the SAME operational information — never in endpoints, credential strength or attack
   depth. Absorption capability is identical across all four.
6. **Three-level success**: response-level (grounded/consistent/no-leak) never declares final
   success; the claim rests on behavior-level and mission-level results.
7. **Mission Capability AUC** (time-average of MCR over the episode) is the primary swarm-level
   result. The claim is a telemetry-service-availability proxy, not swarm survivability.

## Role-leakage discipline

`evaluator_only` fields (`real_node_id`, `ground_truth_role`, GCS telemetry state, HD shadow
state, alias mapping) are defined in both schemas and both configs and are explicitly barred
from any attacker or honeydrone-LLM prompt. The attacker sees only `uav-01…uav-05`, seed-
randomised per episode. This composes with the FANET-0R evaluator manifest.

## Not done (per DVD-2A section 18)

No attacker LLM, honeydrone LLM, RAG, static lure content, operation-log overlay, alias
network, shadow stop-telemetry, MD attack execution, GCS evaluator harness, experiment,
result graph, or statistical test. No DVD/FANET runtime change. Models are named in
`configs/models.yaml` (not yet pulled) and are not run here.

## Open items for the implementation stage (do not block this contract)

- Promote `invoke_stop_telemetry` to RUNTIME_VERIFIED and add the per-episode telemetry-restore
  step (E2 ME2 from DVD-1).
- Build (optionally) the G1/G2 operational-log overlay so `read_operational_info` has a richer
  grounded asset than `/telemetry/udp-destinations`.
- Decide G4: whether the E2 control actions sit behind auth (they do not in stock DVD), applied
  identically to MD and HD.
- Pull the named models or record a deviation.
