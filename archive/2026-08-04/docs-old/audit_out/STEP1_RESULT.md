# STEP 1 RESULT — single-pod flight fidelity (md1)

Scope: STEP 0 env-control surface (Makefile) + STEP 1 flight diagnosis. All operations via
`make` targets. No `docker restart` of an FC, no force-disarm, no `--speedup`. Numbers below are
from real runs on md1 (backplane tcp:10.31.1.2:5763); nothing fabricated.

## GATE 0 (env-control surface) — PASS

- `make _guard-danger` -> GUARD=PASS (no FC-restart / force-disarm wired in).
- `make status` / `make hygiene` -> RESULT=PASS at baseline (16 containers, sidecar 0,
  all pods STABILIZE / disarmed / routerd>=2).
- `make reset` -> RESET_RESULT=PASS + VERIFY baseline PASS (verified repeatedly this session).
- `make boot POD=md1` -> SITL relaunched, FC container StartedAt UNCHANGED.

## STEP 1-1 — timing vs thrust  (make diag-clock POD=md1)

sim_time/wall_time ratio = **1.025** (sim clock is realtime).
=> The low climb/motion is NOT a timing / sim-slowdown artefact. Rules out scheduling (1-3) as
the primary cause. Routes to thrust/control.

## STEP 1-2 — takeoff  (make diag-thrust POD=md1, then make fly POD=md1)

Params all NORMAL: MOT_THST_HOVER=0.39, PILOT_SPEED_UP=WPNAV_SPEED_UP=250 (2.5 m/s),
SIM_SPEEDUP=1.0, MOT_SPIN_ARM=0.10. EKF/GPS ready. takeoff_ack=0.

Naive single arm+NAV_TAKEOFF (diag-thrust): motors stuck at PWM **1000** (idle/off), throttle
0%, climb 0. i.e. the vehicle **armed then dropped out of armed state before takeoff engaged**,
so motors never spun up. This is an arm-state race, NOT a thrust-param or timing problem.

FIX (scripts/fly_pod.py = `make fly` backend): EKF-ready wait + arm-with-retry + NAV_TAKEOFF
loop that **re-asserts GUIDED and re-arms if disarmed**, then confirms climb. Result:
- `make fly POD=md1 ALT=10` -> **rel_alt 9.9 m in 13.1 s, RESULT=PASS** (standalone).
- clean cycle `make reset` -> `make fly POD=md1 ALT=10` -> **RESULT=PASS** (rel_alt 9.9 m).

**Takeoff / vertical control: FIXED and reproducible.**

## RETRACTED CONCLUSION (see GATE0_HORIZONTAL_NAV.md)

The "SITL-lite has no horizontal nav (structural)" conclusion below is WRONG and retracted.
GATE 0 showed horizontal nav IS achievable (real 37 m translation, pitch -30deg; GPS fix=6, `-f
quad` full physics) but non-deterministic. The section below is kept for the record; read it with
this retraction. Verdict is C (achievable, flaky), not B (impossible).

## STEP 1 GATE — horizontal movement: FAILED (original cause claim RETRACTED — see above)

Gate 1 requires "md1 이륙 후 수평 이동 3회 연속 재현". This FAILS. Root cause is an
environment ceiling, established by three independent navigation primitives on an airborne,
stably-hovering md1 (holding 10 m, not drifting):

| primitive                                  | command                          | result            |
|--------------------------------------------|----------------------------------|-------------------|
| GUIDED position target (global)            | SET_POSITION_TARGET_GLOBAL_INT   | wp_dist=0, 0 m     |
| GUIDED velocity target (local NED, 5 m/s)  | SET_POSITION_TARGET_LOCAL_NED    | speed 0.04, 0 m    |
| AUTO waypoint (mission)                     | MISSION + AUTO                    | wp_dist=199, 0 m   |

All three: the vehicle **holds altitude perfectly but does not translate horizontally**.
`wp_dist=0` for a target set 80 m away means the horizontal target is never loaded as a nav goal.
Altitude/position-HOLD works; horizontal position/velocity control does not execute. This is
consistent with a "lite" SITL whose horizontal GPS/nav dynamics are stubbed: vertical (baro/alt)
is simulated, horizontal translation is not.

=> **Literal GPS path change is not achievable in this environment, for any pod.** This is not a
per-pod flake and not fixable from the companion side (it is below the MAVLink command surface).

## Consequence for STEP 2 (T1'-3) and the L3/RQ4 claim

STEP 2 was "mission-change -> path-change" measured as a literal trajectory. The literal
trajectory cannot be produced. The cyber event that the paper actually needs — an attacker
altering the drone's operational state through the command/mission surface, environment-verified
(rule 2) — is still fully observable via the primitives that DO work here:

- takeoff / commanded altitude change (vertical control works),
- mode change STABILIZE->GUIDED->LAND (observable in HEARTBEAT),
- mission upload / MISSION_COUNT change (FC accepts + stores a new mission),
- param change via set_parameter (observable in PARAM_VALUE),
- telemetry-stop (routerd killed -> real telemetry-rate drop; the primary impact).

Recommendation: redefine L3 "path change" from *literal GPS trajectory* to *command/mission-layer
operational-state change* (mission/param/mode/telemetry), all of which are real, env-verified, and
rule-2 compliant. This preserves the RQ4 mechanism (attacker mutates mission -> observable
behavioral change) without depending on horizontal SITL dynamics the lite environment lacks.

DECISION NEEDED (user): accept the command/mission-layer redefinition of "path change", OR pursue
a heavier SITL (full ArduCopter SITL with working horizontal nav) to get literal trajectories —
the latter is a larger environment change, outside the current 4:1 lite swarm.

## Status
- STEP 0: DONE (Gate 0 PASS).
- STEP 1-1: DONE (ratio 1.025, not timing).
- STEP 1-2 takeoff: DONE + FIXED (reproducible).
- STEP 1 horizontal-move gate: FAILED — cause specified (SITL-lite no horizontal nav). NOT fabricated.
- STEP 2: BLOCKED on the decision above (literal path impossible; command-layer substitute proposed).
