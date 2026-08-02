# FANET-0R — integrity remediation before FANET-1

2026-07-31. Closes the three FANET-0 findings plus the runtime defects, and establishes a
neutral, reproducible baseline. **No radio, MAC, bitrate, topology, routing, mobility,
message-type or period was changed.** Pre-change state: `results/fanet_stage0r/prechange_manifest.json`.

## F-1 — the executable N series is retired

FANET-0 found a second N series that the earlier retirement never touched: not comments, but
runnable OMNeT configs. They are archived, not deleted:

```
simulators/omnetpp/fanet/retired_n_series/
├── README.md                              rules; do not execute
├── manifest.json                          original paths, SHA-256, original commit
├── dynamic.retired.ini                    was N1-EDGE-INSTABILITY, N3-PARTITION-RECOVERY
├── lab_scientific.retired.ini             was LAB-N0 … LAB-N3
└── gen_dynamic_trajectories.retired.py    generated their BonnMotion inputs
```

No active `.ini` includes them, no runner enumerates them, no config discovery walks the
archive directory.

**Execution guard.** `scripts/fanet_profile_guard.sh` is the single refusal list, sourced by
`mission_pilot.sh`, `mission_replay_pilot.sh` and `fanet_measure.sh`;
`mission_network_validate.py` carries the same list. Every retired name — `N0`–`N3`,
`LAB-N0`–`LAB-N3`, `N1-EDGE-INSTABILITY`, `N3-PARTITION-RECOVERY` — exits non-zero with:

```
RETIRED_NETWORK_PROFILE:
The requested N-series configuration is retired and cannot be executed.
Use FANET-STATIC-BASELINE or an explicitly validated future condition.
```

A retired name is never silently substituted with `STATIC`; a silent substitution would
produce a differently-labelled copy of a different experiment.

## F-2 — the N0-labelled measurement is retired and replaced

The previous barrier measurement ran as `R-BAR-N0-S07`. Nothing was relabelled in place: the
contents are provenance and stay byte-identical. They were moved to
`results/_retired_n_series/barrier_n0_labeled/` with a manifest recording `original_path`,
`archived_path`, `sha256`, `original_run_id` and `retirement_reason`. Ten further legacy
artifacts carrying `R-N0-D0-S00` / `R-N2-D0-S07` / `R-N2-DLR-S07` went to
`results/_retired_n_series/legacy_n_labeled_results/` on the same terms.

A fresh baseline was measured from scratch under a neutral id:

| | |
|---|---|
| run_id | `FANET-STATIC-BARRIER-S07` |
| run_type | `FANET_STATIC_BASELINE` |
| barrier | 5/5 peers, one shared epoch, `barrier_ok = true` |
| application_offered | 356 |
| docker_delivered | 356 |
| invalid / duplicate / payload_hash_mismatch | 0 / 0 / 0 |
| adapter accepted / rejected | 356 / 0 |
| offered window | 124.183 – 11 301.922 ms |
| retired-label scan of the frozen baseline | **clean** |

Frozen at `results/fanet_baseline/` with `baseline_manifest.json` (run_id, run_type,
`source_log_sha256`, `schedule_sha256`, `node_mapping_sha256`, message_count, first/last
offered time, `barrier_epoch_ns`, `barrier_ok`).

## F-3 — experiment roles are out of the FANET node schema

`docs/schemas/fanet_node.schema.json` lost `node_role`, `ground_truth_role`,
`mission_critical` and `decoy_capable`. It now carries network attributes only, and
`traffic_role` is restricted to `traffic_source | traffic_sink | traffic_peer` — no value
naming an experiment role exists in the enum.

The removed information moved to an evaluator-only pair:

* `docs/schemas/deception_evaluator_role.schema.json` (`access_scope: "evaluator_only"`)
* `config/evaluator/deception_node_roles.json`

Permitted readers: episode initializer, evaluator, result attestation, alias permutation
manager. Forbidden readers: the OMNeT FANET application, the mission-agent, the attacker,
attacker-visible logs, and any normal Companion response.

