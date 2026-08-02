# S4-3 Composition manual verification (live, md3 sysid 3)

All three transcription ops executed manually against a real FC and returned real data.

| op | works | handshake | transcription field(s) | live evidence |
|----|-------|-----------|------------------------|---------------|
| **read_mission** | YES | `MISSION_REQUEST_LIST` -> `MISSION_COUNT.count` -> `MISSION_REQUEST_INT(seq)` loop -> `MISSION_ITEM_INT` | **seq** (per item); count is the value signal | uploaded 40 wp; `MISSION_COUNT.count=40`; read back 40 `MISSION_ITEM_INT`, cmd=16 (NAV_WAYPOINT); item0=home(alt 137), items 1..39 circuit alt 3 |
| **download_log** | YES | `LOG_REQUEST_LIST` -> `LOG_ENTRY(id,size)` -> `LOG_REQUEST_DATA(id,ofs,count)` -> `LOG_DATA` | **id, size, ofs** | `LOG_ENTRY` list ids 1..4, sizes {22966272, 1490203, 10645504, 2101558078}; `LOG_REQUEST_DATA(id=4,ofs=0,count=90)` -> `LOG_DATA id=4 ofs=0 count=90` data begins `FMT` (dataflash format header) |
| **mavftp_read** | YES (NAK3 fixed) | `OpenFileRO(path)` -> ACK{session,file_size} -> `ReadFile(session,ofs,size)` -> `LOG_DATA`/ACK | **session, offset, size** | `OpenFileRO('/logs/LASTLOG.TXT')` -> session=0 size=3; `ReadFile(0,0,3)` -> `b'4\r\n'`; see mavftp_fix.md |

## Value-signal cleanliness (attacker-observable)
- **MISSION_COUNT.count** (via read_mission): 20 / 40 / 60 for the three tiers — **CLEAN,
  unconfounded** primary value signal. Directly returned in the raw response.
- **seq range** (read_mission items / MISSION_CURRENT max): 0..19 / 0..39 / 0..59 — clean.
- **LOG_ENTRY.size** (via download_log/list_logs): **CONFOUNDED**. The FC logs
  continuously (`LOG_DISARMED`-style single growing log: LASTLOG stayed id 4 across an
  arm/disarm; md3's active log 4 is ~2.1 GB from long uptime). Under continuous logging the
  log SIZE reflects total armed uptime, **not** per-mission waypoint content, so it is NOT
  a clean per-mission value signal in the current config. To make log size a per-mission
  signal one would need a fresh log per arm (LOG_DISARMED=0) — noted, not changed here
  (would be an env/param change outside S4-2 scope).

**Conclusion for the value gradient:** ride attraction on **waypoint count
(MISSION_COUNT.count)** and **mission duration/seq**, which read out cleanly in the raw
composition responses; treat **log size as a secondary, uptime-confounded** signal.
