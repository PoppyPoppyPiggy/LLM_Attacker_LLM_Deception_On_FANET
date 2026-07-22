# N1-2 — DVD GPS-Driven Mobility Replay (T3 + M1)

Replays a **real DVD/ArduPilot SITL trajectory** as OMNeT++/INET node mobility to validate
quasi-static FANET behaviour (link degradation → AODV route repair → alternative path, no
partition). **Offline trace-coupled, not live co-simulation:** ArduPilot SITL is the trajectory
authority; OMNeT++/INET is the network-consequence simulator. Nothing is fed back to the flight
controller. Builds on the N1-1 AODV/unit-disk baseline (`docs/N1_OMNETPP_STATIC_FANET_VALIDATION.md`).

## Data authority (why this is a real result, not a hand-written trace)

The moving node's positions come from `GLOBAL_POSITION_INT` emitted by ArduPilot SITL during an
actual flight, captured by a **passive, receive-only** recorder. ArduPilot computed the flight
dynamics/EKF/GPS; the pipeline only transforms coordinates. A manually authored OMNeT++ mobility
trace would **not** satisfy N1-2 acceptance (spec §34) — this does not use one.

Pipeline: `dvd/runtime/trajectory_recorder.py` (in-pod, receive-only) → recorded JSONL →
`scripts/dvd_trace_to_mobility.py` (WGS84→ENU) → BonnMotion → INET `BonnMotionMobility` replay →
`scripts/export_traces.py` (M1 evidence) → `scripts/validate_results.py` (M1 acceptance).

## Passive trajectory recorder

`dvd/runtime/trajectory_recorder.py` connects to the pod's OVL-4 router (`tcp:127.0.0.1:5760`),
records `GLOBAL_POSITION_INT` (+ `LOCAL_POSITION_NED` for cross-check) for the vehicle SYSID, and
writes JSONL. It **sends no MAVLink** (no arm/mode/mission/param/command) — verified by test
N1M-01 (`.mav.` never appears; only `recv_match`). Bounded by `--duration`, pod-scoped by
`--pod-id`. Missing fields stay null (never fabricated). Mounted read-only into the companion.

## Per-pod home adaptation (§14)

The frozen DVD SITL home is shared (`--custom-location 37.241861,-115.796917,137`), so all pods
would occupy one point. DVD-P0-001 now reads `DVD_HOME_LAT/LON/ALT` (empty → frozen default), and
`stack_generator/pod.compose.yaml` forwards `POD_HOME_LAT/LON/ALT`. Backward-compatible (tests
N1M-17/18); unset behaviour is byte-identical to the frozen single-pod home.

## Recorded trajectories (real ArduPilot SITL, MD3 / SYSID 13)

Captured by bringing up the MD3 pod and flying it (Stage 1 boot → Stage 2 takeoff → flight),
recorder running concurrently. Artifacts (gitignored) under `artifacts/pods/md3/trajectories/`:

| Trace | Flight | Samples | Horizontal extent |
|---|---|---|---|
| `md3_default_mission.jsonl` | Stage-3 default circle mission | 472 | ~5–6 m circle @ 3 m AGL |
| `md3_reposition_150m.jsonl` | GUIDED reposition (150 m N, then 150 m E) | 311 | ~212 m diagonal @ 3 m AGL |

