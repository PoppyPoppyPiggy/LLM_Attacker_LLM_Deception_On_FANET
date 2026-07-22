# DVD Runtime Overlay Design

- Document status: Active
- Implementation status: **OVL-2 (stage result correctness)** — first behavioral overlay.
  `dvd/overlay/simulator/mgmt/routes/stages.py` + `.../templates/components/flight_controls.html`
  are compose-mounted read-only over the pinned images. Routes now check `exit_code`, handle a
  missing GCS as **409** (no 500 traceback), advance the stage DB **only after** a read-only
  environment verification, and return HTTP/JSON that reflect real state; the UI gates on the
  verified result. Runtime-verified: Stage 1–4 → `PASS`/HTTP 200; GCS-down → **409**; Stage 5 →
  **501 NOT_IMPLEMENTED**; Stage 6 → **404**. Manifest entries `DVD-P0-001/002` pin the upstream
  `sha256`. Scope-limited: timeouts (OVL-3), 14550→14551 (OVL-4), Stage 5/6 impl (OVL-5/6),
  event logging (OVL-6) are NOT in OVL-2. See [`../dvd/README.md`](../dvd/README.md).
- Phase: OVL-3 (OVL-0/1/2 complete). **OVL-3 timeout hardening** overlays the three GCS stage
  scripts so every MAVLink wait is bounded/classifiable/recoverable; the route maps timeout
  exit codes to `TIMEOUT`/**504**. Runtime-verified: direct timeout → exit 20 in ~3 s (no hang),
  route → **504 WAIT_HEARTBEAT_TIMEOUT** (bounded), and Stage 1–4 normal path still PASS. See the
  OVL-3 section below.
- Validated baseline commit: `4ae94c6e9308c69a0592e1975cd24b9ccf724139` (branch `feat/track-a1-single-dvd`)
- Upstream pin (immutable): `d757a31aa7da091c1ee1d649efcd0b3d6ba28580`
- Related: [`adr/0012-dvd-runtime-overlay.md`](adr/0012-dvd-runtime-overlay.md),
  [`adr/0002-upstream-strategy.md`](adr/0002-upstream-strategy.md),
  [`DVD_STAGE_VALIDATION.md`](DVD_STAGE_VALIDATION.md),
  [`SWARM_2D_VISUALIZATION_PLAN.md`](SWARM_2D_VISUALIZATION_PLAN.md)

## Purpose

Make DVD Lite's **normal flight-execution path** a trustworthy simulation base for the
Honeydrone research: reproducible, with **explicit success/failure judgment**, **no hangs**,
and **environment-state-based verification**. This is not an effort to make DVD a finished
product.

## Scope

P0 only, four areas: (A) stage-route correctness, (B) MAVLink endpoint isolation, (C)
timeout/hang prevention, (D) a read-only Environment Verifier. Plus supporting design: stage
verification contracts, an event/log schema, Stage 5/6 policy, patch mechanism, manifest,
compose integration, and a regression matrix.

## Non-goals (this phase and this overlay)

Honeydrone / Attacker / LLM / RAG / MCP / FANET / Mininet-WiFi / Containernet / OLSR / attack
execution / honeytoken generation. Also **not** in OVL-0: writing any overlay file, patch,
`schemas/event.py`, compose override activation, image rebuild, upstream edit, or git commit.

## Validated upstream baseline

From [`DVD_STAGE_VALIDATION.md`](DVD_STAGE_VALIDATION.md): Stage 1–4 PASS (environment-verified),
Stage 5 `NOT_IMPLEMENTED` (0-byte script), Stage 6 `ORPHAN_STAGE_DEFINITION` (`/stage6` → 404).
Data path: FC SITL → UART socket (`/sockets/socket.sock`) → companion `mavlink-routerd`
(`tcp *:5760`, forwards `-e 10.13.0.4:14550` …) → GCS mavproxy / stage scripts on `udp:14550`.

## Current DVD runtime defects (mapped to fixes)

| # | Defect (upstream, do not edit in place) | Source | Fixed by |
|---|---|---|---|
| D1 | Routes ignore `exec_run` `exit_code` | `simulator/mgmt/routes/stages.py` | P0-A |
| D2 | Stage DB advanced **before** script runs | stages.py | P0-A |
| D3 | `get_container()` outside try/except → GCS-absent = 500 | stages.py:105 | P0-A |
| D4 | UI shows Active on HTTP 2xx only | `templates/components/flight_controls.html` | P0-A + Verifier |
| D5 | mavproxy + stage scripts share `udp:0.0.0.0:14550` | `ground-control-station/init`, stage scripts | P0-B |
| D6 | No timeout on `wait_heartbeat`/`wait_for_mode`/`wait_for_ekf_status`/`MISSION_REQUEST` | GCS stage scripts | P0-C |
| D7 | `wait_for_gps_fix` returns True on timeout (bypass) | `arm-and-takeoff.py` | P0-C |
| D8 | Takeoff has no `COMMAND_ACK`/altitude check | `arm-and-takeoff.py` | P0-A/C + Verifier |
| D9 | `RTL_ALT=275` cm but prints "50 meters" | `return-to-land.py` | P0-A (honest output) |
| D10 | Stage 5 script 0 bytes | `post-flight-analysis.py` | Stage 5 → Post-Flight Environment Verification (OVL-5) |
| D11 | Stage 6 orphan | `models.py` + no route | Stage 6 → Episode Finalization / Recovery (OVL-6) |
| D12 | `communicate()` blocks on long-running `mavlink-routerd` | `companion/interface/routes/telemetry.py` | P0-B (telemetry launch) |
| D13 | Probe HEARTBEAT can lock onto sysid‑0 GCS frame | audit finding | P0-D filtering |

## Overlay principles

ADR-0002 + ADR-0012: upstream pristine and pinned; corrections live in `dvd/` in this repo,
declare the exact upstream SHA + per-file `sha256` they target, mount read-only over container
paths, and are trivially resettable. Environment state (not HTTP/UI) decides success.

## Proposed repository structure (design; NOT created in OVL-0)

No conflict found — `dvd/`, `compose/`, `overlay/` do not exist. Canonical top-level `dvd/`
(already envisioned in spec §23); no duplicate top-level dirs.

```text
dvd/
├── PATCH_MANIFEST.yaml            # upstream SHA + per-overlay target file + sha256
├── patches/
│   ├── README.md
│   ├── series                     # ordered list (human-readable .patch docs only)
│   └── p0/                        # unified diffs for review (not the apply mechanism)
├── overlay/
│   ├── simulator/mgmt/routes/stages.py            # shadows upstream stages.py
│   ├── ground-control-station/stages/*.py         # timeout+verified stage scripts
│   └── companion-computer/...                     # telemetry launch / endpoint seeding
├── verifier/
│   └── stage_verifier.py          # read-only environment verifier (evolves the probe)
└── compose/
    └── docker-compose.runtime-overlay.yaml        # override: RO bind-mounts overlays
```

The verifier may instead live under `scripts/` since a read-only probe already does
(`scripts/probe_dvd_mavlink_state.py`); final placement decided at OVL-1.

## P0-A — Stage route correctness

Target behavior (per stage):

```text
request → check runtime dependency (container up) → run script (bounded)
→ read exit_code → environment verification (Verifier)
→ advance DB stage ONLY on verified success → HTTP status reflecting the real result
```

Structured result contract (returned by the overlaid route):

```json
{ "stage": 2, "request_accepted": true, "script_started": true,
  "script_exit_code": 0, "environment_verified": true,
  "result": "PASS", "reason": null }
```
```json
{ "stage": 2, "request_accepted": false, "script_started": false,
  "script_exit_code": null, "environment_verified": false,
  "result": "BLOCKED", "reason": "GCS_NOT_RUNNING" }
```

HTTP mapping (candidate — finalized at OVL-2 design review):

| HTTP | Meaning |
|---|---|
| 200 | operation verified success (`result=PASS`) |
| 409 | runtime precondition failure (e.g. `GCS_NOT_RUNNING`, `SITL_NOT_RUNNING`) |
| 422 | script executed but environment verification failed (e.g. `ARM_REJECTED`) |
| 500 | unexpected internal error |
| 504 | operation timed out (`WAIT_*_TIMEOUT`) |

Notes: `get_container()` is wrapped so an absent GCS yields `409 GCS_NOT_RUNNING`, never an
unhandled 500. DB stage advance and any "next stage Enabled" happen **only** when
`environment_verified` is true. The overlay leaves the UI file semantics but the UI now consumes
the structured `result`/`reason` (the truth), not bare HTTP 2xx.

## P0-B — MAVLink endpoint isolation

Contention (D5): mavproxy (`/init`) and every stage script bind `udp:0.0.0.0:14550`. Plan:
give each consumer a **dedicated** endpoint via the telemetry router's `-e` fan-out, and move
stage scripts off 14550.

Observed current usage (audit): `mavlink-routerd … --tcp-port 5760 /dev/ttyUSB0:57600
-e 127.0.0.1:14560(mavros) -e 127.0.0.1:14540 -e 10.13.0.4:14550(GCS) -e 10.13.0.6:14550
-e 172.17.0.1:14550`. FC SITL uses the UART (no TCP). Router TCP server = `10.13.0.3:5760`.

Proposed endpoint map (candidate; confirm no collision at OVL-4 against compose/router/mavros):

| Purpose | Protocol | Endpoint (candidate) | Producer | Consumer | Mutating? |
|---|---|---|---|---|---|
| FC serial | UART | `/sockets/socket.sock` ↔ `/dev/ttyUSB0` | SITL | companion routerd | yes (control) |
| GCS / MAVProxy | UDP | `10.13.0.4:14550` | routerd `-e` | mavproxy (`/init`) | yes |
| Stage Control | UDP | `10.13.0.4:14551` (new) | routerd `-e` | overlaid stage scripts | yes (arm/mode/mission) |
| Environment Verifier | TCP | `10.13.0.3:5760` (router TCP server) | routerd | verifier (read-only client) | **No** |
| MAVROS | UDP | `127.0.0.1:14560` | routerd `-e` | mavros | yes |
| (reserved) telemetry local | UDP | `127.0.0.1:14540` | routerd `-e` | companion | — |

Mechanism (overlay, no upstream edit): overlaid stage scripts bind `udp:0.0.0.0:14551`; the
telemetry launch (overlaid `telemetry.py` and/or the `UdpDestination` seed) adds
`-e 10.13.0.4:14551`. Verifier uses the existing read-only TCP server `:5760` (multiple TCP
clients allowed) — no new mutating path. Also fixes D12: overlaid telemetry launch **detaches**
`mavlink-routerd` (no `communicate()` block) and drains its pipes. Final port numbers chosen at
OVL-4 after re-confirming `14540/14550/14560/5760` usage in compose + router + mavros.

## P0-C — Timeout / hang prevention

Every blocking wait becomes a bounded operation with a uniform shape:

```text
wait(operation, timeout_seconds, expected_message) ->
   { ok: bool, last_observed_state, failure_reason }
```

Failure reasons: `WAIT_HEARTBEAT_TIMEOUT`, `WAIT_GUIDED_TIMEOUT`, `WAIT_EKF_TIMEOUT`,
`WAIT_ARM_TIMEOUT`, `WAIT_MISSION_REQUEST_TIMEOUT`, `WAIT_MISSION_ACK_TIMEOUT`, `WAIT_RTL_TIMEOUT`.
On any timeout: **no infinite wait, no DB stage advance, no HTTP success**; record environment
state + STATUSTEXT; leave the system in a recoverable state (reset still works).

Initial candidate timeouts (rationale, not fixed — configurable, tuned at Pilot):

| Wait | Candidate | Rationale |
|---|---:|---|
| heartbeat | 30 s | SITL boot + routerd forward observed within a few s in audit; headroom |
| GUIDED mode | 10 s | mode change is fast when telemetry flows |
| EKF pos_horiz_abs | 45 s | EKF/GPS convergence in SITL; audit saw fix_type 6 quickly, but allow margin |
| arm | 15 s | upstream used 10 s; slightly higher to reduce false timeouts |
| mission request (per item) | 10 s | autopilot request cadence |
| mission ack | 15 s | after last item |
| RTL / land | 60 s | descent from low altitude; SITL speedup=1 |

Config surface: a single `dvd/overlay/.../timeouts.yaml` (or env) so the timeouts are one
declared, Pilot-tunable object, marked `Research design`.

## P0-D — Environment Verifier (read-only)

Evolves `scripts/probe_dvd_mavlink_state.py` into the stage arbiter. **Read-only**: connects to
the router TCP server (`tcp:10.13.0.3:5760`), never sends commands (no arm/mode/mission/param).
Minimum observed state: HEARTBEAT, system_id, component_id, armed, mode, GPS fix, EKF flags,
`GLOBAL_POSITION_INT`, relative altitude, battery, `MISSION_COUNT`, `MISSION_CURRENT`,
STATUSTEXT, plus container health and telemetry health.

**Autopilot-frame filtering (fixes D13).** The verifier must not mistake a GCS/router heartbeat
for the vehicle. Accept a HEARTBEAT as the autopilot only when (design; confirm field values
against pymavlink dialect):

```text
autopilot != MAV_AUTOPILOT_INVALID          # exclude GCS/router (INVALID=8)
AND type   != MAV_TYPE_GCS                   # exclude GCS component
AND system_id != 0                           # exclude sysid-0 frames
AND (prefer) type in {QUADROTOR, HEXAROTOR, ...}   # copter vehicle types
```

Do not judge on a single field; combine autopilot + type + sysid. The verifier locks its
`target_system`/`target_component` to the first frame satisfying the rule and reads
mode/armed only from that source; GPS/EKF/position/mission are also filtered to that system.

## Stage verification contracts (environment-based PASS)

| Stage | PASS requires (environment) | Explicitly NOT sufficient |
|---|---|---|
| 1 | ArduCopter process up; vehicle HEARTBEAT; GPS valid; EKF valid; position observable; `mavlink-routerd` up; forwarding healthy | container merely "Up" |
| 2 | mode=GUIDED; armed=true; relative altitude increases; target altitude within tolerance; no fatal pre-arm STATUSTEXT | "Takeoff command sent" |
| 3 | `mission_count>0`; AUTO / valid mission-execution state; `MISSION_CURRENT` progresses; position consistent with mission | "Mission uploaded" string |
| 4 | RTL mode confirmed; homeward/landing observed; altitude decreases; ground reached; disarm confirmed | `RTL_ALT` param set alone |
| 5 | final vehicle state captured; armed/disarmed verified; final position/altitude, mission_count, mission_current, mission result + snapshot; Verifier verdict produced; no hidden runtime failure | (verification stage — captures outcome, does not fly) |
| 6 | events/logs flushed; episode summary + run/seed metadata + final snapshot written; verifier session closed; SITL/telemetry stopped-or-reset as configured; stage state reset; recovery verified; next episode can start clean | (recovery stage — conserves outcome, computes no new PASS/FAIL) |

AUTO-mode judgment in Stage 3 uses the P0-D autopilot-frame filter (resolves the sysid‑0 caveat).
Tolerances (e.g. target-altitude ±) are `Research design`, set at OVL-5/Pilot.

## Logging / event model (design only; `schemas/event.py` NOT created)

Even normal stage execution becomes episode-traceable and schema-compatible with the future
attacker/honeydrone/verifier logs ([`SWARM_2D_VISUALIZATION_PLAN.md`](SWARM_2D_VISUALIZATION_PLAN.md)).

```json
{ "timestamp": "", "run_id": "", "episode_id": "", "stage": null,
  "source": "", "event_type": "", "system_id": null, "component_id": null,
  "request_id": "", "trace_id": "", "result": "", "reason": "", "data": {} }
```

Minimum event types for a normal stage: `STAGE_REQUEST`, `STAGE_PRECONDITION`, `SCRIPT_START`,
`SCRIPT_EXIT`, `MAVLINK_HEARTBEAT`, `MODE_CHANGE`, `ARM_CHANGE`, `ALTITUDE_CHANGE`,
`MISSION_UPLOAD`, `MISSION_ACK`, `MISSION_PROGRESS`, `RTL_START`, `LANDING`, `DISARM`,
`STAGE_VERIFY`, `STAGE_RESULT`, `RECOVERY`. `trace_id` stays server-side (never exposed to any
attacker-visible surface, consistent with ADR-0010).

## Episode lifecycle (Stages 1–6) & Stage 5/6 policy

The research runtime keeps a **six-stage episode lifecycle**. Upstream DVD leaves Stage 5 as a
0-byte no-op and Stage 6 as an orphan; the overlay **repurposes** them as the episode's
**verification and finalization/recovery** phases (not as "unimplemented upstream features",
and not as standalone research contributions).

```text
Stage 1 — Initialization / SITL Boot
Stage 2 — Arm & Takeoff
Stage 3 — Mission Execution
Stage 4 — RTL / Landing
Stage 5 — Post-Flight Environment Verification
Stage 6 — Episode Finalization / Recovery
```

### Stage 5 — Post-Flight Environment Verification

Purpose: after flight ends, **independently collect the real environment state** and fix the
episode's mission/vehicle/telemetry outcome. Minimum responsibilities: final vehicle state
collection; armed/disarmed verification; final position and altitude; `mission_count`;
`mission_current`; mission completion/result; mission-state snapshot; mission hash (if
applicable); telemetry health; container health; relevant MAVLink STATUSTEXT; final Environment
Verifier verdict.

> **Stage 5 is evaluation infrastructure used to determine the final environment-grounded
> outcome of an episode.** It is **not** a defensive technique. Episode success is decided by
> environment state via the read-only Verifier — **never** by an LLM or Observer judgment.

### Stage 6 — Episode Finalization / Recovery

Purpose: **preserve the already-determined episode result** and re-establish a reproducible
clean initial state for the next episode. Minimum responsibilities: flush structured
events/logs; write the final episode summary; write run/seed metadata; write the final
environment snapshot; close the verifier session; stop or reset SITL as configured; stop
telemetry if required; reset stage state; verify recovery; prepare a clean state for the next
episode.

> **Stage 6 does not compute a new PASS/FAIL.** It conserves the confirmed episode outcome and
> guarantees a reproducible clean start.

### Research-contribution boundary

> **Stages 5 and 6 are not claimed as standalone research contributions.** They are experimental
> lifecycle and evaluation infrastructure for reproducible Honeydrone experiments.

The paper's core contributions remain: Stateful Context-aware LLM Honeydrone; Context-aware
Honeytoken; attacker target-value / plan revision; decoy redirection; real mission protection;
mission survivability evaluation. The six-stage lifecycle (Stage 1–6) itself is **not** claimed
as a novel framework.

Implementation: Stage 5 is realized in **OVL-5** (with the Environment Verifier), Stage 6 in
**OVL-6** (with structured event logging). No Stage 5/6 code is written in OVL-0.

## Patch mechanism — options compared

| Option | Upstream pristine | Reproducibility | Easy diff | Easy reset | Drift risk | Runtime overhead | Verdict |
|---|---|---|---|---|---|---|---|
| 1. Unified diff `.patch` (apply to a build copy) | ✅ (copy) | ✅ | ✅ (is a diff) | ⚠️ rebuild copy | ⚠️ patch rot | build step | docs only |
| 2. Overlay files + compose RO bind-mount | ✅ | ✅ (with manifest sha256) | ✅ (full file) | ✅ (unmount) | ✅ detected via sha256 | ~0 | **PRIMARY** |
| 3. Derived image (`FROM pinned … COPY overlay`) | ✅ | ✅✅ (frozen) | ⚠️ (image) | ⚠️ image mgmt | ✅ | rebuild | secondary (batch/CI) |

**Decision (ADR-0012): Option 2 primary** — the lite compose already bind-mounts
`./simulator/mgmt`, so a compose override that read-only mounts overlay files over the exact
container paths is the natural, zero-rebuild, easily-reset mechanism; the `PATCH_MANIFEST.yaml`
`sha256` pins make drift detectable. **Option 3 derived-image** is the packaging for fully
reproducible batch/CI runs. Option 1 `.patch` files are kept only as reviewable documentation.

## Patch manifest design

`dvd/PATCH_MANIFEST.yaml` (design; not created):

```yaml
upstream:
  repository: nicholasaleks/Damn-Vulnerable-Drone
  commit: d757a31aa7da091c1ee1d649efcd0b3d6ba28580
patches:
  - id: DVD-P0-001
    component: simulator
    purpose: stage-route-result-verification
    upstream_file: simulator/mgmt/routes/stages.py
    upstream_sha256: "<computed at OVL-1>"
    overlay_file: dvd/overlay/simulator/mgmt/routes/stages.py
    verification_test: OVL-P0-04, OVL-P0-08, OVL-P0-14
    research_impact: reliable stage success/failure judgment
  - id: DVD-P0-002
    component: gcs
    purpose: stage-script-timeouts + endpoint 14551 + verified takeoff
    upstream_file: ground-control-station/stages/arm-and-takeoff.py
    upstream_sha256: "<computed at OVL-1>"
    overlay_file: dvd/overlay/ground-control-station/stages/arm-and-takeoff.py
    verification_test: OVL-P0-04, OVL-P0-05, OVL-P0-06, OVL-P0-07, OVL-P0-16
    research_impact: no hangs; environment-verified takeoff
  - id: DVD-P0-003
    component: telemetry
    purpose: dedicated-stage-mavlink-endpoint + non-blocking routerd launch
    upstream_file: companion-computer/interface/routes/telemetry.py
    upstream_sha256: "<computed at OVL-1>"
    overlay_file: dvd/overlay/companion-computer/interface/routes/telemetry.py
    verification_test: OVL-P0-15
    research_impact: endpoint isolation; no telemetry deadlock
```

Each entry carries `reason`, `upstream_file`, `upstream_sha256`, `overlay_file`,
`verification_test`, `research_impact`. A manifest check (`sha256(upstream_file) == recorded`)
runs before mounting so upstream drift blocks the overlay instead of silently mis-patching.

## Compose integration (design)

`dvd/compose/docker-compose.runtime-overlay.yaml` is an **override** layered on the pinned lite
compose (`docker compose -f <lite> -f <overlay>`). It adds read-only bind mounts of each overlay
file over its container path, e.g. (illustrative; paths finalized at OVL-1):

```yaml
services:
  simulator-lite:
    volumes:
      - ../overlay/simulator/mgmt/routes/stages.py:/app/simulator/mgmt/routes/stages.py:ro
  ground-control-station-lite:
    volumes:
      - ../overlay/ground-control-station/stages/arm-and-takeoff.py:/opt/gcs/stages/arm-and-takeoff.py:ro
```

Activation is **not** performed in OVL-0. It becomes opt-in via a wrapper (e.g.
`scripts/run_single_drone.sh --overlay`) at OVL-1+.

## Regression test matrix

| ID | Test | Expected |
|---|---|---|
| OVL-P0-01 | Upstream SHA unchanged | PASS |
| OVL-P0-02 | Stage 1 normal boot | PASS |
| OVL-P0-03 | Stage 2 without GCS | clear 4xx (409), no crash |
| OVL-P0-04 | Stage 2 normal | verified takeoff |
| OVL-P0-05 | Missing heartbeat | timeout (504), no advance |
| OVL-P0-06 | EKF unavailable | timeout, no advance |
| OVL-P0-07 | Arm rejected | explicit FAIL (422) |
| OVL-P0-08 | Stage script exit != 0 | no stage advance |
| OVL-P0-09 | Mission ACK failure | explicit FAIL |
| OVL-P0-10 | Stage 3 mission progress | PASS |
| OVL-P0-11 | Stage 4 RTL/landing | PASS |
| OVL-P0-12 | Stage 5 final environment verification | PASS (final vehicle+mission state captured, verifier verdict produced, no hidden runtime failure) |
| OVL-P0-13 | Stage 6 episode finalization / recovery | PASS (logs flushed, episode summary + final snapshot written, runtime reset, next episode clean-start) |
| OVL-P0-14 | UI result matches backend | PASS |
| OVL-P0-15 | Environment verifier read-only | PASS (no mutating msg sent) |
| OVL-P0-16 | endpoint conflict absent | PASS (distinct 14550/14551) |
| OVL-P0-17 | no infinite waits | PASS (all waits bounded) |
| OVL-P0-18 | reset/recovery | PASS |
| OVL-P0-19 | raw upstream clean | PASS |

## OVL-3 implementation (timeout hardening)

Overlays: `dvd/overlay/ground-control-station/stages/{arm-and-takeoff,autopilot-flight,return-to-land}.py`
(manifest `DVD-P0-003/004/005`), compose-mounted RO over `/opt/gcs/stages/…`; the simulator
route (`DVD-P0-001`) maps stage-script exit codes. Every wait is bounded (deadline +
`recv_match(timeout=1)` so no inner blocking call defeats the outer deadline), classifiable
(exit code → reason), and recoverable (the script always exits). The upstream GPS silent-bypass
is removed; an unaccepted mission does not transition to AUTO; the false "50 m" RTL string is fixed.

**Config (env; Pilot-tunable initial values, not paper constants).** Propagated from the
management side into stage execs (`DVD_*` env). Missing → these defaults:

| Env | Default | Env | Default |
|---|---:|---|---:|
| `DVD_WAIT_HEARTBEAT_TIMEOUT` | 30 s | `DVD_WAIT_EKF_TIMEOUT` | 45 s |
| `DVD_WAIT_MODE_TIMEOUT` | 10 s | `DVD_WAIT_MISSION_REQUEST_TIMEOUT` | 10 s |
| `DVD_WAIT_GPS_TIMEOUT` | 60 s | `DVD_WAIT_MISSION_ACK_TIMEOUT` | 15 s |
| `DVD_WAIT_ARM_TIMEOUT` | 15 s | `DVD_WAIT_RTL_TIMEOUT` | 20 s |
| `DVD_STRICT_GPS` | 1 | `DVD_WAIT_LANDING_TIMEOUT` | 60 s |

**Reason codes → exit code → result → HTTP:**

| exit | reason | result | HTTP |
|---:|---|---|---:|
| 20 | WAIT_HEARTBEAT_TIMEOUT | TIMEOUT | 504 |
| 21 | WAIT_GPS_TIMEOUT | TIMEOUT | 504 |
| 22 | WAIT_GUIDED_TIMEOUT | TIMEOUT | 504 |
| 23 | WAIT_EKF_TIMEOUT | TIMEOUT | 504 |
| 24 | WAIT_ARM_TIMEOUT | TIMEOUT | 504 |
| 30 | WAIT_MISSION_REQUEST_TIMEOUT | TIMEOUT | 504 |
| 31 | WAIT_MISSION_ACK_TIMEOUT | TIMEOUT | 504 |
| 32 | MISSION_REJECTED | FAIL | 422 |
| 40 | WAIT_RTL_TIMEOUT | TIMEOUT | 504 |
| 0 | — (route env-verify decides) | PASS/FAIL | 200/422 |

`failure ≠ timeout`: a rejected command/mission is `FAIL`/422; a missing expected message before
the deadline is `TIMEOUT`/504. A timeout does **not** advance the lifecycle (OVL-2 policy).

**Maximum bounded wait (execution-safety bound, not a performance metric):**

- Stage 1 ≈ route heartbeat verify (40 s).
- Stage 2 ≈ heartbeat(30) + GPS(60) + GUIDED(10) + EKF(45) + arm(15) + route verify(12) ≈ **172 s**.
- Stage 3 ≈ heartbeat(30) + 60 × mission-request(10) + mission-ack(15) + route verify(15) ≈ **660 s**
  worst case (per-waypoint 10 s × 60 waypoints; normally far less). Lower `DVD_WAIT_MISSION_REQUEST_TIMEOUT`
  to tighten.
- Stage 4 ≈ heartbeat(30) + RTL(20) + route verify(25) ≈ **75 s**.

**Runtime timeout tests (executed):** direct `arm/autopilot/return-to-land` against a dead
endpoint (`DVD_WAIT_HEARTBEAT_TIMEOUT=3`) → **exit 20 in ~3 s**, no hang; route (reset → Stage 2,
no telemetry) → **HTTP 504 `WAIT_HEARTBEAT_TIMEOUT`**, bounded ~30 s, no traceback, no advance.
Mission-request/ack timeouts are covered by source tests (`OVL3-S06/07`) — injecting a
live-heartbeat-but-mission-unresponsive state at runtime is non-deterministic, so it is asserted
statically. Normal Stage 1–4 path still PASS; `restarts=0`.

## OVL-4 implementation (MAVLink endpoint isolation)

**Problem removed.** Upstream had MAVProxy (`--master=udp:0.0.0.0:14550`) and every GCS stage
script both binding `udp:0.0.0.0:14550`, a control/telemetry contention risk; and the companion
started the long-lived `mavlink-routerd` with `Popen(...).communicate()`, blocking the
`/start-telemetry` request and, on repeat calls, spawning duplicate routers.

**Final endpoint architecture.**

```text
ArduPilot SITL ──serial(/dev/ttyACM0)──socat──/dev/ttyUSB0──▶ mavlink-routerd (companion)
                                                                 ├─ UDP -e 10.13.0.4:14550 ─▶ GCS MAVProxy (operational)
                                                                 │        MAVProxy --out ─▶ udp 127.0.0.1:14551 (Stage-Control)
                                                                 ├─ UDP -e 127.0.0.1:14560 ─▶ mavros (on-demand)
                                                                 ├─ UDP -e 127.0.0.1:14540 ─▶ companion Flask reader
                                                                 └─ TCP :5760 (multi-client) ─▶ read-only Verifier probe
```

| Purpose | Transport | Bind/Dest | Producer | Consumer | Mutating? | Research role |
|---|---|---|---|---|---|---|
| FC↔Companion | UART/socket | `/dev/ttyACM0`↔`/dev/ttyUSB0` | SITL | routerd | yes | ground-truth link |
| GCS operational | UDP | MAVProxy binds `0.0.0.0:14550` | routerd `-e 10.13.0.4:14550` | MAVProxy | yes | interactive GCS |
| **Stage-Control** | UDP | script binds `udpin:127.0.0.1:14551` | MAVProxy `--out` | stage script | yes (bidirectional) | isolated stage control |
| Verifier | TCP | `tcp:127.0.0.1:5760` (in companion) | routerd TCP server | probe (multi-client) | **no** (receive-only policy) | Stage env verification |
| mavros | UDP | `127.0.0.1:14560` | routerd | mavros sysid 2 | yes | ROS bridge (idle) |
| Flask reader | UDP | `127.0.0.1:14540` | routerd | companion Flask | read | companion telemetry |

The verifier transport (TCP 5760) is bidirectional at the socket layer; the verifier's
**application behavior is strictly receive-only** (the probe never sends MAVLink — no
arm/mode/mission/param). Configurable via `DVD_VERIFIER_MAVLINK` (default `tcp:127.0.0.1:5760`,
correct because the probe runs inside the companion). Stage-Control is loopback-only
(`DVD_STAGE_MAVLINK=udpin:127.0.0.1:14551`, injected into `simulator-lite`).

**Overlay files.** `ground-control-station/init` (MAVProxy fan-out, DVD-P0-006); the three GCS
stage scripts flip their default to the Stage-Control endpoint (DVD-P0-003..005);
`companion-computer/interface/routes/telemetry.py` (detached non-blocking router launch +
duplicate guard + scoped stop, DVD-P0-007). All read-only bind-mounts; upstream untouched.

**Router lifecycle.** `/start-telemetry` reuses a running router (`ROUTER_ALREADY_RUNNING`) or
launches it detached (`start_new_session=True`, no `communicate()`) with a 1.5 s poll to catch an
immediate failure (`ROUTER_START_FAILED`); stop kills only `mavlink-routerd` (scoped `pgrep -x`,
never ArduPilot/SITL). Stable enum reasons, no raw tracebacks.

**Runtime evidence (executed).** Live listeners: GCS `0.0.0.0:14550` = MAVProxy only (14551 bound
only transiently by the running stage script → no double-bind); companion single `mavlink-routerd`,
`5760` + `14540` listening. Full regression: reset → **Stage 1 PASS**, **Stage 2 PASS** (arm+takeoff,
altitude verified — bidirectional Stage-Control proof), **Stage 3 PASS** (mission), **Stage 4 PASS**
(RTL/landed). Router lifecycle: repeat `/start-telemetry` returns in ~0.01 s with
`ROUTER_ALREADY_RUNNING`, router count stays 1. OVL-3 timeout preserved (dead endpoint → exit 20 in
~3 s). Verifier read HEARTBEAT sys=1/comp=1 (sysid-0/GCS filtered), read-only. Stage 5 still
`501 STAGE5_PLANNED_OVL5`; Stage 6 still unrouted. `restarts=0`. A clean full-stack restart was
performed once to re-establish the socat serial bridge after mid-flight container recreation.

## OVL-5 implementation (Environment Verifier + Stage 5)

**Verifier architecture.** A new research-owned module `dvd/verifier/environment_verifier.py`
(manifest `DVD-R-001`; NOT an overlay of an upstream file, so no `upstream_sha256`) is mounted
read-only into the companion at `/opt/dvd-verifier/environment_verifier.py` and exec'd there by the
Stage-5 route (the companion has pymavlink; `simulator-lite` does not). It reads the OVL-4 router
TCP `:5760` (`DVD_VERIFIER_MAVLINK`, default `tcp:127.0.0.1:5760`).

**Read-only boundary.** The verifier NEVER sends MAVLink (no arm/mode/mission/param/command). The
transport (TCP 5760) is bidirectional at the socket layer; the verifier's *application behavior* is
strictly receive-only. Enforced by test `OVL5-V05` (no `_send`/`command_long`/`set_mode`/… in the
module) and the route's existing no-send guard.

**Vehicle-frame filtering (anti-contamination).** Selection is a pure function
`select_vehicle(heartbeats)`: reject `system_id in (0, None)`, `autopilot == MAV_AUTOPILOT_INVALID`,
`type == MAV_TYPE_GCS`; then prefer known vehicle frame types; pick deterministic lowest
`(system_id, component_id)`. sysid alone is **not** the filter — a non-zero-sysid GCS is still
rejected. Snapshot records `selected_system_id/component_id/vehicle_type/autopilot_type`. Pure logic
is unit-tested with synthetic frames (`OVL5-V01..V03`), so no live corruption is needed.

**Stage-5 contract** (`evaluate_post_flight`, pure): no heartbeat → `TIMEOUT/NO_VEHICLE_HEARTBEAT`;
heartbeats but all filtered → `FAIL/VEHICLE_FILTER_FAILED`; still armed → `FAIL/VEHICLE_STILL_ARMED`;
altitude unconfirmable or `> DVD_GROUND_ALT_M` (default 0.5 m, an engineering tolerance) →
`FAIL/VEHICLE_NOT_LANDED`; else `PASS`. The route layers infrastructure health on top
(`CONTAINER_UNHEALTHY` → BLOCKED; verifier exec unparsable → `ERROR/VERIFIER_INTERNAL_ERROR`).
Bounded like OVL-3: outer `monotonic` deadline + inner `recv timeout=1` (`DVD_VERIFIER_TIMEOUT`, 30 s).

**Mission semantics.** `MISSION_CURRENT` is broadcast (observed passively). `MISSION_COUNT` requires
a `MISSION_REQUEST_LIST` *send*, which a read-only verifier must not do — recorded as `null` with
`count_note: requires_request_not_sent_read_only`. `mission.hash` is `null`
(`hash_note: deferred_future_mission_integration`); no fabricated hash result. Mission completion is
recorded, not equated with success.

**Snapshot schema / reason codes.** Stable deterministic JSON (`vehicle`, `position`, `gps`, `ekf`,
`battery`, `mission`, `statustext` [≤10], `health`, `container_health`, `verdict`) written best-effort
to the gitignored `artifacts/runs/<run_id>/stage5_snapshot.json`. Reasons: `NO_VEHICLE_HEARTBEAT`,
`VEHICLE_FILTER_FAILED`, `VEHICLE_STILL_ARMED`, `VEHICLE_NOT_LANDED`, `CONTAINER_UNHEALTHY`,
`VERIFIER_INTERNAL_ERROR`. HTTP: PASS→200, TIMEOUT→504, FAIL→422, BLOCKED→409, ERROR→500. Stage 5 is
**not** an LLM/observer — objective environment ground truth only.

**Lifecycle.** PASS → Stage 5 Active, Stage 6 Enabled (state only); anything else does not advance.
`POST /stage6` stays absent until OVL-6 (returns 404).

**Runtime verification (executed).** Live `reset → S1..S4 PASS → S5 PASS` (HTTP 200,
`environment_verified=true`). Snapshot selected the vehicle correctly (sysid=1/comp=1/type=2, not the
GCS), disarmed, `rel_alt=0.001 m`, GPS fix 6, EKF `pos_horiz_abs`, battery 12.59 V/88 %,
`mission_current=0`, all four containers running/not-restarting. Lifecycle DB confirmed Stage 1–5
Active, Stage 6 Enabled. Failure injection (`reset` → transport down → `stage5`) → bounded
`TIMEOUT/NO_VEHICLE_HEARTBEAT`, HTTP 504 in ~0.8 s, **no advance** (Stage 5/6 stayed Disabled). OVL-3
timeout preserved (exit 20); `/stage6` → 404. OVL-4 topology intact (GCS 14550 = MAVProxy only,
single `mavlink-routerd`, 5760 up). `restarts=0`.

## OVL-6 implementation (structured event logging + Stage 6)

**Infrastructure only — NOT a research contribution.** OVL-6 turns one UAV execution into a
reproducible, self-contained episode. The scientific contribution remains later (Honeydrone,
Honeytoken, attacker plan revision, mission survivability).

**Event envelope + logger.** A research-owned module `dvd/runtime/event_logger.py` (+ `episode.py`,
manifest `DVD-R-002`) mounted read-only into the simulator at `/opt/dvd-runtime`. Common envelope
(fixed order): `timestamp` (UTC ISO-8601), `run_id`, `episode_id`, `stage`, `source`, `event_type`,
`system_id`, `component_id`, `request_id`, `trace_id` (= episode_id when no finer trace), `result`,
`reason`, `data`. Append-only JSONL, flush-safe, UTF-8, failure-tolerant. The envelope is generic
enough to carry later research events (NODE_STATE, ATTACK_ACTION, HONEYTOKEN_EVENT, …) unchanged, but
no future producers are implemented. **The log records the outcome; it never decides it** (environment
/Verifier state stays authoritative). A `data` scrubber redacts any key that looks sensitive
(password/token/cookie/authorization/pin/…); no HTTP bodies/headers are logged.

**Episode artifact layout.** `artifacts/runs/<run_id>/<episode_id>/` (gitignored) holds
`events.jsonl`, `episode_metadata.json`, `stage5_snapshot.json` (migrated here from OVL-5),
`final_environment_snapshot.json`, `episode_summary.json`. IDs are path-safe and not
timestamp-only (`run_/episode_<UTC>_<rand>`). One run → many episodes; the run id persists across
resets, episode state is per-episode. Seed is `DVD_EPISODE_SEED` or honest `null` (never invented).
Provenance in metadata: repo commit (env-injected or null), pinned upstream commit, `overlay_phase`.

**Stage 1-5 integration.** Minimal, meaningful transitions: EPISODE_START, STAGE_REQUEST,
SCRIPT_START/EXIT, STAGE_VERIFY, STAGE_RESULT (emitted uniformly from `_respond`), and Stage-5
ENVIRONMENT_SNAPSHOT (references the snapshot path). Logging is best-effort and never blocks a stage.

**Stage-6 contract.** `POST /stage6` requires Stage 6 Enabled (Stage 5 PASSed) else
`BLOCKED/STAGE5_NOT_COMPLETE` (409). Ordered finalization: EPISODE_FINALIZE/RECOVERY_START → read the
Stage-5 snapshot/outcome → **write metadata + final snapshot + summary BEFORE resetting** (never lose
artifacts) → recover runtime → reset lifecycle → verify recovery → RECOVERY_RESULT/EPISODE_FINALIZED.
**Outcome-preservation rule:** Stage 6 conserves the Stage-5 verdict and introduces no scientific
verdict — a Stage-6 PASS means finalization+recovery succeeded, *not* "the defense won"
(`episode_summary.json` carries `stage5_result`/`environment_verified`; no defender_win/PDR/etc.).

**Recovery sequence + verification.** Recovery reuses the safe reset mechanisms (stop SITL, stop
telemetry). The on-demand router is stopped deterministically (scoped `mavlink-routerd` kill, not
dependent on the companion Flask) and confirmed by a **live** router count that excludes `<defunct>`
zombies — a killed router lingers as a zombie until its Flask parent reaps it, and counting it would
wrongly report a running router (this also fixes OVL-4's duplicate-guard, which now ignores zombies so
the next episode's telemetry starts cleanly). SITL is DVD-supervised (crash-loops until the next
Stage 1 re-initialises it) — recorded as a diagnostic, not a failure. Verification checks environment
state (containers healthy, router stopped, lifecycle reset, Stage-1 callable), not exit codes.

**Failure semantics.** `STAGE5_NOT_COMPLETE`→409; `ARTIFACT_FLUSH_FAILED`/`RECOVERY_FAILED`/
`ROUTER_STILL_RUNNING`/`RECOVERY_VERIFY_FAILED`→422; `FINALIZATION_INTERNAL_ERROR`→500. A Stage-6
failure never overwrites the already-preserved Stage-5 result.

**Runtime evidence (executed).** Full live episode `reset → S1..S5 PASS → S6 PASS`: 33 events across
all 6 stages; artifacts written; `episode_summary.json` preserved `stage5_result=PASS`,
`environment_verified=true`, `recovery_success=true` (honest null seed/repo, provenance `OVL-6`);
lifecycle reset to initial; **next episode's Stage 1 PASS** (zombie fix prevents cross-episode
telemetry starvation). Failure injection (root-owned directory blocking the metadata write) →
`FAIL/ARTIFACT_FLUSH_FAILED` (422), Stage-5 snapshot verdict intact, no false recovery, runtime
restored. OVL-2/3/4/5 regressions still PASS; OVL-4 topology intact (14550/14551/5760, single live
router); `restarts=0`. Stage lifecycle model now spans Stages 1–6.

## Reproducibility

Overlay pinned to `d757a31…`; manifest `sha256` per file; compose override is explicit and
opt-in; verifier is deterministic and read-only; timeouts are one declared config object. A run
records `run_id`/`episode_id` so normal-flight verification is replayable like an experiment.

## Security considerations

Verifier is strictly read-only (no arm/mode/mission/param). `trace_id` server-side only.
Overlay does not weaken safety (no `ARMING_CHECK=0`, no GPS/EKF bypass — in fact P0-C removes
the existing GPS bypass). Turn off Flask debug in the overlaid simulator to stop the Debugger-PIN
leak noted in the audit. No attacker/honeydrone surface is introduced.

## Implementation phases

```text
OVL-0  Design (this document + ADR-0012)        <-- COMPLETE (design only)
OVL-1  Overlay skeleton (dvd/ tree, manifest, compose override, sha256 pins)  <-- COMPLETE (behavior-neutral)
OVL-2  Stage result correctness (P0-A)                                        <-- COMPLETE (runtime-verified)
OVL-3  Timeout hardening (P0-C)                                              <-- COMPLETE (runtime-verified)
OVL-4  MAVLink endpoint isolation (P0-B)                                     <-- COMPLETE (runtime-verified)
OVL-5  Environment verification (P0-D + stage contracts + Stage 5 final-state verification)  <-- COMPLETE (runtime-verified)
OVL-6  Logging integration (event model + Stage 6 episode finalization/recovery)  <-- COMPLETE (runtime-verified)
OVL-7  Regression validation (matrix OVL-P0-01..19)  <-- COMPLETE (validation-only; see DVD_RUNTIME_OVERLAY_REGRESSION.md); DVD foundation FROZEN
```

## Acceptance criteria (OVL-0)

- Design + ADR-0012 exist; upstream pin unchanged and clean; no `dvd/` files, no overlay, no
  compose activation, no image build, no upstream edit, no commit.
- P0-A/B/C/D each have a concrete design; endpoint table, stage contracts, event schema, patch
  mechanism decision, manifest design, and regression matrix are recorded.
- The next phase (OVL-1) can start from this document without further design.
