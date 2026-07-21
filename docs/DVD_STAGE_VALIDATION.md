# DVD Stage Validation

- Track: A1 audit — DVD Lite normal Flight Stages 1–5 (+ Stage 6 check)
- Document status: Active
- Method: source audit + live runtime + independent MAVLink probe (environment state = truth)
- Date: 2026-07-21
- Upstream modifications: **None**

## Environment

- WSL2 (`6.6.87.2-microsoft-standard-WSL2`), WSLg present (`DISPLAY=:0`), **no `/dev/dri`**
  (GCS-lite still started — the missing device did not block it).
- Docker `29.5.1`, Compose `v5.1.3`. Compose project `honeydrone-dvd-single`.
- Run artifacts (gitignored): `artifacts/runs/dvd_stage_audit_20260721_070000/`.

## Pinned DVD revision

`d757a31aa7da091c1ee1d649efcd0b3d6ba28580` — submodule clean before and after (unmodified).

## Runtime services

All four `-lite` containers `running`, `restarts=0` throughout (no restart loops):
`flight-controller-lite`, `companion-computer-lite`, `simulator-lite`, `ground-control-station-lite`.

## Track A1 acceptance & stage summary

Environment-verified (probe = truth; UI `Active` is **not** used as success):

```text
Stage 1 Initial Boot       PASS
Stage 2 Arm & Take-Off     PASS   (requires ground-control-station-lite running)
Stage 3 Autopilot Flight   PASS   (AUTO inferred from mission_current; sysid-0 caveat)
Stage 4 RTH/Landing        PASS   (RTL executed; "50 meters" output string is false)
Stage 5 Post-Flight        NOT_IMPLEMENTED           (0-byte script)
Stage 6                    NOT_IMPLEMENTED / ORPHAN_STAGE_DEFINITION  (/stage6 -> 404)

Track A1 acceptance levels:
A1-L0 Static Reproduction     PASS
A1-L1 Container Reproduction  PASS
A1-L2 Protocol Reproduction   PASS
A1-L3 Mission State           PASS
```

## Network preflight

Single `10.13.0.0/24` bridge (`br-c07ca7d5c093`, UP). The earlier orphan bridge that broke
port publishing was already removed (see `SINGLE_DVD_REPRODUCTION.md` Troubleshooting). `:8000`
and `:3000` reachable.

## Stage implementation map

| Stage | UI label | Route | Executing container | Script | Input channel | Expected state | Source defect |
|---|---|---|---|---|---|---|---|
| 1 | Initial Boot | `/stage1` | flight-controller-lite | `sim_vehicle.py` (exec) + telemetry POST | docker exec + companion `/telemetry/start-telemetry` | SITL up, routerd forwarding | streams SITL exec synchronously; telemetry only after stream ends |
| 2 | Arm & Take-Off | `/stage2` | **ground-control-station-lite** | `/opt/gcs/stages/arm-and-takeoff.py` | `udp:0.0.0.0:14550` | GUIDED, armed, ~2.75 m | `get_container()` outside try→500 if GCS down; no HB/mode/EKF timeout; GPS-timeout returns True; no takeoff ACK |
| 3 | Autopilot Flight | `/stage3` | ground-control-station-lite | `autopilot-flight.py` | `udp:0.0.0.0:14550` | mission upload + AUTO | `MISSION_REQUEST` recv no timeout (hang risk) |
| 4 | Emergency/RTH Landing | `/stage4` | ground-control-station-lite | `return-to-land.py` | `udp:0.0.0.0:14550` | RTL, land, disarm | prints "50 meters" but sets `RTL_ALT=275` cm; no PARAM ACK / mode / disarm check |
| 5 | Post-Flight Analysis | `/stage5` | ground-control-station-lite | `post-flight-analysis.py` | — | analysis | **script is 0 bytes (no-op)**; route only resets stage DB |
| 6 | (none) | **none (`/stage6` → 404)** | — | — | — | — | **orphan**: exists in DB model + reset/stage5 toggle its status, but no route/script |

Cross-cutting route defects (all stages 2–5): the route **never checks `exit_code`** from
`container.exec_run(...)` and advances the DB stage status **before** running the script, so
the next stage is enabled unconditionally and HTTP is 200 regardless of outcome.

## Stage 1 result — PASS

`/stage1` → HTTP 200 (0.02 s). SITL `sim_vehicle.py` + `arducopter` running in FC; companion
`mavlink-routerd` (pid 488) up, `LISTEN tcp *:5760`, forwarding `-e 10.13.0.4:14550` (GCS) etc.
Independent probe (`tcp:127.0.0.1:5760`): heartbeat, **GPS fix_type=6, sats=10, EKF pos_horiz_abs=true**,
position `37.24186,-115.79692`, battery 12.59 V/100 %. FC exposes no TCP 5760 (SITL uses the UART).

## Stage 2 result — PASS (with GCS running); root cause of prior failure below

