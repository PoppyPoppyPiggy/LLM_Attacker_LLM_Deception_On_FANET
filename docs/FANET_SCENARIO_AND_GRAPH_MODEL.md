# FANET Scenario and Graph Model (N0)

**Design and schema phase only.** N0 defines the FANET network model that N1 will implement and
validate in OMNeT++/INET. N0 implements **no** simulation code, connects **no** Docker networks, and
changes **no** runtime behavior. It is not the scientific contribution — it is the network substrate
definition. See ADR [`0013-omnetpp-inet-offline-fanet-validation.md`](adr/0013-omnetpp-inet-offline-fanet-validation.md)
and the JSON schemas under [`schemas/`](schemas/).

## Control-plane vs FANET boundary

The A3 pod-internal networks **`10.31.1.0/24` … `10.31.5.0/24` are internal control/runtime isolation
networks — NOT a FANET, NOT an Ad Hoc network.** They stay isolated; N0 does not connect them. The
FANET is a separate, future data/mission network. Docker bridge reachability is never FANET evidence.

The FANET-facing component of each UAV pod is its **Companion / FANET adapter**; the pod-internal
components (FC, serial bridge, pod-local MAVProxy control harness, simulator/stage controller) remain
behind it and are **not** FANET graph vertices.

```text
FANET Plane
    ↕
Per-UAV Companion / FANET Adapter        <-- the FANET node
    ↕
Pod-internal control network (10.31.x)   <-- NOT the FANET
    ↕
FC / SITL
```

## FANET logical node set

`V = { GCS, MD1, MD2, MD3, MD4, HD1, ATT }` (graph vertices).

| Node | FANET IP (future) | MAVLink SYSID | role / ground truth | forwarding |
|---|---|---|---|---|
| GCS | 10.20.0.1 | 255 | ground_control / gcs | disabled (default) |
| MD1 | 10.20.0.11 | 11 | mission_uav / mission_drone | enabled |
| MD2 | 10.20.0.12 | 12 | mission_uav / mission_drone | enabled |
| MD3 | 10.20.0.13 | 13 | mission_uav / mission_drone | enabled |
| MD4 | 10.20.0.14 | 14 | mission_uav / mission_drone | enabled |
| HD1 | 10.20.0.99 | 99 | honeydrone_uav / honeydrone | **disabled** |
| ATT | 10.20.0.200 | — | attacker / attacker | disabled |

**Decoy VIP `10.20.0.250` is a logical service address — NOT a radio node and NOT a graph vertex.**
The following are explicitly **not** FANET vertices: Flight-Controller containers, pod-local
MAVProxy/GCS harnesses, simulator containers, Ollama, the experiment orchestrator, the Environment
Verifier, the offline evaluator, and the future Attacker Controller.

At N0, `HD1.decoy_capable = true` is future capability metadata only; **`HD1 active deception = false`**
— HD1 is modeled identically to a Mission Drone. HD1 does not behave differently merely because it will
later become a Honeydrone.

## Graph layers (four distinct, time-varying)

- **G_phy(t) = (V, E_phy(t))** — physical reachability. An edge = two radios *can* exchange frames under
  the radio/PHY model (3D position, distance, TX power, path loss, interference, RX sensitivity,
  SNIR/PER). Trace: `fanet_link_trace`, `fanet_mobility_trace`.
- **G_neighbor(t) = (V, E_neighbor(t))** — recognized Ad Hoc neighbors. **Not identical to G_phy** (a
  reachable pair may not yet be symmetric neighbors). Trace: `fanet_neighbor_trace`.
- **G_route(t, d)** — selected next-hop/path toward destination `d`; may be directional. Trace:
  `fanet_route_trace`.
- **G_flow(t)** — actual mission/telemetry/attack/deception/control flows. Trace: `fanet_flow_trace`,
  `fanet_packet_trace`.

These are **not** collapsed into one generic node-edge graph.

## Forwarding policy and the HD1 non-relay invariant

MD1–MD4 forwarding **enabled**; HD1, ATT, GCS forwarding **disabled** by default.

**Hard requirement:** HD1 must never be a required transit node for normal Mission traffic. Normal
Mission reachability must survive **HD1 removal / isolation / failure**. This prevents the Honeydrone
from gaining apparent benefit merely by being a necessary relay (schema-enforced:
`fanet_scenario.hd1_required_relay = false`).

## Topology scenario family

### T0 — Pod Isolation Baseline
`MD1 MD2 MD3 MD4 HD1` with **no** inter-pod FANET edges. Reference against the completed A3 isolation
runtime. **Not a FANET scenario** (no links).

### T1 — GCS-Centric Star
Every UAV is a one-hop GCS neighbor: edges `GCS–MD1`, `GCS–MD2`, `GCS–MD3`, `GCS–MD4`, `GCS–HD1`.
Single-hop baseline; **no multi-hop claim**.

### T2 — Relay Chain
`GCS – MD4 – MD3 – MD2 – MD1`, with `HD1` hanging off `MD1` (leaf, not a relay), `ATT` at the edge.
Hop-count / relay-dependence stress. HD1 remains a non-relay leaf.

### T3 — Diamond / Partial Mesh (primary research topology)
Initial undirected physical/neighbor adjacencies:
`ATT–MD1, ATT–HD1, MD1–MD2, HD1–MD2, MD2–MD3, MD2–MD4, MD3–MD4, MD3–GCS, MD4–GCS`.
Provides multi-hop, route redundancy, similar initial accessibility for MD1 and HD1, and normal routes
that do **not** require HD1 forwarding. This is the primary candidate for N1.

### T4 — Clustered Swarm
Cluster-head/relay topology as a sensitivity scenario. **No cluster-management protocol is claimed** to
exist yet.

