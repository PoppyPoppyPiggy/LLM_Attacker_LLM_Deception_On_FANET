# DVD Runtime Overlay — Full Regression Validation (OVL-7)

Consolidated final validation record for the DVD runtime foundation. This phase adds
**no runtime behavior** — it validates the assembled overlay (OVL-2…OVL-6) as one
coherent, reproducible single-UAV episode runtime. Not a research contribution.

## Validated state

- Repository: `~/honeydrone` · branch `feat/dvd-runtime-overlay`
- Validated commit: OVL-6 `7511bfe57d16a29135613a2343b9adb69e16c015`
  (`feat: add DVD episode logging and finalization`)
- Pinned upstream DVD: `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` — pristine, working tree clean
- Manifest `overlay.phase = OVL-6` (last behavior-changing phase); OVL-7 is validation-only,
  so the phase marker is intentionally unchanged.

## OVL-0…6 summary

| Phase | Scope | Commit |
|---|---|---|
| OVL-0 | Design + six-stage lifecycle | 5854806, 4e7e87d |
| OVL-1 | Overlay skeleton (manifest, sha256 pins, drift verifier) | 5498deb |
| OVL-2 | Stage result correctness (env-grounded PASS, HTTP contract) | 07ca9a2 |
| OVL-3 | Timeout / hang hardening (bounded MAVLink waits) | 10ad8c1 |
| OVL-4 | MAVLink endpoint isolation (14550/14551 fan-out; router lifecycle) | f763ac9 |
| OVL-5 | Environment Verifier + Stage 5 (read-only ground truth) | dec6645 |
| OVL-6 | Structured event logging + Stage 6 finalization/recovery | 7511bfe |

## Components

Overlay (upstream-shadowing, read-only mounts, sha256-pinned — all 7 match the pin):
`DVD-P0-001` simulator `stages.py` · `DVD-P0-002` `flight_controls.html` ·
`DVD-P0-003/004/005` GCS stage scripts · `DVD-P0-006` GCS `init` · `DVD-P0-007` companion
`telemetry.py`. Research-owned (new code, no upstream hash): `DVD-R-001`
`dvd/verifier/environment_verifier.py` · `DVD-R-002` `dvd/runtime/{event_logger,episode}.py`.

## Final endpoint architecture

| Purpose | Transport | Bind/Dest | Mutating? |
|---|---|---|---|
| GCS operational | UDP | MAVProxy binds `0.0.0.0:14550` | yes |
| Stage-Control | UDP | `udpin:127.0.0.1:14551` (MAVProxy `--out` fan-out) | yes (bidir) |
| Verifier | TCP | `tcp:127.0.0.1:5760` (in companion) | no (receive-only policy) |
| Flask telemetry | UDP | `127.0.0.1:14540` | read |
| mavros | UDP | `127.0.0.1:14560` (on-demand) | yes |

Verified live: MAVProxy is the sole `14550` consumer; `14551` is loopback stage-control (no
double-bind); exactly one **live** `mavlink-routerd`; `<defunct>` router zombies excluded from
alive counts.

## Six-stage lifecycle

S1 boot+telemetry → S2 arm/takeoff → S3 mission → S4 RTL/land → S5 read-only post-flight
verification → S6 finalization/recovery. `POST /stage6` blocked (`STAGE5_NOT_COMPLETE`/409) until
S5 PASS. Environment state is authoritative; events record outcomes, never decide them.

## Test-suite results

`test_dvd_stage_result_correctness` + `test_dvd_stage_timeouts` +
`test_dvd_mavlink_endpoint_isolation` + `test_dvd_environment_verifier` +
`test_dvd_episode_finalization` = **67/67 PASS**. Repo validator PASS · drift verifier PASS ·
`git diff --check` PASS.

## Full successful episode (live)

`reset → S1 PASS → S2 PASS → S3 PASS → S4 PASS → S5 PASS → S6 PASS` (all HTTP 200, backend result
+ environment state, not UI). 29 events across all six stages.

## Failure-path results

- **OVL-3 timeout**: dead endpoint + `DVD_WAIT_HEARTBEAT_TIMEOUT=3` → exit 20
  `WAIT_HEARTBEAT_TIMEOUT`, bounded (~3 s), no hang.
- **OVL-5 verifier**: transport unavailable → `TIMEOUT/NO_VEHICLE_HEARTBEAT`/504, no lifecycle
  advance (Stage 5/6 stayed Disabled).
- **OVL-6 finalization**: blocked metadata write → `FAIL/ARTIFACT_FLUSH_FAILED`/422, Stage-5
  snapshot verdict intact (`PASS`/verified), no false `recovery_success`, runtime restored.