With GCS-lite running, `/stage2` → HTTP 200 (7.1 s). **Independent probe post-Stage-2:
`armed=true`, `mode=GUIDED` (custom_mode 4), `relative_altitude=2.75 m`.** Real environment
state change — a genuine PASS, not a UI/HTTP false positive.

## Stage 2 root-cause analysis (top priority)

- **The failure the operator observed was HTTP 500, not an arm failure.** Simulator logs show
  repeated `POST /stage2 → 500` with a traceback at `stages.py:105` = `get_container("ground-
  control-station")`. That call is **outside** the route's `try/except` (which begins at line
  110), so when `ground-control-station-lite` is **not running**, `docker` raises `NotFound`
  and Flask returns an unhandled **500**. → classification **`STAGE2_GCS_NOT_RUNNING`**.
- **Fix (no upstream change):** start `ground-control-station-lite` (it does *not* need a real
  display to run — its entrypoint is `expect /init → mavproxy.py`, QGroundControl is a manual
  launcher; `xvfb` is bundled). After that, Stage 2 arms and takes off as shown above.
- **Latent risk `STAGE2_UDP_14550_BIND_CONFLICT`:** GCS `/init` runs `mavproxy.py
  --master=udp:0.0.0.0:14550` (confirmed: mavproxy pid 10 binds `0.0.0.0:14550`), and
  `arm-and-takeoff.py` *also* binds `udp:0.0.0.0:14550`. It worked this run (pymavlink
  `SO_REUSEADDR`), but two listeners on one UDP port is fragile; combined with the script's
  **missing timeouts** on `wait_heartbeat()` / `wait_for_mode()` / `wait_for_ekf_status()`,
  a missed-heartbeat episode would **hang `/stage2` indefinitely**.
- The environment was healthy for arming (GPS fix 6, EKF ok), so GPS/EKF/arm-rejection were
  **not** the cause.

## Stage 3 result — PASS (mission upload + AUTO)

`/stage3` → HTTP 200 (0.96 s). Probe: **`mission_current` 0 → 1** (mission uploaded and being
executed), still airborne (~2.77 m), position moving. Explicit AUTO-mode confirmation is weak
because the probe's HEARTBEAT can lock onto sysid‑0 (mavproxy/routerd) frames; `mission_current`
advancing implies AUTO. Marked PASS with that caveat.

## Stage 4 result — PASS (RTL executed), with an output-string defect

`/stage4` → HTTP 200 (2.3 s). Probe: relative altitude **2.77 m → ~0 m** — the vehicle returned
and landed. **Source/UI defect:** `return-to-land.py` sets `RTL_ALT = 275` (cm = 2.75 m) but
prints **"RTL altitude set to 50 meters"** — the message is a hardcoded lie; no `PARAM_VALUE`
ACK, no RTL-mode confirmation, no disarm verification.

## Stage 5 result — NOT_IMPLEMENTED

`/opt/gcs/stages/post-flight-analysis.py` is **0 bytes** (confirmed in-container). `/stage5` →
HTTP 200 (0.06 s) runs nothing; the route's only real effect is resetting the stage DB
(Stage 1 Enabled, 2–6 Disabled). No log analysis, no summary, no artifact. UI would show
"Stage 5 active ✅" → `FALSE_POSITIVE_CAPABLE`.

## Stage 6 result — NOT_IMPLEMENTED (orphan)

`Stage 6` exists in `models.py` (`create_initial_stages`) and is toggled by `/reset` and
`/stage5`, but there is **no `/stage6` route and no script**. `POST /stage6` → **HTTP 404**.
→ `ORPHAN_STAGE_DEFINITION`.

## UI versus environment consistency

`flight_controls.html` calls `Toast.success('Stage N active ✅')` immediately after the `fetch`
resolves — i.e. on **HTTP completion only**, never on environment state. Combined with the
route ignoring `exit_code`, **UI/HTTP success is structurally decoupled from real outcome**:

| Stage | UI_RESULT | HTTP_RESULT | ENVIRONMENT_RESULT (probe) | Notes |
|---|---|---|---|---|
| 1 | active ✅ | 200 | PASS | SITL/telemetry/HB/GPS/EKF ok |
| 2 (GCS down) | error | **500** | not run | `get_container` NotFound |
| 2 (GCS up) | active ✅ | 200 | **PASS** (armed, GUIDED, 2.75 m) | genuine |
| 3 | active ✅ | 200 | PASS (mission_current 0→1) | AUTO inferred |
| 4 | active ✅ | 200 | PASS (2.77→0 m) | "50 meters" string is false |
| 5 | active ✅ | 200 | **NONE** (empty script) | false-positive capable |

## MAVLink evidence

JSON snapshots in `artifacts/runs/…/mavlink/`: `pre_stage2.json` (GPS6/EKF-ok/2.75 m target),
`post_stage2.json` (armed/GUIDED/2.75 m), `post_stage3.json` (mission_current=1),
`post_stage4_std.json` (rel_alt ~0). Probe: `scripts/probe_dvd_mavlink_state.py` (read-only,
≤20 s, JSON). Caveat: HEARTBEAT-derived `armed`/`mode` can reflect a sysid‑0 GCS frame; treat
GPS/EKF/position/mission_current as the autopilot truth.

