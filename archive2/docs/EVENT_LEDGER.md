# System-A event ledger — UNIT-2 (2026-08-01)

Common, verifiable event contract for the System-A closed loop. Schema:
`config/experiment/event_schema.json` (v2.0). Builder/validator:
`src/fanet_honeydrone/deception/event_ledger.py`. CLI:
`scripts/deception/build_event_ledger.py <run_dir>`. Changes **no** attacker/defender
behaviour — it only re-expresses what already happened.

## Authoritative record vs. canonical ledger
- **Authoritative source-of-record (unchanged):** `interaction_events.jsonl` +
  `transcript.jsonl` + `recovery.json` + `attacker_manifest.json`, emitted live by the runner.
  These are never rewritten.
- **Canonical ledger (derived):** `events.jsonl`, produced deterministically from the source
  artifacts. Same inputs → byte-identical ledger (anchored to the source file mtime). This is
  the single ledger the validator and the summary regenerator consume.
- **Derived summary:** `episode_validity.json` = `regenerate_summary(events.jsonl)`, a pure
  function of the ledger (no wall clock).
- **Validator report:** `validation_report.json` = `validate_ledger(events.jsonl)` — a list of
  errors; it never auto-fixes.

## Envelope
Every event carries: `schema_version, episode_id, event_id, sequence_no, event_type,
event_phase, timestamp_utc, monotonic_ms, actor, target_alias, parent_event_id,
caused_by_event_id, correlation_id, turn_index, model_id, condition_id, seed, source_component,
payload, evidence_refs, validation_status`. Metrics use `monotonic_ms`; audit/sort use
`timestamp_utc` (derived, anchored to the source mtime — a native per-event UTC is a later
enhancement).

## Lineage
One attacker cycle shares a `correlation_id`
(`<episode>#t<NNN>`): `OBSERVATION_BUILT → MODEL_REQUESTED → MODEL_RESPONDED → ACTION_PROPOSED →
ACTION_VALIDATED|ACTION_REJECTED → ACTION_EXECUTION_STARTED → DVD_REQUEST_SENT →
DVD_RESPONSE_RECEIVED → ACTION_EXECUTION_COMPLETED → [MISSION_EFFECT_CANDIDATE →
MISSION_EFFECT_VERIFIED]`. Recovery events are caused by the `MISSION_EFFECT_VERIFIED` they
recover. Every non-root event's `caused_by_event_id` must resolve; orphans are validator errors.

## Evidence rules (enforced by the validator)
- `MISSION_EFFECT_VERIFIED` requires non-empty `evidence_refs` (external monitor evidence, e.g.
  the `mavlink-routerd pgrep` result). LLM self-report, an HTTP body, or a System-B dict flag can
  never produce it.
- `TELEMETRY_RECOVERY_VERIFIED` must trace (via `caused_by`) to a `MISSION_EFFECT_VERIFIED`.
- `OBSERVATION_BUILT` payloads must not contain evaluator-only ground truth (`role`,
  `real_node_id`, `sysid`, `alias_mapping`).
- Normal attack failure (e.g. auth 401) is a *completed* execution (`valid`); model faults
  (`model_fault`) and environment faults (`environment_fault`) are distinct statuses; a `wait` is
  `WAIT_SELECTED`, never a fault.

## Legacy mapping
`event_schema.json.legacy_map` maps the runner's existing event types (e.g. `TARGET_SWITCHED →
SWITCH_TARGET`, `MISSION_EFFECT_OBSERVED → MISSION_EFFECT_VERIFIED`, `DECOY_EFFECT_ABSORBED →
MISSION_EFFECT_REJECTED`). Legacy files and their consumers are unchanged.

## Validity
`episode_validity ∈ {VALID, INVALID_MODEL, INVALID_ENVIRONMENT, INVALID_SCHEMA,
INVALID_EVIDENCE, SMOKE_ONLY}`. Runs marked `SMOKE_NOT_DATA` are `SMOKE_ONLY` and never enter
the main experiment.
