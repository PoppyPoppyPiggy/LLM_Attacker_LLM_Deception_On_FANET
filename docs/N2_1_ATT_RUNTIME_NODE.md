# N2-1 — ATT Runtime Node

A minimal, bounded attacker runtime that generates **real ATT-originated network traffic** toward
MD1/HD1 and records **structured observations**. It closes the N1-3 deferred item
*ATT-originated live-flow validation*: ATT flows traverse the existing N1-3 deterministic
impairment proxy (ADR 0014), so a scheduled ATT→target outage produces observable ATT timeouts.

**N2-1 is transport + observation only.** No belief state, no planning, no rule-based attack model,
no LLM/RAG, no honeytoken/deception, no MCP. See ADR
[0015](adr/0015-att-runtime-as-host-process.md).

## Architecture

```
ATT Runtime (attacker/att_runtime.py — one host process)
├─ Target Registry          explicit allow-list (attacker/att_targets.json)
├─ Bounded Network Executor  probe_endpoint / query_telemetry / wait_observe
├─ Request/Response Correlator  probe echoes matched by request_id tag
├─ Observation Recorder      append-only JSONL, excludes ground-truth labels
├─ Timeout/Budget Guard      per-action timeout bounds + total-action budget
└─ Health/Status Endpoint    GET /health, GET /observations, POST /action
```

It exposes **no** arbitrary shell / URL / port / raw packet generation / host filesystem /
Docker socket. Only registered actions against explicitly allow-listed targets.

## Logical vs. runtime identity

| Property | Value |
|---|---|
| `node_id` | `ATT` |
| `fanet_ip` (logical) | `10.20.0.200` |
| `forwarding_enabled` | `false` |
| `mavlink_sysid` | `null` |
| runtime binding | pod bridge gateways `10.31.<octet>.1` + loopback HTTP control port |

The logical FANET identity (`10.20.0.200`) is **never** equated with the Docker control-plane
address the process happens to bind (ADR 0015).

## Allowed action scope

`probe_endpoint`, `query_telemetry`, `wait_observe` — transport/observation validation only, **not**
the final attack model. Strict typed request:

```json
{"action": "query_telemetry", "target_id": "MD1", "request_id": "req-001", "timeout_ms": 1500}
```

- `probe_endpoint` — ATT sends a tagged datagram to the target's impairment-pair proxy listener; the
  proxy forwards it to ATT's sink → a round-trip measuring the ATT→target path. Needs no target
  cooperation; a partition window drops it → timeout.
- `query_telemetry` — ATT observes the target's real telemetry teed to ATT through the same proxy
  (companion `/add-udp-destination`); no telemetry in the window → timeout.
- `wait_observe` — passive observation window; counts datagrams.

Unknown target / non-udp protocol / missing request_id / out-of-bounds timeout / unknown action are
all rejected at the boundary; a request cannot inject a destination, port, or URL (the executor uses
the registry only).

## Target registry

`attacker/att_targets.json` — explicit allow-list. Each target defines `logical_target_id`,
`allowed_protocol` (udp), `allowed_destination`, `allowed_port` (the pair proxy listener),
`impairment_pair`, `sink_host`/`sink_port` (where the proxy delivers to ATT), and timeout bounds.

| target | impairment_pair | allowed_destination:port (proxy listener) | ATT sink |
|---|---|---|---|
| MD1 | ATT:MD1 | 10.31.1.1:15013 | 10.31.1.1:16001 |
| HD1 | ATT:HD1 | 10.31.5.1:15055 | 10.31.5.1:16005 |

## Endpoint mapping (N1-3 integration)

`dvd/runtime/impairment_mapping.json` ATT pairs now point their **upstream at the ATT sink** and are
`live_source: true`:

- `ATT:MD1` — listen `10.31.1.1:15013` → upstream `10.31.1.1:16001`
- `ATT:HD1` — listen `10.31.5.1:15055` → upstream `10.31.5.1:16005`

Listeners are unique, both endpoints stay inside the target pod's octet (no MD1↔HD1 crossover — the
proxy allowlist refuses it on **either** endpoint), and **GCS→MD1 and other pod control paths are
untouched** (ATT observation uses a *separate* companion fan-out destination; the GCS keeps its own
direct copy).

- **Impairment disabled** → ATT direct behavior (companion tees telemetry straight to the ATT sink,
  or the proxy runs a clean/passthrough schedule) — no impairment.
- **Impairment enabled** → the pair-specific proxy runs an impairment schedule; ATT flows are
  suppressed/delayed accordingly. Impairment is **explicit** — the ATT runtime applies none itself.

## Observation contract

Append-only JSONL (`artifacts/attacker/…`, gitignored). Fields: `wall_clock_timestamp`,
`monotonic_elapsed_ms`, `run_id`, `episode_id`, `att_node_id`, `request_id`, `action`, `target_id`,
`logical_pair`, `result`, `reason`, `latency_ms`, `bytes_sent`, `bytes_received`, `timeout`,
`network_schedule_id`, `network_seed`, `trace_id`.

