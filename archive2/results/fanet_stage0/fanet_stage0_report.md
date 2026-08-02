# FANET-0 — scope freeze and baseline audit

2026-07-31 · HEAD `38fb299` · branch `feat/a3-multi-uav` · read-only, nothing committed.
Full manifest: `fanet_baseline_manifest.json`.

## Gate result: **FAIL**

FANET-0 fails its own §1 gate. The retirement of the N series was incomplete, and the
measurement run I produced in the previous stage carries a retired profile label.

`fanet_nseries_scan.csv` — 301 classified entries:

| classification | entries |
|---|---|
| RETIRED_DOCUMENTATION | 142 |
| UNRELATED_IDENTIFIER | 51 |
| **FALSE_SEMANTIC_REFERENCE** | **47** |
| **ACTIVE_EXPERIMENT_REFERENCE** | **33** |
| BACKWARD_COMPATIBILITY_REJECTION | 18 |
| PENDING_CODE_REVIEW | 10 |

### F-1 · ACTIVE_EXPERIMENT_REFERENCE — a second, untouched N series

The previous stage retired the N profiles in the **mission-replay runners**. A separate N
series lives in the OMNeT ini files and was never in scope of that change. These are
runnable configs, not comments:

* `simulators/omnetpp/fanet/dynamic.ini` — `[Config N1-EDGE-INSTABILITY]`,
  `[Config N3-PARTITION-RECOVERY]`, each with a real BonnMotion trajectory file
* `simulators/omnetpp/fanet/lab_scientific.ini` — `[Config LAB-N0]`, `[LAB-N1]`, `[LAB-N2]`,
  `[LAB-N3]`
* `simulators/omnetpp/fanet/scripts/gen_dynamic_trajectories.py` — generates their inputs
* `simulators/omnetpp/fanet/ned/FanetT3Network.ned:27` — comment "Timed network-condition
  changes for mission profiles N2/N3"

These operate on the attacker/GCS probe flows, not the mission replay, so they did not
contaminate the mission results. They are nevertheless live N-profile experiment
definitions. §14 forbids changing the NED and the OMNeT wireless configuration at this
stage, so they are **reported, not fixed**.

### F-2 · FALSE_SEMANTIC_REFERENCE — the barrier run is labelled `N0`

The ready-barrier measurement was run as `R-BAR-N0-S07` (and its control as
`R-NOBAR-N0-S07`). Neither is a profile run. The label propagated into:

* every one of the 356 `message_id` / `transmission_id` values,
* `results/real_mission_log.csv`, `results/omnet_mission_schedule.csv`,
* `results/omnet_input_manifest.json` (`run_id`), all `barrier_*.json`, all agent logs.

This is my defect from the previous stage. It is cosmetic in mechanism and serious in
consequence: the frozen schedule that FANET-1 will consume announces itself as an N0 run.

### F-3 · FALSE_SEMANTIC_REFERENCE — role leak in the FANET node schema

`docs/schemas/fanet_node.schema.json:32` declares `decoy_capable = true` for HD1 inside the
**FANET radio-node** schema. HD1/MD parity is supposed to hold everywhere except the
deception layer. Annotated "future capability metadata only", but it is in the wrong schema.

Also unresolved: `src/fanet_honeydrone/recorders.py:32,96` still carries a `partition_state`
field with a hardcoded `"connected"` example.

## §2 Baseline freeze

`fanet_baseline_manifest.json` records HEAD, branch, SHA-256 for 17 frozen files, OMNeT++
6.0.3, INET 4.5, g++, Python and Docker versions, image IDs/digests, and adapter version
`1.0`. Dirty files are split: **37 pre-existing**, **2 created by this audit**.

`src/fanet_honeydrone/mission_metrics.py` from the FANET-0 file list **does not exist**; the
module is `scripts/mission_metrics.py`. Recorded in the manifest rather than assumed.

## §3 Data path — 22 checks, `fanet_data_path_validation.csv`

**A · Mission execution — PASS with one defect.** All 5 FCs hold one connected UDP socket to
their own companion:14550; FC tx equals companion rx exactly over 10 s (hd1: 1201/1201). All
5 SYSIDs are distinct and mavproxy logged `Detected vehicle 1..5:1 on link 0` — **blocker B1
is resolved at runtime** (though injected by `dvd_swarm_boot.sh`, so lost on restart).

