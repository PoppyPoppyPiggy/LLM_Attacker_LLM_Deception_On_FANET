# Single DVD Reproduction

- Track: **A1 — Single DVD Lite Reproduction**
- Document status: Active
- Implementation status: **A1-L0 PASS; A1-L1 PASS; A1-L2 PASS; A1-L3 PASS** (2026-07-21, environment-verified — see [`DVD_STAGE_VALIDATION.md`](DVD_STAGE_VALIDATION.md))
- Last verified: 2026-07-21
- Upstream modifications: **None**

## Environment

- Host: WSL2 (`6.6.87.2-microsoft-standard-WSL2`), **headless** (no X server).
- Docker `29.5.1`, Docker Compose `v5.1.3` (v2 plugin).
- Compose project name: `honeydrone-dvd-single`.

## Pinned upstream

- Submodule: `upstream/Damn-Vulnerable-Drone` (git submodule, ADR-0002).
- Pinned SHA: `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (verified clean before and after).

## Compose file

`upstream/Damn-Vulnerable-Drone/docker-compose-lite.yaml` — used **externally**, never
copied or modified. `docker compose config` validates with exit 0 and no warnings.

## Services

| Service | Image (`n1ckaleks/damn-vulnerable-drone-…`) | Build dockerfile | Fixed IP | Privileged | Notes |
|---|---|---|---|---|---|
| `flight-controller-lite` | `…-flight-controller-lite:latest` | `flight-controller/lite/Dockerfile` (FROM `ubuntu:22.04`) | `10.13.0.2` | yes | ArduPilot SITL; `ENTRYPOINT mgmt/init.sh`; `EXPOSE 5760 9003` |
| `companion-computer-lite` | `…-companion-computer-lite:latest` | `companion-computer/lite/Dockerfile` (FROM `ubuntu:22.04`) | `10.13.0.3` | yes | `depends_on` FC; `CMD /start.sh`; `EXPOSE 3000 5000 22`; ROS 2 (`ROS_DOMAIN_ID=42`) |
| `ground-control-station-lite` | `…-ground-control-station-lite:latest` | `ground-control-station/lite/Dockerfile` (FROM `ubuntu:24.04`) | `10.13.0.4` | yes | GUI; needs X11 `DISPLAY` + `/dev/dri` + `Xauthority`; `HEADLESS=0` |
| `simulator-lite` | `…-simulator-lite:latest` | `simulator/lite/Dockerfile` (FROM `ubuntu:22.04`) | `10.13.0.5` | yes | mgmt UI `:8000`; mounts `/var/run/docker.sock` |

## Ports

- `flight-controller-lite`: `5760/tcp` (MAVLink), `9003/tcp` (SITL) — exposed, not host-published in lite.
- `companion-computer-lite`: **`3000:3000`** (web) host-published; `5000`, `22` exposed.
- `simulator-lite`: **`8000:8000`** (mgmt) host-published.
- `ground-control-station-lite`: none published (GUI).

## Volumes

- `serial-uart-socket` → `/sockets` shared by **FC** and **companion** (Unix-socket UART link).
- `ardupilot` (declared).

## Networks

- `simulator` — bridge, subnet **`10.13.0.0/24`**, `internal: false`, fixed IPv4 per service (above).

## Startup procedure

```bash
# 1. (once, online) ensure upstream is present & pinned
bash scripts/bootstrap_upstream.sh          # or: make bootstrap

