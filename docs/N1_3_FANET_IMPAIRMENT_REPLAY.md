# N1-3 — Deterministic FANET Impairment Replay

Converts normalized OMNeT++/INET FANET results (N1-1/N1-2) into a **deterministic, time-indexed
impairment schedule** that is replayed against **real DVD runtime traffic**. OMNeT++ does **not**
run during replay. This is FANET analysis **Level 2** (spec §5 / ADR
[0014](adr/0014-deterministic-impairment-replay-before-live-omnetpp.md)); live OMNeT++
Network-in-the-Loop (Level 3) is explicitly out of scope here.

```
DVD/ArduPilot trajectory ─▶ OMNeT++ offline sim ─▶ impairment schedule ─▶ DVD runtime impairment
        (N1-2)                     (N1-1/N1-2)            (N1-3 gen)            (N1-3 proxy)
```

**Scientific purpose.** A frozen schedule lets every later S0–S4 / H0–H4 attack/deception
condition experience the *same* mobility, network seed, link availability, delay, jitter, loss,
and bandwidth — matched network conditions across baselines, reproducible by construction.

## Architecture decision (ADR 0014)

- **Offline, not live.** The main experiment replays a pre-computed schedule; no
  `RealTimeScheduler`, TAP/TUN, Mininet, or co-simulation. Reproducibility over live coupling.
- **Injection = research-owned deterministic UDP proxy (Option B), not tc/netem.** The proxy's
  loss/jitter PRNG is **seeded from `network_seed`**, so a replay is bit-reproducible (spec §4) —
  a property stock `netem` cannot provide. It holds **no kernel/qdisc/route state**, so cleanup is
  a process teardown (spec §12). The current DVD runtime has pod-local control harnesses, not the
  final shared FANET GCS/ATT nodes, so a logical→endpoint **mapping layer** is needed anyway and
  the proxy's endpoint table *is* that layer (spec §10). tc/netem is documented as the future
  higher-fidelity Level-3 mechanism, gated behind a later ADR.

## Inputs and provenance (spec §5)

The generator consumes an OMNeT++ run directory: `link_trace.jsonl`, `route_trace.jsonl`,
`run_manifest.json`. Every schedule records its exact source in `provenance`:
`simulation_run_id`, `scenario_id`, `network_seed`, `configuration_hash` (SHA-256 of the source
manifest), `trajectory_metadata_hash`, `source_manifest_path`, and a `toolchain` block
(`omnetpp_version`, `inet_version`, `git_commit`, `generator_version`). Nothing is derived from
screenshots or visual inspection.

## Derivation rules (spec §8) — and the honesty boundary

The N1-1/N1-2 source is **unit-disk**: `snir` and `packet_error_rate` are `null`. So the only
impairment **derivable** from it is availability:

| Source condition | `link_up` | `route_available` | `loss_probability` | `delay/jitter/bandwidth` |
|---|---|---|---|---|
| end-to-end route exists | true | true | **null** (not measured) | **null** (not measured) |
| physically connected, no route | true | false | **1.0** (derived) | null |
| no physical path | false | false | **1.0** (derived) | null |

- **Direct-link vs end-to-end are separated (§8).** These are **end-to-end logical pairs**
  (e.g. GCS↔MD1 are multi-hop peers whose *direct* radio link is always down). `link_up` here
  means end-to-end physical connectivity; effective end-to-end loss is driven by
  `route_available`, never by the down direct link. The initial proxy applies impairment at the
  logical source→destination flow (end-to-end); per-hop enforcement is future work — stated, not
  hidden.
- **Missing measurements are never zeroed.** An `omnetpp_trace_derived` up+routed window leaves
  delay/jitter/loss/bandwidth `null`; the validator rejects a `0` there.
- **No invented radio values.** Configured impairment *magnitudes* appear **only** in the I4
  synthetic scenario (`derivation_method = synthetic_validation`), never in derived schedules.

Granularity is **piecewise-constant** windows (spec §7): the generator samples on a configurable
aggregation interval (100/200/500/1000 ms; default 500) and coalesces consecutive identical
samples, so a schedule is a compact set of windows, not one record per packet.

## Schedule schema

`docs/schemas/fanet_impairment_schedule.schema.json` — a document with `provenance`,
`aggregation_interval_ms`, `derivation_method`/`derivation_version`, `pairs`, and `records`.
Each record carries the spec §6 fields (`timestamp_start/end`, `src/dst_node`, `link_up`,
`route_available`, `delay_ms`, `jitter_ms`, `loss_probability`, `bandwidth_kbps`,
`source_link_state`, `source_route_state`, derivation metadata) plus optional
`queue_limit_packets` / `reorder_/duplicate_/corrupt_probability` (not enabled in N1-3 — no
source evidence). Units are explicit in the schema: delay/jitter in **ms**, bandwidth in
**kbit/s**, probabilities in **[0,1]**.

## Variants (spec §9)