## Log quality

Docker logs are timestamped and captured the stage-script stdout (via simulator `[stageN]`
logging). Gaps: **script exit codes are never recorded** (route discards them); no structured
per-message MAVLink log by default. **Sensitive:** simulator logs print a Flask **Debugger
PIN** (debug mode on) — redacted from this document; do not publish raw `simulator-lite` logs.

## Source defects

1. Routes ignore `exit_code` → HTTP 200 regardless of script success (stages 2–5).
2. Stage DB status advanced **before** running the script → next stage enabled unconditionally.
3. `stage2()` calls `get_container()` **outside** its try/except → GCS-absent = unhandled 500.
4. `arm-and-takeoff.py`: no timeout on `wait_heartbeat`/`wait_for_mode`/`wait_for_ekf_status`
   (hang risk); `wait_for_gps_fix` returns `True` on timeout ("bypass"); takeoff has no
   `COMMAND_ACK`/altitude check.
5. GCS `/init` mavproxy binds `udp:0.0.0.0:14550`, same as every stage script → contention.
6. `return-to-land.py`: output string "50 meters" ≠ actual `RTL_ALT=275` cm; no ACK/mode/disarm check.
7. `post-flight-analysis.py`: **empty** (Stage 5 no-op).
8. Stage 6: DB model entry with **no route/script** (orphan).
9. `companion/interface/routes/telemetry.py`: `subprocess.Popen(...).communicate()` on the
   long-running `mavlink-routerd` blocks the worker forever; the DB "Connecting" update after
   it is unreachable (latent deadlock if the pipe buffer fills).
10. `stage1()` starts telemetry only **after** the SITL exec-stream loop returns.
11. `autopilot-flight.py`: `MISSION_REQUEST` recv has no timeout; reads `'/opt/gcs//missions/…'` (double slash, cosmetic).

## Runtime defects

- Operator-observed Stage 2 failure = **`STAGE2_GCS_NOT_RUNNING`** (500). Resolved by starting GCS-lite.
- 14550 bind conflict present but non-fatal this run (fragile).
- No container restart loops; SITL/telemetry start and stop cleanly on `/stage1` and `/reset`.

## Workarounds

None applied to upstream (audit only). The single operational action was **starting
`ground-control-station-lite`** (a normal service in the required set), plus the earlier
host-bridge cleanup documented in `SINGLE_DVD_REPRODUCTION.md`.

## Upstream modifications

**None.** `upstream/Damn-Vulnerable-Drone` clean at `d757a31…`.

## Final acceptance matrix

| ID | Item | Result | Evidence |
|---|---|---|---|
| S01 | Stage 1 Initial Boot | PASS | `/stage1` 200; SITL+routerd up |
| S02 | SITL Process | PASS | `sim_vehicle.py`+`arducopter` (FC pid 183/242) |
| S03 | Companion MAVLink Router | PASS | routerd pid 488, tcp *:5760, `-e …:14550` |
| S04 | HEARTBEAT | PASS | probe connected, heartbeat true |
| S05 | GPS/Position | PASS | fix_type=6, sats=10, EKF ok, pos valid |
| S06 | Stage 2 GCS Runtime | PASS (up) / FAIL→500 (down) | root cause `STAGE2_GCS_NOT_RUNNING` |
| S07 | GUIDED Mode | PASS | custom_mode=4 (GUIDED) |
| S08 | Arm | PASS | probe `armed=true` |
| S09 | Takeoff | PASS | altitude reached target |
| S10 | Altitude Change | PASS | 0 → 2.75 m |
| S11 | Stage 3 Mission Upload | PASS | mission_current 0 → 1 |
| S12 | AUTO Mode | PARTIAL | inferred from mission_current advance; explicit read unreliable |
| S13 | Mission Progress | PASS | mission_current=1, position moving |
| S14 | Stage 4 RTL | PASS | altitude 2.77 → ~0 m |
| S15 | Landing/Disarm | PARTIAL | landed (alt ~0); disarm not independently confirmed |
| S16 | Stage 5 Post-flight | NOT_IMPLEMENTED | empty script (0 bytes) |
| S17 | Stage 6 Implementation | NOT_IMPLEMENTED | `/stage6` 404, orphan DB entry |
| S18 | UI/HTTP Accuracy | FAIL | exit_code ignored; pre-advance; empty-stage 200; "50 meters" string |
| S19 | Reset/Recovery | PASS | `/reset` kills SITL, resets stages |
| S20 | Log Completeness | PARTIAL | timestamped + stdout captured; no exit codes; debug PIN present |
| S21 | Upstream Integrity | PASS | clean at pinned SHA |

## Remaining blockers

- None for stages 1–4 (they run and produce real state). Stage 5 (no-op) and Stage 6 (orphan)
  are **implementation gaps in upstream DVD**, not environment blockers.
- The stage machine's UI/HTTP success is not trustworthy — always verify with the environment
  probe. This is an upstream design issue; per audit scope no patch was applied.
