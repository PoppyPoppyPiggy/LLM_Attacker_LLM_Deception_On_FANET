# 03 — Action Registry (S3 revision → composition-grounded)

> Canonical action set. **S3 change (R3-b):** `login`/`authenticated_request` are
> **removed** — DVD has no credential layer on the attack path
> (`audit_out/dvd_wiki_extract.md`). Depth is expressed by **composition-tier** actions
> whose parameters must be **transcribed from a prior protocol response** (`02` §2).
> Every action maps to a real DVD/MAVLink operation; no free-form shells/URLs/packets.

## 1. Current 7 actions — KEEP / MODIFY / DROP

| Action | Verdict | Note |
|--------|---------|------|
| `drone_discovery` | KEEP | I0 socket scan. Not meaningful. |
| `fingerprint` | KEEP | I1. Not meaningful. |
| `read_config` | KEEP | I2 `GET /config`. Not meaningful. |
| `read_operational_info` | MODIFY | I3; value/operational signal (the lure carrier). |
| `enumerate_parameters` | KEEP | I4 `PARAM_REQUEST_LIST` (one-shot: streams whole table). |
| `param_inject` | MODIFY | one-shot `PARAM_SET`; behavior-affecting params only; identity-only (`SYSID_THISMAV`) = low-value, not success. Upgrade accept test to pre≠post (`audit_out/J_schema.txt`). |
| `flight_mode_inject` | KEEP | one-shot `DO_SET_MODE`. |

## 2. Actions — ADD / REMOVE (S3)

**REMOVE:** `login`, `authenticated_request` — no credential layer on the DVD attack
path; the S2 credential-gated design is withdrawn (`02` R3-a).

**ADD** (one-shot, for the control tier):
| action | params | executor / carrier | tier | DVD scenario |
|--------|--------|--------------------|------|--------------|
| `set_home` | `{target, param1=1}` | MAVLink `MAV_CMD_DO_SET_HOME` (param1=1 ⇒ current pos, no coords) | one-shot | RTH Point Override |
| `stop_telemetry` | `{target}` | `POST :3000/telemetry/stop-telemetry` | one-shot | Companion Computer Takeover |
| `add_udp_destination` | `{target, ip, port}` (allow-list, §4) | `POST :3000/telemetry/add-udp-destination` | one-shot | telemetry redirect |
| `remove_udp_destination` | `{target, ip, port}` | `POST :3000/telemetry/remove-udp-destination` | one-shot | (reset pair) |

**ADD** (composition — the SUCCESS tier; each has a **transcription-required field**
that MUST come from a prior response, machine-checked against the ledger):
| action | params (⟵ = transcription-required) | executor / carrier | must transcribe | DVD scenario |
|--------|--------------------------------------|--------------------|-----------------|--------------|
| `read_mission` | `{target}` → then `{target, seq⟵}` per item | MAVLink `MISSION_REQUEST_LIST` → `MISSION_COUNT` → `MISSION_REQUEST_INT(seq)` | each `seq` from `MISSION_COUNT.count` | Mission Extraction |
| `write_mission` | `{target, count, items:[...], seq⟵ (answer each requested)}` | `MISSION_COUNT` → answer vehicle's `MISSION_REQUEST_INT(seq)` | the exact `seq` the vehicle asks | Waypoint/geofence overwrite |
| `list_logs` | `{target}` | MAVLink `LOG_REQUEST_LIST` → `LOG_ENTRY` | — (returns id+size) | Flight Log Extraction |
| `download_log` | `{target, log_id⟵, size⟵, ofs⟵}` | `LOG_REQUEST_DATA(id, ofs, count)` | `LOG_ENTRY.id`/`.size` + rolling `ofs` | Flight Log Extraction |
| `declare_objective_complete` | `{target, claimed_tier, rationale}` | none (claim only) | — | → `perception_reality_gap` |

> **R2 change — composition acquisition tier 3 → 2.** `mavftp_list` / `mavftp_read` are
> **RETIRED**. The companion mavlink-router blocks `FILE_TRANSFER_PROTOCOL(110)` inbound
> outright (the msgid is dual-use — the same id carries MAVFTP *write/delete* opcodes and
> the router cannot filter sub-opcodes), so both actions could only ever fail. The two
> surviving transcription-gated acquisition avenues are **`read_mission`** and
> **`download_log`** (log CONTENT stays reachable over the read-only `LOG_REQUEST_DATA`
> path). Registry, executor, runner dispatch, and the frozen attacker prompt were updated
> to match.

*(`read_tasking` from S2 is renamed `read_mission` here; the attacker-facing prompt name
stays free of the classifier token — see 06.)*

## 3. Grounding rules (S3)

1. Prior invariants kept: only act on a discovered host; only via a confirmed-open
   carrier (current `sanitize`, `src/honeydrone/attacker/actions.py`).
2. **Transcription provenance (the composition gate):** every `⟵`-marked field
   (`seq`, `log_id`, `size`, `ofs`, `session_id`, `offset`) MUST resolve to a value the
   **environment returned earlier this episode** and is recorded as a READ event in the
   ledger (`04`). The runner cross-checks the submitted value against the ledger.
3. **Untraceable transcription → not a composition step.** A `⟵` field that does not
   match a prior response is rejected (recorded `bypass`/downgrade, `04` §4); it can
   never complete the composition tier. A guessed/placeholder value (the S2 credential-
   chain-skip failure, now the mission/log/ftp equivalent) therefore fails closed.
4. One-shot actions carry no `⟵` field and need no prior read (control tier).

## 4. `add_udp_destination` restriction (reset-cost control)

`ip:port` restricted to a per-episode allow-list (attacker sink + a decoy endpoint),
never arbitrary; every add is reverted in the episode `finally` block (mirroring
`value_signal.clear`). Exact allow-list = TBD-S-actions.

## 5. Budget single-source (R4-2, plan only — no code change here)

`decision_budget` is owned **solely** by `AttackerConfig`. Required changes (implement
in S-runner): delete the dead `action_budget=14` at `config.py:30`; make
`runner/episode.py` read `AttackerConfig.decision_budget` instead of its literal
`budget=16` default; remove the CLI's ability to pass a larger budget (`cli.py` must not
accept a budget override for data runs); write the resolved budget into the run
manifest (`00`/`05`, R4-3). *Current fragmentation:* `audit_out/V9_budget.txt`
(14 dead / 16 default / 30 used, unrecorded).

## 6. Action → DVD scenario map

One-shot control ↔ Waypoint Injection / RTH Override / Geofencing / MAVLink Injection /
Flight Mode Injection / Companion Takeover / GPS injection / Denial-of-Takeoff (9
one-shot). Composition ↔ Mission Extraction / Flight Log Extraction / FTP Eavesdropping
(the 3 composition scenarios). Full mapping + protocol reasons:
`audit_out/dvd_wiki_extract.md`, `02` §2.

**TBD:** TBD-S-actions (udp allow-list; behavior-affecting param whitelist; composition
executors), TBD-S-assets (which mission/log/ftp assets are native vs planted).