| Variant | Source | Role |
|---|---|---|
| **I0** | none | no-impairment control (0 records, passthrough) |
| **I1** | `T3-M0-AODV` | M0 static baseline schedule |
| **I2** | `T3-M1-AODV-DVD` | M1 real-trajectory-driven schedule |
| **I3** | `T3-M1-AODV-DVD` | I2 restricted to route-availability transitions (AODV repair events) |
| **I4** | synthetic | controlled partition/recovery + delay + loss — `derived_validation_scenario` |

I4 is **explicitly synthesized** for runtime validation and labelled as such; it is never
presented as observed from N1-2 traces.

### Self-check against the real local artifacts (offline, non-live)

Generated from the committed N1-2 run artifacts (seed 0), the I2 schedule for the mapped pairs
shows GCS↔MD1 / GCS↔MD2 **sustained available** (no partition = mission continuity) and
**ATT→MD1 a transient route-unavailable window at t≈[15.5, 16.0] s (loss=1.0)** — anchored to the
documented AODV route-repair at ~16 s driven by the real MD3 trajectory. Byte-identical on
re-run (deterministic). *(This is a generator self-check on existing traces, not a new sim run.)*

## Runtime injection: the impairment proxy

`dvd/runtime/impairment_proxy.py` — per logical pair, a UDP relay applies the active window:
route/link down ⇒ drop-all; else a seeded Bernoulli loss draw + delay + jitter (+ bandwidth cap).

