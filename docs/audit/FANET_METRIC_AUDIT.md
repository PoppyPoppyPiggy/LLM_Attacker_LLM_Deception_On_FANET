# FANET metric audit — FANET-0 (2026-07-31)

Per-metric definitions, code locations and usability verdicts:
`results/fanet_stage0/fanet_metric_validity.csv`. No metric code was modified.

## Verdicts

| metric | verdict | why |
|---|---|---|
| PDR | **VALID** | ratio is well defined; the *absolute value* is radio-bound |
| mean delay | **VALID_AFTER_FIX** | survivor bias — undelivered packets are excluded and never stated |
| median delay | **UNVERIFIED** | not implemented; only mean and p95 exist |
| p95 delay | **VALID_AFTER_FIX** | same survivor bias |
| jitter | **UNVERIFIED** | not implemented anywhere |
| hop count | **UNVERIFIED** | the column exists but is never populated |
| throughput | **UNVERIFIED** | not implemented |
| AoI | **DEPRECATED** | produces negative values — see below |
| state consistency | **VALID_AFTER_FIX** | scope is far narrower than the name implies |
| recovery time | **NOT_MEANINGFUL_IN_STATIC** | no outage event exists to recover from |

## AoI — defect reproduced

Reproduction: `results/fanet_stage0/fanet_aoi_defect_repro.csv`. The code was **not** changed.

The recurrence at `scripts/mission_metrics.py:57-66` sets

```python
last_update = r["send"] + (r["delay"] or 0)      # the RECEIVE time
...
area += (r["send"] - prev_t) * ((prev_t - last_update) + (r["send"] - last_update)) / 2.0
```

so `last_update` can lie **after** the next send instant. When the delay exceeds the send
interval, `(prev_t - last_update)` is negative and the trapezoid subtracts area.

Minimal reproduction, three sends 1000 ms apart:

| case | delay | AoI |
|---|---|---|
| A (control) | 100 ms < interval | **+0.4 s** |
| B (defect) | 3000 ms > interval | **−2.5 s** |

This is not hypothetical: the replay's mean delay is ~0.9–1.0 s against 1000 ms heartbeat and
2000 ms position intervals, so the condition holds constantly. **17 negative `aoi_s_*` cells**
exist in the retired pilot metrics (`results/_retired_n_series/mission_measurement_metrics.csv`),
e.g. `aoi_s_neighbor_status = -1.554`.

Three separate problems are bundled here and all must be settled before AoI returns:

1. **negative area** — the age at a sampling instant must be clamped at ≥ 0;
2. **out-of-order / in-flight reception** — `last_update` must be the largest receive time
   *not later than* the sampling instant, not simply the most recent send's receive time;
3. **delay > source interval** — the intended semantics when a newer update arrives before an
   older one has landed is undefined in the current code.

**AoI is excluded from every paper metric until it is fixed.** It is not merely imprecise;
it is sign-wrong.

## Recovery time — not meaningful in STATIC

`scripts/mission_metrics.py:90-101` measures the longest run of consecutive drops in a flow
that is followed by a delivery. With the N series retired the only condition is STATIC, which
has no outage, no partition and no route change (`fanet_topology_audit.csv`: edges
time-invariant, route changes structurally 0). Any value it returns is measuring random
radio loss, not recovery from a network fault.

Do not construct a recovery state from a profile name. That is exactly what
`profile_partition()` used to do; it now returns `""`.

## State consistency — state the scope

`scripts/mission_metrics.py:69-88` computes, sampled every 1 s, the fraction of directed
`mission_phase` links whose destination received a `mission_phase` within 6 s.

Its actual scope:

* **one message type only** — `mission_phase`;
* **one source only** — the leader MD2 (`config/mission_nodes.json: mission_leader`);
* **8 directed links** (MD2 → each of 4 peers, over the pairs present);
* **2 mission_phase sequences** in the current 11.5 s window, against a 6 s freshness
  threshold — so the metric has very few independent samples;
* freshness is measured at the **receive** instant, inheriting the delay.

That is "leader mission-phase dissemination freshness". It is **not** swarm-wide state
consistency, and must not be reported as such. The discretised values observed in the retired
pilot (0.625 / 0.75 / 0.875 / 1.0) are the visible symptom of the tiny denominator.

## PDR — the one metric usable as a ratio

Numerator: result rows with `delivered == 1`. Denominator: all 356 scheduled rows. Counted
**per unicast datagram**, not per logical message — a logical broadcast expands to 4
datagrams (`results/fanet_stage0/fanet_count_ladder.csv`), so PDR weights a broadcast four
times. That is defensible for a network metric but must be stated, because it is not the
application's view of message delivery.

A packet still in flight at the simulation limit counts as lost. At the 20 s limit that set
is empty (verified in `fanet_simtime_sufficiency.csv`), so the denominator is clean.

## Delay — state the survivor bias

Mean and p95 are computed over delivered packets only. In a run where a third of the packets
never arrive, the delay distribution is conditioned on success, and the packets most likely
to be lost are the ones that would have had the longest delays. Both figures are therefore
**optimistic**, and neither is currently reported with that caveat.

## Not implemented but requested by the FANET-0 spec

`median delay`, `jitter`, `throughput` and a populated `hop count` do not exist in the
pipeline. The hop stratification reported earlier (1-hop 0.918 vs 2-hop 0.732) was derived
from the **geometry** in `omnetpp.ini`, not from anything OMNeT recorded — the `hop_count`
column in `mission_plane.py` is written as an empty string. That derivation is sound for a
static topology but would be wrong the moment the topology moves, and it is not a
measurement.
