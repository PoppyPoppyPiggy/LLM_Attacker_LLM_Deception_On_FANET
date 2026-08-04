# STEP 0.5 EXECUTABILITY — T1 flight (gate result) + why T2/T3 did NOT proceed

Evidence = command output + code (file:line). No fabricated numbers. Ordering was enforced:
T2/T3 were NOT started because GATE T1 did not fully pass (rule: no next step before the gate).

## T1 — SITL flight

Script: scripts/bring_swarm_airborne.py (host orchestrator; per-pod flight routine docker-exec'd
into the companion, talking to the FC on backplane tcp:<fc_ip>:5763 — the SETUP channel, not the
attacker :5760, so BlockMsgIdIn does not gate setup).

Root cause fixed first: the old runner/takeoff.py latched target_system from the FIRST heartbeat
(router/GCS), which ArduPilot answers for ARM but REJECTS for TAKEOFF (result=4). The new routine
filters the VEHICLE autopilot heartbeat (component=AUTOPILOT1, type!=GCS). After that fix, takeoff
succeeds (verified: md1 climbed to ~10m; a GUIDED reposition moved it ~100m east).

### T1 result (audit_out/STEP05/t1_airborne.json)

| pod | ok | mode | armed | rel_alt(m) | mission_items | mission_ack | moving(AUTO) |
|---|---|---|---|---|---|---|---|
| md1 | True | AUTO | True | 15.0 | 4 | 0 | False |
| md2 | True | AUTO | True | 8.2 | 6 | 0 | False |
| md3 | True | AUTO | True | 8.9 | 5 | 0 | False |
| md4 | True | AUTO | True | 10.0 | 7 | 0 | False |
| hd1 | True | AUTO | True | 8.2 | 8 | 0 | False |

### Per-node mission scale (differential; value as an OBSERVABLE, not a label)

| node | waypoints | note |
|---|---|---|
| md1 | 4 | smallest |
| md3 | 5 | |
| md2 | 6 | |
| md4 | 7 | largest MD |
| hd1 | 8 | richest, inside the MD distribution (not "MDs identical + HD big") |

### GATE T1 verdict: NOT FULLY MET

| gate item | status | evidence |
|---|---|---|
| 5 pods AUTO + ARMED | MET | all rows mode=AUTO armed=True |
| waypoint mission loaded (backplane) | MET | mission_items 4/6/5/7/8, mission_ack=0 (accepted) |
| differential mission sizes | MET | table above |
| GLOBAL_POSITION_INT changes (real movement) | FAILED | md1 30s in AUTO: MISSION_CURRENT stuck at 1, dlat=dlon=0 |
| reproducible script 2x | NOT_MEASURED | ran once |

Diagnosis of the movement failure: the vehicle is airborne/armed/AUTO with an accepted mission,
but does NOT translate — MISSION_CURRENT does not advance past the takeoff item and position is
static over 30s. Params do not explain it: WPNAV_SPEED=1000 (10 m/s), FENCE_ENABLE=0,
WP_YAW_BEHAVIOR=2, AUTO_OPTIONS=0. Meanwhile GUIDED reposition DID move md1 ~100m, so the vehicle
can move — AUTO waypoint navigation is what fails to engage in this SITL-lite build. Root cause
UNKNOWN (candidate: DVD-lite ArduCopter build / mission-start handshake). This is a real blocker.

### T1 AUTO diagnosis (checklist) and pivot to T1' (companion-mediated guidance)

Diagnostic (md1, all 6 checklist items): AUTO_OPTIONS=0; mission uploaded ack=0; MISSION_CURRENT
DOES advance (0->2), STATUSTEXT "Mission: 2 WP"; NAV_CONTROLLER_OUTPUT wp_dist=199, nav_bearing=101
(target ACQUIRED) — but position static. So it is NOT a target-acquisition failure; the L1 nav
computes the target, yet the SITL-lite vehicle does NOT translate in AUTO. GUIDED reposition DOES
move it (~100m verified). Conclusion: AUTO waypoint execution is broken in this build; GUIDED works.

