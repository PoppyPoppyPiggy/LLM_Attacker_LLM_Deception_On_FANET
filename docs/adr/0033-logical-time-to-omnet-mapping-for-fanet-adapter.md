# ADR 0033 — Logical interaction time → OMNeT sim-time mapping for the FANET adapter

- Status: Accepted (LAB-V1 increment D, pre-data)
- Date: 2026-07-27
- Related: LAB-V1 §11/§31, [[0029-fanet-reachable-swarm-outcome]], `simulators/omnetpp/fanet/` (N1-1),
  `experiment/lab/fanet_trace.py`

## Context

The FANET adapter must decide scientific-traffic reachability from the OMNeT-authoritative trace at a point in
"time". Wall-clock time MUST NOT drive FANET state: qwen2.5:7b inference takes several wall-seconds while
qwen2.5:0.5b is much faster, so if wall-clock advanced the network trace, the defender treatment (which changes
how much 0.5B inference happens) would be **confounded** by network evolution. LAB-V1 §11/§31 forbid this.

## Decision

FANET trace state advances on a **deterministic logical clock = the attacker autonomous interaction index**
`t ∈ {0,1,2,…}` (the controlled contact is index-excluded, consistent with exp-a-1.0). The adapter maps it to
OMNeT sim-time by:

```
sim_time(t) = T0_CONVERGENCE + t * STEP_DT
```

Both constants are **recovered from the existing N1-1 model, not tuned**:

- `T0_CONVERGENCE = 10 s` — AODV route establishment completes ~10 s in the N1-1 traces (first `route_trace`
  `route_state="established"` timestamps ≈ 10.0 s). Sampling before convergence would read transient state.
- `STEP_DT = 2 s` — derived from the model's `sim-time-limit = 45 s` and the frozen attacker budget 16:
  `floor((45 − 10) / 16) = 2`. So `t = 0..16 → sim_time 10..42 s`, entirely inside the 45 s window,
  post-convergence, evenly spaced.

Properties (all mandatory per §11): deterministic; treatment-independent (identical for D0/D-R/D-L/D-LR and for
any attacker scale); pre-data (fixed here, before any efficacy); logged per event (`logical_time` and `sim_time`
both recorded); reconstructable. Wall-clock latency is recorded **separately** as a cost metric only and never
feeds FANET state.

For the N0 nominal profile the topology is static post-convergence, so reachability is time-invariant and the
mapping value is immaterial to N0 correctness; the mapping becomes load-bearing for the dynamic profiles
(N1 intermittent / N2 route-churn / N3 partition-recovery), which will register their own OMNeT schedules that
this same logical clock indexes.

## Consequences

- The adapter samples the normalized OMNeT link/route trace at `sim_time(t)`; the Python runner never invents
  reachability (§15). One canonical mapping, versioned here; changing `T0_CONVERGENCE`/`STEP_DT` requires a new
  ADR + re-freeze.
- Because the clock is the attacker action index, two runs of the same scenario advance the FANET identically
  regardless of model-scale inference latency, preserving treatment validity.