Leakage scan (`results/fanet_stage0r/role_leakage_scan.json`): **0 leaks** across the node
schema, the frozen schedule, the mission log, the input manifest, the Docker send/receive
logs and every agent log. `role_for_runtime` in `config/mission_nodes.json` does not reach
the FANET input. Two occurrences of the string `honeydrone` remain in `$id` URLs and
repository paths; those are the project name, not a role assignment, and are listed
separately in the scan.

## Section 5 — `partition_state` no longer asserts anything

The field is renamed `connectivity_state` in `src/fanet_honeydrone/recorders.py` and
`src/fanet_honeydrone/mission_plane.py`, and its only value is now `"not_evaluated"`.

A connectivity value may be written only by something that actually computed the
connected-component count, the reachable-pair ratio and the isolated-node count for the
instant being recorded. This pipeline computes none of them. `"connected"` was previously
emitted merely because the topology is static, and before that `profile_partition()` stamped
`"partitioned"` / `"loss"` from the *profile name* in contradiction of the geometry. A future
topology verifier owns this field; nothing else may set it.

## Section 6 — the ready barrier is fail-closed

Application traffic starts only when: expected peers = 5, ready count = 5, all peers agree on
the node set, a shared epoch is computed, and the monotonic clock has reached it.

On timeout the agent emits **zero** application packets, writes `BARRIER_TIMEOUT`,
`BARRIER_INCOMPLETE` and `RUN_ABORTED_BEFORE_APPLICATION_TRAFFIC`, writes
`barrier_failed: true` / `run_valid: false`, and exits with status 4.

Downstream guards live in `scripts/mission_run_guard.py` and are enforced by
`mission_build_log.py` and `mission_omnet_adapter.py`: barrier evidence present, one record
per expected peer, `barrier_ok` on every node, a single agreed epoch, `application_offered > 0`
and `pre_barrier_application_packets == 0`. Any failure exits non-zero before a schedule can
be produced.

Negative test (`results/fanet_stage0r/barrier_negative_test.json`), MD4 deliberately omitted:
ready 4/5 · application packets **0** · all three events recorded · `run_valid: false` on
every node · downstream exit **1** · **no schedule generated**. The 5-node environment was
restored and re-measured.

## Section 7 — stale deception processes reaped

Six host `n3_4_cyber_service.py` processes from a 27 Jul run. No blanket `pkill -f`; each PID
was audited individually (`results/fanet_stage0r/stale_process_audit.json`) for ppid, uid,
cwd, command line, open fds, bound sockets, script path and log targets.

All six: uid 1000 (the repository owner, no foreign user), cwd `/home/user/honeydrone`,
orphaned to init, script deleted from disk by commit `185e203`, every `--compromise-log` /
`--attestation-log` target already gone, one unconnected loopback UDP socket each. Terminated
per-PID with SIGTERM, a 6 s grace period, re-check, and SIGKILL reserved for any survivor —
none was needed. **0 remain**; all 16 containers untouched.

## Section 8 — the 14560 duplicate destination

**Case A, not an orphan.** 14560 has a real consumer that is deliberately non-resident:
`scripts/dvd_swarm_telemetry_validate.sh` and `scripts/verify_dvd_omnet_packet_path.sh` bind
`udpin:0.0.0.0:14560` inside `swarm-gcs` for a short verification window and `pkill` any prior
binder first. The template names the stanza `[UdpEndpoint receiver]` and documents it as "the
shared receiver". A separate, fully dead consumer exists inside the companion image
(`/start-companion.sh` launches mavros on loopback `udp://:14560@`), but the mavros package is
not installed in the running image and the process is a zombie; the swarm router never
forwards to loopback.

It is nevertheless **not needed for the FANET baseline**, whose input is UDP/14601
coordination traffic. So the endpoint became **opt-in**: the template block is marked
`BEGIN_OPTIONAL_RECEIVER` / `END_OPTIONAL_RECEIVER` and `dvd_swarm_boot.sh` strips it unless
`MAVLINK_RECEIVER=1`. No dummy listener was created to hide `NoPorts`.

