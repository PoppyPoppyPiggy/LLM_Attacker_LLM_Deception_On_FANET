# UPSTREAM_FLIGHT_SEQUENCE — DVD flight states (pin d757a31, READ-ONLY)

How upstream DVD actually flies. The mgmt console (:8000) POSTs to stage routes; the routes exec
Python scripts INSIDE the ground-control-station container. The real flight logic is in those GCS
scripts, not in the web route. All line refs are to the pinned upstream tree.

## Trigger layer (web route -> GCS script)

`simulator/mgmt/routes/stages.py`:
- `/stage1` Initial Boot: exec's sim_vehicle.py in the FC container (stages.py:66-69, LITE `-f quad`).
- `/stage2` Arm & Takeoff -> `get_container("ground-control-station").exec_run(
  "python3 /opt/gcs/stages/arm-and-takeoff.py")` (stages.py:105-111).
- `/stage3` Autopilot Flight -> `python3 /opt/gcs/stages/autopilot-flight.py` (stages.py:129-135).
- `/stage4` Return to Land -> `python3 /opt/gcs/stages/return-to-land.py` (stages.py:153-159).
- `/stage5` Post-Flight -> `python3 /opt/gcs/stages/post-flight-analysis.py` (stages.py:182-188).

So Stages 2-5 run in the GCS container, over the GCS MAVLink channel — NOT the FC :5763 backplane.

## Channel

GCS container runs MAVProxy bound to 14550 (`ground-control-station/init`: `spawn mavproxy.py
--master=udp:0.0.0.0:14550`). Companion mavlink-router forwards FC telemetry to the GCS at :14550.
Every stage script connects `udp:0.0.0.0:14550` and uses `master.wait_heartbeat()` -> the FIRST
heartbeat's `target_system/target_component` (no vehicle-autopilot filtering). Verified running in
our swarm: `swarm-gcs` has `mavproxy.py --master=udp:0.0.0.0:14550`.

## Stage 2 — Arm & Takeoff  (arm-and-takeoff.py)

Pseudocode with line refs:
```
master = mavlink_connection("udp:0.0.0.0:14550")          # :40-41
master.wait_heartbeat()                                    # :44  (first HB = target sys/comp)
master.waypoint_clear_all_send()                           # :47  clear waypoints
wait_for_gps_fix(fix_type>=3, timeout=60)                  # :51  BUT returns True on timeout (:26)
set_mode(GUIDED); wait_for_mode(custom_mode==GUIDED)       # :56-57  confirm GUIDED BEFORE arm
wait_for_ekf_status(flags & EKF_POS_HORIZ_ABS)             # :61  blocks until EKF horiz-abs OK
master.arducopter_arm()                                    # :64
loop<=10s: break when HEARTBEAT shows SAFETY_ARMED         # :68-78
if armed:
    command_long(NAV_TAKEOFF, p1..p6=0, param7=2.75)       # :82-85  TAKEOFF ALT = 2.75 m
    time.sleep(5); print("Takeoff complete")               # :88-89  fixed wait, NO alt check
```
Notable: target = first heartbeat (not filtered); GUIDED confirmed before arm; EKF_POS_HORIZ_ABS
gate; **takeoff altitude 2.75 m**; completion = fixed 5 s sleep, no altitude/landed_state check;
no takeoff retry (single attempt after arm).

## Stage 3 — Autopilot Flight  (autopilot-flight.py)  [MOST IMPORTANT]

```
waypoints = read_waypoints("/opt/gcs//missions/waypoints_circle.txt")   # :42  lat,lon,alt/line
master = connect_to_drone("udp:0.0.0.0:14550", retries=5)               # :44
master.waypoint_clear_all_send()                                        # :46
master.mav.mission_count_send(sys, comp, len(waypoints))                # :47
for i,(lat,lon,alt):                                                    # :50-61
    wait MISSION_REQUEST(seq==i)
    mission_item_int_send(i, GLOBAL_RELATIVE_ALT_INT, NAV_WAYPOINT,
                          0,0,0,0,0,0, lat*1e7, lon*1e7, alt)
wait MISSION_ACK == MAV_MISSION_ACCEPTED                                # :64-66
master.set_mode_auto()                                                  # :72  <-- start = AUTO only
print("AUTO mode set, mission started")                                 # :73
```
Notable: the mission is **pure NAV_WAYPOINTs — NO takeoff item, NO home item**; flown while ALREADY
airborne from Stage 2. Start = **`set_mode_auto()` ONLY; there is NO `MAV_CMD_MISSION_START` (300)**,
no throttle manipulation. No per-waypoint arrival check (fire-and-forget; MAVProxy/telemetry shows
progress). No handling for a "wp_dist set but no translation" case — it assumes AUTO just flies.

## The mission itself — waypoints_circle.txt

20 waypoints, all near 37.241861, -115.796917, **alt = 3 m**. Lat/lon deltas are ~3e-5 deg ~=
**a ~3 m radius circle**. So "Autopilot Flight" is a 3 m circle at 3 m altitude — meter-scale motion,
matching the 2.75 m takeoff. Upstream never exercises tens-of-metres horizontal legs.

## Stage 4 — Return to Land  (return-to-land.py)

```
master = connect("udp:0.0.0.0:14550"); wait_heartbeat()
param_set(RTL_ALT = 275)   # cm -> 2.75 m   (:set_rtl_altitude, arg 275)
set_mode(RTL)              # COPTER_MODE_RTL
```
RTL altitude 2.75 m, then RTL mode.

## Stage 5 — Post-Flight

`post-flight-analysis.py` (log/telemetry processing; not a flight driver).

## Parameters

Loaded via `--add-param-file drone.parm` at SITL launch (stages.py:66-69). No WPNAV_*/GUID_*/
AUTO_OPTIONS tuning is done by the stage scripts themselves; they rely on drone.parm defaults +
ArduCopter defaults. (drone.parm content = FC image asset; not set by the flight scripts.)

## Bottom line

Upstream's "working flight" is: GUIDED arm + NAV_TAKEOFF to 2.75 m (fixed 5 s), then **AUTO** over a
3 m circle at 3 m alt, started by `set_mode AUTO` alone. It is meter-scale and uses AUTO, not GUIDED
repositioning. Completion is never verified (fixed sleeps). This is the sequence STEP C replicates.
