# DVD MULTI-UAV IDENTITY AND TELEMETRY BASELINE (2026-07-31)

Goal: boot the 5 UAV stacks as **distinct** ArduPilot SITL vehicles (SYSID 1-5)
and verify identity from **real MAVLink heartbeats**. No OMNeT / attacker /
Honeydrone / RAG. Not committed.

## 1. How SYSID is actually applied (investigated first, per §3)
- FC container `init.sh` does **not** run ArduPilot — it only sets up a `socat`
  serial bridge (`/dev/ttyACM0` ↔ `/sockets/socket.sock`) and idles.
- SITL is launched by the simulator's **Stage 1** (`routes/stages.py`) via the
  Docker API: `Tools/autotest/sim_vehicle.py -v ArduCopter --add-param-file
  drone.parm --custom-location … -f quad --no-mavproxy -A '--serial0=uart:/dev/ttyACM0:57600'`.
- **SYSID comes from `drone.parm` (`SYSID_THISMAV`)**, applied to SITL at boot.
- Why `DVD_VEHICLE_SYSID` env never worked: ArduPilot doesn't read it; only the
  param file matters.
- Why the single-pod HTTP boot can't drive the swarm: `get_container("flight-controller")`
  resolves one fixed name; multi-pod needs either the `DVD_POD_PREFIX` overlay or
  a direct per-pod `docker exec` (we use the latter).

## 2. Overlay implemented (§4)
- `dvd/overlay/swarm/params/{md1,md2,md3,md4,hd1}.parm` — one line each
  (`SYSID_THISMAV 1..5`), mounted read-only at `/overlay/sysid.parm` in each FC
  (compose). Upstream `drone.parm` is untouched; upstream submodule untouched.
- **Key detail**: ArduPilot applies the **first** `SYSID_THISMAV` it sees, so a
  second appended value is ignored. The boot script **replaces** the line in
  `drone.parm` (`sed`) into a single generated `/tmp/pod.parm` — verified working.

## 3. Boot / status tooling (§5)
- `scripts/dvd_swarm_boot.sh` — per-pod `sim_vehicle.py` (DVD's own command) with
  the replaced SYSID param; idempotent (skips running pods).
- `scripts/dvd_swarm_status.sh` — reads a real heartbeat per FC (tcp:5762) and
  reports SYSID + position/velocity availability.

## 4. Verified results (REAL heartbeats)
| pod | platform | SITL | SYSID (heartbeat) | companion |
|---|---|---|---|---|
| md1 | uav-01 | up | **1** | up |
| md2 | uav-02 | up | **2** | up |
| md3 | uav-03 | up | **3** | up |
| md4 | uav-04 | up | **4** | up |
| hd1 | uav-05 | up | **5** | up |

- **SYSID 1-5 confirmed** by `wait_heartbeat()` at each FC's SITL MAVLink
  (`tcp:127.0.0.1:5762`).
- **Persistence (T3)**: `docker restart md1-flight-controller` → param still
  `SYSID_THISMAV 1` (mounted) → reboot → heartbeat SYSID still **1**. PASS.
- 5 independent `arducopter` processes (distinct containers/backplanes/volumes).
- `platform_map.yaml` SYSID 1-5 == runtime SYSID 1-5. PASS.

## 5. Telemetry (verified) + NOT RUN (honest)
- **Position/velocity telemetry** (`GLOBAL_POSITION_INT`/`VFR_HUD`): **VERIFIED**
  for all 5 after an explicit `request_data_stream` — each SITL reports pos=y,
  alt≈137.07 m, and its own (distinct-noise) velocity. Independent SITL messages
  per SYSID confirmed. (Same altitude/home because `--custom-location` is uniform;
  per-pod home is feasible — §9.)
- **Shared-GCS multi-vehicle aggregation** (§7): **NOT RUN / incomplete.** The
  companion has the FC serial (`/dev/ttyUSB0` → shared `/sockets/socket.sock` via
  socat) and can resolve `swarm-gcs` (10.31.250.2); `mavproxy` runs on the GCS
  (`:14550`). But a probe `mavlink-routerd` forwarder on the companion did **not
  stay up** — the forwarder invocation needs debugging before the GCS can be
  confirmed to see SYSID 1-5. MAVProxy demuxes by SYSID (no 5-GCS fan-out is the
  intended fix). **This is the one remaining PASS item.**
- **Independent initial position** (§9): technically **FEASIBLE** — `sim_vehicle.py
  --custom-location LAT,LON,ALT,HDG` is a per-pod argument (currently uniform; no
  research coords finalized). See `configs/dvd_flight_baseline.yaml` (TBD).

## 6. Test outcomes (§11)
| id | test | result |
|---|---|---|
| T1 | compose config | PASS |
| T2 | clean restart, 16 containers, no restart loop | PASS |
| T3 | persistent SYSID across container restart | PASS |
| T4 | 5 SITL processes, no duplicates | PASS |
| T5 | heartbeat SYSID 1-5 observed | **PASS** |
| T6 | position/velocity per SYSID | NOT RUN (streams not requested) |
| T7 | isolation (per-drone backplane; one pod restart independent) | PASS |
| T8 | platform_map == runtime SYSID | PASS |
| T9 | no new external host ports | PASS (localhost only) |

## 7. Verdict
**IDENTITY = PASS** (SYSID 1-5 in real heartbeats, persistent, independent SITL).
**TELEMETRY/GCS-AGGREGATION = NOT COMPLETE** (position streams + shared-GCS
multi-vehicle not yet verified). Per §12, this is **NOT a full PASS** →
**do NOT proceed to OMNeT Mobility integration yet**.

## 8. Remaining blockers
- **B-GCS**: start companion→shared-GCS forwarding; confirm MAVProxy sees SYSID 1-5.
- **B-TLM**: request data streams (or await GPS/EKF) to capture position/velocity.