### T5 — Dynamic Formation
A sequence of controlled 3D formation changes causing link degradation, neighbor change, route repair,
and alternative-path selection.

### T6 — Partition / Rejoin
One or more relay departures producing temporary partition → alternative route (if available) →
reconnection.

## Mobility phases (staged; random mobility is not first)

`M0` Static → `M1` Quasi-static waypoint changes → `M2` Controlled formation transition → `M3`
Partition and rejoin → `M4` Bounded stochastic mobility. Initial N1 begins with **M0 then M1**; random
mobility is not the first acceptance test.

## FANET characteristics N1 will validate

Ad Hoc operation without an access point; multi-hop packet delivery; 3D movement; time-varying physical
adjacency; time-varying neighbor relationships; route establishment/repair/alternative-path selection;
temporary partition and rejoin; relay load distribution; mission-traffic continuity; **HD1 non-relay
invariance**. Simple container reachability / Docker routing is **not** FANET evidence.

## Routing-protocol boundary

- **Runtime FANET routing target = OLSR** (unless changed by a later ADR).
- **Initial OMNeT++/INET validation routing = a protocol actually available and pinned in the chosen
  INET version.** If initial N1 uses AODV/DSDV/DYMO/GPSR, it validates FANET *mechanics* and is **not
  protocol-identical to the intended OLSR runtime** — this must be reported honestly (recorded per
  record in `routing_protocol`). Any OLSR simulation extension must later be version-pinned, its source
  provenance recorded, and separately validated. N0 does **not** select the protocol; N1 selects it
  from what the pinned INET actually provides and documents why.

## Traffic classes (defined, not implemented)

`mission_control`, `mavlink_telemetry`, `mission_upload`, `gcs_command`, `swarm_coordination`,
`attacker_recon`, `attacker_exploit`, `honeydrone_decoy_response`, `honeytoken_artifact`.

For each, N1 will specify: source roles, destination roles, protocol abstraction, packet-size
distribution, send interval/rate, priority, reliability requirement, and correlation identifiers.
Numerical rates are **not** invented — placeholders are `TBD_MEASURED` / `TBD_PILOT` until empirical or
literature support exists.

## Metric families (kept separate)

- **Graph/connectivity:** neighbor degree, connected-component count, largest-component size, GCS
  reachability, link lifetime, partition duration.
- **Routing:** hop count, route-discovery time, route-convergence time, route changes, path stretch,
  routing control overhead.
- **Packet/network:** PDR, end-to-end delay, jitter, throughput, retransmissions, packet drops by
  reason, hop-weighted bytes.
- **Mission/swarm:** Mission PDR, GCS command-path availability, mission-service availability,
  operational-UAV ratio, swarm mission survivability.
- **Cost domains (never combined):** LLM token cost, network packet overhead, CPU/GPU cost, wireless
  energy are separate measures.

## Trace schemas and correlation contract

Schemas (JSON Schema draft 2020-12) under [`schemas/`](schemas/): `fanet_node`, `fanet_scenario`,
`fanet_mobility_trace`, `fanet_link_trace`, `fanet_neighbor_trace`, `fanet_route_trace`,
`fanet_packet_trace`, `fanet_flow_trace`. Correlation keys join the DVD runtime and the FANET
simulation: `run_id`, `episode_id`, `simulation_run_id`, `scenario_id`, `seed`, `timestamp`, `node_id`,
`flow_id`, `trace_id`.

## Offline coupling architecture (initial)

```text
DVD Multi-UAV Runtime  --(application + episode events)-->  [ Offline Correlator / Evaluator ]
OMNeT++/INET           --(mobility, link, neighbor, route, packet, flow traces)-->  joins on
                          run_id / episode_id / scenario_id / trace_id / flow_id
```

The coupling is **offline trace-coupled validation**. **No real-time co-simulation** in N0 or initial
N1. The DVD containers do **not** currently communicate through the OMNeT++ FANET, and N0 does not claim
they do.

## Animation boundary

Animation is deferred until after N1 packet and state traces exist. Future animation requires the
mobility, physical-link, neighbor, routing, and packet traces plus application/runtime events. **PCAP
alone is insufficient** for 3D position, neighbor state, routing state, link-failure cause, or formation
evolution. Animation is a replay/visualization artifact, **not** primary experimental evidence.

## Observational-equivalence note (future attack/deception model — not an N0 metric)

If, for every allowed attacker action and history,
`P(observation | Mission Drone, action, history) = P(observation | Honeydrone, action, history)`,
the two node types are observationally equivalent in the modeled action space. The research does **not**
claim perfect indistinguishability; the actual target is comparable initial attack surface,
cross-surface consistency, temporal consistency, sustained plausibility under sequential active probing,
and behavioral redirection toward the decoy path. This belongs in the future model, not N0.

## Attacker/deception terminology (future; NOT implemented, MCP excluded)

Future attacker state uses **Evidence History**, an **Evidence-Conditioned Attacker Belief State** (a
structured belief over each observed node's latent role, operational value, compromise feasibility,
deception suspicion, and attack progress, conditioned only on attacker-visible evidence), a
**Target-Value Estimate**, **Attack Progress**, and a **Current Plan**; an optional **Attack Knowledge
RAG**; **strict JSON actions**; and a **deterministic action validator/executor**. The term **"World
Model" is removed** — the belief state is not a learned simulator of FANET dynamics. Future Honeydrone
terminology: Stateful UAV Store, Deception RAG, Deception LLM, Protocol Validator, Temporal Consistency
Validator, Context-aware Honeytoken, Decoy GCS/Mission State. **MCP is excluded** from the architecture.
