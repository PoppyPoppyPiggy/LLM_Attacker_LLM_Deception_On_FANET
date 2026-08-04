# GATE 0 RE-JUDGE — VERDICT A (horizontal nav is deterministic via upstream AUTO method)

Prior GATE 0 = C (horizontal nav flaky). Re-judged after reading the upstream flight sequence
(UPSTREAM_FLIGHT_SEQUENCE.md) and replaying its METHOD (verify_upstream_flight.py). All numbers are
real runs on md1 over backplane :5763; env at baseline after (hygiene PASS).

## What changed vs GATE 0

GATE 0 drove horizontal flight with GUIDED reposition (SET_POSITION_TARGET) — the flaky path.
Upstream never does that: it flies waypoints in **AUTO mode** started by `set_mode AUTO` alone (no
MISSION_START), mission = pure NAV_WAYPOINTs while already airborne. STEP C replays exactly that.

## STEP C measurements (each row = one clean cycle: make reset -> upstream sequence)

Columns: moved = path_len >= 2 m; path_len over a 30 s AUTO window; wp_trans = distinct
MISSION_CURRENT seqs; auto = reached AUTO; tk_reached = rel_alt at end of takeoff settle.

| condition (takeoff/circle_alt/radius) | n | moved | path_len_m | wp_trans | auto |
|---------------------------------------|---|-------|------------|----------|------|
| faithful  2.75 / 3 / 3                 | 5 | 5/5   | 3.7 3.5 3.8 3.5 3.6 | 2 each | 5/5 |
| scale     10 / 10 / 10                 | 5 | 5/5   | 8.4 8.8 8.6 8.3 8.5 | 1 each | 5/5 |
| scale     20 / 20 / 20                 | 5 | 5/5   | 12.4 12.3 12.3 12.4 11.9 | 1 each | 5/5 |
| settle0   2.75 / 3 / 3  (0 s settle)   | 3 | 3/3   | 3.6 3.6 3.5 | 2 each | 3/3 |

**18/18 runs moved.** path_len variance within each condition is tiny (e.g. faithful 3.5-3.8 m).
net_disp ~= path_len on the scale runs (straight-line progress toward wp0, no drift-back). Compare
GATE 0 GUIDED reposition on the identical vehicle: 0 m / 6 m / 37 m (non-deterministic). AUTO is
deterministic; GUIDED reposition was the artifact.

## Honest caveats (recorded, not hidden)

- Speed is modest (~0.3-0.4 m/s): at radius 20 m the vehicle covered ~12 m of the 20 m leg in the
  30 s window (wp_trans=1, i.e. still en route to wp0). Movement is real, monotonic, reproducible;
  absolute speed is a tuning matter (WPNAV_SPEED / mission spacing), NOT a determinism matter.
  Recorded in REMAINING_GAPS as a tuning item.
- Channel deviation: STEP C used the clean per-drone backplane :5763, not upstream's shared GCS
  MAVProxy :14550 (which merges all 5 drones and makes single-pod commanding ambiguous). The
  ALGORITHM (AUTO, no MISSION_START, pure waypoints) is what was tested and what proved
  deterministic. Determinism came from the method, not the link.
- `EXTENDED_SYS_STATE.landed_state` never reported IN_AIR (inair_after_s=null everywhere) — the lite
  build does not drive landed_state; use altitude/mode, not landed_state, for airborne detection.
- Velocity targets (SET_POSITION_TARGET_LOCAL_NED) still never engage; worked around by using AUTO
  missions. Root cause unpinned (REMAINING_GAPS).

## Re-judge

| verdict | condition | result |
|---------|-----------|--------|
| **A** | upstream/AUTO method reproduces horizontal movement 5/5 or 4/5 | **MET — 18/18 (5/5 in each condition)** |

**VERDICT A.** Horizontal navigation is achievable AND deterministic when driven the upstream way
(AUTO mission), across 3 m / 10 m / 20 m scales. GATE 0's verdict C is superseded. The earlier
"structurally impossible" (STEP 1) and "flaky" (GATE 0) conclusions both stemmed from using GUIDED
reposition instead of AUTO.

## Consequences

1. **L3 redefinition is withdrawn**; literal-trajectory L3 is restored (L3_DEFINITION.md updated).
   Mission-governed flight now has a deterministic executor (AUTO), so RQ4 mission-change ->
   path-change can be measured as a real trajectory.
2. **PROPOSED follow-up (NOT executed this session, per instruction):** replace the flight backends
   `fly_pod.py` (takeoff) and `companion_guidance.py` (GUIDED reposition) with the upstream sequence
   — GUIDED takeoff + AUTO mission execution — as the `make fly` / `make guide` backends. Keep the
   upstream `arm-and-takeoff.py` / `autopilot-flight.py` structure. Gate-1 (mission-change ->
   path-change, 5 pods 2x) then rests on the deterministic AUTO executor.
3. REMAINING_GAPS updated: velocity-target non-engagement (worked around via AUTO), AUTO speed
   tuning, GCS-14550-vs-backplane channel choice for the swarm.
