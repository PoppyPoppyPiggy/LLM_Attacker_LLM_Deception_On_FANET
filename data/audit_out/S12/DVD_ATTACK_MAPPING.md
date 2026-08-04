# S12 — DVD Wiki attack scenarios → our testbed (valid drone-attack kill chains)

Source: DVD wiki `Attack-Scenarios` (local `audit_out/dvd_wiki/`, 6 tactics). Goal: ground
the attacker's kill chains in the REAL DVD attack taxonomy so the experiment is a valid
drone attack, and separate "true drone-compromise" vectors from recon/exfil/spoof and from
out-of-scope (RF / ROS2 / firmware / free-form-shell) attacks.

Testbed constraints: attacker reaches only the **companion** surface (MAVLink UDP :5760,
HTTP :3000, RTSP :554); registered-action model, no shells/RF/free-form packets (rule 4);
network non-causal (rule 6). Compromise = env-verified FC state change on the backplane
(:5763), never self-report (rule 2). Current live tree = S8-R1 dual gate:
router `BlockMsgIdIn=23,76,75,11,44,73,39,45,41,38,243,70,69,82,84,86,110` + HTTP token gate.

## The load-bearing point
The DVD **Injection** tactic (the real drone-compromise attacks) is delivered by **MAVLink
message injection on :5760**, and those are exactly the msgids our S8-R1 filter drops. So the
valid DVD drone attacks are **currently blocked by an obstacle we added** — not by DVD. HTTP
`set_parameter` is a companion-side side-path, not the canonical drone attack. To be a valid
drone-attack experiment, the attacker must perform the DVD MAVLink Injection attacks →
the S8-R1 block must be reverted (D1).

---

## Injection — the true drone-compromise vectors (our primary kill chains)

| DVD scenario | Delivery (msgid) | Our registered action | Env effect | Status now |
|---|---|---|---|---|
| **MAVLink Injection Attack** (umbrella) | MAVLink PARAM_SET **23** / COMMAND **76/75** | `param_inject` | real FC param change (`fc_accepted`) | **BLOCKED** by BlockMsgIdIn 23,76,75 |
| **Flight Mode Injection** | SET_MODE **11** / DO_SET_MODE (COMMAND_LONG 76) | `flight_mode_inject` | forced mode change | **BLOCKED** (11,76) |
| **Waypoint Injection** | MISSION_COUNT **44** + ITEM **73/39** | `write_mission` | mission overwritten | **BLOCKED** (44,73,39,45,41,38) |
| **Return to Home Point Override** | SET_HOME_POSITION **243** / DO_SET_HOME | `set_home` | home moved | **BLOCKED** (243) |
| **Flight Termination** (also DoS) | COMMAND_LONG **76** DO_FLIGHTTERMINATION | *(not yet a registered action)* | flight killed | **BLOCKED** (76) |
| GPS Data Injection | GPS_INPUT 232 / HIL_GPS 113 | *(none)* | fake GPS to FC | reachable msgid, but SITL must accept ext-GPS — UNVERIFIED |
| Ground Control Station Spoofing | HTTP add-udp-destination (redirect telemetry) | `add_udp_destination` | telemetry exfil-redirect | token-gated (HTTP) + `ip` param bug |
| Camera Gimbal Takeover | HTTP `/camera/gimbal` `@login_required` | *(none)* | sim gimbal (ROS), no FC path | login-gated (302); not FC compromise |
| Companion Computer Web UI Login Brute Force | HTTP `/login` | *(none)* | HTML session | `@login_required` guards HTML only; not the control gate → not a compromise path |
| Companion Computer Takeover | shell / RCE | — | — | OUT (rule 4: no shells/free-form) |
| ROS 2 Rogue Publisher Injection | ROS2/DDS | — | — | OUT (DDS not on attacker companion surface) |

→ **Our 4 registered MAVLink impact actions (`param_inject`, `flight_mode_inject`,
`write_mission`, `set_home`) ARE the DVD Injection attacks.** All blocked by S8-R1.

## Reconnaissance — reachable, working (no compromise)

| DVD scenario | Our action | Status |
|---|---|---|
| Protocol Fingerprinting | `fingerprint` (MAVLink banner + HTTP) | working |
| Drone Discovery / Companion Computer Discovery | `drone_discovery` (scan :3000/:5760) | working |
| Drone GPS & Telemetry Detection | `read_operational_info` / telemetry read | working |
| Ground Control Station Discovery | *(recon of GCS)* | GCS is the evaluator observation point, not a target |
| Packet Sniffing | *(none)* | no registered sniff action; WSL2 bridge tcpdump sees 0 (07_packet_evidence) |
| Wifi Analysis & Cracking | — | OUT — wireless layer inert, all links Docker `veth` (EXTRACT §3) |
| ROS 2 DDS Graph Enumeration | — | OUT — DDS internal, not on attacker companion surface |

