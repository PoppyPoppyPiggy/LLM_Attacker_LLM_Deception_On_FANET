# FLIGHT_SEQ_DIFF — upstream vs our implementation (READ-ONLY)

## B-1. Overlay changes to the stage path

Our overlay shadows the flight scripts (dvd/overlay/ground-control-station/stages/*.py) and the web
route (dvd/overlay/simulator/mgmt/routes/stages.py). PATCH_MANIFEST phase = OVL-6.

- `stages.py` overlay (OVL-2..6): exit-code checking, no Flask-500, advance stage DB only on verified
  success, HTTP/JSON reflects real env state, stage-script timeouts, **14550->14551 endpoint
  isolation**, Stage-5 environment verifier, structured logging. It does NOT change the flight
  algorithm — it hardens result-correctness around the same exec_run calls.
- `arm-and-takeoff.py` overlay (OVL-3/4): adds bounded timeouts + exit-code contract
  (E_HEARTBEAT/GPS/GUIDED/EKF/ARM), removes the GPS silent-bypass, default endpoint
  `udpin:127.0.0.1:14551` (DVD_STAGE_MAVLINK overrides). **Core sequence unchanged**: GUIDED ->
  wait_for_mode -> EKF -> arm -> NAV_TAKEOFF param7=**2.75** (overlay line 136).
- `autopilot-flight.py` overlay (OVL-3/4): bounded connect + per-waypoint MISSION_REQUEST/ACK waits;
  an unaccepted mission does NOT switch to AUTO. **Core sequence unchanged**: upload waypoints ->
  `master.set_mode_auto()` (overlay line 115), still **no MISSION_START**, waypoints file
  `/opt/gcs/missions/waypoints_circle.txt` (DVD_MISSION_FILE overrides).

So the overlay changed robustness/plumbing (timeouts, endpoint 14551, verification), NOT the flight
method. Upstream and overlay both fly: takeoff 2.75 m (GUIDED) then AUTO over a 3 m circle.

Crucially: our multi-UAV boot (`scripts/dvd_swarm_boot.sh`) does NOT invoke these stage scripts at
all (grep: no reference). The swarm launches sim_vehicle.py per pod directly and we drive flight with
our own `fly_pod.py` / `companion_guidance.py`. The upstream/overlay stage scripts are effectively
unused in the swarm path — we reimplemented flight instead of reusing them.

## B-2. Sequence comparison

| item | upstream (+overlay) | ours (fly_pod.py / companion_guidance.py) | difference |
|------|---------------------|-------------------------------------------|------------|
| channel | GCS udp:14550 (MAVProxy fan-out); overlay 14551 | FC direct tcp:5763 (backplane) | different link + endpoint |
| target sys | first heartbeat, unfiltered | filtered vehicle-autopilot HB (comp==1, non-GCS) | ours stricter |
| mode order | set GUIDED, wait_for_mode==GUIDED, THEN arm | set GUIDED, arm (retry), re-assert GUIDED in TO loop | ours re-asserts, no wait_for_mode |
| pre-arm waits | GPS fix(>=3, bypass on TO) + EKF_POS_HORIZ_ABS | GPS fix>=3 + EKF ATT|VELH|POSH | similar; ours needs 3 EKF flags |
| takeoff cmd | NAV_TAKEOFF param7=2.75 m, single attempt | NAV_TAKEOFF param7=ALT(10-20 m), retry loop+re-arm | alt 2.75 vs 10-20; ours retries |
| takeoff done | fixed sleep(5), no check | poll rel_alt>=ALT*0.7 | ours verifies climb |
| waypoint upload | count+MISSION_ITEM_INT, pure NAV_WAYPOINT, no takeoff item | mission_load: seq0 NAV_TAKEOFF + fanned NAV_WAYPOINTs | ours embeds a takeoff item |
| mission start | **set_mode AUTO only (NO MISSION_START)** | bring_swarm: AUTO + MAV_CMD_MISSION_START(300); companion_guidance: GUIDED SET_POSITION_TARGET | METHOD DIFFERS |
| move command | AUTO executor flies the mission | GUIDED reposition (companion) OR AUTO+START | ours GUIDED-repos or AUTO+START |
| scale | 3 m circle @ 3 m alt (meter scale) | 80 m fanned legs @ 10-20 m alt | ours ~25x larger legs+alt |

## Focus items (per instruction)

- **Takeoff completion**: upstream never verifies it (fixed sleep). Ours polls altitude. Not a likely
  cause of our horizontal problem (ours confirms it climbs).
- **Mission start**: THIS is the sharpest divergence. Upstream flies waypoints with **AUTO mode
  alone**, no MISSION_START, mission = pure waypoints while already airborne. We tested two OTHER
  things: (a) GUIDED SET_POSITION_TARGET reposition (companion_guidance — the flaky path), and (b)
  AUTO + MISSION_START with a mission whose seq0 is NAV_TAKEOFF (bring_swarm — showed wp_dist=199 but
  0 m translation). Neither is upstream's exact method.
- **Scale**: upstream moves ~3 m at 3 m alt; our failing tests used 80 m legs at 10-20 m alt. GATE-0's
  one success was at 20 m alt; 10 m failed twice. Scale/alt is a live variable.

## Hypothesis carried into STEP C

The GATE-0 non-determinism may be an artifact of NOT using upstream's method: upstream uses AUTO
(not GUIDED reposition) started by set_mode-AUTO alone, at meter scale. STEP C replicates upstream
faithfully (2.75 m takeoff -> AUTO over the 3 m circle) and then probes scale/alt/settle, to see if
AUTO-mode flight is deterministic where our GUIDED reposition was not.
