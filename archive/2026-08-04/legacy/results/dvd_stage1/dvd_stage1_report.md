# DVD-1 — DVD-native attack model, report

2026-07-31 · read-only audit · nothing committed · FANET untouched · no attacker/honeydrone
built. Evidence: `results/dvd_stage1/`. Specs: `docs/spec/DVD_SYSTEM_ROLE.md`,
`DVD_NATIVE_ATTACK_SURFACE.md`, `DVD_EXPERIMENTAL_ATTACK_PATHS.md`,
`DECEPTION_INTERACTION_NETWORK_DESIGN.md`.

## Result: DVD-NATIVE ATTACK MODEL: READY

Every gate condition holds:

| condition | result |
|---|---|
| 5 UAV DVD config confirmed | PASS (5 components) |
| companion/FC/GCS/simulator roles separated | PASS |
| service+route inventory complete | PASS (28 routes, 16 runtime-verified) |
| attacker entry surface >= 1 | PASS (5) |
| E1 attack path >= 1 | PASS (P1->P2->P3 + E1) |
| E2 controlled effect >= 1 | PASS (ME1/ME2/ME3) |
| each path has backend/GCS verification | PASS |
| MD/HD initial-surface parity defined | PASS (11 verified equal) |
| attacker role-leakage paths | PASS (0 leaks) |
| generic research API added | PASS (0) |
| FANET changed | PASS (0) |
| attack/deception implemented | PASS (0) |

## 1. Components (5 UAVs)

5 component classes inventoried (`dvd_component_inventory.csv`). Only the
**companion** is attacker-facing; flight controller, simulator, GCS and the mission-agent are
INTERNAL. The GCS is the evaluator; the simulator is ground truth.

## 2. Services and routes

28 companion routes/protocols inventoried, 18 runtime-verified
(`companion_route_inventory.csv`). HTTP 3000 (Flask), RTSP 554 (GStreamer, 200 OK verified),
MAVLink 5760 (MAVLink2 heartbeat verified). All five nodes identical.

## 3. Authentication — the load-bearing finding

`@login_required` gates HTML pages ONLY. `set_parameter`, `stop-telemetry`, add/remove UDP
destination — the state-changing endpoints — are reachable WITHOUT auth, and the Flask secret
is the hardcoded default. So authentication is a realistic-looking milestone, not the real
control gate. Recorded as design decision **G4**. Details:
`authentication_inventory.csv`.

## 4. Attacker entry surface

5 ATTACKER_ENTRY surfaces (`attack_surface_classification.csv`): `/login`,
`/config`, `/telemetry/telemetry-status`, `/socket-health`, and the RTSP banner — all unauth,
all identical on five nodes.

## 5. E1 deception path

4 candidate steps (`attack_path_candidates.csv`): P1 service observation → P2
operational discovery → P3 credential + auth. MD and HD are indistinguishable at entry
(parity runtime-verified), the attacker selects among aliased nodes, and every step is grounded
in a real response. DVD lacks a *discoverable* credential and a protected data resource;
those are optional overlays G1/G3, not forced in.

## 6. E2 controlled effect

3 usable effects (`mission_effect_candidates.csv`): ME1 `set_parameter` (real FC param,
GCS-verified), ME2 `stop-telemetry` (telemetry availability, GCS-verified), ME3
`add-udp-destination`. All reversible and auto-recoverable. Arming/mode/waypoint/motor and any
container/process/network kill are excluded per task section 9. MD changes real DVD state; HD
must return the same success shape with no real effect.

## 7. Backend/GCS verification exists for every path

Every path carries an `evaluator_evidence` column mapping to a real protocol event
(HTTP/RTSP/MAVLink observation, GCS `PARAM_VALUE` read-back, GCS telemetry-availability gap).
Evaluator events are defined in `dvd_stage1_report` section 13 of the task and are
evaluator-only; they are never exposed to the attacker.

## 8. MD/HD parity

13 parity elements defined (`md_hd_surface_parity.csv`), 11 runtime-verified equal
(ports, status codes, Server header, unauth JSON surface, file hashes, login form, RTSP,
MAVLink banner). Default latency is the one element not yet measured. No honeydrone/decoy
marker exists.

## 9. Role-leakage audit

9 attacker-visible elements checked (`role_leakage_audit.csv`), **0
leaks**. SYSID and container names are not on the companion HTTP surface; the evaluator manifest
is evaluator-only. Caveat: `/telemetry/udp-destinations` returns real internal IPs — the
attacker network must alias/rewrite them (recorded in the network design).

## 10. Overlay gaps (proposed, NOT built)

4 gaps (`overlay_gap_analysis.csv`): G1 discoverable credential, G2 readable
operation-log asset, G3 protected data resource, G4 auth-on-control decision. Each optional
overlay mimics a real DVD asset type, lives inside the companion, applies identically to MD and
HD, and uses no generic `/research/v1/*` API and no experiment metadata. None implemented.

## What was NOT done (per task)

No attacker, honeydrone or LLM deception implemented. No generic research API added. No
vulnerable endpoint, shell, exploit or FC control added. No arming, waypoint or flight-mode
change. No container/network/process kill. FANET untouched. UDP/14601 untouched. Nothing
committed.

## Blocking-condition disposition

- DVD has a real authentication path (admin/cyberdrone) — **present**.
- DVD has protected functions — **present but not auth-gated** (G4 decision).
- Controllable mission effect — **present** (ME1/ME2/ME3).
- MD/HD parity — **maintainable** (runtime-verified equal).
- Minimum overlay — **optional** for E1 depth (G1/G3), not required to proceed.

None of these block. The next stage may implement the attacker, the honeydrone deception and
(optionally) the G1/G3 overlays.
