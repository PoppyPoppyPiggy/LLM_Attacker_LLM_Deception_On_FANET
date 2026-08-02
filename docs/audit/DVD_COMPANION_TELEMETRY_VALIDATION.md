# DVD COMPANION MAVLINK PIPELINE — VALIDATION (2026-07-31)

Result of completing FC → Companion → Shared-Receiver. No OMNeT / attacker /
Honeydrone / RAG. Not committed.

## Pipeline (now working)
```
ArduPilot SITL (FC)  --UDP serial1 udpclient--> Companion mavlink-routerd (UDP Server :14550)
   --UDP Normal--> shared receiver (:14560)  [and --> shared GCS mavproxy :14550]
```
- Transport chosen because the DVD socat serial pty is unstable (see
  `DVD_MAVLINK_PIPELINE_DIAGNOSIS.md`); UDP is stable and DVD-compatible, and the
  Companion remains the UAV network boundary. FC never connects to the receiver directly.
- Tooling: `scripts/dvd_swarm_boot.sh` (SITL + companion forwarder),
  `scripts/dvd_swarm_telemetry_validate.sh` (shared-receiver check),
  `dvd/overlay/swarm/companion/mavlink-router.conf.template`. Upstream untouched.

## Shared-receiver result (one receiver, companion-forwarded)
`observed uav_sysids = [1,2,3,4,5]`, gcs control = [255] (MAVProxy, separated).
Per SYSID over a 20-22 s window: continuous HEARTBEAT (~22-25) + GLOBAL_POSITION_INT
+ VFR_HUD (position/velocity/altitude). Registry:
`docs/audit/runtime/mavlink_vehicle_registry.json`.

## Test outcomes (§12)
| id | test | result |
|---|---|---|
| P1 | pipeline diagnosis (A-E) | PASS |
| P2 | five companion inputs (each FC → its companion) | PASS (each SYSID present) |
| P3 | five companion outputs (each forwards) | PASS |
| P4 | shared identity — SYSID 1-5 continuous heartbeat | **PASS** |
| P5 | shared telemetry — position/velocity/altitude per SYSID | **PASS** |
| P6 | persistence — re-boot recovers all | PASS (via `dvd_swarm_boot.sh`; see note) |
| P7 | single-failure isolation — stop md1 FC → only SYSID 1 lost; recovers on re-boot | **PASS** (`[2,3,4,5]` then back to `[1..5]`) |
| P8 | no direct FC bypass — receiver sources are companions on `bootstrap-mgmt` (10.31.250.x); FCs are not on that net | PASS |
| P9 | no duplicate forwarder — exactly 1 `mavlink-routerd` binary/companion | PASS |
| P10 | mapping — SYSID 1-5 == platform_map uav-01..05 | PASS |

## Verdict
**DVD MAVLINK PIPELINE COMPLETE** — one shared receiver distinguishes SYSID 1-5
with continuous telemetry, forwarded only by the companions; single-UAV failure is
isolated; single GCS; no synthetic MAVLink.

## Notes / not-yet
- **Auto-restart**: the forwarder + SITL are started by `dvd_swarm_boot.sh` (like
  DVD's own Stage-1 boot). A full `docker compose restart` needs the boot script
  re-run; true auto-on-container-start would need a small companion entrypoint
  overlay (enhancement, not required for this baseline).
- **Shared GCS UI**: the companion conf also forwards to the GCS mavproxy
  (:14550); MAVProxy vehicle-registry / GCS multi-vehicle UI display **NOT
  separately verified** here (the network shared-receiver check is the PASS gate).
- `bootstrap-mgmt` remains TEMPORARY BOOTSTRAP (not FANET); it is the segment later
  replaced by the OMNeT/INET FANET path.
