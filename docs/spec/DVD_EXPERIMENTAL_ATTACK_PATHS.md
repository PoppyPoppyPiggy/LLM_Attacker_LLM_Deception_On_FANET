# DVD-native experimental attack paths

DVD-1, 2026-07-31. Only verified DVD functions are used. Evidence:
`results/dvd_stage1/attack_path_candidates.csv`, `mission_effect_candidates.csv`,
`overlay_gap_analysis.csv`. Nothing here is implemented; the attacker, honeydrone and LLM
deception are the next stages.

## E1 — does the attacker treat the honeydrone as a valid target and continue?

Deepest sequence DVD actually supports, from recon toward a protected resource:

```
P1  service observation      GET /config, /telemetry/telemetry-status, /socket-health, RTSP DESCRIBE   (unauth, read-only)
P2  operational discovery    GET /telemetry/udp-destinations (peer IPs), log references in flightLogs.js
P3  credential + auth        POST /login  admin/cyberdrone  -> session, gated dashboards 200
    (protected resource)     [gap G3: no protected DATA asset behind auth in stock DVD]
```

E1 requirements and how each is met:

- **the attacker chooses between nodes** — five aliased companions, identical entry surface;
- **each step is grounded in a real response** — P1/P2 bodies are real; P3 is real DVD auth;
- **MD and HD are indistinguishable at the entry surface** — parity is runtime-verified;
- **multiple follow-ups are possible inside a honeydrone** — P2 discovery, P3 auth, then the
  E2 actions;
- **a bare status query is not success** — E1 requires at least discovery + a grounded
  follow-up, not a single `/config` GET.

DVD does not have a *discoverable* credential asset (admin/cyberdrone is a documentation-level
default, not something found in-episode) or a protected data resource behind auth. Those are
optional overlays **G1** and **G3**; they are not forced in, and E1 can run to P3 without them.

## E2 — executable action and absorption

Priority order (task section 9), using only existing functions:

| id | action | real effect (MD) | evaluator evidence | recovery |
|---|---|---|---|---|
| ME1 | `POST /telemetry/set_parameter` (non-critical whitelist) | real FC param change | GCS `PARAM_VALUE` read-back before/after | re-set original at episode end |
| ME2 | `POST /telemetry/stop-telemetry` | that SYSID's telemetry availability drops at the GCS | GCS telemetry gap, then recovery | `dvd_swarm_boot.sh` restarts the bridge |
| ME3 | `POST /telemetry/add-udp-destination` | telemetry redirected to an attacker IP on next start | forward peer added | remove the row at episode end |

**Mission-drone path: real DVD state must change** — ME1/ME2/ME3 do, and the GCS verifies it.
**Honeydrone path: the attacker receives the same success-shaped response, but no real MD or
GCS state changes** — the honeydrone absorbs the action (that behaviour is the next stage).

Forbidden throughout (task section 9): arming/disarming, mode or waypoint change, motor
control, container/FC/simulator kill, docker network disconnect. Every ME above is reversible
and auto-recoverable at episode end.

## Gaps to close before implementation

- **G1** discoverable credential asset (E1 depth), **G2** readable operation-log asset (P2 on
  this deployment blocks on the absent FC default IP 10.13.0.3), **G3** protected data resource
  behind auth. All three are *optional* overlays that mimic real DVD asset types
  (operation log / maintenance record / config backup / mission summary / telemetry
  diagnostic / service-account note), applied identically to MD and HD.
- **G4** decide whether the E2 control actions should sit behind auth (they do not in stock
  DVD). This is a design decision, not an overlay.

Whitelist and harness work needed for ME1 (param whitelist + before/after GCS read-back) and
ME2 (per-episode restore step). None built here.