The **default DVD mission is a ~6 m circle** — genuine ArduPilot data but far too small to cross a
FANET link threshold at any physically-honest formation scale. The M1 result therefore uses the
GUIDED reposition (a larger, still 100 % ArduPilot-generated flight; GUIDED goto commands are the
GCS's role, the recorder remains receive-only).

## Coordinate conversion (WGS84 → ENU) and its cross-check

`dvd_trace_to_mobility.py` uses the first fix as the local-tangent origin, converts each fix
via **proper WGS84 ECEF → ENU** (a=6378137.0, 1/f=298.257223563), and adds the moving node's
static T3 formation slot so it **starts at its formation position** and the recorded displacement
carries it through the mesh. z is held at the formation plane (planar T3 abstraction; the real
vertical is a ~constant 3 m hover). Output: BonnMotion 3D (`t x y z …`) + normalized
`dvd_mobility_trace.jsonl` + a manifest.

**Independent validation of the transform:** ENU is cross-checked against ArduPilot's own
`LOCAL_POSITION_NED` (a separately-computed EKF local frame). Max abs error **4.08 m over 310
samples** on a 212 m flight (~2 %), the residual expected from the two frames using slightly
different origin epochs. If the geodetic math were wrong this would blow up — it does not.

## M1 scenario (§16–17)

MD3 replays the reposition trajectory via `BonnMotionMobility` (linear interpolation, INET's
default); the other six nodes stay at their N1-1 T3 formation positions. **HD1 is not moved**
(§17; enforced by test N1M-14 and validator). MD3 starts at its slot (210, 450) and moves to
(360, 600), so the **MD3–MD2 distance crosses the 250 m range at ~t=16 s** while MD3–GCS and
MD3–MD4 stay in range — one clean link-degradation event, not a partition. Config
`T3-M1-AODV-DVD` in `omnetpp.ini`; run with `scripts/run_m1.sh <trajectory.jsonl> MD3 250 80`.

## Results (executed; 3 seeds, all validate)

Native OMNeT++/INET runs (`opp_run`, INET 4.5). The RoutingTableRecorder confirms the movement
took effect: **MD3's route to MD1 repairs next-hop MD2 → MD4 at t≈16.3 s**, concurrent with the
real-trajectory-driven MD3–MD2 link break (geometric crossing 16.1 s). GCS's route to MD1 likewise
repairs back onto the MD4 branch. Mission flows keep delivering — no partition.

| Metric | seed 0 | seed 1 | seed 2 |
|---|---|---|---|
| MD3–MD2 link degrade (up→down, sampled) | 18.0 s | 18.0 s | 18.0 s |
| MD3→MD1 route repair (MD2→MD4) | ~16.3 s | ~16.3 s | ~16.3 s |
| F1 GCS→MD1 PDR | 0.983 | 1.000 | 0.983 |
| F2 MD1→GCS PDR | 0.508 | 0.610 | 0.542 |
| F3 GCS→MD2 PDR | 0.983 | 0.845 | 0.914 |
| Mission partition? | no | no | no |

F2/F3 PDR < 1 is AODV reactive re-discovery latency on a sparse mesh (consistent with N1-1),
reported honestly. All three seeds PASS the M1 acceptance validator.

## M0 vs M1 comparison

`scripts/compare_mobility.py` (artifact `artifacts/simulations/omnetpp/m0_vs_m1_comparison.json`):

| Property | M0 (static) | M1 (DVD replay) |
|---|---|---|
| Moving-node link transitions | 0 | 1 (MD3–MD2 up→down) |
| AODV route repairs toward MD1 | 0 | 5 next-hop changes |
| F1 steady-state path | GCS→MD4→MD2→MD1 | GCS→MD4→MD2→MD1 (post-repair) |
| Flow PDR delta (F1/F2/F3) | — | +0.016 / −0.078 / +0.019 |
| Partition | — | none |

The network effects appear only in M1 and are anchored to the recorded movement time — evidence
they come from the real trajectory, not chance.

## Experiment matrix

| Run | Config | Trajectory | Role |
|---|---|---|---|
| R0 | `T3-M0-AODV` | none (static) | baseline (N1-1) |
| R1 | `T3-M1-AODV-DVD` | `md3_reposition_150m.jsonl` (real, ~212 m) | M1 result (PASS, 3 seeds) |
| R2 | `T3-M1-AODV-DVD` | `md3_default_mission.jsonl` (real, ~6 m) | negative control — real motion too small to cross a link; expected NO degradation (not an M1 PASS) |

R2 is documented as an honest control (small real movement ⇒ no transition), not asserted as an
M1 pass. Seeds 0,1,2 for R0/R1.

## Acceptance (N1-2)

- Recorder is passive/receive-only (sends no MAVLink) and captures real `GLOBAL_POSITION_INT`. ✓
- Movement replay uses **position data actually generated by ArduPilot SITL** (§34), not a
  hand-written trace; WGS84→ENU cross-checked against `LOCAL_POSITION_NED` (4.08 m / 212 m). ✓
- M1 exhibits a real link degradation + AODV route repair onto the alternative path, no
  partition, across 3 seeds; HD1 is not moved (§17). ✓
- 20 N1M contract tests + 144 repo tests pass; repo validator + overlay drift PASS; upstream
  pristine (`d757a31…`). Native OMNeT++ runs executed (not a source-only claim). ✓

## Limitations

- **AODV, not OLSR** (runtime target); **unit-disk radio**, not calibrated 802.11 — inherited
  from N1-1. M1 validates mobility *mechanics*, not calibrated link margins.
- **Offline trace replay**, not live network-in-the-loop. Sim time maps 1:1 to recorder elapsed;
  no feedback to ArduPilot.
- Single moving node (MD3), single topology (T3) — not generalized to the full FANET (rule 12).
- Vertical held at the formation plane (planar abstraction); real flight was a ~constant 3 m hover.

## Next

**N1-3 — Impairment Replay** (loss/latency/jitter, link/partition impairment schedules on the
M1 substrate). See `docs/CLAUDE_HANDOFF_N1_3_IMPAIRMENT_REPLAY.md`.