The defect: `mavlink-routerd` duplicates every packet to `10.31.250.2:14550` **and** `:14560`,
and 14560 has no resident listener. **An unused duplicate UDP destination generated orphan
telemetry traffic and NoPort noise; loss on the active GCS destination was not established.**
(`swarm-gcs` counters: `Udp InDatagrams 17 395 006 / NoPorts 17 374 312`; tx is rate-limited
ICMP port-unreachable.) RESOLVED in FANET-0R section 8.

All 5 simulators are **completely idle** (0 packets in 10 s); they are not in the MAVLink
path. Companion `eth0`/`eth1` roles are **reversed on md2 and md3** relative to the others.

**B · Mission coordination — PASS.** See §6 below.

**C · FANET replay — PASS on all 8 checks.** 356 offered → 356 accepted → 356 single-fire
apps → app `packetSent = 356`. Node mapping validated against `config/mission_nodes.json`;
timestamps carried without rescaling; 11 distinct packet sizes (430–459 B) preserved;
`message_id`, `transmission_id` and `payload_hash` present in every result row; adapter
fail-closed with 5 rejection reasons and 0 rejections on clean input.

**D · Deception separation — PASS, one finding.** The replay schedule contains only the 4
mission message types; every logged record is `message_class = MISSION`; `mission_metrics.py`
reads only the OMNeT delivery trace. TCP/3000 has exactly one listener per companion, and it
is `/interface/app.py`.

Finding: **six stale host processes** `dvd/runtime/n3_4_cyber_service.py` from a 27 Jul run
are still resident — reparented to init, loopback-only UDP, log targets missing, ~0 CPU over
4 days. Inert and unable to reach the container networks, but they are deception-layer code
running on the host during a mission measurement.

## §4 Node parity — PASS at the radio level

`fanet_node_parity.csv`. All five nodes are `AodvRouter` and inherit radio, MAC, routing,
queue, bitrate, range and mobility from global keys. **No node has a radio/MAC/routing/queue
override in `[General]`.**

The `communicationRange = 0m` for HD1 and the BonnMotion mobility for MD3 exist only inside
named configs (`T3-M0-AODV-NO-HD1`, `T3-M1-AODV-DVD`) that the replay does not inherit — the
replay configs declare no `extends`. Verified by section-aware parsing, not by grep.

The only parity breach is F-3 above, and it is in a schema, not in the simulation.

## §5 Traffic semantics — `fanet_traffic_semantics.csv`, `fanet_count_ladder.csv`

Four message types. Every one is a **logical broadcast realised as N−1 = 4 unicast
datagrams**; that is the expansion rule.

| type | logical | datagrams | interval | note |
|---|---|---|---|---|
| heartbeat | 56 | 224 | ~1000 ms | all nodes |
| position_summary | 26 | 104 | ~2000 ms | all nodes |
| neighbor_status | 5 | 20 | on change | event-driven, not periodic |
| mission_phase | 2 | 8 | ~5000 ms | leader MD2 only |

The count ladder — **these are six different quantities and must never be called "the number
of messages"**:

```
logical_messages                    89    what the agents decided to say
udp_datagrams_sent                 416    sendto() calls, startup window included
application_offered                356    after startup exclusion — the OMNeT input
adapter_accepted                   356    fail-closed admission
omnet_packet_sent                  356    one single-fire app per row, 1:1
docker_received_all                416    Docker-plane receipts incl. startup (NOT an OMNeT figure)
docker_delivered_in_offered_window 356    offered datagrams that arrived with a matching hash
omnet_packet_received              263    UdpSink receptions, seed 7, 20 s
```

## §6 Ready barrier — PASS, `fanet_barrier_audit.csv`

| counter | ready_barrier=1 | ready_barrier=0 |
|---|---|---|
| nodes bound | 5 | 5 |
| distinct mission epochs | **1** | 1 (degenerate: barrier disabled) |
| peers seen (min) | **5/5** | 0/5 |
| node start skew | **86.8 ms** | 1246.8 ms |
| raw_send_records | 416 | 448 |
| application_offered | 356 | 356 |
| docker_delivered | **356** | 353 |
| startup_excluded | 60 | 92 |
| invalid | 0 | 0 |
| duplicate | 0 | 0 |
| payload_hash_mismatch | 0 | 0 |
| barrier_failed | 0 | — |
| CONTROL/READY records in traffic logs | **0** | 0 |

