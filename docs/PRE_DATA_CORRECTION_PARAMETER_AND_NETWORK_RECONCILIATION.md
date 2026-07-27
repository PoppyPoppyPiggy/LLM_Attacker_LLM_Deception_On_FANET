# PRE-DATA CORRECTION — Parameter / Mission-Threshold / Network Reconciliation

Companion to [`PRE_DATA_CORRECTION_A1_DVD_PATH_MAPPING_REVIEW`](PRE_DATA_CORRECTION_A1_DVD_PATH_MAPPING_REVIEW.md).
Covers review items A7 (probe workload), A10 (N3 timing), and the parameter / mission-threshold audit.
All values are recovered/observed; none is outcome-tuned. Efficacy episodes = 0.

## 1. Parameter ledger (classification)

| Constant | Value | Location | Class | Role / note |
|---|---|---|---|---|
| `COMM_RANGE` | 250 m | gen_dynamic_trajectories.py | PRIOR-PROTOCOL (N1-1) | geometry only; not tuned to any treatment |
| `T0_CONVERGENCE_S` | 10.0 s | fanet_adapter.py | RECOVERED (ADR 0033) | logical t0; turn 0 = sim 10 |
| `STEP_DT_S` | 2.0 s | fanet_adapter.py | RECOVERED (ADR 0033) | `sim = 10 + 2·turn` |
| `PROBE_INTERVAL_S` | 2.0 s | fanet_trace.py | ENGINEERING (=STEP_DT) | probe cadence = logical step |
| probe stagger | 0.2 s / flow | fanet_trace.py | ENGINEERING (instrumentation) | prevents simultaneous AODV RREQ contention (A7) |
| `_MATCH_TOL_S` | 0.25 s | fanet_trace.py | ENGINEERING | send-time↔outcome match tolerance |
| `HORIZON` / action_budget | 16 | analysis / runner | PRIOR-PROTOCOL | finite interaction budget = right-censoring horizon (NOT an empirical optimum) |
| `HISTORY_WINDOW` | 6 | r1b_honeydrone_defender.py | PRIOR-PROTOCOL (ADR 0032) | bounded defender memory |
| `LOG_ID_MAX` / leak_id_range | 8 | attacker / credential registry | MODEL ASSUMPTION | bounded integer artifact-enumeration range |
| `degrade_at` | 1.0 | mission_state.MissionEffectPolicy | MODEL ASSUMPTION | 1 verified MD compromise → DEGRADED |
| `unavailable_at` | 2.0 | mission_state.MissionEffectPolicy | MODEL ASSUMPTION | 2 → MISSION_UNAVAILABLE |
| `min_capable` (K) | 3 of 4 | swarm_mission_state / SR.MISSION_K | MODEL ASSUMPTION | swarm requirement; **sensitivity preregistered (§2)** |
| `MD_GOAL_EFFECT_WEIGHT` | 1.0 | runner | MODEL ASSUMPTION | per-compromise modeled effect weight |

`HORIZON=16` is recovered as the pre-registered finite interaction budget (Experiment-A autonomous-turn
budget), documented as a **preregistered finite interaction budget**, not an empirically optimal threshold.

## 2. Mission-consequence thresholds + PREREGISTERED sensitivity

`MissionDroneState` (degrade_at=1.0, unavailable_at=2.0) and `MissionRequirement.min_capable=3` are **MODEL
ASSUMPTIONS** with no external physical calibration. They are NOT promoted to empirical claims. Because the swarm
capability requirement (K-of-4) is an assumption, a **deterministic threshold sensitivity over ALL feasible
integer thresholds `K ∈ {1,2,3,4}`** is preregistered as a secondary/model-robustness analysis
(`experiment_integrated_analysis.swarm_threshold_sensitivity`), evaluated on the SAME episodes; the primary
endpoint (`time_to_first_md_exposure`) does not depend on K. Thresholds are frozen pre-data and never selected
after data.

## 3. A7 — probe workload (honest description + quantification)

The canonical ATT→UAV UDP probes are NOT passive measurements: each triggers AODV route discovery. Frozen,
correct interpretation:

> a **pre-generated modeled scientific transport-probe workload** whose packet outcomes define the replayed
> transport availability for potential ATT→UAV transactions.

The workload is fixed pre-data, identical across matched treatment conditions, independent of defender condition,
independent of efficacy outcome. Quantified on the N3-R1 frozen trace: **5 ATT probe pairs** (MD1-4, HD1),
**85 probe packets**, **16 ATT-origin route-establishment events**. Network state is therefore *conditional on
this frozen probe workload* — a stated MODEL LIMITATION, not hidden instrumentation. The corrected architecture
wording: **OMNeT-generated FANET packet-outcome traces are replayed as authoritative transport conditions over
the executable DVD-backed service environment**; the real wall-clock DVD HTTP request itself does not traverse
OMNeT (it is gated by the replayed outcome). The 0.2 s/flow stagger is an ENGINEERING scheduling constant that
avoids simultaneous-RREQ contention; it does not correlate with MD-vs-HD role after the A2b alias/position
deconfounding (aliases are per-scenario balanced).

## 4. A10 — N3 configured vs effective timing (ONE canonical table)

The configured geometric window and the effective packet-level partition are DIFFERENT quantities:

| Quantity | Value | Source |
|---|---|---|
| CONFIGURED HD1 out-of-range window | **[18, 28] s → 10 s** | gen_dynamic_trajectories `partition_window_s` |
| transit legs (waypoints) | 16→18 s out, 28→30 s back | `n3_hd1_partition.bonnmotion` |
| OBSERVED effective packet-level partition | **14.0 s** | frozen trace `att_hd1_max_partition_s` |
| dropped / delivered ATT→HD1 probes | 7 / 10 | frozen trace characterization |

The 10 s geometric window and the 14 s effective partition are **not** the same quantity: transit legs plus the
staggered HD1 probe grid extend the sustained unreachable *run* to 7 consecutive dropped probes = 14 s. Any prior
"8 s" statement is SUPERSEDED and retired from paper-facing truth.

## 5. Canonical N0-N3 profile table (recomputed from frozen traces)

| Profile | Construct | Discriminant (both seeds) |
|---|---|---|
| N0 | nominal | churn 0, transitions 0, partition 0 |
| N1 | path instability / next-hop churn (connectivity retained) | ATT→MD1 next-hop churn = 4 / 3 |
| N2 | transient loss / route transition + recovery | ATT→MD3 transitions = 2 / 4, max loss = 4.0 / 2.0 s |
| N3 | sustained packet-level partition + recovery | ATT→HD1 effective partition = 14.0 / 14.0 s |

Single-topology results are not generalized to the whole FANET (CLAUDE.md rule 12).
