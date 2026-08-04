# DVD system role — frozen for the attack model

DVD-1, 2026-07-31. Companion to `docs/spec/DVD_OMNET_FANET_ROLE.md` (which fixes the FANET
side). The FANET environment is frozen and unchanged in this stage.

## Layers

**DVD Docker = the real UAV system.** Five UAVs, each
`Simulator -> Flight Controller -> Companion -> shared GCS`: MD1–MD4 and HD1. DVD owns real
GPS and flight state, the flight controller, MAVLink telemetry, the companion services (HTTP
3000, RTSP 554, MAVLink router 5760), mission/config/log assets, GCS observation, and the
actual attack outcome and mission state.

**OMNeT++ FANET = communication environment only.** GPS-trace replay, IEEE 802.11 ad hoc,
AODV mission-message delivery, PDR and delay. Not modified here. **Attacker traffic never
enters OMNeT.**

## Per-component role in the study

| component | container | role |
|---|---|---|
| Companion | `*-companion` | the **only** attacker-facing surface (HTTP 3000, RTSP 554, MAVLink 5760) |
| Flight Controller | `*-flight-controller` | real flight state and parameters; reachable **only through** the companion, never directly |
| Simulator | `*-simulator` | **ground truth** for position/flight state; never an attack target; TCP 8000 never exposed (it also mounts docker.sock) |
| Shared GCS | `swarm-gcs` | the **evaluator's** observation point — per-SYSID telemetry, mode and position; not attacked |
| Mission-agent sidecar | `*-mission-agent` | UAV-to-UAV FANET coordination (UDP 14601); not an attack target |

The GCS is used to verify effects, not as a target. The simulator provides the before/after
ground truth. The flight controller is never exposed to the attacker as a default.

## Runtime facts established (read-only)

- All five companions are byte-identical: same open ports (3000/554/5760/22 + UDP MAVLink and
  CycloneDDS), same `/interface` file hashes, same HTTP status codes, same Server header, same
  seeded account.
- GCS distinguishes SYSID 1–5 and observes each UAV's telemetry, mode and position — usable as
  the evaluator for real mission effects.
