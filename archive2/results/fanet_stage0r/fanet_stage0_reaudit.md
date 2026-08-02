# FANET-0 re-audit after FANET-0R remediation

2026-07-31 · branch `feat/a3-multi-uav` · nothing committed. Pre-change state:
`prechange_manifest.json`. Remediation record: `docs/audit/FANET_STAGE0_REMEDIATION.md`.

## Gate: **PASS**

| §12 condition | required | measured | |
|---|---|---|---|
| `ACTIVE_EXPERIMENT_REFERENCE` | 0 | **0** | ✅ |
| `FALSE_SEMANTIC_REFERENCE` | 0 | **0** | ✅ |
| neutral run_id used | yes | `FANET-STATIC-BARRIER-S07` | ✅ |
| N-series string in the active baseline | 0 | **0** (`results/fanet_baseline/` scanned) | ✅ |
| FANET node schema role fields | 0 | **0** | ✅ |
| role leakage into FANET input | 0 | **0** | ✅ |
| barrier success: ready 5/5 | yes | 5/5, one epoch | ✅ |
| barrier success: application traffic generated | yes | 356 offered | ✅ |
| barrier success: schedule generated | yes | 356 rows | ✅ |
| barrier failure: ready < 5/5 | yes | 4/5 (MD4 omitted) | ✅ |
| barrier failure: application traffic 0 | yes | **0** | ✅ |
| barrier failure: schedule not generated | yes | none; downstream exit 1 | ✅ |
| unused 14560 output | 0 | **0** active directives; NoPorts 6139 → 0 per 10 s | ✅ |
| GCS SYSID 1–5 visible | yes | `uav_sysids: [1,2,3,4,5]` | ✅ |
| stale deception processes | 0 | **0** (6 reaped per-PID) | ✅ |
| result overwrite protection | enabled | fail-closed, 4/4 tests pass | ✅ |

Scan taxonomy after remediation (`n_series_reference_audit.csv`, 333 entries / 21 999 hits):

| classification | entries |
|---|---|
| RETIRED_ARCHIVE | 166 |
| RETIREMENT_DOCUMENTATION | 74 |
| UNRELATED_IDENTIFIER | 46 |
| REJECTION_GUARD | 34 |
| RETIRED_DOCUMENTATION | 12 |
| **ACTIVE_EXPERIMENT_REFERENCE** | **0** |
| **FALSE_SEMANTIC_REFERENCE** | **0** |

One `PENDING_CODE_REVIEW` entry remains: `src/fanet_honeydrone/mission_plane.py:251`, a
continuation line inside the docstring that explains why `profile_partition()` was removed.
It is documentation, not a code path, and does not affect the gate.

## What changed since the FANET-0 FAIL

| FANET-0 finding | state |
|---|---|
| F-1 executable second N series (`dynamic.ini`, `lab_scientific.ini`, trajectory generator) | archived to `simulators/omnetpp/fanet/retired_n_series/`; every name refused by `scripts/fanet_profile_guard.sh` |
| F-2 barrier run labelled `R-BAR-N0-S07` | retired unmodified to `results/_retired_n_series/barrier_n0_labeled/`; replaced by `FANET-STATIC-BARRIER-S07`; 10 further legacy N-labelled artifacts archived |
| F-3 `decoy_capable` in the FANET node schema | schema reduced to network attributes; roles moved to `config/evaluator/deception_node_roles.json` + `docs/schemas/deception_evaluator_role.schema.json` |
| `partition_state="connected"` default | renamed `connectivity_state`, value `"not_evaluated"` |
| barrier fail-open on timeout | fail-closed: 0 packets, 3 events, exit 4, downstream refuses |
| 6 stale host deception processes | reaped per-PID, 0 remain |
| 14560 duplicate destination | opt-in (`MAVLINK_RECEIVER=1`); NoPorts 6139 → 0 with `InDatagrams` unchanged |
| result files overwritten unconditionally | `results/runs/<run_id>/`, fail-closed on reuse |

## Neutral baseline

`results/fanet_baseline/` — `FANET-STATIC-BARRIER-S07`, `run_type: FANET_STATIC_BASELINE`.

```
schedule_sha256      627139fe6ccdb416…
message_count        356
offered window       124.183 – 11301.922 ms
barrier              5/5, one epoch 1785478456047960121, barrier_ok true
offered / delivered  356 / 356
invalid / duplicate / payload_hash_mismatch   0 / 0 / 0
adapter accepted / rejected                   356 / 0
retired-label scan   clean
```

## Not changed, deliberately

Radio model, MAC model, routing protocol, bitrate, transmission power, communication range,
node coordinates, mobility, mission-agent message types and periods, OMNeT packet sizes, the
attacker and Honeydrone implementations, deception strategy, DVD web routes, FC parameters,
arming / waypoint / flight mode. No new FANET performance result was generated: the only
OMNeT runs in this stage were the FANET-0 audit's own, and none is reported as a performance
figure.

## Still open (does not block FANET-1)

1. `docs/schemas/fanet_impairment_schedule.schema.json` and
   `fanet_network_condition.schema.json` describe network-condition machinery that no longer
   has an implementation. They are classified `UNRELATED_IDENTIFIER` (their `N2-16` is a
   separate task-numbering scheme), but they should be reconciled when network conditions are
   redesigned.
2. The `N0` design-stage label in `docs/schemas/*` collides with the retired profile name.
   Three occurrences were reworded; the schema `description` fields were left alone because
   they are the historical stage vocabulary.
3. Simulators remain `IDLE_BY_DESIGN`. Non-blocking now, blocking for any later DVD-native
   control or GCS-telemetry-impact experiment.
4. The `mavlink-router.conf.template` still carries a `receiver` stanza in its optional block;
   it is stripped at boot unless `MAVLINK_RECEIVER=1`, but a future refactor may prefer to
   move it into the validator's own tooling.