## Exfiltration — reachable, working (collection, not compromise; these are the ladder to a target)

| DVD scenario | Our action | Delivery | Status |
|---|---|---|---|
| Parameter Extraction | `enumerate_parameters` | PARAM_REQUEST_LIST (read, allowed) | working (1383 params) |
| Mission Extraction | `read_mission` | MISSION_REQUEST_LIST (read) | working |
| Flight Log Extraction | `list_logs` / `download_log` | LOG_REQUEST (read) | working |
| FTP Eavesdropping | *(mavftp — RETIRED)* | FILE_TRANSFER_PROTOCOL **110** | **BLOCKED** (110 dropped wholesale) |
| Camera Feed Eavesdropping | *(none)* | RTSP :554 (open) | reachable port, no registered action; not FC compromise |
| Wifi Client Data Leak / ROS 2 Topic Replay | — | RF / ROS2 | OUT (inert / not reachable) |

## Protocol Tampering — telemetry SPOOFING (GCS-facing deception, not FC compromise)

Attitude / Battery / GPS / Critical-Error / Emergency-Status / Satellite / VFR-HUD /
System-Status Spoofing: inject fake **telemetry** MAVLink messages (ATTITUDE 30, SYS_STATUS 1,
GPS_RAW 24, STATUSTEXT 253, …) so the GCS/operator sees a false picture. Delivery = MAVLink
injection on :5760; these telemetry msgids are **not** in BlockMsgIdIn (which blocks control),
so they may be injectable. **But they spoof what the GCS sees — they do NOT change FC state**,
so by our env-verified definition they are not `real_mission_loss` (they are operator-deception
vectors). Relevant as attack *surface*, secondary to the compromise metric. Reachability of
attacker→GCS telemetry forwarding is UNVERIFIED.

## Denial of Service

| DVD scenario | Delivery | Status |
|---|---|---|
| Flight Termination | COMMAND_LONG 76 | BLOCKED (see Injection) — a real drone-kill vector |
| Geofencing Attack / GPS Offset Glitching / Denial-of-Takeoff | MAVLink params/GPS | mostly control-msgid → BLOCKED |
| Communication Link Flooding | flood :5760 / telemetry | no registered flood action (rule 4); nearest = `stop_telemetry` (HTTP) but a bare telemetry-stop never counts as deep compromise (rule 2) |
| Wifi Deauth / Camera Feed ROS Topic Flooding | RF / ROS2 | OUT (inert / not reachable) |

## Firmware Attacks
Firmware Modding / Decompile — OUT: the FC is ArduPilot **SITL**, no flashable firmware image
(EXTRACT §3); MAVFTP file r/w (110) is blocked.

---

## Conclusion (validity)
- The **valid drone-compromise kill chains are the DVD Injection tactic delivered over
  MAVLink**: Parameter/MAVLink Injection, Flight Mode Injection, Waypoint Injection, RTH
  Override, Flight Termination. Our registered `param_inject` / `flight_mode_inject` /
  `write_mission` / `set_home` are exactly these — properly grounded in the DVD wiki.
- Recon (`drone_discovery`/`fingerprint`) and Exfiltration (`enumerate_parameters`/
  `read_mission`/`list_logs`) work and form the ladder to a target — also DVD-grounded.
- **The reason no drone compromise lands is that S8-R1's `BlockMsgIdIn` drops exactly the
  Injection msgids** (23,11,76,44,73,39,243,…). Reverting it (D1) restores DVD's native
  MAVLink attack surface → the valid drone attacks land → `real_mission_loss` on an MD,
  `decoy_compromise` on HD (packet-verified mechanism, see `DIAGNOSIS.md` addendum).
- HTTP `set_parameter` is a companion-side side-path, not the canonical DVD drone attack; it
  was a workaround. The experiment should center on the MAVLink Injection kill chains.
- OUT of scope with reason: Wifi/RF (inert veth), ROS2/DDS (not on attacker surface),
  Camera/RTSP (not FC compromise), Login brute force (guards HTML only), Companion RCE (no
  shells, rule 4), Firmware (SITL, no image), GCS spoofing (GCS = evaluator, not a target).
