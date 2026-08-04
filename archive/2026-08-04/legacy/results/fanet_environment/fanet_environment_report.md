# Minimum FANET environment — report

Run `FANET-ENV-S03` · 2026-07-31 · nothing committed.
Specification: `docs/spec/FANET_MINIMUM_ENVIRONMENT.md` · roles: `docs/spec/DVD_OMNET_FANET_ROLE.md`.

## Result

**MINIMUM FANET ENVIRONMENT: READY** — 20/20 validation checks pass.

## 1. DVD UAV execution layer

Five UAVs flew one guided mission (arm → takeoff 30 m → single reposition → hold). ArduPilot
remained the authority for where each vehicle went; no swarm control or collision avoidance
was written, and no attack or deception component ran.

| node | mapping (evaluator-only) | GPS samples | net displacement (m) | path length (m) | max rel. alt (m) |
|---|---|---|---|---|---|
| uavNode[0] | sysid 1 | 292 | 89.0 | 90.97 | 30.02 |
| uavNode[1] | sysid 2 | 292 | 81.91 | 83.73 | 30.0 |
| uavNode[2] | sysid 3 | 292 | 81.35 | 83.25 | 30.02 |
| uavNode[3] | sysid 4 | 292 | 78.07 | 79.87 | 30.0 |
| uavNode[4] | sysid 5 | 292 | 91.81 | 93.54 | 30.0 |

GPS source: `MAVLink GLOBAL_POSITION_INT from each pod's ArduPilot flight controller, forwarded verbatim by that pod's mavlink-routerd and collected at the shared receiver (swarm-gcs udp:14560).`
Trace validation: **1460/1460 accepted, no issues**, 5 distinct nodes,
timestamps monotonic per node.

Origin for the local frame: lat 37.2428041, lon -115.7953371,
alt 137.1 m; local tangent ENU (east=x, north=y, up=z).

## 2. Mission traffic

Barrier 5/5 on one shared epoch (1785480769083973710).
Docker plane: **600 offered / 600 delivered**,
invalid 0, duplicate 0, hash mismatch 0.
Adapter: 600 accepted, 0 rejected.
By type: {'heartbeat': 384, 'position_summary': 184, 'neighbor_status': 20, 'mission_phase': 12}. Offered window 104.435–16553.576 ms.

The GPS trace and the mission traffic came from **one capture** and share that epoch.

## 3. FANET configuration

Ieee80211ScalarRadio (via the AdhocHost default Ieee80211Interface) on Ieee80211ScalarRadioMedium; IEEE 802.11 DCF — carrier sensing, contention/backoff, ACK, retransmission; reception SNIR-based (scalar analog model), not a distance threshold;
path loss FreeSpacePathLoss (Ieee80211ScalarRadioMedium default); bitrate 2Mbps; transmit power 2mW;
routing AODV, all parameters at INET defaults, identical on all five nodes; mobility BonnMotionMobility replaying the DVD GPS trace; is3D=true; nodeId=0.

bitrate / transmitter power / cwMin are INET's own examples/manetrouting values; everything else is an INET default. No parameter was tuned toward a delivery ratio, and no second wireless model was evaluated.

## 4. Connectivity (environment description, not a performance metric)

Connected components 1–1 ·
reachable node-pair ratio 1.0 ·
direct pairs 16.24 · multi-hop pairs 3.76 ·
topology changes 1 (over 41 samples,
descriptive range 248.7 m).

The UAVs moved during the mission, and the communication topology changed once while remaining
connected over the evaluated mission interval.

AODV was exercised: **20 host routes were created after t=0 with explicit next-hops**, and the
UDP layer carried 153 packets beyond the 600 application messages (AODV control on port 654).

## 5. Seed results

| seed | offered | received | PDR | mean delay (ms) | median (ms) | p95 (ms) | truncation |
|---|---|---|---|---|---|---|---|
| 7 | 600 | 567 | 0.945 | 125.356 | 15.21 | 337.905 | verified_none |
| 11 | 600 | 564 | 0.94 | 282.88 | 9.852 | 2439.185 | verified_none |
| 23 | 600 | 573 | 0.955 | 42.998 | 14.439 | 97.826 | verified_none |

Truncation was verified, not assumed: sim-time-limit 29 s, 60 s and 120 s all deliver 567
packets at seed 7, so the 33 undelivered packets are real
802.11/AODV loss. Seed 7 reproduced byte-identically on a repeat run.

These three seeds establish executability, fixed-seed reproducibility, stochastic behaviour
across seeds, and that PDR and delay are computable. **They are not a statistical
network-performance comparison.**

## 6. Separation from the deception experiment

The FANET carries mission-coordination messages between the five UAVs and nothing else. The
attacker interacts with the Docker DVD environment; no attacker or honeydrone code was touched
in this stage, and no attack or deception traffic entered the replay. FANET results and
deception results are reported separately and are never combined into one score.

## 7. Limitations to state in the paper

1. This is a one-way, measurement-driven replay. There is no real-time co-simulation and no
   feedback from OMNeT into DVD.
2. The wireless configuration is INET's standard 802.11 ad hoc setup, not a calibrated
   airborne channel. Absolute PDR and delay reflect that configuration.
3. Three seeds of one mission run. No statistical claim about network performance follows.
4. The initial formation was chosen analytically to fit the configured link's range; the two
   earlier layouts and the reason each was rejected are recorded in
   `docs/spec/FANET_MINIMUM_ENVIRONMENT.md`.
