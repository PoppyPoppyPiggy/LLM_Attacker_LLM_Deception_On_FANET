# FANET CLI VALIDATION (2026-07-31)

Read-only, CLI+log validation of the DVD runtime and the OMNeT/INET FANET.
Tool: `scripts/fanet_cli_validate.sh {quick|suite|run <cfg> <limit>|capture <s>}`
(Cmdenv only, no GUI; no NED/INI/C++/Compose edits; no container restart). Runtime
outputs go to `/tmp/fanet_cli_validation_<ts>/` (never committed).

## Environment (verified)
- OMNeT++ **6.0.3** at `/home/user/omnetpp-6.0.3` (`source setenv` → `opp_run`,
  `opp_scavetool` available).
- INET **4.5** `libINET.so` at `/home/user/inet4.5/src/` (~61 MB).
- FANET project `simulators/omnetpp/fanet` (NED+ini only, no custom C++).
- Docker 29.5.1; tcpdump present.

## Result (quick)
| verdict | value |
|---|---|
| DVD_CONTAINER_BASELINE | **PASS** (16/16: sim 5, fc 5, companion 5, gcs 1) |
| DVD_MAVLINK_IDENTITY | **PASS** (SYSID 1-5 heartbeats) |
| DVD_MAVLINK_TELEMETRY | **PASS** (SYSID 1-5 position+velocity+altitude > 0) |
| OMNET_FANET_STANDALONE | **PASS** (`T3-M0-AODV` exit 0; `.sca/.vec/.rt`; nodes received > 0; 0 runtime errors) |
| DVD_MAVLINK_STANDALONE | **PASS** |
| **OMNET_DVD_INTEGRATED** | **NOT IMPLEMENTED** |

OMNeT `T3-M0-AODV` (20 s sim, ~1 s wall): real INET wireless + AODV delivered UDP —
`MD1.app[0]` 10 pkts, `MD2.app[0]` 8, `GCS.app[1]` 5, `HD1.app[0]` 3; `GCS.udp
packetReceived=25`; 0 dropped-wrong-port. Suite adds `T3-M0-AODV-NO-HD1` (HD1
non-relay) and `T3-M1-AODV-DVD` (DVD ArduPilot mobility trace, 250 s).

## Three states (kept distinct)
- **OMNET_FANET_STANDALONE = PASS** — OMNeT-internal INET wireless/AODV works.
- **DVD_MAVLINK_STANDALONE = PASS** — Docker FC→Companion→shared-receiver works
  (companion is the boundary; see `DVD_COMPANION_TELEMETRY_VALIDATION.md`).
- **OMNET_DVD_INTEGRATED = NOT IMPLEMENTED** — verified by `scripts/verify_dvd_omnet_packet_path.sh`,
  NOT merely by TAP/TUN absence: (1) no bridge of any kind (emulation, RT-scheduler,
  socket bridge, custom app, external forwarder); (2) **causal test** — MAVLink SYSID
  1-5 is still received with OMNeT fully OFF (0 `opp_run`), so the traffic bypasses
  OMNeT; (3) receiver sources are companion bootstrap-mgmt IPs (10.31.250.x), no OMNeT
  hop; (4) disjoint ports (OMNeT 5011-5015 vs MAVLink 14550/14560), `.sca` has 0
  MAVLink refs. Two standalone PASSes do **not** imply integration.

`T3-M1-AODV-DVD` uses a DVD *position trace* for mobility — that is NOT the same as
real Docker MAVLink packets crossing OMNeT.

## Live capture note
`capture <s>` finds the `bootstrap-mgmt` bridge and runs tcpdump on UDP 14550/14560.
In this WSL2/Docker host, tcpdump on `br-*` does **not** see intra-bridge container
UDP (returns 0) even though the forwarders are alive; the authoritative evidence of
the FC→Companion→receiver traffic is the MAVLink registry
(`docs/audit/runtime/mavlink_vehicle_registry.json`) + `dvd_swarm_telemetry_validate.sh`.
This traffic uses Docker `bootstrap-mgmt` — **not** a FANET path.

## Next step (single segment swap — not GUI, not this task)
Replace `Companion → bootstrap-mgmt → Shared Receiver` with
`Companion → External Interface → OMNeT/INET FANET → External Interface → Shared
Receiver` (INET emulation: RealTimeScheduler + Ext*Interface + veth/TAP). Validation
stays Cmdenv + `.sca/.vec` + tcpdump + MAVLink registry.
