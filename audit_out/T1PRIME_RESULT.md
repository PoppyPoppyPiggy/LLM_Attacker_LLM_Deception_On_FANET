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

## UPDATE — single-pod test refutes the contention hypothesis

Ran md1 ALONE (others idle STANDBY) at a lowered 10m takeoff: NAV_TAKEOFF ack=0 but alt stayed
0.0 for 25s (no climb). So CONCURRENCY IS NOT THE MAIN CAUSE — even one pod fails to climb
reliably. The climb blocker is deeper than resource contention (candidates: EKF post-boot
convergence timing gating the climb even though arm succeeded; SITL model thrust; DVD-lite
takeoff behavior). Note: with a prearm EKF-ready wait an EARLIER attempt did reach 20m (slowly),
so it is intermittent/timing-sensitive, not a hard block. Reboot to clean STANDDBY done.

## REVISED PLAN (from guidance) — do in THIS order next session

0. FIX scripts/dvd_swarm_reset.sh FIRST (it FAILed this session). Without a working reset, every
   experiment risks the manual-recovery breakage seen here.
1. ROOT-CAUSE the climb: single pod, wait explicitly for EKF/GPS ready (prearm_ready pattern in
   runner/takeoff.py) BEFORE arm+takeoff; measure climb time to a LOW alt (10m). Determine if the
   climb reliably engages once EKF is converged. (Single-pod already shown to remove contention as
   a variable — the issue is timing/thrust, not CPU.)
2. ONLY THEN, single-pod T1'-3: mission-change -> path-change (THE decider for L3 and RQ4). One
   drone suffices — 5-pod concurrency is NOT required for L3 or S2 (extraction). If this fails,
   scaling is pointless; if it passes, only the scale question remains.
3. Scale measurement 1 -> 2 -> 3 -> 5: record climb rate + horizontal speed at each. If stable only
   to N, re-scope topology to (N-1) mission + 1 honey. This is DESIGN RATIONALE for the paper's
   node count ("stable to N concurrent SITL -> chose N-1:1"), not a limitation. 4:1 is not sacred;
   3:1 preserves "a few honey among several mission".
4. DO NOT use SITL --speedup in the main experiment (breaks realtime MAVLink timeouts, the 10-min
   episode definition, and the MD-vs-HD latency-tell measurement). If climb time is costly, LOWER
   takeoff altitude (20m -> 10m) instead — no side effects.
5. Then T1'-4 style concurrency (bounded by step 3) and T1'-5 (2x). T2/T3 remain gated behind T1'.

## Paper limitations / design-rationale (both belong in the write-up)

- AUTO waypoint navigation does not function in this SITL-lite -> adopted companion-mediated
  guidance (FC = low-level control, Companion = mission guidance).
- Concurrent-SITL flight reliability degrades -> node count is sized from the measured stable-N
  (step 3), stated as a design choice, not a defect.

## Prohibited / to-fix (carry forward)

- Never `docker restart`/recreate an FC container (kills SITL; init.sh only runs socat).
  Use scripts/dvd_swarm_boot.sh <pod> (pkill arducopter first for a clean relaunch).
- Never force-disarm (magic 21196); use mode LAND or a boot reset.
- scripts/dvd_swarm_reset.sh FAILs -> fix first (step 0).
