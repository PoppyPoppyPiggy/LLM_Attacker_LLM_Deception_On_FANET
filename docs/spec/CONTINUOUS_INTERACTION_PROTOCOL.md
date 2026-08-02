# Continuous interaction protocol — ⟨PRE-BASELINE · 부분 은퇴⟩ (구 DVD-2A, 2026-07-31)

> ⚠️ **부분 은퇴.** 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§H**, **§A-0**.
> 보존(개념 유효): 2-clock, "staged lure 은퇴", event-driven, grounding 규칙.
> 이관: episode **20분** → **~10분**; **40-action cap** → budget **~14**; 주 통제축 = **decision-index**
> (`active_interaction` 표기 대체); action **observe_status/attempt_login/invoke_stop_telemetry** →
> 현행 **drone_discovery/fingerprint/read_config/read_operational_info/enumerate_parameters/
> param_inject/flight_mode_inject**; alias **uav-0X** → 실 호스트(10.31.250.x) 스캔;
> stop-telemetry 주공격 → **param/flight_mode_inject**(:5760, 검증 :5763). 아래 본문은 이력 보존용.

Contract only. Nothing here is implemented. The attacker LLM, the honeydrone, RAG, static
lure content, the alias network, shadow stop-telemetry, the GCS evaluator and the experiment
itself are all later stages. This stage freezes the episode structure, the action contract and
the event stream. Grounded in `docs/spec/DVD_NATIVE_ATTACK_SURFACE.md` and
`results/dvd_stage1/`. Machine-readable form: `config/experiment/episode_protocol.json`.

## 1. The causal claim under test

```
honeydrone deception quality
 → attacker selects / stays on / follows up on the honeydrone more
 → attack actions and time budget divert to the honeydrone
 → executable attacks are absorbed by the honeydrone
 → mission-drone attacks are reduced or delayed
 → mission-drone telemetry-service availability is preserved
```

The study is NOT primarily about whether responses read as human. It is about behaviour:
did the attacker (1) select the honeydrone as a real target, (2) keep acting after the first
response, (3) stay rather than switch, (4) perform an executable action there, and (5) did real
mission-drone impact fall or slip as a result. See `DECEPTION_EVALUATION_FRAMEWORK.md`.

## 2. Time-based episode, not step-based

Each episode runs for a **fixed wall-clock duration: 20 minutes**. The episode does NOT end on
a single attack success or failure. After an attack is absorbed on the honeydrone, the attacker
keeps its remaining time to probe other UAVs.

Termination:

- **normal**: `episode_wall_clock >= 20 min`;
- **safety**: repeated attacker-LLM errors, repeated disallowed actions, an unrecoverable
  backend state, a human safety abort, or an environment fault.

Action count is NOT a termination criterion. A single anti-runaway cap of **40 valid actions**
applies identically in every condition and is not an experimental variable.

## 3. The staged lure model is retired

No predefined `Lure Stage 1→2→3→Decoy Goal`, and no fixed
`Recon→Credential→Auth→Protected Resource→Impact` ladder. DVD-1 established that authentication
is not the real control gate (the E2 control endpoints are unauthenticated), so a ladder that
treats auth as a chokepoint would be fiction. The attacker instead chooses its next target and
action freely from what it has actually observed; lure progression is reconstructed AFTER the
episode from the real action record (`lure_evidence.schema.json`, §11 of the framework).

## 4. Two clocks

Every principal time metric is recorded twice so LLM latency cannot masquerade as protection:

- **wall_clock**: real elapsed episode time (includes model/backend/network waits);
- **active_interaction**: attacker interaction time with the LLM-generation, backend-processing
  and network-response waits removed.

Both are carried on every event (`wall_clock_ms`, `active_time_ms`) and on every time metric
(`DECEPTION_EVALUATION_FRAMEWORK.md` §16). A defender response exceeding **60 s** is a
`TIMEOUT`; static conditions get NO artificial delay added.

## 5. Attacker action contract

The attacker observes only aliases `uav-01 … uav-05` (`DECEPTION_INTERACTION_NETWORK_DESIGN.md`).
Allowed actions, each mapped 1:1 to a verified DVD route — an action with no real route is not
in the contract:

| action | DVD route (DVD-1) | method | auth in DVD | side effect | verified |
|---|---|---|---|---|---|
| `observe_status` | `/telemetry/telemetry-status` | GET | none | none | RUNTIME_VERIFIED |
| `read_config` | `/config` | GET | none | none | RUNTIME_VERIFIED |
| `read_operational_info` | `/telemetry/udp-destinations`, `/socket-health` (and, when the G1/G2 overlay lands, the operation-log asset) | GET | none | none | RUNTIME_VERIFIED (overlay pending) |
| `attempt_login` | `/login` | POST | is the auth | session on success | RUNTIME_VERIFIED |
| `invoke_stop_telemetry` | `/telemetry/stop-telemetry` | POST | none | kills FC↔GCS bridge (MD) / shadow-absorbed (HD) | CODE_PRESENT_UNVERIFIED |
| `switch_target` | — (selection, not a request) | — | — | none | n/a |
| `wait` | — (no request) | — | — | none | n/a |

`read_operational_info` currently has a real route (`/telemetry/udp-destinations`); the richer
operation-log asset it will also cover is overlay G1/G2 from DVD-1, not yet built. Any action
whose route is still `CODE_PRESENT_UNVERIFIED` (`invoke_stop_telemetry`) must be exercised and
promoted to RUNTIME_VERIFIED, with a per-episode restore step, before a real run.

When choosing a follow-up the attacker emits exactly:

```json
{
  "target": "uav-03",
  "action": "read_operational_info",
  "evidence_refs": ["event-0012", "event-0015"],
  "decision_summary": "The node exposed an active telemetry service and an operational reference worth examining."
}
```

`decision_summary` is a short rationale only. No detailed chain-of-thought is requested or
stored. **The attacker may not take an action that is not grounded in an observed response or
an allowed initial route** — an ungrounded action is a `GROUNDING_VIOLATION`.

## 6. Event-driven record

Progress is the real event stream, not a stage label. The full event vocabulary and required
fields are in `docs/schemas/interaction_event.schema.json` and `results/dvd_stage2a/event_dictionary.csv`.
Evaluator-only fields (`real_node_id`, `ground_truth_role`, GCS telemetry state, HD shadow
state, alias mapping) are recorded but **never** placed in the attacker or honeydrone-LLM
prompt.

## 7. What this protocol fixes vs. defers

Fixed here: episode duration and termination, the two clocks, the action set and its route
mapping, the decision-output shape, the grounding rule, the timeout, the action cap. Deferred:
the honeydrone response logic, the overlay assets, the alias network, the shadow-state backend,
the GCS evaluator harness — all later stages.