## Artifact validation

Episode dir holds valid `events.jsonl`, `episode_metadata.json`, `stage5_snapshot.json`,
`final_environment_snapshot.json`, `episode_summary.json`. Every event carries the 13-field
envelope; `trace_id == episode_id`; run/episode ids consistent; ordering `EPISODE_START` first,
`ENVIRONMENT_SNAPSHOT < EPISODE_FINALIZE < RECOVERY_START < RECOVERY_RESULT < EPISODE_FINALIZED`.
Provenance: `overlay_phase=OVL-6`, pinned upstream commit, seed null, repo commit null (honest).

## Environment-verifier validation

Selected a real vehicle frame (sysid=1, component=1, type=2 — not the GCS/sysid-0), disarmed,
`rel_alt=0.001 m` (≤0.5 tolerance), GPS fix 6, EKF `pos_horiz_abs=true`, container health captured.
`mission_count` stays `null` (not passively observable; verifier never sends). Read-only.

## Outcome-preservation validation

`episode_summary.stage5_result == "PASS"`, `environment_verified=true`, `recovery_success=true`. No
`defender_win`/`attacker_win`/`PDivR`/`TokAR`/`TgtAR`/`MissionPDR`. A Stage-6 PASS means
finalization/recovery succeeded, not that any defense/mission outcome occurred.

## Recovery + next-episode readiness

After S6: lifecycle reset (S1 Enabled, S2–6 Disabled); episode state cleared; run state persists;
telemetry/router stopped (live count 0); containers healthy. Next `reset → S1 PASS` with a **fresh
`episode_id` under the same `run_id`**.

## Router-zombie regression (mandatory)

After reset, a killed router lingers as `<defunct>`: naive `pgrep -xc` = 1, **live count
(excluding state Z) = 0**, zombies = 1. Both the OVL-6 recovery counter and OVL-4's duplicate-guard
exclude zombies, so the next Stage 1 starts a fresh live router and telemetry is available.

## Container / restart state

`flight-controller-lite`, `companion-computer-lite`, `ground-control-station-lite`,
`simulator-lite` — all `running`, `RestartCount=0`, no restart loop. One deliberate documented
full-stack down/up was used for cold-start testing.

## Security check

No Debugger PIN / session cookie / Authorization header / password / credential in committed
candidates or generated episode artifacts. The event `data` scrubber redacts sensitive-looking keys;
no HTTP bodies/headers are logged. Runtime artifacts remain gitignored.

## Upstream integrity

`d757a31aa7da091c1ee1d649efcd0b3d6ba28580` — unchanged, clean throughout.

## Known limitations

- **SITL is DVD-supervised** and crash-loops after kill until the next Stage 1 re-initialises it —
  the canonical post-reset state; recovery records SITL presence as diagnostic, not a failure.
- `mavlink-routerd` + TCP 5760 are **on-demand** (up only after Stage 1 starts telemetry); the
  verifier tolerates their absence.
- Bind-mounted overlay `.py` edits require a container restart to reload the Flask process; recreating
  one container mid-flight breaks the FC↔companion `socat` bridge — use a full-stack down/up.
- **WSL2 lacks `mac80211_hwsim`** → real Mininet-WiFi wireless FANET is blocked in this environment;
  Docker bridge is NOT a FANET. Application/Multi-UAV work may proceed before the FANET layer.

## Final PASS/FAIL matrix (OVL7-01…38)

All **PASS**: repo/upstream/drift/validator/diff (01–06); suites + manifest + compose (07–09);
topology 14550/14551/5760 + no collision + router lifecycle + zombie-excluded (10–15); Stage 1–6
PASS (16–21); verifier env truth + outcome preservation (22–23); events/metadata/snapshots/summary
valid (24–28); recovery + lifecycle reset + next-Stage-1 + fresh episode identity (29–32); timeout +
verifier + finalization failure regressions (33–35); no restart loops + no secret leakage (36–37);
this regression document (38).

## DVD foundation freeze decision

**DVD Runtime Foundation = FROZEN.** No further general DVD feature work. Only blocking defects
surfaced by later Multi-UAV integration justify a narrowly scoped, documented change.

## Post-OVL transition

Next: **A3 — Multi-UAV DVD Lite** (MD1/MD2/MD3/MD4/HD1 as ordinary equivalent pods first, no
deception) → pod isolation → multi-node network integration → quasi-static multi-hop FANET →
identity blinding → attacker O1/O2 → HD1 Honeydrone → context-aware Honeytoken → Decoy GCS/Mission →
S0–S4 baselines → visualization/replay → pilot → main seeded experiment.