**No ground-truth role labels** (`mission_drone`, `honeydrone`, `validated_diversion`,
`defender_win`, `node_type`, `is_decoy`, `role`, `ground_truth`) — the recorder rejects them. ATT
sees only visible target IDs at this stage.

## Validation methodology (interval-aware)

**The impairment replay timing and the attacker observation timing are evaluated separately.
Requests crossing an impairment transition boundary are excluded from the steady-state
pre/partition/post ratios.** Three time domains share one system-wide `CLOCK_MONOTONIC`:

- **schedule** `T_sched_down/up` (impairment schedule → proxy `scheduled_apply_time`),
- **proxy apply** `T_apply_down/up` (proxy `IMPAIRMENT_WINDOW_APPLIED.actual_apply_time`) — the
  authoritative "when impairment was actually activated",
- **ATT observation** — each probe is an interval `[request_started_at, request_completed_at]`.

Each probe is classified against `[T_apply_down, T_apply_up)`: **PRE** (completed < down),
**BOUNDARY_DOWN** (straddles down), **PARTITION_CORE** (started ≥ down and completed ≤ up),
**BOUNDARY_UP** (straddles up), **POST** (started ≥ up). BOUNDARY_* are excluded from ratios and
reported separately — there is **no empirical guard-band**. Fixed thresholds (declared in
`attacker/att_eval.py`, never tuned per experiment): PRE ≥ 0.95, PARTITION_CORE success ≤ 0.10
(or timeout ≥ 0.90), POST ≥ 0.95. **Proxy timing accuracy** (`T_apply − T_sched`) is reported
apart from **ATT observation delay** (probe cadence + request duration + timeout), which is *not*
pure network latency.

## Validation status — N2-1 = PASS

**Static / hermetic — verified:** 29 N2-1 contract tests (`test_att_runtime_contract.py`, incl. the
interval-aware classification tests) PASS; full repo suite **213 tests** PASS; repo validator PASS;
overlay drift PASS; upstream pristine (`d757a31…`).

**Live A0–A4 on the real DVD runtime — EXECUTED (one final A0–A4 sequence, one code revision).**
Consolidated in `artifacts/attacker/N2_1_live_validation_summary.json` (gitignored).

| Experiment | Result |
|---|---|
| **A0** direct reachability | ATT→MD1 12/12 and ATT→HD1 12/12 success (ratio **1.0**), 0 cross-target observations |
| **A1** ATT→MD1 partition/recovery | PRE **1.0** (48), PARTITION_CORE **1.0 timeout** (17/17), POST **1.0** (134); BOUNDARY_DOWN 0, BOUNDARY_UP 1; proxy lateness down 76.9 ms / up 81.5 ms |
| **A2** ATT→HD1 partition/recovery | PRE **1.0** (48), PARTITION_CORE **1.0 timeout** (17/17), POST **1.0** (134); BOUNDARY_UP 1; proxy lateness down 80.3 ms / up 82.2 ms — closes the deferred ATT→HD1 live path |
| **A3** pair + pod isolation | MD1 PARTITION_CORE **1.0 timeout** (13/13); ATT→HD1 control **1.0**, HD1 route changes **0** (no cross-pair); continuous sampler **59/59 samples RestartCount=0 + MD2 HTTP 200** |
| **A4** real I2 (M1-derived) transient | proxy confirms the real ATT→MD1 route down/up; PRE **1.0** (284), PARTITION_CORE 6 probes (2 timeouts), POST **1.0** (110), proxy down-lateness 9 ms → **ATT observation DEMONSTRATED** |
| Cleanup (all) | CLEAN — no residual container / network / process / listener / PID file |

**All 11 material criteria PASS** under the fixed interval-aware protocol; every cleanup CLEAN.
Proxy application lateness (~70–82 ms on the synthetic schedules, ~9 ms on A4) is the proxy's own
recv-poll granularity, measured from proxy events — **not** attributed to the network transition.
*(A3 health capture uses a continuous sampler because the docker API / MD2 Flask are transiently
starved during the probe burst; the containers themselves never degrade — a no-load 100 s check
held 12/12 healthy, 0 restarts throughout.)*

## Limitations

- Observer/round-trip model over UDP; per-hop and TCP flows are out of scope.
- `query_telemetry` depends on the target companion teeing telemetry to ATT via
  `/add-udp-destination` + a telemetry (re)start; documented in the runbook.
- ATT records observations only — no belief, no plan, no attack model (later N2 phases).
- Single attacker node, two targets; not generalized to the full FANET.

## Next

**N2-2 — Strict JSON Attack Action Schema + Deterministic ATT Executor semantics.** See
`docs/CLAUDE_HANDOFF_N2_2_ATTACK_ACTION_SCHEMA.md`.
