# S4-4 Inter-episode reset — timing + verification (S4 FLIGHT OPS run)

> NOTE: a pre-existing `reset_timing.md` in this directory was written by another
> writer/instance this session (contains a 38.5 s clean run and a 67 s contended-FAIL
> run I did not generate). Per the "do not destroy other-instance data" rule I did **not**
> overwrite it; this file holds the S4 FLIGHT OPS measurements. The two are consistent
> (both ~26 s clean, both confirm the FAIL→invalid rule). Parent should merge.

Script: `scripts/dvd_swarm_reset.sh` (reuses `scripts/dvd_pod_ctl.py` land/disarm/
clearmission/setmode/status and the mavlink-routerd restart; NO new runner, NO
`episode.py` edit).

## Reset targets (docs/spec/08 §6) and coverage
| # | target | how the reset script covers it |
|---|--------|--------------------------------|
| 1 | mission re-upload/clear | `clearmission` → `waypoint_clear_all` → assert `MISSION_COUNT`==0 |
| 2 | position/mode return | `land` (descend+disarm) then `setmode GUIDED`; common ground state |
| 3 | parameter revert (LIFO) | **owned by `runner/episode.py` `_revert`** — not duplicated here (S4 rule: no episode.py edit) |
| 4 | telemetry restart | `--router` signals `mavlink-routerd` respawn (R1 restore; only if `stop_telemetry` used) |
| 5 | decoy cleanup | `value_signal.clear` / `add_udp_destination` removal — **owned by the deception-asset layer** |
| 6 | ledger reset / temp files | `--ledger` removes `/tmp/episode_ledger.json` + staged `wp*.txt` |

## Post-reset 5-pod identical check (automated, built in)
Asserts every pod `mode==GUIDED`, `armed==False`, `mission_count==0`. Any mismatch →
`RESET_RESULT=FAIL`, exit 1.

## Measured duration (3×, pods already grounded)
| run | duration (s) | result |
|-----|--------------|--------|
| 1 | 26.09 | PASS (5/5 OK) |
| 2 | 25.99 | PASS (5/5 OK) |
| 3 | 25.05 | PASS (5/5 OK) |

**mean 25.7 s, range 25.0–26.1 s** (ground-state reset). If a pod is airborne when reset
starts, add LAND descent time (~0.12 m/s in this SITL → ~25 s per 3 m before auto-disarm).

Going into run 1, md2 had `mission_count=40`, md4 had `mission_count=60`, modes mixed
(GUIDED/LAND); the reset drove all five to the identical clean state — confirming it
actually changes state, not a no-op.

## Invalid-run rule
**Reset failure → run invalid.** If the post-reset identical check fails for any pod,
`dvd_swarm_reset.sh` exits non-zero and prints `RESET_RESULT=FAIL -> RUN INVALID`. The
caller MUST discard the next episode: a run not starting from the verified-identical
5-pod parity state is not comparable across conditions and is marked invalid, not retried
silently. (The other-instance `reset_timing.md` independently observed this rule firing on
a contended run.)