# 2. bring up the lite stack (scoped to project honeydrone-dvd-single)
bash scripts/run_single_drone.sh            # all services
#   headless: start only the non-GUI pair
bash scripts/run_single_drone.sh flight-controller-lite companion-computer-lite
```

`run_single_drone.sh` validates docker, the submodule, the pinned SHA, and `compose config`
before any `up`. It does **not** invoke upstream `start.sh` (which needs `sudo` and
`mac80211_hwsim`).

## Verification procedure

```bash
bash scripts/inspect_single_drone.sh        # ps + logs(tail 200) + network IPs + submodule integrity
python3 tests/integration/test_single_dvd_layout.py   # static layout assertions (no containers)
```

## Minimal-execution service closure (source-read; not executed)

Critical finding: `docker compose up` does **not** produce a HEARTBEAT on its own.
The FC entrypoint only sets up the UART socket; **SITL is started on-demand by the
simulator**, and **MAVLink routing is started on-demand by the companion**.

| Service | Startup responsibility | Required dependencies | Needed for A1-L2 | Evidence path |
|---|---|---|---|---|
| `flight-controller-lite` | Hosts the ArduPilot build; entrypoint `mgmt/init.sh` sets up only the `socat` UART bridge (`/sockets/socket.sock`) + `tail -f`. **Does NOT auto-start SITL.** | `serial-uart-socket` volume | Yes (SITL host) | `flight-controller/init.sh`; `flight-controller/lite/Dockerfile` (`ENTRYPOINT mgmt/init.sh`) |
| `simulator-lite` | Flask stage controller; via `/var/run/docker.sock` `container.exec_run` runs `Tools/autotest/sim_vehicle.py -v ArduCopter …` **inside the FC container** to start SITL — only when a **stage is triggered** (API/UI), not at boot. | `docker.sock`, FC container | Yes (**starts SITL**) | `simulator/mgmt/routes/stages.py:37-61` |
| `companion-computer-lite` | `/start.sh` → `sshd` + `start-companion.sh`: `socat` connect to the UART socket (backgrounded, **non-fatal if absent**), Flask UI `:3000`, MAVROS on-demand; `mavlink-routerd` started **on-demand** via the telemetry API → UDP `14550`. | `serial-uart-socket`; FC socket; telemetry API trigger | Yes (routes MAVLink) | `companion-computer/start-companion.sh`; `interface/routes/telemetry.py:39-64`; `interface/app.py:297-327` |
| `ground-control-station-lite` | QGC-style GUI viewer over X11; a MAVLink client only. | X11 `DISPLAY`/`/dev/dri` | **No** (external MAVLink client suffices) | `ground-control-station/lite/Dockerfile` |

Closure notes:
- **SITL is on-demand** (simulator stage trigger via docker.sock), so the minimal set for
  A1-L2 is **FC + simulator + companion** — not FC + companion alone.
- **Companion telemetry (`mavlink-routerd`) is on-demand** (companion API/UI action).
- **Companion does not hard-exit** without the UART socket (socat is backgrounded).
- **HEARTBEAT without GCS: yes** — once SITL + telemetry are up, connect an external MAVLink
  client (e.g. `pymavlink`) to `tcp:10.13.0.3:5760` (companion router) or a UDP `:14550`
  destination. GCS-lite is only a viewer.

## Runtime vs GUI scope (Track A1 correction)

- **Full DVD / Gazebo 3D / gzweb rendering is excluded.** The runtime backend is **DVD Lite**
  only (`docker-compose-lite.yaml`).
- **The DVD GCS GUI is not removed** — `ground-control-station-lite` is an **optional**
  development/validation interface (`OPTIONAL_DEVELOPMENT_UI`), usable under WSLg/X11 for
  single-UAV debugging; never required by automated experiments.
- **A lightweight integrated 2D swarm visualization is planned as the primary research
  visualization** (management-plane, read-only) — see
  [`SWARM_2D_VISUALIZATION_PLAN.md`](SWARM_2D_VISUALIZATION_PLAN.md) and
  [`adr/0011-2d-swarm-visualization-boundary.md`](adr/0011-2d-swarm-visualization-boundary.md).
- **Automated outcome verification stays headless and UI-independent** (Environment Verifier).

### `simulator-lite` management UI findings (source-read)

The existing DVD simulator UI on TCP `8000` **is** a 2D map — but **single-UAV** (a Leaflet /
OpenStreetMap view fed by Socket.IO from one companion, with external tile dependency). It is
**not** a swarm / FANET / attack-deception dashboard, so it is reference-only for the research UI.

| Component | Runtime role | GUI role | Required for A1 | Required for final 2D UI | Evidence path |
|---|---|---|---|---|---|
| `flight-controller-lite` | ArduPilot SITL host (SITL started on-demand by simulator) | none | Yes | Yes (telemetry source) | `flight-controller/init.sh`; `simulator/mgmt/routes/stages.py:61` |
| `companion-computer-lite` | MAVLink router + Flask API + Socket.IO telemetry | companion web UI `:3000` | Yes | Yes (telemetry/event source: Socket.IO + REST) | `companion-computer/start-companion.sh`; `interface/app.py:250`; `interface/routes/telemetry.py` |
| `simulator-lite` | Stage orchestrator (starts SITL via docker.sock) + mgmt Flask `:8000` | **single-UAV** Leaflet/OSM 2D map (lite) via Socket.IO to one companion | Yes (starts SITL) | **No** — single-UAV, external OSM tiles, not swarm/FANET/attack/deception (reference only) | `simulator/mgmt/app.py:68`; `templates/pages/simulator.html:118-369`; `routes/bridge.py:16` |
| `ground-control-station-lite` | QGC-style GUI viewer (X11) — `OPTIONAL_DEVELOPMENT_UI` | optional dev/debug only | No | No | `ground-control-station/lite/Dockerfile`; `simulator/mgmt/routes/gcs.py:7` |

Answers to the closure questions: (1) FC does **not** start SITL itself; (2) `simulator-lite`
**does** start a process inside the FC container (`sim_vehicle.py` via docker.sock); (3) the
`:8000` UI is a stage/attacks/guide console **plus** a single-UAV Leaflet map; (4) that map is
**single-UAV only**; (5) it is **not** designed for multi-UAV (one marker, one CC socket) →
extension is non-trivial, motivating the separate research 2D UI; (6) companion telemetry is
collected via **Socket.IO** (simulator subscribes as a socket.io client) plus REST; (7) yes,
WebSocket (`/ws/telemetry`, Socket.IO) and REST endpoints exist on the companion; (8) mission
state **can** be read without GCS-lite (`mavutil.mavlink_connection('tcp:10.13.0.3:5760')`).

## A1-L0 result — Static Reproduction: **PASS**

- `docker compose -f docker-compose-lite.yaml config` → exit 0, no warnings.
- Services, images, ports, volumes, network subnet, fixed IPs documented and asserted by
  `tests/integration/test_single_dvd_layout.py` (6/6 pass).
- Upstream unchanged (clean at pinned SHA).

## A1-L1 result — Container Reproduction: **PASS** (2026-07-21)

Once the `n1ckaleks/…-lite:latest` images were present locally, the runtime set
`flight-controller-lite` + `companion-computer-lite` + `simulator-lite` started under project
`honeydrone-dvd-single` and stayed **Up with `restarts=0`** (no restart loop). Verified after
the host-bridge fix below: `simulator-lite` serves the mgmt UI on `:8000` (**HTTP 200**) and
`companion-computer-lite` serves its UI on `:3000` (**HTTP 302** → login). `ground-control-
station-lite` is intentionally **not** started (X11-only, `OPTIONAL_DEVELOPMENT_UI`), so it is
excluded from the required runtime set.

> Historical note: L1 was previously BLOCKED because the `-lite` images were absent (first run
> needs a heavy ArduPilot/ROS build or multi-GB pull). That blocker is resolved now that the
> images exist locally.

## A1-L2 result — Protocol Reproduction: **PASS** (2026-07-21)

Environment-verified during the all-stage audit ([`DVD_STAGE_VALIDATION.md`](DVD_STAGE_VALIDATION.md)).
After Stage 1 (SITL + telemetry) and Stage 2 with `ground-control-station-lite` running, the
independent MAVLink probe confirmed HEARTBEAT, FC↔companion link (companion `mavlink-routerd`
`tcp *:5760` forwarding to `10.13.0.4:14550`), vehicle recognized, **GPS fix_type=6 / EKF ok**,
and a real GUIDED-mode arm + takeoff to **2.75 m**. Judged by environment state, not the UI.

## A1-L3 result — Mission State Reproduction: **PASS** (2026-07-21)

Stage 3 uploaded a mission (`mission_current` 0 → 1, executing) and Stage 4 (RTL) returned the
vehicle to ~0 m — both confirmed by the read-only probe. No *attack*/mission-tamper performed
(out of scope for A1); this is normal mission-state reproduction. Caveat: the probe's
HEARTBEAT-derived `mode`/`armed` can lock onto a sysid‑0 GCS frame, so AUTO mode is inferred
from `mission_current` advance; GPS/EKF/position/mission_current are the autopilot truth. UI
`Active` is never treated as success.

## Logs inspected

`docker compose … logs` for the running stack: `simulator-lite` Flask on `0.0.0.0:8000`,
`companion-computer-lite` "Listening to MAVLink messages" + Flask, `flight-controller-lite`
"Flight Controller Build Complete" (socat UART socket `/sockets/socket.sock` created). No
crash/restart loops.

## Failures

None in Track A1 artifacts. (The earlier `validate_repository.sh` false positive on upstream's
`webify_models_v2.py` was **fixed** — the validator now prunes `upstream/Damn-Vulnerable-
Drone/**` while still checking `upstream/DVD_UPSTREAM_PIN.txt`; it exits 0.)

## Workarounds

None needed for the DVD stack itself. One **host-level** fix was required (see Troubleshooting).

### Troubleshooting: management UI (`:8000` / `:3000`) unreachable — orphaned docker bridge (WSL2)

**Symptom.** Containers `Up`; ports published (`0.0.0.0:8000->8000`, `0.0.0.0:3000->3000`) and
listening on the host, and the Windows-side `wslrelay.exe` mirrors them to `127.0.0.1` — yet
the browser and host `curl` get `curl: (56) Recv failure: Connection reset by peer`. The app is
healthy **inside** the container (`127.0.0.1:8000` and its own `10.13.0.5:8000` both return 200).

**Root cause (not the container OS).** The DVD `-lite` images are Ubuntu 22.04 — irrelevant.
A leftover **dangling bridge** (e.g. `br-4da3a703bc1f`, DOWN) from a previously-removed
`simulator` network shared the same subnet `10.13.0.0/24` and gateway IP `10.13.0.1` as the
live bridge (`br-c07ca7d5c093`, UP). With two equal `10.13.0.0/24` routes and
`net.ipv4.conf.all.ignore_routes_with_linkdown=0`, the kernel routed host→container traffic
out the **dead** bridge, so `docker-proxy` could never reach the container and reset the client.
This also degrades container-to-container reach on the same subnet. Confirm with:

```bash
ip route get 10.13.0.5          # BAD if it shows the DOWN br-<id>
ip route | grep 10.13           # two 10.13.0.0/24 routes = the problem
docker network inspect <that-br-id>   # "not found" => dangling, not a docker network
```

**Fix (root; not a docker network, so `docker network rm` cannot remove it):**

```bash
sudo ip link delete br-4da3a703bc1f   # deletes the orphan bridge and its stale route
```

No container restart needed. Verify:

```bash
ip route get 10.13.0.5                                              # now dev br-c07ca7d5c093
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/   # 200
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3000/   # 302 (login)
```

**Prevention.** The orphan typically survives an unclean dockerd restart. When tearing down,
prefer `docker compose … down` (removes the network) over `stop`, and before `up` confirm
`ip route | grep 10.13` shows no duplicate `10.13.0.0/24` bridge.

## Upstream modifications

**None.** `upstream/Damn-Vulnerable-Drone` remains clean at `d757a31…`.

## Remaining blockers

1. On-demand startup: `compose up` does not yield a HEARTBEAT. **A1-L2** needs a
   **simulator stage trigger** (starts SITL via docker.sock) and a **companion telemetry
   enable** (starts `mavlink-routerd`). Minimal set = FC + simulator + companion.
2. GCS-lite needs X11 → headless WSL2 cannot run it; use an external MAVLink client for
   GCS-side checks instead of `ground-control-station-lite`.
3. FANET remains a separate **Track C** blocker (`mac80211_hwsim`), unrelated to A1.

(Resolved: `-lite` images are now present locally, so L1 runs — see A1-L1 result. A WSL2
host-bridge orphan that blocked the UI ports was fixed — see Troubleshooting.)

(Resolved this round: the minimal-execution service closure is now determined — see the
service-closure table above. `validate_repository.sh` now excludes the vendored submodule.)

## Exact reproduction commands

```bash
# static (works now, offline)
docker compose --project-name honeydrone-dvd-single \
  -f upstream/Damn-Vulnerable-Drone/docker-compose-lite.yaml config
python3 tests/integration/test_single_dvd_layout.py

# preview only (no start)
bash scripts/run_single_drone.sh --dry-run flight-controller-lite companion-computer-lite simulator-lite

# container run (user-initiated; online; heavy first build/pull)
# minimal set for HEARTBEAT = FC + simulator + companion (GCS omitted: X11)
bash scripts/run_single_drone.sh flight-controller-lite companion-computer-lite simulator-lite
#   then: trigger a simulator stage (starts SITL) + enable companion telemetry,
#   then connect an external MAVLink client to tcp:10.13.0.3:5760 or udp :14550.
bash scripts/inspect_single_drone.sh
bash scripts/stop_single_drone.sh
# destructive, explicit:
bash scripts/reset_single_drone.sh --yes
```