Pivot (endorsed fallback 2'): scripts/companion_guidance.py — the COMPANION reads the FC's loaded
mission and drives the vehicle through the waypoints via GUIDED SET_POSITION_TARGET, advancing on
arrival. Properties: (a) the loaded mission GOVERNS flight (waypoint injection -> executor flies the
changed target -> route deviates = L3 lives); (b) if the mode leaves GUIDED (flight-mode injection),
the executor STOPS (verified: it aborted with mode=AUTO). This is a real FC+Companion architecture
("companion-mediated guidance"), DVD-aligned.

T1' demonstration (md1): path_len_m=83.1, start != end, flew toward the loaded mission's waypoints
(mission-driven movement). Waypoints not yet REACHED within the 40s/wp window (they were 150-247m
out); "arrived=false" is a tuning matter, not a mechanism failure — the vehicle moves under mission
governance.

### Revised GATE T1 (per guidance): "the loaded mission governs flight; changing the mission
changes the actual path" — judged the same for AUTO or companion-mediated.

| revised gate item | status | evidence |
|---|---|---|
| vehicle moves (real translation) | MET | companion_guidance md1 path_len 83m, start!=end |
| movement is mission-driven | MET | executor reads loaded mission, flew toward its waypoints |
| mode-leaves-GUIDED stops governance | MET | executor aborted on mode=AUTO |
| changing mission changes path | NOT_MEASURED | not yet demonstrated (needs waypoint-injection run) |
| all 5 pods | NOT_MEASURED | demonstrated on md1 only |
| reproducible 2x | NOT_MEASURED | one run |

Honest architecture note (to be stated in the paper, not hidden as a gap): flight is governed by
companion-mediated guidance, NOT ArduPilot's internal AUTO executor; WPNAV_* params do not govern
the path here.

## T2 — S3 authentication rework

NOT STARTED. Rule: T1 (revised) gate must fully pass first (5 pods + mission-change + 2x still open). (Reference facts from STEP 0 stand: control-token =
OVERLAY_ADDED, stop-telemetry gate = OVERLAY_ADDED; /login exists as the DVD-canonical S3 entry.)

## T3 — S4 instrumented unblock

NOT STARTED. Rule: no S4 opening before T1 gate and before a verified revert script. Not reached.

## T4 — Updated scenario feasibility

Unchanged from STEP 0 (S4/S5 not opened because T3 was gated out). One update: SITL CAN be armed
and airborne (T1), but AUTO mission NAVIGATION does not engage, so flight-path / mission-impact
scenarios (Waypoint effect, RTL, Geofence trigger, Flight Termination observed as route change)
remain NOT_MEASURED until AUTO nav works or movement is driven via GUIDED.

## STATE / hygiene

- Flight reverted: all 5 vehicles force-disarmed, mode LAND, on ground (md1/hd1 verified
  armed=False). Pre-task baseline was STABILIZE/STANDBY disarmed; now disarmed (LAND) — disarmed
  on ground either way.
- containers=16, sidecar=0, routerd=2 on all pods.

## REMAINING_GAPS

1. AUTO waypoint navigation does not engage in SITL-lite (vehicle holds; MISSION_CURRENT frozen).
   GUIDED movement works. Must be resolved before T1 gate passes — options to investigate:
   (a) DVD-lite ArduCopter mission-execution config, (b) proper AUTO takeoff-then-nav handshake,
   (c) drive movement via GUIDED reposition sequence instead of AUTO (deviates from "AUTO 수행").
2. T2 (web-UI-login S3, remove overlay token chain) and T3 (msgid unblock + revert) not done —
   correctly gated out by the failed T1 movement sub-gate.
3. Mission-impact grades L3/L4 (route deviation, mission abort) remain unobservable until #1.

STOPPING per the ordering rule: T1 movement sub-gate not passed -> T2/T3 not attempted.