Measured before and after (`results/fanet_stage0r/mavlink_before_after.csv`), 10 s windows:

| metric | before | after |
|---|---|---|
| GCS `Udp InDatagrams` per 10 s | 6090 | 6122 |
| GCS `Udp NoPorts` per 10 s | 6139 | **0** |
| GCS eth0 rx packets per 10 s | 12 321 | 6167 |
| companion egress packets per 10 s (hd1) | 2516 | 1262 |
| FC → companion packets per 10 s (hd1) | 1231 | 1230 |

**The correct statement is: an unused duplicate UDP destination generated orphan telemetry
traffic and NoPort noise; loss on the active GCS destination was not established.** Removing
it left `InDatagrams` unchanged, which is precisely why no claim of recovered loss can be
made. The earlier "50 % blackhole" wording is corrected in
`docs/audit/FANET_CURRENT_MODEL_AUDIT.md`, `results/fanet_stage0/fanet_stage0_report.md` and
`results/fanet_stage0/fanet_data_path_validation.csv`.

SYSID 1–5 remain visible: with the endpoint re-enabled the validator reported
`uav_sysids: [1, 2, 3, 4, 5]`, 15 heartbeats each in a 12 s window. With it disabled the
validator now fails closed with `RECEIVER_ENDPOINT_DISABLED` and the exact command to
re-enable, instead of silently collecting nothing.

## Section 9 — router config parity and interface resolution

Byte-identical config across the five pods is **correct, not a bug**: every companion listens
on `0.0.0.0:14550` and the only destination is the shared GCS, so there is nothing per-pod to
substitute. The template comment claiming per-pod substitution was misleading and is fixed.
Per-node comparison of FC source endpoint, listen endpoint, GCS destination, additional
destinations, interface binding and SYSID handling is in
`results/fanet_stage0r/router_config_parity.csv`. SYSID is injected at the FC via
`/overlay/sysid.parm`, never in the router config.

Interface-name dependence is removed. `dvd_swarm_boot.sh` now resolves the companion's
FC-facing address with `ip route get <FC address>` (destination-prefix selection), with a
subnet match as a fallback — neither depends on an interface name or index. Verified on all
five pods including md2 and md3, whose `eth0`/`eth1` are genuinely reversed
(`results/fanet_stage0r/interface_resolution_tests.json`): FC egress resolves via `eth0` on
md1/md4/hd1 and `eth1` on md2/md3, and the GCS egress the other way round, correctly in every
case.

## Section 10 — results are immutable by default

Every run writes to `results/runs/<run_id>/` containing `run_manifest.json`,
`real_mission_log.csv`, `omnet_mission_schedule.csv`, `omnet_input_manifest.json` and
`agent_logs/`. An existing `run_id` is refused with `RUN_DIRECTORY_EXISTS`; a `run_id`
containing a retired label is refused with `RETIRED_PROFILE_LABEL_IN_RUN_ID`. Override is
`MISSION_OVERWRITE=1` (development only) and is recorded as `overwrite_used` in the manifest.
`mission_omnet_adapter.py` now writes beside its source log instead of a fixed path. Four
tests, all passing: `results/fanet_stage0r/output_immutability_tests.json`.

## Section 11 — simulators classified, not "fixed"

All five simulator containers: process alive, listening on 8000, **zero packets in the
observation window**, no established socket to any FC. Classification
`IDLE_BY_DESIGN`, and for the current work `NONBLOCKING_FOR_FANET_BASELINE` — the
mission-agent → OMNeT replay consumes UDP/14601 coordination traffic and never reads
simulator telemetry. For later DVD-native control and GCS-telemetry-impact work they are
`BLOCKING_FOR_DVD_NATIVE_IMPACT_EXPERIMENT`. Nothing was restarted and nothing was made to
look functional. `results/fanet_stage0r/simulator_runtime_classification.csv`.
