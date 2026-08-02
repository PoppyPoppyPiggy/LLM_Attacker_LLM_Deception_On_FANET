# N-series network profiles — RETIRED (2026-07-31)

Status: **RETIRED. Do not revive without re-deriving the topology schedule below.**

The N0/N1/N2/N3 "network condition" profiles are withdrawn from the mission-coordination
replay. This note records why, so the series is not resurrected on the strength of a table
of differing numbers.

## The reason, stated precisely

The retirement reason is **not** "a FANET exists, therefore network conditions are
unnecessary". Those are different things, and conflating them would be wrong:

- the **FANET** is the structure — UAV nodes communicating over a dynamic wireless topology;
- an **N profile** is an operating or failure condition *within* that FANET.

A FANET run always at the same mobility and connectivity leaves the network as a passive
background. Comparing route variation, transient loss, partial partition, recovery, or the
time-varying reachability of a Honeydrone endpoint genuinely does require network conditions.

The reason for retirement is narrower and empirical:

> **The N0–N3 profiles as implemented did not produce distinguishable FANET states. The
> radio configuration and seed noise dominated the outcome.**

So the series cannot support any of the claims it was named for — path instability, routing
churn, transient disconnection, partial partition, or recovery. What it actually measured is:

> replay outcomes varying by seed and hop count under one fixed validation radio.

Reading that as a ladder of network robustness is a non sequitur.

## Consequence for the current paper

The main independent variable of the current study is the **deception strategy** (none /
static decoy / rules + retrieval / LLM + history / LLM + history + RAG), not the network
profile. The N series is therefore removed from the main experiment rather than repaired.

The FANET keeps two roles, both of which survive this retirement:

1. the execution environment in which real UAV mission messages are exchanged, and
2. an independent mission-traffic analysis environment.

The deception experiment runs on a separate interaction plane. There is no reason to force
the same profile factor onto both experiments.

**Every FANET number currently in `results/` is pipeline-feasibility evidence, not a paper
performance value.** See "What is kept" below for the specific list.

## The profiles never varied the network

Profiles were mobility-induced, defined identically in `scripts/mission_pilot.sh`,
`scripts/mission_replay_pilot.sh` and `scripts/mission_network_validate.py`:

| profile | mobility override |
|---|---|
| N0 | none (static) |
| N1 | MD3 LinearMobility 8 m/s @ 40° |
| N2 | MD3 16 m/s @ 40°, MD4 14 m/s @ 200° |
| N3 | HD1 22 m/s @ 70° |

Node start positions come from `simulators/omnetpp/fanet/omnetpp.ini`; the radio is
UnitDisk with `communicationRange = 250 m`. Propagating the linear mobility against that
threshold gives the actual link schedule:

t=0 topology (all profiles): `MD1-MD2, MD2-MD3, MD2-MD4, MD3-MD4, HD1-MD2`
— a star centred on MD2, with MD1 and HD1 at degree 1.

| profile | first topology change | inside the 105–11470 ms measurement window? |
|---|---|---|
| N0 | never | — |
| N1 | t = 20 s (MD2-MD3 breaks) | **no — 0 % of messages** |
| N2 | t = 10 s (MD2-MD3 breaks) | only the last 18 % of messages |
| N3 | t = 4 s (HD1-MD4 **gains**), HD1-MD2 breaks later | partial, and it is a rewiring |

Consequences:

1. **N1 is byte-identical to N0** over the entire measurement window. Any N0-vs-N1
   difference ever reported was RNG, by construction.
2. **N2** differs from N0 only over the final 18 % of messages, through a single lost link;
   MD3 stays reachable via MD4 and is not isolated until t = 20 s, outside the run.
3. **N3 is not a partition.** HD1 acquires a link to MD4 at t = 4 s *before* losing MD2, so
   it stays connected throughout. The label "sustained-partial-partition" in
   `scripts/mission_pilot.sh` is wrong.

`mission_plane.profile_partition()` nevertheless stamped `partition_state="partitioned"`
on every N3 row for 8 ≤ t < 18 s and `"loss"` on every N2 row for 10 ≤ t < 15 s. Those
annotations were hardcoded guesses that contradict the geometry, and they were written into
every trace and every derived metric.

## The differences that were reported are not resolvable anyway

Independent of the geometry, the replay is too noisy to separate the profiles. Same
schedule (356 messages, hash `f6111a92c76971d8`), sim-time-limit 20 s:

| seeds | N0 | N1 | N2 | N3 | ranking |
|---|---|---|---|---|---|
| 3 (7, 11, 23) | 0.742 | 0.790 | 0.821 | 0.776 | N2 > N1 > N3 > N0 |
| 10 | 0.826 | 0.795 | 0.759 | 0.752 | N0 > N1 > N2 > N3 |

The ranking inverts. Within-profile spread (N2: sd 0.107, range 0.537–0.862) exceeds every
between-profile difference (max 0.074). Pairwise Welch t over 10 seeds clears |t| > 2.1 only
for N0 vs N3 (t = +2.24), and that pair is exactly the one whose geometry is mislabelled.