All five nodes agreed on one epoch, no application traffic precedes it, CONTROL/READY never
enters the mission logs or the offered schedule, and the Docker plane is lossless.

One honest qualification on **fail-closed**: on barrier timeout the implementation records
`barrier_ok=false` on every message and continues — it is **fail-open with an audit flag**,
not fail-closed. It did not trigger here (0 failures), but a run with a partial barrier would
still produce data. Rejecting such a run is currently a manual step.

## §7 Radio model — `fanet_radio_model_inventory.csv`

26 items: **VALIDATION_ONLY 13, PROJECT_ASSUMPTION 9, UNKNOWN 3, LITERATURE_SUPPORTED 1**.
Zero CALIBRATED.

Absent entirely: propagation model, path loss, carrier frequency, transmit power, receiver
sensitivity, CSMA/CA, contention, backoff, retransmission, warm-up period. Interference is
explicitly disabled. Reception is a boolean function of distance.

**This is a deterministic validation radio and must be described as one.** Never as a
calibrated 802.11 FANET model. Detail in `docs/audit/FANET_CURRENT_MODEL_AUDIT.md`.

## §8 Topology — `fanet_topology_audit.csv`

```
MD1-MD2(219.3m)  MD2-MD3(174.9m)  MD2-MD4(174.9m)  MD2-HD1(219.3m)  MD3-MD4(180.0m)
degree: MD1=1  MD2=4  MD3=2  MD4=2  HD1=1
```

1 connected component · 0 isolated · diameter 2 · reachable ordered-pair ratio 1.0 ·
10 pairs at 1 hop, 10 at 2 hops · **edges time-invariant, route changes structurally 0**.

**MD2 is a star centre and the sole relay for all 10 two-hop pairs** — a structural confound
for any per-node comparison.

On HD1 identifiability: MD1 has the same degree (1) and the same 219.3 m distance to MD2, so
**HD1 and MD1 are structurally interchangeable**. HD1 is not singled out by the topology. No
position change proposed.

## §9 Metrics — `fanet_metric_validity.csv`, `docs/audit/FANET_METRIC_AUDIT.md`

VALID: PDR (as a ratio). VALID_AFTER_FIX: mean delay, p95 delay, state consistency.
UNVERIFIED: median delay, jitter, throughput, hop count — **not implemented**.
DEPRECATED: AoI. NOT_MEANINGFUL_IN_STATIC: recovery time.

**AoI defect reproduced** (`fanet_aoi_defect_repro.csv`), code unmodified. Three sends 1000 ms
apart: delay 100 ms → AoI **+0.4 s**; delay 3000 ms → AoI **−2.5 s**. `last_update` is set to
the receive time, so when delay exceeds the send interval the trapezoid subtracts area. The
replay's mean delay (~0.9–1.0 s) against 1000/2000 ms intervals means the condition holds
constantly; **17 negative `aoi_s_*` cells** exist in the retired pilot metrics. AoI is
excluded from all paper metrics until fixed.

Note on hop count: the 1-hop/2-hop stratification reported earlier came from the **geometry**,
not from OMNeT. `hop_count` is written as an empty string throughout.

## §10 Simulation time — 20 s verified sufficient, `fanet_simtime_sufficiency.csv`

| quantity | value |
|---|---|
| last offered send | 11 470 ms |
| max observed delay | 7 468 ms |
| actual final receive | 18 847 ms |
| required drain | 7 377 ms |
| configured limit | 20 000 ms |
| margin | **1 153 ms** |

Verified, not assumed: 20 s, 45 s and 120 s all deliver **263** with an identical final
receive time. **Truncation at 20 s = 0.** The 12 s setting is gone.

Residual undelivered (93 at seed 7): `NoRouteFound = 0`, `QueueOverflow = 0`, HopLimit and
ARP negligible, MAC queue max 10 / timeavg 0.013. INET records **no drop signal** for these,
so they are classified `UNCLASSIFIED` rather than given a mechanism. What is established is
that they scale with airtime; naming an INET internal would be speculation.

The 1.15 s margin on a 7.4 s drain is thin. It holds for this schedule and is not a general
guarantee.

## §11 Seed reproducibility — PASS, `fanet_seed_reproducibility.csv`

* same seed + same schedule + same config → **byte-identical delivery outcome** (hash over
  `message_id, delivered, receive_time, delay, payload_hash` — a first attempt that hashed
  the whole result file failed spuriously because `run_id` is a column)
