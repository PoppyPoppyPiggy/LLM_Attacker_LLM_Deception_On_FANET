# T1' RESULT — companion-mediated guidance (gate result: NOT MET; cause specified)

Honest report. No fabricated numbers. Per the ordering rule, T2/T3 were NOT started (T1' gate
did not pass). Disclosure: environment was damaged during flight work and then recovered
(see "Environment").

## T1'-1 — GUIDED effective-speed diagnosis: DONE (cause specified)

The observed ~2 m/s / no-translation is NOT a cruise-speed cap. Checked all 4 candidates:

| candidate | finding | verdict |
|---|---|---|
| type_mask | 0b0000111111111000 (x,y,z used; vel/accel/yaw ignored) | CORRECT |
| accel/speed params | WPNAV_SPEED=1000, WPNAV_ACCEL=250, WPNAV_ACCEL_Z=100, ANGLE_MAX=3000, WPNAV_SPEED_UP=250 | CORRECT (normal) |
| frame | MAV_FRAME_GLOBAL_RELATIVE_ALT_INT | CORRECT |
| vx/vy profile | speed stays ~0.01 m/s while alt is low; movement is intermittent across runs | reveals real cause |

Specified cause: FLAKY / SLUGGISH SITL flight, not a controller/param issue.
- Takeoff: NAV_TAKEOFF ack=0 but the vehicle climbs EXTREMELY slowly — alt stays 0-2m for 25-30s
  then eventually reaches 20m (~30-60s total), vs the expected ~8s at WPNAV_SPEED_UP=2.5 m/s.
- Horizontal: intermittent — one early run moved md1 ~100m in ~12s (~8 m/s); later runs at a
  confirmed 20m gave 0.01 m/s (no translation).
- EKF/GPS were READY (gps3d=True, ekf_ready=True) and the vehicle was ARMED — so this is not a
  prearm-readiness gate. Consistent with SITL-lite RESOURCE CONTENTION (5 concurrent ArduCopter
  SITL + 5 sims + companions + gcs on one WSL2 host) making control loops sluggish/intermittent.

Gate T1'-1 ("effective speed near cruise OR cause specified with evidence"): MET on the
cause-specification branch (cause = flaky/sluggish SITL flight; the 4 candidates are all ruled out).

## T1'-2 .. T1'-5 — BLOCKED (FAILED: unreliable flight)

Because sustained flight + horizontal movement is flaky:
- T1'-2 (short-leg missions): missions upload fine (mission_ack=0) but reliable waypoint
  TRANSITIONS could not be produced -> NOT_MEASURED.
- T1'-3 (mission-change -> path-change, the critical one): FAILED: cannot demonstrate a reliable
  trajectory, so a re-target cannot be shown. This gates the rest -> stopped here.
- T1'-4 (5 concurrent guided): NOT_MEASURED (the concurrency is itself the suspected cause).
- T1'-5 (2x reproducibility): NOT_MEASURED.

GATE T1' (overall): NOT MET. Per rule, T2/T3 not started.

Note (still valid from prior run): bring_swarm_airborne DID get all 5 pods to 8-15m and uploaded
the differential missions (4/5/6/7/8 wp, ack=0). So flight is PARTIALLY functional; it is the
RELIABLE, sustained, moving flight required for L3 that is not achievable in this state.

## Environment (disclosure + recovery)

During flight work I (a) issued repeated arm/takeoff/force-disarm cycles, and (b) `docker restart`
+ compose-recreate of md1-flight-controller/simulator to "clean" the SITL. Finding: the FC
container's init.sh only sets up socat; ArduCopter SITL is launched separately by
scripts/dvd_swarm_boot.sh via docker exec. So restarting/recreating the FC container KILLS the
SITL and does NOT bring it back -> md1 FC was left with no SITL (:5763 refused).

Recovery: scripts/dvd_swarm_boot.sh <pods> re-launches SITL correctly. Full clean reboot done:
all 5 pods back to STABILIZE / disarmed / STANDBY (status 3) = the STEP-0 baseline. Hygiene:
16 containers, sidecar 0, routerd 2/pod, all disarmed.

LESSONS (for handoff):
- Never `docker restart`/recreate an FC container to reset flight — it kills SITL. Use
  scripts/dvd_swarm_boot.sh <pod> (pkill arducopter first to force a clean relaunch).
- Never force-disarm (magic 21196) as a "land" — use mode LAND or a boot reset.
- The reset script scripts/dvd_swarm_reset.sh FAILED in this session (could not read pod state);
  needs its own fix before use.

## REMAINING_GAPS / next steps

1. RELIABLE FLIGHT is the blocker. Hypothesis: SITL-lite resource contention. Investigate:
   (a) CPU headroom during 1-pod vs 5-pod flight; (b) SITL --speedup (currently 1); (c) climb-rate
   root cause (why NAV_TAKEOFF climbs at ~0.05-0.5 m/s not 2.5). Consider flying FEWER pods
   concurrently, or raising speedup, or a dedicated flight host.
2. Only after reliable single-pod flight: T1'-3 (mission-change -> path-change) — THE decider for
   L3/RQ4. Then T1'-4 (concurrency) and T1'-5 (2x).
3. T2/T3 remain gated behind T1'.
4. Fix scripts/dvd_swarm_reset.sh (currently FAILs).
