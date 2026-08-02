# DVD SWARM RUNTIME CONTRACT (2026-07-31)

Runtime contract for the 5-UAV + shared-GCS DVD swarm. What is guaranteed, how
identity/telemetry are established, and what is not yet wired.

## 1. Identity (established, verified)
- Each pod's FC runs one ArduPilot SITL with a distinct `SYSID_THISMAV`
  (MD1..HD1 = 1..5), applied by **replacing** the SYSID line in `drone.parm`
  (ArduPilot takes the first occurrence). Overlay: `dvd/overlay/swarm/params/*.parm`
  mounted at `/overlay/sysid.parm`; upstream untouched.
- Verified from **real heartbeats** (tcp:5762 per FC): SYSID 1-5. Persistent
  across container restart (mount survives; boot re-applies).

## 2. Boot / status
- `scripts/dvd_swarm_boot.sh` — per-pod `sim_vehicle.py` (DVD's own command),
  idempotent. `scripts/dvd_swarm_status.sh` — per-pod heartbeat + telemetry.
- SITL MAVLink endpoints inside each FC: serial0 → uart `/dev/ttyACM0` (→ companion
  via socat/`/sockets/socket.sock`); serial1/2 on tcp `5762`/`5763` (used for
  verification).

## 3. Telemetry (established, verified)
- After `request_data_stream`, each SITL emits `HEARTBEAT`, `GLOBAL_POSITION_INT`,
  `VFR_HUD` with its own SYSID. Independent SITL processes.

## 4. NOT wired yet (contract gaps)
- **Companion → common-receiver/GCS forwarding**: NOT working. The FC↔companion
  serial bridge (`socat ...,fork` on the FC, `unix-connect` on the companion) does
  not deliver SITL MAVLink to the companion's `/dev/ttyUSB0`; a common receiver on
  the GCS saw **0** SYSIDs. Proper bring-up needs the companion-side serial setup
  + a non-blocking `mavlink-routerd` start (the upstream HTTP `start-telemetry`
  blocks on `communicate()`; the research overlay fixes this but is not mounted).
  This is the blocker before any GCS/FANET aggregation.
- **Initial-position independence**: feasible via per-pod `--custom-location`
  (not finalized; `configs/dvd_flight_baseline.yaml`).

## 5. Isolation / networks
- Per-UAV backplane isolates sim/fc/companion of different drones. Companions also
  join `bootstrap-mgmt` (TEMPORARY BOOTSTRAP; GCS↔companion only). Host ports
  `127.0.0.1:800X/300X` are debug-only; never the attacker path.

## 6. Downstream dependency
FANET real-transport + mobility work needs §4 resolved (a common receiver
distinguishes SYSID 1-5 — **now done**) plus INET **emulation** (RealTimeScheduler
+ Ext-interface) added to the OMNeT project. CORRECTION (2026-07-31): OMNeT++ 6.0.3
+ INET 4.5 are installed, built, and run the FANET project here (Cmdenv); the only
missing piece is the emulation bridge, not the toolchain. See
`docs/audit/FANET_CLI_VALIDATION.md`.
