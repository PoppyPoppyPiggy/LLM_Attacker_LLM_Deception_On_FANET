# DVD MAVLINK PIPELINE DIAGNOSIS (2026-07-31)

Segment-by-segment trace of the FC → Companion → Shared-Receiver MAVLink path,
done **before** modifying anything (the earlier "socat is the cause" claim was
NOT assumed). Measured with real processes/sockets/byte counts.

## Segment status (initial serial path)
| seg | point | measurement | status |
|---|---|---|---|
| A | ArduPilot output | SITL boots `--serial0=uart:/dev/ttyACM0:57600 -I0`; heartbeat present at SITL's own tcp:5762 (SYSID correct) | **PACKETS PRESENT** |
| B | FC serial bridge | `socat pty,link=/dev/ttyACM0 … unix-listen:/sockets/socket.sock,fork`; FC-side `cat /dev/ttyACM0`=0 bytes (SITL owns the pty — read contention, not proof of no flow) | INCONCLUSIVE at FC |
| C | Companion input | `socat …unix-connect:/sockets/socket.sock` → `/dev/ttyUSB0`. Initially **36 643 bytes/5 s** flowed; **later the pty died** (`/dev/pts/0` gone, `readlink` empty, 0 bytes) | **UNSTABLE / ENDPOINT ABSENT** |
| D | Companion forwarder | `mavlink-routerd v4` on `/dev/ttyUSB0:57600` → **"Could not open /dev/ttyUSB0 (No such file or directory)"**; also v4 **rejects the CLI positional** device (`"Invalid IP address /dev/ttyUSB0"`) | **CONFIG MISMATCH + ENDPOINT ABSENT** |
| E | Shared receiver | pymavlink collector on udp:14560 → **0 SYSIDs** | **SOCKET OPEN, NO PACKETS** |

## Root cause (two, both downstream of A)
1. **FC↔companion serial bridge is unstable.** The companion socat pty
   (`/dev/ttyUSB0` → `/dev/pts/0`) dies and does not auto-recover; `mavlink-routerd`
   then cannot open the device. (So the socat *fork* theory was wrong; the real
   problem is pty lifecycle instability.)
2. **`mavlink-routerd` v4 conf, not CLI.** The v4 binary rejects the upstream
   `telemetry.py` CLI positional (`/dev/ttyUSB0:57600` parsed as a UDP address);
   `/etc/mavlink-router/main.conf` ships with **no endpoints** (only `[General]`),
   so bare `mavlink-routerd` forwards nothing. The upstream HTTP `start-telemetry`
   also blocks on `communicate()`.

## Chosen transport (per §3: serial is broken → use SITL UDP)
`ArduPilot SITL --serial1=udpclient:<companion-backplane-ip>:14550` →
companion `mavlink-routerd -c <conf>` (UDP **Server** 14550 in, UDP **Normal** out
to the shared receiver 14560 and the GCS 14550). serial0 stays as the DVD uart.
MAVLink is forwarded verbatim (no regeneration). This keeps the **Companion as the
UAV network boundary** and is stable. Verified: shared receiver sees SYSID 1-5.
Conf template: `dvd/overlay/swarm/companion/mavlink-router.conf.template`.
