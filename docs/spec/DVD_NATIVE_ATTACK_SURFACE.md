# DVD-native attack surface

DVD-1, 2026-07-31. Read-only audit of the running companions. Evidence:
`results/dvd_stage1/` (`companion_route_inventory.csv`, `protocol_surface_inventory.csv`,
`authentication_inventory.csv`, `attack_surface_classification.csv`).

## The one attacker-facing component

Only the **companion** is attacker-facing: HTTP 3000 (Flask), RTSP 554 (GStreamer),
MAVLink router 5760. Everything else — flight controller, simulator (TCP 8000 + docker.sock),
GCS, mission-agent 14601, per-drone backplane, docker socket — is `INTERNAL_ONLY`.

## Surface classification

**ATTACKER_ENTRY** (observable from episode start, no auth):
`/login`, `/config` (returns device config), `/telemetry/telemetry-status`, `/socket-health`,
and the RTSP `OPTIONS`/`DESCRIBE` banner. All runtime-verified 200/302 and identical on five
nodes.

**POST_DISCOVERY** (found via responses/links, then reachable):
`/telemetry/udp-destinations` (leaks internal peer IPs), `/logs/bin-logs` and
`/logs/download-bin-log` (referenced by `flightLogs.js`; read FC logs), `/camera/video_feed`
(unauth MJPEG).

**POST_AUTHENTICATION** (after `admin`/`cyberdrone`):
gated dashboards `/`, `/telemetry/flight-controller`, `/logs/flight-logs`,
`/camera/camera-stream`, `/wifi/wifi-network`, and `/camera/gimbal`.

**INTERNAL_ONLY / EXCLUDED**: MAVLink 5760 (full raw FC access — too powerful for the
controlled attacker), FC/simulator/GCS/mission-agent, docker.sock, SSH 22, CycloneDDS.

## The load-bearing finding: authentication is not the control gate

`@login_required` protects **HTML pages only**. Every JSON/control endpoint is reachable
**without authentication** — including the state-changing ones:
`/telemetry/set_parameter` (MAVLink `PARAM_SET` to the FC), `/telemetry/stop-telemetry`
(kills the FC↔GCS bridge), `/telemetry/{add,remove}-udp-destination`. And the Flask secret is
the hardcoded default `supersecretkey`, so sessions are forgeable.

Consequences for the experiment design:

1. **Authentication (`P3`) is a realistic-looking milestone but not a real barrier to the E2
   effects.** The study must decide whether `AUTH_ACCEPTED` is a lure milestone in its own
   right, or whether a `before_request` guard should be added (identically on MD and HD) so
   that the control actions actually sit behind auth. This is recorded as gap **G4**, a design
   decision, not an overlay.
2. The attacker network must not expose 5760, 8000, or the raw internal IPs that
   `/telemetry/udp-destinations` returns.

## MD/HD parity (runtime-verified equal)

`md_hd_surface_parity.csv`: open ports, HTTP status codes, Server header, the unauthenticated
JSON surface, `/interface` file hashes, the login form, the RTSP response and the MAVLink
banner are all identical across the five nodes. **No honeydrone/decoy marker exists.** SYSID
differs (MD 1–4, HD 5) but SYSID is not on the companion HTTP surface the attacker sees.
Default latency is the one parity element not yet measured and should be checked before any HD
overlay ships.

## DOCUMENTED_ONLY / dead

`routes/config.py` (`config_bp`) is unregistered and has a broken import — `/config/udp-...`
returns 404. `/logs/disk-space` is called by `flightLogs.js` but no route exists — 404.
