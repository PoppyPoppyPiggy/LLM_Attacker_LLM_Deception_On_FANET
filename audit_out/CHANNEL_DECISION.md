# CHANNEL_DECISION — setup/command channel for flight backends

## STEP C channel (fact)

verify_upstream_flight.py connects `tcp:<fc>:5763` (verify_upstream_flight.py:30) — the FC-direct
ArduCopter TCP endpoint. So the 18/18 determinism was measured on the DIRECT backplane, not GCS.
Per the decision tree: the channel was NOT a variable in STEP C.

## Decision: keep FC-direct :5763 as the setup channel

FC :5763 is `arducopter` listening directly (netstat: `0.0.0.0:5763 LISTEN <pid>/arducopter`), no
router in between. Rationale:
- **Per-drone determinism.** The GCS path merges all 5 drones onto one MAVProxy: every companion's
  router forwards to the SAME `[UdpEndpoint gcs] 10.31.250.2:14550`, and `swarm-gcs` runs a single
  `mavproxy.py --master=udp:0.0.0.0:14550`. Commanding one specific SYSID through that merged link is
  ambiguous. Direct :5763 addresses exactly one FC.
- **Clean separation from the attacker channel (rule 2).** See table below.
- **Simplicity / no filter interaction.** Direct :5763 bypasses the router entirely, so setup
  commands never touch `BlockMsgIdIn`.

## GCS-path liveness (1x confirmation)

The GCS path is live and unfiltered: FC `--serial1=udpclient:10.31.1.4:14550` -> companion router
`[UdpEndpoint fromfc] :14550` -> `[UdpEndpoint gcs] 10.31.250.2:14550` (Mode=Normal, bidirectional,
no BlockMsgIdIn) -> `swarm-gcs` mavproxy bound on :14550. So GCS-mediated commanding WOULD reach the
FC unfiltered — but only as a 5-drone-merged stream, which is why direct :5763 is preferred for
deterministic per-drone setup. Not re-run as a full sequence (shared mavproxy is not per-drone-clean;
would require sysid-routed MAVProxy outputs — out of scope, direct channel chosen).

## Router endpoint / filter relationship (from /tmp/swarm-mavlink-router.conf)

| endpoint | addr:port | mode | BlockMsgIdIn | role |
|----------|-----------|------|--------------|------|
| fromfc | 0.0.0.0:14550 | Server | none | receives FC telemetry (serial1 udpclient) |
| attacker | 0.0.0.0:5760 | Server | **23,76,75,11,44,73,39,45,41,38,243,70,69,82,84,86,110** | attacker-facing, control/impact msgids dropped inbound |
| companion_local | 127.0.0.1:14540 | Normal | none | on-board consumer |
| gcs | 10.31.250.2:14550 | Normal | none | forward to GCS mavproxy |
| (FC direct) | fc:5763 (arducopter) | TCP, no router | none | SETUP CHANNEL (chosen) |

Separation (rule 2): the attacker only ever reaches `:5760` (filtered). Setup uses `:5763` (a
different process — arducopter itself — on a different port, no router, no filter). They are
physically distinct paths; nothing the attacker sends on :5760 can appear on the :5763 setup channel.

## Relevance to T3 (recorded now, acted on later)

`BlockMsgIdIn` on :5760 drops the control/impact msgids the attacker would need: 23=PARAM_SET,
76=COMMAND_LONG, 11=SET_MODE, 39/73=MISSION_ITEM(_INT), 243=SET_HOME, 84/86=SET_POSITION_TARGET,
etc. T3's msgid-unblock work operates on THIS list and THIS endpoint; the setup channel (:5763) is
unaffected and stays the ground-truth path for the evaluator.

## Gate 0 result

- Channel confirmed: FC-direct :5763 (kept; not a variable in STEP C). Evidence above.
- BlockMsgIdIn relationship table produced (useful for T3). No channel change needed, so no
  filter-vs-setup conflict exists for the setup path.
