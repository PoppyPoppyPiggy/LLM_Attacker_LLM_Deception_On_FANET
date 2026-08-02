# DVD and OMNeT++ — division of roles

Frozen with the minimum FANET environment (2026-07-31). Companion document:
`docs/spec/FANET_MINIMUM_ENVIRONMENT.md`. Scope boundary:
`docs/spec/FANET_RESEARCH_SCOPE.md`.

The study is about four mission UAVs, one honeydrone, an autonomous attacker and LLM-based
deception. The FANET is the communication environment those operate in — nothing more. No
protocol contribution, no network-model comparison, no failure-profile experiment.

## A. DVD UAV execution layer — the ground truth

The DVD Docker environment is the authority for UAV system state. Each UAV is
`Simulator -> Flight Controller -> Companion Computer -> GCS`, and five exist: MD1–MD4 and
HD1.

DVD owns: UAV position and GPS, flight state, flight mode, mission state, flight-controller
state, companion services, GCS telemetry, the attackable services and resources, and the
actual behaviour of the mission drones and the honeydrone.

**The flight controllers' own MAVLink `GLOBAL_POSITION_INT` is the position ground truth.**
OMNeT++ never generates a UAV flight model and never invents a coordinate.

## B. OMNeT++ FANET communication layer

OMNeT++ does exactly four things: replay the recorded UAV GPS positions, compute wireless
ad hoc connectivity from them, deliver mission messages directly or over multiple hops, and
measure packet delivery and delay.

It does **not** do: flight dynamics, GPS generation, mission execution, flight-controller
behaviour, companion services, attacker behaviour, honeydrone deception responses, credential
validation, or mission-impact judgement.

## Data flow — one-way, measurement-driven

```
DVD Simulator / Flight Controller ──► GPS + UAV state ──► timestamped position trace ─┐
                                                                                       ├─► OMNeT++ FANET replay ─► delivery / delay
DVD Mission-agent ────────────────► timestamped message log ──► OMNeT mission schedule ┘
```

There is no return path. OMNeT results are never fed back into DVD, and no real-time
co-simulation exists or is planned at this stage.

## Result separation

FANET environment results (PDR, end-to-end delay, connectivity) and deception experiment
results (honeydrone attraction, attacker engagement, attack diversion, impact absorption,
mission-drone protection) are reported separately. **They are never combined into one score.**
The attacker interacts with the Docker DVD environment — companion computers, flight-controller
services, UAV state, mission resources, honeydrone assets — not with the FANET.

## How the FANET may be described

> The experimental environment comprised four mission UAVs and one honeydrone instantiated in
> the DVD-based containerized UAV testbed. GPS traces obtained from the UAV execution layer
> were replayed in OMNeT++ to model IEEE 802.11 ad hoc communication and AODV-based
> mission-message delivery among the five UAVs.

Forbidden: "realistic FANET digital twin", "high-fidelity UAV wireless model", "calibrated
airborne channel", "real-time cyber-physical co-simulation", "attack traffic over FANET",
"network-resilient deception", "dynamic partition recovery", any FANET protocol contribution.
