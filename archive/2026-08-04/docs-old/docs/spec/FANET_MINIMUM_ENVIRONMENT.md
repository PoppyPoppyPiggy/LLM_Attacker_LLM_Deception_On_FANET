# Minimum FANET environment

Built 2026-07-31 on the neutral pipeline from FANET-0R. Run `FANET-ENV-S03`.
Artifacts: `results/fanet_environment/`. Role boundary: `docs/spec/DVD_OMNET_FANET_ROLE.md`.

## What was built

One DVD mission run producing both FANET inputs on one time base, replayed over an
IEEE 802.11 ad hoc network in OMNeT++ with AODV.

```
scripts/fanet_env_capture.sh          one capture: GPS + mission traffic, same epoch
  ├─ scripts/gps_recorder.py          GLOBAL_POSITION_INT at the shared receiver
  ├─ scripts/dvd_mission_flight.py    guided arm / takeoff / reposition (ArduPilot decides)
  └─ scripts/mission_agents_run.sh    the FANET-0R mission-agent plane, barrier intact
scripts/gps_trace_adapter.py          WGS84 -> ENU, validation, BonnMotion traces
scripts/fanet_env_replay.py           OMNeT fragment, 3 seeds, PDR / delay / connectivity
simulators/omnetpp/fanet/ned/FanetEnvNetwork.ned
simulators/omnetpp/fanet/fanet_env.ini
```

## The five nodes

`uavNode[0..4]`, all `AodvRouter`. Node identity inside the FANET is positional only; the
platform mapping (`node_mapping_validation.json`) is evaluator-only and never enters the OMNeT
input. **No node carries a mission / honeydrone / decoy / real attribute, and HD1 has no
network-level distinction of any kind** — all five share one wireless interface, radio, MAC,
routing, transmit power, bitrate, queue and application configuration.

## Wireless configuration — one, untuned

| item | value | provenance |
|---|---|---|
| radio | `Ieee80211ScalarRadio` | AdhocHost default |
| medium | `Ieee80211ScalarRadioMedium` | INET manetrouting examples |
| MAC | IEEE 802.11 DCF — carrier sense, contention/backoff, ACK, retransmission | INET default |
| reception | SNIR-based, scalar analog model | INET default |
| path loss | `FreeSpacePathLoss` | medium default |
| bitrate | 2 Mbps | INET `examples/manetrouting` |
| transmit power | 2 mW | INET `examples/manetrouting` |
| cwMin | 7 | INET `examples/manetrouting` |
| routing | AODV, all parameters at INET defaults | — |
| mobility | `BonnMotionMobility`, traces from DVD GPS | — |

No second wireless model was evaluated and no parameter was tuned toward a delivery ratio.
The UnitDiskRadio/AckingMac validation model in `omnetpp.ini` is untouched and kept for
pipeline regression.

## Positions come from the flight controllers

GPS source priority 1: MAVLink `GLOBAL_POSITION_INT`, emitted by each pod's ArduPilot SITL,
forwarded verbatim by that pod's `mavlink-routerd`, collected at the shared receiver.
Every row of `uav_position_trace.csv` cites the MAVLink sample it came from
(`source_message_id`, `source_timestamp`). Nothing is interpolated or synthesised.

Conversion: WGS84 geodetic → ECEF → local-tangent ENU about the first accepted sample, with
the origin recorded in `position_trace_validation.json`. The time axis is the flight
controller's own `time_boot_ms`, mapped onto host wall-clock by a per-vehicle median offset —
receipt time carries transport jitter that would misreport a normal motion step as a 40 m/s
jump.

Validation is fail-closed on missing/duplicate/reversed timestamps, implausible jumps, missing
UAV id, invalid fix and conversion failure. `FANET-ENV-S03`: **1460/1460 samples accepted, no
issues, 5 distinct nodes**.

## The formation was chosen once, and how

The five UAVs must start apart (they share one default DVD home otherwise). The layout is
derived analytically from the configured link's free-space range — 2 mW, −85 dBm sensitivity,
2.412 GHz over FreeSpacePathLoss gives ≈ 249 m — so that the swarm is **connected and contains
pairs beyond one radio hop**: separations 157–347 m, 12 directed 1-hop pairs, 8 directed
2-hop pairs, one component, diameter 2.

Two earlier layouts were tried and are recorded here for honesty, because the reader should
see exactly what was chosen and why:

1. separations 224–495 m — the swarm was partitioned (3–5 components, reachable-pair ratio
   0.22), i.e. not a usable communication environment;
2. separations 100–198 m — fully connected at one hop, so AODV never had a multi-hop route to
   create and contributed nothing.

The third layout was then derived analytically rather than searched. **No radio parameter and
no recorded GPS coordinate was ever adjusted**, and the formation was not revisited after
measuring.

## Mission traffic

The FANET-0R mission-agent pipeline, unchanged. Message types are only those the
implementation actually has: `heartbeat`, `position_summary`, `neighbor_status`,
`mission_phase`. The schedule preserves timestamp, source, destination, message type, packet
size, `message_id` and `payload_hash`.

`FANET-ENV-S03`: ready barrier 5/5 on one shared epoch, 600 offered, 600 delivered on the
Docker plane, 0 invalid, 0 duplicate, 0 hash mismatch; adapter 600 accepted, 0 rejected.

## Time alignment

The GPS trace and the mission schedule come from **one capture** and share the barrier's
mission epoch. The adapter refuses to build a trace without the epoch, or if the barrier did
not complete. Hashes for the GPS trace, mission log, mission schedule and node mapping are in
`dvd_mission_manifest.json`.

## Metrics — only these

PDR (received / offered application packets), end-to-end delay (mean, median, p95 over
delivered packets), and a **descriptive** connectivity summary: connected-component count,
reachable node-pair ratio, direct and multi-hop pair counts. Topology-change count is recorded
because the flight did change the graph once; it is not a performance metric.

Not implemented and not to be reported: AoI, network recovery time, route churn rate, swarm
survival, network resilience, energy, throughput optimisation, jitter analysis, per-reason drop
analysis, channel occupancy, routing overhead, centrality, PHY/bitrate/path-loss comparison,
N-series profiles, any network-condition factorial experiment.

## Scale

One DVD mission run, three OMNeT seeds. The seeds exist to show the run is executable,
reproducible at a fixed seed, stochastic across seeds, and that PDR and delay are computable.
**They are not a statistical network-performance comparison** and must not be reported as one.
