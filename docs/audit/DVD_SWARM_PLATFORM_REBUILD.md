# DVD SWARM PLATFORM REBUILD (2026-07-31)

Reset the mixed/duplicate DVD Docker environment to the canonical structure:
5 UAV platforms (MD1–MD4 + HD1) + 1 shared GCS. No OMNeT edits, no attacker /
Honeydrone / RAG. Not committed.

## 1. Removed (previous containers)
25 Lab containers removed (`docker rm -f`), all confirmed Lab:
- **Duplicate companion-only** (project `honeydrone-lab`): `hd-lab-md1..md4`,
  `hd-lab-hd1` (ports 13011–13099 on `0.0.0.0`).
- **Per-drone full stacks** (projects `a3-md1..md4`, `a3-hd1`): each simulator +
  flight-controller + companion + **its own GCS** (5 GCS total), companion ports
  3001–3005 on `0.0.0.0`. These also bind-mounted the removed `dvd/runtime/*` and
  were already partially broken.
- Orphaned Lab networks removed (`md1-net`…`hd1-net`, `honey_internal`,
  `honey_isolated`, `honeydrone-mgmt`) to avoid subnet collisions.
- **Images and volumes preserved** (5 DVD images, 6 old `*-serial-uart-socket`
  volumes kept per instruction). Pre-reset audit: `docker_pre_platform_reset/`.

## 2. New containers (16 = 5×3 + 1)
Compose `dvd/compose/swarm-platforms-lite.yaml` (pure upstream lite images; no
research overlay). Per platform: simulator + flight-controller + companion.

| Platform | sim (127.0.0.1) | companion (127.0.0.1) | FC | backplane |
|---|---|---|---|---|
| MD1 | 8001→8000 | 3001→3000 | md1-flight-controller | md1-backplane 10.31.1.0/24 |
| MD2 | 8002 | 3002 | md2-flight-controller | md2-backplane 10.31.2.0/24 |
| MD3 | 8003 | 3003 | md3-flight-controller | md3-backplane 10.31.3.0/24 |
| MD4 | 8004 | 3004 | md4-flight-controller | md4-backplane 10.31.4.0/24 |
| HD1 | 8005 | 3005 | hd1-flight-controller | hd1-backplane 10.31.5.0/24 |
| GCS | — | — | swarm-gcs (headless mavproxy :14550) | bootstrap-mgmt 10.31.250.0/24 |

HD1 uses the identical base stack (no deception extension yet).

## 3. Network isolation
- **Per-UAV backplane** (distinct bridges): only that UAV's sim/fc/companion.
  **Verified**: `md1-simulator` is on `md1-backplane` only and cannot resolve
  `md2-simulator` → isolated.
- **bootstrap-mgmt** = TEMPORARY BOOTSTRAP ONLY (GCS↔companion MAVLink). All 5
  companions + the GCS share it. **Limitation**: companions are mutually reachable
  over this net (`md1-companion`→`md2-companion` pings). This is a bootstrap
  concession, retired once GCS↔UAV traffic moves onto the OMNeT FANET path; the
  backplane isolation (the core requirement) is unaffected.
- No fake FANET Docker network created.

## 4. Host ports
Simulator UIs `127.0.0.1:8001–8005`, companion UIs `127.0.0.1:3001–3005`
(localhost only). FC ports not published. The 13011–13099 duplicate exposure is
gone. Debug-only; the attacker must never use these.

## 5. SYSID
Intended MD1..HD1 = SYSID 1..5 (`configs/platform_map.yaml`). **BLOCKER B1 —
NOT differentiated**: upstream `drone.parm` hardcodes `SYSID_THISMAV=1`, and the
`DVD_VEHICLE_SYSID` env is not consumed by ArduPilot; verified `SYSID_THISMAV=1`
on both md1 and md2 FCs. **Proposed minimal overlay** (implement after go-ahead):
a per-drone `drone.parm` (or FC-init env → `SYSID_THISMAV`) mounted read-only per
FC. Until then the swarm is not vehicle-distinguishable.

## 6. Health (verified now)
- 16/16 containers **running**, stable (~30 s, no restart loop, `restart: no`).
- 5/5 simulator UIs respond (HTTP 200); 5/5 companion UIs respond (HTTP 302).
- No duplicate companion, no duplicate GCS, no port conflict.
- Shared GCS: `mavproxy.py --master=udp:0.0.0.0:14550` running.

## 7. NOT RUN / unverified
- **ArduPilot SITL flight**: FC containers up, but no `arducopter` process visible
  — in DVD, SITL is likely started on a stage/arm trigger via the simulator mgmt,
  not at boot. Flight/telemetry **NOT RUN**.
- **Independent live position** per UAV: structurally separate SITL instances, but
  live position not extracted (the `:800X` UI returns HTML, not a JSON telemetry
  route) — **NOT RUN**.
- **Shared GCS multi-UAV telemetry** (B2): depends on B1; DVD stage-control assumes
  a single vehicle — **unverified**.

## 8. Commands
```
docker compose -p honeydrone-swarm -f dvd/compose/swarm-platforms-lite.yaml config
docker compose -p honeydrone-swarm -f dvd/compose/swarm-platforms-lite.yaml up -d
docker compose -p honeydrone-swarm -f dvd/compose/swarm-platforms-lite.yaml ps
```

## 9. Blockers (decision needed before a real swarm run)
- **B1** SYSID differentiation → per-drone `drone.parm` overlay (proposed).
- **B2** Shared-GCS multi-vehicle aggregation + single-vehicle stage-control.
- **B3** bootstrap-mgmt companion mutual reachability (transient; removed with FANET).
- **B4** SITL flight bring-up mechanism (trigger vs auto) to confirm live telemetry.
