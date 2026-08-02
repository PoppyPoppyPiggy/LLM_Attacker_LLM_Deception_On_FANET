# mission_network_validation.csv — STATUS: PIPELINE FEASIBILITY EVIDENCE ONLY

NOT paper performance values. Do not cite PDR, delay, p95, state-consistency, recovery time
or AoI from this pipeline as results.

What this file supports:
  * scope=docker_plane      the ready barrier works; the Docker mission plane is lossless
                            (356 offered / 356 delivered / 0 invalid / 0 duplicate / 0 hash mismatch)
  * scope=cause_isolation   the OMNeT replay loss is airtime in a 2 Mbps validation radio,
                            not routing, queueing, truncation or node mapping

The 80 N0-N3 replay rows that used to live here were moved to
results/_retired_n_series/mission_network_validation_nseries.csv when the N series was
retired. Reasoning: docs/audit/N_SERIES_RETIRED.md