## The loss being measured is not a network condition

One factor changed at a time, 10 seeds, sim-time-limit 20 s:

| manipulation | PDR | Δ |
|---|---|---|
| baseline | 0.826 | — |
| sim-time-limit 20 → 120 s | 0.826 | +0.000 |
| useAck = false | 0.834 | +0.008 |
| communicationRange 250 → 600 m | 0.844 | +0.018 |
| offered load ÷ 10 | 0.927 | +0.101 |
| **bitrate 2 → 54 Mbps** | **0.978** | **+0.151** |

Delay behaves the same way: 2 → 54 Mbps takes mean delay 1049 → 74 ms and p95 5947 → 379 ms,
while AODV timer changes (`activeRouteTimeout = 30 s`, jitter removed) move neither.
`packetDropNoRouteFound` and `packetDropQueueOverflow` are 0 across all 80 runs and MAC
queues stay near-empty (max 10 packets, timeavg 0.013).

So the quantity the N series was measuring is airtime in a 2 Mbps contention-free
`AckingWirelessInterface` + `UnitDiskRadio` link — which `omnetpp.ini` already declares is
"a CONTROLLED, deterministic validation radio, NOT calibrated 802.11 SNIR/path-loss
hardware". Mobility never got a chance to matter.

## The executable second series (retired in FANET-0R)

The retirement above covered the mission-replay runners only. A second N series lived in the
OMNeT ini files and was still runnable: `[Config N1-EDGE-INSTABILITY]` and
`[Config N3-PARTITION-RECOVERY]` in `dynamic.ini`, `[Config LAB-N0]`..`[LAB-N3]` in
`lab_scientific.ini`, with BonnMotion trajectories generated by
`scripts/gen_dynamic_trajectories.py`. These operated on the attacker/GCS probe flows, not the
mission replay, so they never contaminated the mission results — but they were live N-profile
experiment definitions.

All three files are archived at `simulators/omnetpp/fanet/retired_n_series/` with their
original paths, SHA-256 and originating commit in `manifest.json`. Every retired name is
refused by `scripts/fanet_profile_guard.sh`. See `docs/audit/FANET_STAGE0_REMEDIATION.md`.

## A second, unrelated fake N mapping

`scripts/fanet_measure.sh` maps its own N0..N3 onto existing configs, and N3 is a literal
placeholder: `N3) CFG=T3-M0-AODV` — the same config as N0. Two profiles there are the same
run. That mapping is retired too.

## What is kept

Nothing about the measurement chain itself is in question. Retained, and usable **as
evidence that the pipeline runs — not as performance results**:

- the Docker mission-agent plane (ready barrier, 356 offered, 356 delivered, 0 invalid,
  0 duplicate, 0 hash mismatch),
- `message_id` / `payload_hash` preservation from Docker send through the OMNeT result rows,
- the fail-closed adapter (356/356 accepted, 0 rejected) and its manifest hashes,
- replay of one identical measured schedule,
- the hop stratification observation (1-hop 0.918 vs 2-hop 0.732), a property of the
  MD2-centred star topology that holds across every seed.

Explicitly NOT usable: absolute PDR, absolute delay and p95, state-consistency and recovery
time (all inherit the radio artefact), and AoI (independently defective — the integration in
`scripts/mission_metrics.py:61` goes negative whenever delay exceeds the send interval, which
it does throughout).

## If network conditions are wanted later — redefine, do not reuse

If "the effect of FANET state on deception efficacy" becomes its own research question, build
new conditions. Do not resurrect N0–N3. Each condition must be defined by an operation that
can be verified, not by a descriptive name:

| condition | manipulation | must-record values |
|---|---|---|
| Stable Connectivity | links held, route changes minimised | connected time, hop count, route changes |
| Route Churn | links stay up, next-hop changes repeatedly | route-change count, path lifetime |
| Transient Disconnection | connectivity lost over a defined interval, then restored | outage duration, recovery time |
| Partial Partition | a UAV subset is separated from the swarm for a defined period | reachable-node ratio, partition duration |

The operational definitions are the point. "N1 is unstable" is not a manipulation;
"next-hop changes at least k times within the session", "end-to-end reachability of node X
is 0 over t1–t2", and "the UAV set splits into two or more connected components for the
configured period" are.

**Report the manipulation check before any outcome.** Route-change count, connected-component
count, reachable-pair ratio, outage duration, partition duration, recovery completion, and
hop-count distribution come first; PDR, delay and deception effect are only comparable once
those confirm the conditions actually differ. The failure recorded in this document is exactly
what happens when that order is reversed.

Two further preconditions:

1. Get out of the airtime-dominated regime first — otherwise the noise floor (sd ≈ 0.07)
   swamps the effect. At 54 Mbps the same schedule sits at 0.978 ± 0.027.
2. Compute `partition_state` from the geometry, never from the profile name.

Seeds: 3 is not enough. 10 inverted the ranking; report a confidence interval.