* different seeds change the outcome: 263 / 264 / 265 for seeds 7 / 11 / 23
* seeded: AODV jitter, `mac.rng-0 = 2`, `mobility.rng-0 = 1`
* deterministic: schedule, positions, packet sizes, UnitDisk reachability, routing topology
* every row carries `input_schedule_hash`, `config_hash`, `seed`, `run_number`, `result_hash`

With a static topology and interference disabled, **AODV timer jitter is the only stochastic
input**. All seed-driven variance in this pipeline traces to protocol timing.

Overwrite hazard confirmed and worth recording: `mission_network_validate.py` writes
`results/mission_network_validation.csv` unconditionally, and a single-seed smoke run during
this stage destroyed a 90-row file (recovered from git).

## §12 Claim boundary — `fanet_claim_boundary.csv`

7 claimable, 4 needing work, 6 forbidden. The forbidden list, unchanged in substance:
attacker traffic traversing the FANET; deception improving FANET performance; `bootstrap-mgmt`
being the FANET; this radio representing a real UAV environment; STATIC results demonstrating
resilience or survivability; retired N0–N3 results demonstrating network-state differences.

---

## Status table

| area | current state | keep | needs change | next step |
|---|---|---|---|---|
| Mission-agent | 5 sidecars, on-demand, lossless on the Docker plane | ✅ | — | none |
| Ready Barrier | epoch agreed 5/5, skew 86.8 ms, 0 invalid/dup/mismatch | ✅ | fail-open on timeout, not fail-closed | decide whether a partial barrier must abort the run |
| Adapter | 356/356, fail-closed, hashed manifest | ✅ | — | none |
| Traffic semantics | 4 types, ×4 unicast expansion, 8-level count ladder documented | ✅ | `neighbor_status` is event-driven, not periodic | keep the ladder in every report |
| Radio model | UnitDisk + AckingMac, 2 Mbps, no CSMA/SNIR/path-loss/retry | ❌ | **replace** | FANET-1: choose a defensible radio; classify every parameter |
| MAC model | AckingMac, no contention, no retry | ❌ | **replace** with the radio | same |
| Routing | AODV, INET defaults, unrecorded route changes | ⚠️ | record route changes; justify timers | instrument `routeChanged` before any churn condition |
| Topology | MD2-centred star, 1 component, diameter 2, time-invariant | ⚠️ | MD2 is a structural confound | decide whether the star is intended; HD1/MD1 parity is fine |
| PDR | ratio well defined, absolute value radio-bound | ⚠️ | state the per-datagram basis | re-measure after the radio is replaced |
| Delay | mean/p95 over delivered only | ⚠️ | state survivor bias; add median and jitter | same |
| AoI | **sign-wrong**, 17 negative cells | ❌ | **fix or drop** | clamp age ≥ 0; define out-of-order and delay > interval |
| Consistency | leader mission-phase freshness, 8 links, 2 sequences | ⚠️ | rename and state the scope | do not call it swarm state consistency |
| Recovery | no outage exists in STATIC | ❌ | **not meaningful** | only revive with a verified outage condition |
| Seed/reproducibility | same seed byte-identical, different seeds differ | ✅ | result files are overwritten unconditionally | add write protection |
| Claim boundary | 7 claimable / 4 pending / 6 forbidden | ✅ | — | consult before any FANET figure ships |
| **N-series retirement** | **incomplete** | ❌ | **F-1, F-2, F-3** | see below |

## Blocking items for FANET-1

1. **F-1** — retire or explicitly scope the second N series in `dynamic.ini` and
   `lab_scientific.ini` (blocked at this stage: §14 forbids touching the OMNeT configs).
2. **F-2** — re-run the barrier measurement under a neutral `run_id`, or relabel the frozen
   schedule. The current frozen input announces itself as `R-BAR-N0-S07`.
3. **F-3** — move `decoy_capable` out of `docs/schemas/fanet_node.schema.json`; clear the
   `partition_state` example in `src/fanet_honeydrone/recorders.py`.
4. Reap the six stale host `n3_4_cyber_service.py` processes before any measurement that
   claims deception separation.
5. Resolve the 14560 duplicate destination. DONE in FANET-0R section 8: made opt-in.

Stopping here. No FANET-1 implementation was started; no model parameter was changed; nothing
was committed.