- **Mapping / allowlist** — `dvd/runtime/impairment_mapping.json` maps `SRC:DST` → the **real** DVD
  endpoint: the pod's Docker **bridge gateway** (`10.31.<octet>.1`) as the proxy listener,
  forwarding to that pod's **GCS** (`10.31.<octet>.4:14550`). The impairable flow is the pod's
  **companion→GCS MAVLink telemetry** stream. The allowlist permits **loopback + `10.31.0.0/16`**
  (pod control nets, ADR: NOT FANET) only; it **refuses the host default route, other subnets,
  Docker control-plane addresses, broad `0.0.0.0` binds, and cross-pod octets on either endpoint**
  (an MD1 pair cannot bind or forward to MD2's subnet). GCS↔MD1/MD2 carry a live source; the
  ATT→MD1/ATT→HD1 pairs are declared (`live_source:false`) with no ATT runtime node yet (§10).
- **Backward-compatible endpoint override** — `stack_generator/pod.compose.yaml` sets
  `DVD_GCS_ENDPOINT=${POD_IMPAIRMENT_GCS_ENDPOINT:-${GCS_IP}:14550}`. Impairment **disabled** (var
  unset) → frozen direct `${GCS_IP}:14550`; **enabled** → the pod's companion sends to the
  pair-specific proxy listener, which forwards to the real GCS. Only explicit config routes through
  the proxy; no pod env sets the override by default.
- **Dry-run (`--dry-run`, spec §13)** — prints every planned window/op and the cleanup plan and
  performs **no** socket bind or forwarding. Validated (test N1I-07: the listen port is still free
  afterward).
- **Clock (spec §15)** — `t0 = time.monotonic()`; windows are triggered off **monotonic elapsed
  time**, never wall-clock. Each applied window logs `scheduled_apply_time`, `actual_apply_time`,
  `apply_lateness_ms`.
- **Events (spec §14)** — `IMPAIRMENT_REPLAY_START/END/ABORTED`, `IMPAIRMENT_WINDOW_APPLIED`,
  `LINK_STATE_CHANGED`, `ROUTE_AVAILABILITY_CHANGED`, `IMPAIRMENT_CLEANUP_START/RESULT`, with
  stable fields (`schedule_id`, `simulation_run_id`, `scenario_id`, `network_seed`,
  `src/dst_node`, `window_start/end`, `result`, `reason`). Written to a separate impairment log,
  not the DVD episode envelope.
- **Cleanup (spec §12)** — sockets always closed on success/failure/signal; a pidfile enables
  `dvd/runtime/impairment_cleanup.py` (emergency stop). The proxy never creates kernel/qdisc/route
  state, so there is nothing else to restore.

## Validation status — N1-3 = PASS

**Static / offline — verified:**
- 40 N1-3 contract + integration tests (`tests/integration/test_fanet_impairment_contract.py`)
  PASS; full repo suite **184 tests** PASS; repo validator PASS; upstream pristine.
- I0–I4 generated + schema-validated from the real local M0/M1 artifacts (offline).
- V0 dry-run performs no state change; V1 delay / V2 loss / V4 partition validated on the
  **loopback** measurement harness (real forward/drop/delay; deterministic).

**Live runtime validation — EXECUTED on the real DVD runtime (MD1 + MD2, minimal safe set per
§16; not the full five-pod runtime).**

### V3 — MD1 impaired, MD2 direct control (live DVD MAVLink telemetry)
The MD1 companion→GCS telemetry (~118 datagrams/s) was routed through the proxy; a
clean→partition→recover schedule (partition [12,24] s of a 40 s run) was replayed inline.

| Metric | Observed |
|---|---|
| rx / tx / dropped (real MAVLink datagrams) | **4704 / 3293 / 1411** |
| observed delivery PDR | **0.70** (12 s partition of 40 s ⇒ 30 % suppressed — exact match) |
| scheduled partition | **12 s of a 40 s run** |
| state transitions applied | down @ 12.0 s, up @ 24.0 s |
| maximum apply lateness | **63 ms** (= 0.1 s recv-poll granularity, sub-100 ms) |
| MD2 direct control | endpoint `10.31.2.4:14550`, **never in the proxy path — unaffected** |
| container health | all **eight** containers `RestartCount=0`, `running` (12 s blackout caused no restart/recovery) |
| cleanup | proxy self-terminated, pidfile removed; `podctl down` removed containers + nets; no residual proxy/listener/kernel state |

Real MD1→GCS telemetry was suppressed **precisely** during the scheduled partition and resumed on
recovery — deterministic FANET impairment replayed on live DVD traffic, with the MD2 control pod
structurally isolated and healthy.

### V5 — real I2 (M1-derived, seed 0) schedule replayed on live MD1
| Metric | Observed |
|---|---|
| rx / tx / dropped | **2352 / 2352 / 0** |
| observed PDR | **1.0**, no state transitions |

**PDR = 1.0 is the expected, faithful result:** I2 marks the GCS→MD1 mission path as
**continuously available** (`route_available=true`, `loss=null` over the whole run — the real MD3
trajectory causes no partition on that pair), so a correct replay delivers all live telemetry
unimpeded. This confirms the real M1-derived schedule imposes **no false impairment** on the live
mission pair and preserves mission telemetry continuity.

### Live vs. schedule/loopback-only validation (explicit scope)
- **Live, real DVD traffic:** GCS→MD1 (V3 partition/recovery, V5 continuity) and the MD2 direct
  control. These are the only pairs with a live source in the current runtime.
- **Schedule- + loopback-only:** the **ATT→MD1** and **ATT→HD1** pairs. Their schedules are
  generated and schema-validated, and the ATT→MD1 transient (route-unavailable ~[15.5,16.0] s in
  I2) is exercised on the loopback harness — but there is **no ATT runtime node**, so they are
  **not** validated on live DVD traffic. **ATT-originated live-flow validation is DEFERRED to N2**
  (which builds the ATT runtime node); no fake ATT source is created to close it early.

## Limitations

- **Application-layer end-to-end proxy**, not per-hop kernel impairment — UDP datagram relay
  (fits MAVLink UDP); TCP and per-hop enforcement are future work.
- **Availability-only magnitudes from the unit-disk source** — up-link delay/jitter/loss are
  `null` (not measured); real magnitudes await a calibrated radio (still AODV + unit-disk,
  per the N1-2 baseline; no radio change without an ADR).
- I4 partition/delay/loss magnitudes are **synthetic** validation stimuli, not observations.
- Single moving node / single topology inherited from N1-2 — not generalized to the full FANET.

## Acceptance matrix

| # | Criterion | Result |
|---|---|---|
| Schema / generator / provenance | strict schema, deterministic generation, complete provenance | PASS |
| I0–I4 variants | generated + schema-validated from real M0/M1 artifacts | PASS |
| Validator invariants | monotonic, bounded, no-silent-zero, route-loss=1.0 | PASS |
| Dry-run (V0) | no host/container/network state changed | PASS |
| Allowlist / cross-pod | host route + Docker CP + cross-pod octet rejected (both endpoints) | PASS |
| Backward-compatible override | unset → direct GCS; set → proxy listener | PASS |
| V1 delay / V2 loss / V4 partition | loopback measurement harness (deterministic) | PASS |
| **V3 live** | MD1 partition/recovery on real telemetry, PDR 0.70, ≤63 ms lateness | **PASS** |
| **V3 isolation / health** | MD2 direct + unaffected, all 8 containers RestartCount=0 | **PASS** |
| **V5 live** | real I2 replay on live MD1, PDR 1.0 (faithful continuity) | **PASS** |
| Cleanup | proxy teardown + pod-down leave no residual state | PASS |
| Regressions / integrity | 184 tests PASS, repo validator PASS, upstream pristine | PASS |
| ATT→MD1 / ATT→HD1 live | **DEFERRED to N2** (no ATT runtime node yet) | DEFERRED |

**N1-3 = PASS.** ATT-originated live-flow validation is explicitly deferred to N2.

## Next

**N2 — Attacker/Deception Foundation** (schema-first, no LLM yet). N2-1 builds the ATT runtime node,
which unblocks the deferred live ATT→MD1 / ATT→HD1 impairment validation. See
`docs/CLAUDE_HANDOFF_N2_ATTACK_DECEPTION_FOUNDATION.md`.
