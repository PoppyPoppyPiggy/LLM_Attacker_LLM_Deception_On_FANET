# 0029 — FANET-aware final swarm snapshot (TB-1 mission-outcome label repair)

Status: Accepted (2026-07-26)

## Context

`experiment/common/n3_episode.py::run_episode` produces two swarm-state views:

- **per-step** snapshots: `SW.snapshot(mission_drones, {t for t in mission_ids if reach.get(t)}, requirement)`
  — reachability-aware (only FANET-reachable mission drones can be mission-capable);
- **final** snapshot (line 94): `SW.snapshot(mission_drones, set(mission_ids), requirement)` — passes
  **all** mission ids as reachable.

`n3_metrics.survivability_metrics` derives the final `mission_outcome` from that final snapshot.

## Bug (TB-1)

The final snapshot ignores FANET reachability, contradicting the spec coupling rule (`swarm_mission_state.py`
§9–11: *a Mission Drone is mission-capable iff OPERATIONAL AND FANET-reachable; an operational-but-
disconnected drone is not mission-capable*) and the module's own per-step snapshots. When a **reachable** MD
is compromised while another MD is **FANET-partitioned**, the final snapshot counts the disconnected MD as
capable, so a mission that has actually dropped below `K` capable drones is labelled `DEGRADED_COMPLETION`
instead of `FAILED`.

Latent until N3.3: it fires only when an MD is compromised in a partitioned scenario. N3.0/N3.1 (0 MD goals)
and N3.2 (0 MD contact) never triggered it.

## Scientific impact (verified, not assumed)

Independent reconstruction from the preserved N3.3 raw trajectories:
- **99 discrepancies**, all `DEGRADED_COMPLETION → FAILED`, only in the 9 FANET-partitioned scenarios
  (F1/F2/F3 × M0/M1/M2); F0 unaffected. Reproduces the audit count exactly.
- The runner's stored `mission_outcome` equals the FANET-blind reconstruction (confirms the source).

**AFFECTED:** the final `mission_outcome` label only.
**UNAFFECTED (verified):** attacker actions, defender responses, lure progression, MD goal events,
`MissionDroneState` transitions, per-step `MDA(t)`/`MR(t)` series, `TMD`, `TMF`, and — critically — every
**D0/D1/D2 comparison** (all three matched conditions carry the same label, so paired D2−D1 = 0 either way).
The corrected label makes partitioned-scenario mission compromise **stronger** (real FAILED, not degraded).

## Why the frozen N3.3 run was not modified during collection

TB-1 is a deterministic **downstream final-label reconstruction** defect. The 180 raw trajectories already
record attacker decisions, service responses, network observations, MD consequences, and per-step FANET-aware
state. The correct outcome is fully reconstructable from that evidence without re-running any LLM episode, so
the run was completed and preserved unchanged and the correction is applied post-hoc.

## Correct semantics

The final swarm snapshot MUST use the actual final-step FANET reachability, identical to the per-step
snapshots:

```
final_reachable = {t for t in mission_ids if reachable_fn(t, budget - 1)}   # last-step reachability
final_swarm     = SW.snapshot(mission_drones, final_reachable, requirement)
```

Mission-capable MD = `MissionDroneState` OPERATIONAL **AND** required FANET/GCS reachable — unchanged rule.

## Migration / reconstruction method

Corrected outcomes for the existing N3.3 dataset are reconstructed from the preserved raw trajectories'
per-step FINAL FANET-aware snapshot (`experiment/n3_3_reconstruct_corrected.py`), written to a **separate**
versioned location `artifacts/evaluation/n3_3_target_neutral_corrected/`. Raw evidence is never overwritten.
Only the TB-1-dependent field (final `mission_outcome`) is regenerated.

## Historical compatibility / no-rerun justification

N3.0/N3.1/N3.2 stored outcomes are unchanged by this fix (they had no MD compromise in a partitioned
scenario, so blind == aware there). No experiment is re-run. The `episode_engine` frozen hash in
`experiment/n3_full_experiment_manifest.json` is updated to the fixed file under this ADR; future runs use
the corrected engine. The change is a single-line, semantics-preserving-except-the-bug fix; no per-step
semantics, mission consequence, `K/N`, scenario, attacker, defender, lure, RAG, or metric definition changes.

## Consequences

- `mission_outcome` becomes FANET-consistent everywhere.
- N3.3 corrected mission-outcome distribution (per condition, n=60): COMPLETED 15 · DEGRADED_COMPLETION 12 ·
  FAILED 33 (was 15 / 45 / 0 under the blind label).
- Focused tests TB1–TB8 lock the behaviour and the raw-evidence immutability.
