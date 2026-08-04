# GATE 0 — horizontal-nav contradiction: VERDICT C (achievable, not reliable in budget)

Purpose: judge the contradiction (earlier "GUIDED moved md1 ~83-100m verified" vs STEP 1 "3
primitives all 0m") before redefining L3. Goal was JUDGMENT, not a full fix. All numbers below are
real runs on md1 this session (backplane tcp:10.31.1.2:5763). Env at baseline after (hygiene PASS).

## What was tested (0-3 checklist)

1-4. `make diag-hnav POD=md1` — airborne md1, steady 5 m/s NED velocity target, sampled GPS_RAW_INT,
   GLOBAL_POSITION_INT, LOCAL_POSITION_NED, ATTITUDE, NAV_CONTROLLER_OUTPUT + SIM_GPS* params.
5. arducopter launch args: OUR `dvd_swarm_boot.sh` vs UPSTREAM `stages.py` — both LITE use `-f quad`.
6. `companion_guidance.py` (the "83m" script) re-run unmodified + its goto() method reproduced with a
   working takeoff.

## Evidence

- **GPS is live, not frozen.** fix_type=6, sats=10, SIM_GPS_DISABLE=0. GPS lat/lon constant only
  because the vehicle isn't moving — the freeze hypothesis (0-2) is REFUTED.
- **Physics/frame fine.** `-f quad` is ArduCopter's built-in full multicopter model (same as upstream
  LITE) — it supports horizontal flight. The vehicle hovers stably (holds alt, no drift).
- **Velocity targets (SET_POSITION_TARGET_LOCAL_NED) never engage.** Under a steady 5 m/s command the
  vehicle does NOT tilt (pitch ±0.6°, hover noise), 0 m, wp_dist=0. Control layer ignores it.
- **Position targets (SET_POSITION_TARGET_GLOBAL_INT / DO_REPOSITION) engage INTERMITTENTLY.** Same
  clean cycle (`make reset` -> `make fly` -> goto), same command:
  | run | primitive | alt | result |
  |-----|-----------|-----|--------|
  | 1 | GLOBAL_INT position | 20 m | **37 m**, pitch -30deg (real translation) |
  | 2 | GLOBAL_INT position | 20 m | 0 m, no tilt |
  | 3 | GLOBAL_INT position | 10 m | 0 m, no tilt |
  | 4 | DO_REPOSITION (ack=0) | 20 m | 6 m (slow) |
  | hist | GLOBAL_INT position | 20 m | 83-100 m (earlier sessions) |
  When it engages, the vehicle pitches to -30deg and flies (unambiguous real horizontal flight). When
  it doesn't, it completely ignores the target (no tilt at all). Binary engage + variable speed.
- `companion_guidance.py` unmodified FAILED at climb (alt 4.38) — its OLD naive takeoff (pre-`fly_pod`
  re-arm fix) can't climb; so its historic "83m" ran on a then-working takeoff, not a different goto.

## Verdict

**C — achievable but not reliable within the GATE-0 budget.**
- B (structurally impossible) is REFUTED: real 37 m translation with correct -30deg tilt; GPS/physics
  /frame all healthy.
- Clean A (recoverable/reliable) is NOT reached: engagement is non-deterministic (~0m / 6m / 37m for
  the identical command), and velocity targets never engage.
- Root cause is localized to the **GUIDED post-takeoff target-engagement state** (control layer), NOT
  physics, NOT GPS, NOT the frame, NOT the router (diag runs on the unfiltered direct FC :5763).
  Consistent with the GUIDED "takeoff" sub-mode not reliably transitioning to accept nav targets.

## Decision (per PHASE-2 GATE-0 table: C -> redefine L3, record gap)

- Adopt the L3 redefinition (command/mission-layer state change + vertical axis, which IS reliable).
- REMAINING_GAPS: horizontal literal trajectory is ACHIEVABLE (not a SITL limit) but currently flaky;
  reviving literal-trajectory L3 later needs a deterministic GUIDED-target engagement (pin the
  engage condition: clean takeoff-complete vs takeoff_result=4; try LOITER->GUIDED sub-mode reset or
  DO_REPOSITION-with-confirm). Bounded future work, out of the 2h GATE-0 budget.

## Correction to STEP1_RESULT.md

STEP 1 concluded "SITL-lite has no horizontal nav (structural)". That conclusion is WRONG and is
retracted: it was a false negative from (a) testing velocity targets (which never engage) and (b)
catching the flaky position-target engagement in its 0m state. Horizontal nav is achievable but
non-deterministic. STEP1_RESULT.md and the memory are corrected accordingly.
