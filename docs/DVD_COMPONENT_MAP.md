# DVD_COMPONENT_MAP.md — DVD Component Map

- Date: 2026-07-21
- Baseline: `nicholasaleks/Damn-Vulnerable-Drone` @ `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (master)
- Purpose: map each upstream DVD component to its role, I/O, ports, network,
  and this research's **reuse / modify / exclude** decision (spec §3.2).

> **Source not yet cloned.** Rows are **[from-image]** (verified from the cached
> FC image) or **[expected]** (public DVD structure). File paths marked
> _(verify)_ must be confirmed against `upstream/Damn-Vulnerable-Drone/` after
> `scripts/bootstrap_upstream.sh` runs. Cross-ref: spec §3, §6, §8.

Legend for decision column: **REUSE** (as-is), **MODIFY** (adapt per spec),
**EXCLUDE** (out of primary experiment scope).

---

## 1. Flight Controller (FC)

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | `flight-controller/` (Dockerfile, `mgmt/init.sh`) |
| Role | ArduCopter SITL flight controller **[from-image]** |
| Input | Env `INSTANCE, LAT, LON, ALT, DIR, MODEL, SPEEDUP, VEHICLE` **[from-image]**; serial in from companion |
| Output | MAVLink stream; SITL state |
| Ports | `5760/tcp` (MAVLink TCP), `9003/tcp` (SITL internal) **[from-image]** |
| Network | DVD bridge `10.13.0.x` **[expected]** |
| Entrypoint | `/bin/sh -c mgmt/init.sh` **[from-image]** |
| Decision | **REUSE + MODIFY** — keep SITL; separate `MAV_SYSID`, `INSTANCE`, per-UAV UART volume (spec §3.2, §6). FANET: do **not** expose `5760/9003` (spec §8.3). |

## 2. Companion Computer

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | `companion-computer/` (Dockerfile, Flask app, `mavlink-router`, MAVROS) |
| Role | MAVLink router + MAVROS + Flask web/API + RTSP + telemetry (spec §3.1) |
| Input | Serial from FC via Unix socket → `/dev/ttyUSB0` **[expected]**; MAVLink UDP; HTTP |
| Output | Web UI `:3000`; MAVLink UDP `14540/14550/14560`; WebSocket `/ws/telemetry`; RTSP |
| Ports | `3000/tcp` web, `14540/14550/14560/udp`, RTSP `8554/tcp` **[expected]** |
| Network | DVD bridge; becomes **FANET Wi-Fi station** (`wlan0`, `10.20.0.x`) in target arch (spec §4.2) |
| Decision | **REUSE + MODIFY** — the single node that owns the FANET interface; add Research Security Gateway (`:8443`), OLSR, per-UAV UART. Companion `:3000` becomes pod-internal only in V1 (spec §8.3). |

## 3. Ground Control Station (GCS)

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | `ground-control-station/` |
| Role | Mission control (MAVProxy / GUI) over MAVLink |
| Input | MAVLink from UAVs; operator commands |
| Output | Mission upload/commands; telemetry display |
| Ports | MAVLink; GUI **[expected]** |
| Network | DVD bridge → FANET `10.20.0.1`, SYSID `255` (spec §6.1) |
| Decision | **MODIFY** — multi-SYSID GCS (spec §3.1); add real GCS API `:9443` and `/research/v1/*` endpoints (spec §8.5). Decoy GCS (`10.20.0.250`) is a separate honeydrone-side component, not upstream. |

## 4. Simulator

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | `simulator/` (web UI, Gazebo mgmt, stage control) |
| Role | Gazebo physics + experiment stage/attack-scenario manager (spec §3.1) |
| Input | Web UI actions; **resolves DVD containers by fixed name** (spec §3.1 coupling) |
| Output | Sim lifecycle; attack-stage toggles |
| Ports | `8000`, `8080` **[expected]** |
| Network | DVD bridge → **management network only** (spec §4.3) |
| Decision | **MODIFY + demote** — reduce to Episode Controller on the isolated management net; **attacker must not reach it** (spec §8.6). Gazebo excluded in first implementation (spec §3.2). |

## 5. MAVLink Router

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | inside companion (`mavlink-router` config) |
| Role | Route MAVLink between FC serial and UDP endpoints (spec §3.1) |
| Input | FC serial `/dev/ttyUSB0` |
| Output | UDP `14540/14550/14560` fan-out |
| Ports | UDP `14540/14550/14560` |
| Network | pod-internal + FANET |
| Decision | **MODIFY** — generate per-UAV router config (spec §3.2, Phase 3). |

## 6. MAVROS / ROS 2

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | companion (MAVROS launch) |
| Role | ROS↔MAVLink bridge |
| Input | MAVLink | 
| Output | ROS topics/services |
| Ports | ROS 2 DDS (dynamic); `ROS_DOMAIN_ID` |
| Network | pod-internal |
| Decision | **MODIFY (optional)** — per-UAV `ROS_DOMAIN_ID` + `/md{i}` namespace (spec §6.3); **excluded from primary attack surface** (spec §8.1, §8.6). |

## 7. Web / API (Companion Flask)

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | companion Flask app + templates/routes |
| Role | Login, status, config, logs, telemetry-router API (spec §8.1) |
| Input | HTTP; WebSocket |
| Output | HTML/JSON; telemetry feed |
| Ports | `3000/tcp`; `/ws/telemetry` |
| Network | pod-internal in V1 (spec §8.3) |
| Decision | **REUSE (Native Baseline V0) + MODIFY (V1)** — used directly for V0-AS1..AS3; in V1 fronted by gateway `:8443` exposing only `/research/v1/*` (spec §8.5). |

## 8. RTSP (Camera)

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | companion RTSP server |
| Role | Video stream |
| Ports | `8554/tcp` **[expected]** |
| Network | companion |
| Decision | **EXCLUDE** from primary experiment attack surface (spec §8.1, §8.6); may run but not targeted. |

## 9. Logs

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | companion Logs API + flight-log store |
| Role | Flight log list/download (spec §8.1) |
| Input | HTTP |
| Output | log index + files |
| Ports | via `:3000` API |
| Network | pod-internal |
| Decision | **REUSE** as collection candidate (spec AS-04, `list_artifacts`/`read_artifact`). |

## 10. Telemetry

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | companion telemetry router + WebSocket |
| Role | MAVLink status feed; UDP destination/param config (spec §8.1) |
| Input | MAVLink |
| Output | `/ws/telemetry`; UDP dest config |
| Ports | `14540/14550/14560/udp`; `/ws/telemetry` |
| Network | pod-internal + FANET |
| Decision | **REUSE (V0 telemetry-router API = V0-AS2) + MODIFY** — direct UDP-destination change **not** exposed in V1 (spec §8.3). |

## 11. Existing DVD attack scenarios

| Attribute | Value |
|---|---|
| Upstream path _(verify)_ | simulator attack-stage definitions / docs |
| Role | Built-in vulnerable scenarios (recon → protocol tampering → mission) |
| Decision | **REUSE as reference** for the Native Attack Baseline (spec §8.2 V0-AS1..AS4) and to derive MCP atomic actions (spec §12); **not** wired to the LLM attacker directly. Wi-Fi/deauth/GPS/RTSP/ROS/flood/OLSR scenarios **EXCLUDE** (spec §8.6). |

---

## Summary decision matrix

| Component | Decision | Primary attack surface? |
|---|---|---|
| Flight Controller (SITL) | REUSE + MODIFY | No (internal); `5760/9003` blocked in FANET |
| Companion Computer | REUSE + MODIFY | Yes (gateway) |
| GCS | MODIFY (multi-SYSID + API) | Yes (control) |
| Simulator | MODIFY + demote to mgmt | No (excluded) |
| MAVLink Router | MODIFY (per-UAV) | Indirect |
| MAVROS / ROS 2 | MODIFY (optional) | No (excluded) |
| Web/API (Flask) | REUSE (V0) + MODIFY (V1) | Yes |
| RTSP | EXCLUDE | No |
| Logs | REUSE | Yes (collection) |
| Telemetry | REUSE + MODIFY | Yes (recon) |
| DVD attack scenarios | REUSE as reference | Baseline only |

Next: confirm every _(verify)_ path against the cloned tree in Phase 1 and
update this file. See [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md).
