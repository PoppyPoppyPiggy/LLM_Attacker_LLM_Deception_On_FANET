# Retired N-series artifacts

Everything here was produced by the N0/N1/N2/N3 mission network profiles, retired on
2026-07-31. The reasoning and the evidence are in `docs/audit/N_SERIES_RETIRED.md`.

Do not cite these numbers. They are kept only so the retirement can be audited:

- `mission_network_validation_nseries.csv` — 80 runs (N0-N3 x 10 seeds x 2 sim-time-limits)
  that established the profiles are not separable from seed noise.
- `mission_results/`, `traces/` — per-run delivery traces from the 452-message pre-barrier
  schedule. Inconsistent with the current 356-message barrier schedule.
- `mission_measurement_metrics.csv`, `mission_metrics_summary.csv` — pilot metrics. Also
  carry the AoI defect (negative Age-of-Information whenever delay exceeds the send
  interval, which it does throughout these runs).
- `mission_fanet_trace.csv`, `omnet_mission_results.csv` — Stage-1 trace outputs whose
  `partition_state` column was stamped from the profile NAME and contradicts the geometry.
