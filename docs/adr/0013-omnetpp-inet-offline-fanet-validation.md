# ADR 0013 — OMNeT++/INET as an Offline FANET Validation Track

- Status: **Accepted**
- Date: 2026-07-22
- Deciders: N0 — FANET Scenario and Graph Model Definition
- Related: [`0001-network-backend.md`](0001-network-backend.md),
  [`0012-dvd-runtime-overlay.md`](0012-dvd-runtime-overlay.md),
  [`../FANET_SCENARIO_AND_GRAPH_MODEL.md`](../FANET_SCENARIO_AND_GRAPH_MODEL.md),
  [`../schemas/`](../schemas/)

## Context

The DVD Multi-UAV runtime (A3) now runs five isolated ordinary UAV pods (MD1–MD4 + HD1) with unique
ground-truth MAVLink SYSIDs. Their pod-internal Docker networks (`10.31.x.0/24`) are control-plane
isolation networks — **not** a FANET. The research requires a real FANET model (Ad Hoc, multi-hop,
3D mobility, dynamic adjacency, route repair, partition/rejoin, mission survivability) that the current
Docker bridge cannot provide, and the host (WSL2) currently lacks `mac80211_hwsim`, blocking real
Mininet-WiFi wireless FANET. We must define how the FANET is modeled and validated without overclaiming.

## Decision

1. **Use OMNeT++/INET as the FANET validation track.** It provides the radio/PHY, mobility, MANET
   routing, and packet-level modeling the Docker cyber-range cannot, and produces per-event scalar/vector
   traces suitable for offline evaluation.
2. **The current pod networks are NOT a FANET.** `10.31.x` are internal control/runtime isolation
   networks; Docker bridge reachability is never reported as FANET evidence. The FANET is a separate
   modeled data/mission network with its own logical addresses (`10.20.0.x`) and node set
   `{GCS, MD1..MD4, HD1, ATT}`; Decoy VIP `10.20.0.250` is a service address, not a graph vertex.
3. **Offline trace coupling first — no real-time co-simulation** in N0 or initial N1. The DVD runtime
   emits application/episode events; OMNeT++/INET emits mobility/link/neighbor/route/packet/flow traces;
   an offline correlator joins them on `run_id`/`episode_id`/`scenario_id`/`trace_id`/`flow_id`.
4. **Separate graph layers.** `G_phy`, `G_neighbor`, `G_route`, `G_flow` are modeled and traced
   distinctly (physical reachability ≠ neighbor recognition ≠ routing ≠ flows); they are never collapsed.
5. **Multiple topology families are required** (T0 isolation baseline, T1 star, T2 chain, T3
   diamond/partial-mesh [primary], T4 clustered, T5 dynamic formation, T6 partition/rejoin) so results
   are not generalized from a single topology, and mobility is staged (M0 static → M1 quasi-static →
   … → M4 bounded stochastic) rather than starting from random mobility.
6. **Routing-protocol identity is reported honestly.** The runtime FANET routing target is OLSR (unless
   a later ADR changes it), but initial INET validation uses a protocol actually available and pinned in
   the chosen INET version; if that is not OLSR (e.g. AODV/DSDV/DYMO/GPSR), records state explicitly that
   FANET *mechanics* are validated and the protocol is **not** identical to the OLSR runtime. Any OLSR
   extension is later version-pinned, provenance-recorded, and separately validated. N0 does not select
   the protocol.
7. **HD1 non-relay invariant.** Normal Mission reachability must survive HD1 removal/isolation/failure;
   HD1 is never a required transit node (schema-enforced). HD1 is modeled identically to a Mission Drone
   at N0 (no deception).

## Consequences

- FANET results are producible and honest without a wireless host driver; the Docker runtime and the
  OMNeT++ model are coupled offline, keeping the DVD foundation frozen and unchanged.
- Trace schemas (`docs/schemas/fanet_*.schema.json`) fix the correlation contract now, so N1 output is
  joinable with DVD runtime episodes and later attacker/deception logs.
- Animation is deferred: it is a replay artifact requiring the full trace set (PCAP alone is
  insufficient), not primary evidence.
- Real-time co-simulation, if ever needed, is a separate future ADR.

## Alternatives considered

- **Docker bridge / overlay as "FANET"** — rejected: no radio/mobility/multi-hop semantics; would be a
  false FANET claim.
- **Mininet-WiFi now** — blocked: WSL2 lacks `mac80211_hwsim`; revisit if the host is remediated.
- **Real-time DVD↔OMNeT++ co-simulation first** — rejected for N0/N1: high coupling risk and complexity;
  offline trace coupling is sufficient to validate FANET mechanics and mission survivability first.
- **Single topology** — rejected: violates the "do not generalize a single topology" rule; a scenario
  family is required.
