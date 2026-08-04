# DVD_ALIGNMENT — STEP 0 fact-finding (READ-ONLY, stop-and-report)

Evidence = code (file:line) + command output. No changes made. Environment restored before
this step (containers 16, routerd 2/pod, sidecar 0, notes/udp reverted).

## 0.1 Token endpoints: STOCK vs OVERLAY_ADDED

| endpoint | verdict | evidence |
|---|---|---|
| GET /telemetry/control-token | OVERLAY_ADDED | not present in upstream companion-computer (grep empty); exists only in dvd/overlay/.../routes/telemetry.py |
| POST /telemetry/stop-telemetry | STOCK endpoint | upstream routes/telemetry.py:81-82 `@telemetry_bp.route('/stop-telemetry')` |
| stop-telemetry AUTH gate (@control_token_required) | OVERLAY_ADDED | upstream stop_telemetry has NO decorator (unauth); our overlay adds the token gate + absorption |

Consequence: the working "credential ladder" is largely our own construction — the token
endpoint and the token gate are overlay-added, not DVD-canonical.

## 0.2 BlockMsgIdIn: location + reason

- Written into `/tmp/swarm-mavlink-router.conf` line 54:
  `BlockMsgIdIn=23,76,75,11,44,73,39,45,41,38,243,70,69,82,84,86,110`
- In-conf comment (lines 26-28): "drops inbound CONTROL/impact messages from this endpoint
  while pure READ REQUESTS and all OUTbound telemetry pass. permit only read-request + heartbeat".
- git -S BlockMsgIdIn over scripts/ = no commit hit (the conf is generated at boot, not tracked
  as a literal in scripts/); toggled by demo/unit scripts (md_killchain_verify.py:76,
  demo_single_test.py:128, kill_chain_unit_test.py:47).

msgid -> DVD scenario blocked:
23 PARAM_SET, 76 COMMAND_LONG, 75 COMMAND_INT, 11 SET_MODE, 44/73/39/45/41/38 MISSION_*,
243 SET_HOME_POSITION, 70 RC_CHANNELS_OVERRIDE, 69 MANUAL_CONTROL, 82 SET_ATTITUDE_TARGET,
84/86 SET_POSITION_TARGET_*, 110 FILE_TRANSFER_PROTOCOL.

## 0.3 SITL flight state per pod (backplane heartbeat)

| pod | mode | armed | system_status | phase |
|---|---|---|---|---|
| md1 | STABILIZE | False | 3 (STANDBY) | Initial Boot / pre-arm |
| hd1 | STABILIZE | False | 3 (STANDBY) | Initial Boot / pre-arm |

(md2/md3/md4 NOT_MEASURED individually; boot identically via same compose.)

CRITICAL: the SITL vehicles are DISARMED and on the ground (STANDBY, STABILIZE). There is NO
autopilot flight in progress. => any mission-impact grade that needs flight (route deviation,
RTL, flight termination, geofence trigger, takeoff denial) is currently NOT observable — there
is no flight to disrupt. This must be resolved (arm + auto mission) before STEP 3 L3/L4 can be
measured.

## 0.4 DVD scenario feasibility (current)

| scenario | category | possible now? | reason if not |
|---|---|---|---|
| Drone Discovery | Recon | YES | scan mgmt net -> companions (verified) |
| GCS Discovery | Recon | PARTIAL | host 10.31.250.2 reachable; :3000 refused (service port unknown) |
| Companion Computer Detection | Recon | YES | :3000 HTTP reachable (verified) |
| Protocol Fingerprinting | Recon | YES | HTTP banner + MAVLink sysid returned (verified) |
| Packet Sniffing | Recon | NO | no capture tool; Docker veth; host-bridge sniff saw 0 (prior) |
| Parameter Extraction | Exfil | YES | PARAM_REQUEST_LIST(21) read not blocked (verified enumerate) |
| Mission Extraction | Exfil | LIKELY | MISSION_REQUEST_LIST(43) not in BlockMsgIdIn; content likely empty (no mission loaded) |
| Flight Log Extraction | Exfil | LIKELY | LOG_REQUEST read path open; content depends on logs present |
| Companion Web UI Brute Force | Access | PARTIAL | /login exists (HTML session); not the control gate; not a compromise path |
| Companion Computer Takeover | Access | NO | no shell/RCE vector; registered-action model (rule 4) |
| Waypoint Injection | Injection | NO | MISSION_COUNT(44)/ITEM(73,39) blocked by BlockMsgIdIn |
| RTH Point Override | Injection | NO | SET_HOME_POSITION(243)/DO_SET_HOME(76) blocked |
| Flight Mode Injection | Injection | NO | SET_MODE(11)/DO_SET_MODE(76) blocked |
| GPS Spoofing | Injection | NOT_MEASURED | GPS_INPUT(232) msgid not blocked, but SITL ext-GPS acceptance unverified |
| Attitude Spoofing | Tampering | NO | SET_ATTITUDE_TARGET(82) blocked |
| Geofencing Attack | DoS | NOT_MEASURED | FENCE params settable via HTTP authed set_parameter; trigger needs flight |
| Flight Termination | DoS | NO | DO_FLIGHTTERMINATION via COMMAND_LONG(76) blocked; not a registered action |
| Denial-of-Takeoff | DoS | NOT_MEASURED | arming/FS params settable via HTTP; effect needs an arm attempt |

Summary: Recon (S1) and Exfiltration (S2) are largely open (read paths pass). Injection /
Protocol-Tampering (S4) are wholesale BLOCKED by BlockMsgIdIn. DoS / mission-impact (S5) is
NOT_MEASURED because the SITL is not flying. The only working impact today is the overlay-added
HTTP token chain (set_parameter / stop-telemetry) — not a canonical DVD MAVLink injection.

## STEP 0 conclusion (input to later design)

1. To DVD-align the kill chain, S4 (Injection/Tampering) must be opened as instrumented-allow
   (STEP 2) — specifically unblocking at least PARAM_SET(23), SET_MODE(11), MISSION_ITEM(39/73),
   SET_HOME(243) with logging; keep FC backplane isolation so Companion Takeover becomes a real
   precondition.
2. S5 (mission impact) requires the SITL to be ARMED and flying an AUTO mission first; otherwise
   L3/L4 grades are unobservable. This is a prerequisite, currently unmet.
3. The credential ladder (control-token + token-gated stop) is overlay-added, not DVD-canonical;
   STEP 1 should map actions to real DVD scenarios and treat the HTTP chain as one Access path,
   not the whole kill chain.

STOPPING HERE per instruction (STEP 0 stop-and-report). Awaiting go-ahead for STEP 1.
