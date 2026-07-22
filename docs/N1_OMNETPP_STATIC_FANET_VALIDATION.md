# N1-1 — Static OMNeT++/INET FANET Validation

Validates Ad Hoc multi-hop FANET **mechanics** for the N0 T3 topology using OMNeT++/INET, offline
(no DVD co-simulation). This is an **AODV-based validation baseline** — it is **NOT** the intended
OLSR runtime and does not claim OLSR equivalence. No calibrated radio, no attacker/deception. Model:
`simulators/omnetpp/fanet/`.

## Toolchain

| Component | Version | Source | Build |
|---|---|---|---|
| OMNeT++ | 6.0.3 (build 240223) | `/home/user/omnetpp-6.0.3` | prebuilt |
| INET | 4.5 | `/home/user/inet4.5` (`src/libINET.so`) | prebuilt |
| Compiler / OS | gcc/g++ 13.3.0 / Ubuntu 24.04 (WSL2), 32 cores | | |

Model is NED + ini only (no custom C++); INET's library is loaded at run time. OMNeT++ 6.0.3 + INET
4.5 is a compatible pinned pair (the host's available toolchain; the N1 handoff's 6.4/4.7 preference
was superseded by what is actually installed, per the failure-policy "use the installed equivalent").

## Model architecture

7 `AodvRouter` nodes (`AdhocHost` + AODV) — GCS, MD1–MD4, HD1, ATT — on a `UnitDiskRadioMedium`, with
`Ipv4NetworkConfigurator` assigning the N0 FANET identities and a `RoutingTableRecorder` capturing
route evolution. Pod-internal DVD components and the Decoy VIP are **not** radio nodes.

## T3 node coordinates (metres, z=50) and identities

| Node | FANET IP | SYSID | x | y | fwd |
|---|---|---|---|---|---|
| GCS | 10.20.0.1 | 255 | 300 | 600 | on |
| MD1 | 10.20.0.11 | 11 | 140 | 150 | on |
| MD2 | 10.20.0.12 | 12 | 300 | 300 | on |
| MD3 | 10.20.0.13 | 13 | 210 | 450 | on |
| MD4 | 10.20.0.14 | 14 | 390 | 450 | on |
| HD1 | 10.20.0.99 | 99 | 460 | 150 | on |
| ATT | 10.20.0.200 | — | 300 | 0 | on |

## Radio / AODV configuration

`AckingWirelessInterface` + `UnitDiskRadio`, `communicationRange=250m`, `interferenceRange=0`,
`ignoreInterference=true`, bitrate 2 Mbps — INET's own canonical AODV/unit-disk MANET validation
setup. This is a **controlled, deterministic validation radio** (reachability = position +
communicationRange), **not** calibrated 802.11 SNIR/path-loss hardware. AODV defaults (rreqRetries 2,
activeRouteTimeout default). The intended T3 edges (≤219 m) fall inside 250 m; non-edges (≥300 m)
fall outside — a clean separation verified by the geometry contract test.

## Forwarding policy and the HD1 relay question (corrected)

**Configured IP forwarding vs allowed research relay role are different things.** INET's AODV route
discovery requires IP forwarding **enabled** to function — disabling it (`forwarding=false`) breaks a
node's *own* delivery (empirically verified). So every node is **forwarding-capable** by INET
constraint. The research invariant is separate: *HD1 must not be a **required** relay for normal
Mission traffic.*

**Correction to an earlier over-claim:** HD1 is **not** a T3 leaf. In the N0 T3 adjacency HD1 has
**degree 2** (`ATT–HD1`, `HD1–MD2`) and sits on the **lower diamond branch** `ATT–HD1–MD2`, which is
an *alternative* path parallel to the direct `MD1–MD2` link. Therefore:

- **HD1 non-required relay — PASS** (authoritative): the `T3-M0-AODV-NO-HD1` config (HD1 off-air)
  delivers all Mission flows F1/F2/F3 in every seed. Mission connectivity does **not** depend on HD1.
- **Steady-state mission routing avoids HD1 — PASS**: route-table reconstruction (chaining AODV
  next-hops at t=20/30/40 s) gives Mission paths through the **top branch**
  `GCS↔MD3/MD4↔MD2↔MD1` — HD1 is never a steady-state Mission next-hop (`hd1_steady_state_mission_hop
  = false`, enforced by the result validator).
- **Strict HD1 non-transit — NOT guaranteed (honest limitation)**: a *mission-only* eventlog run
  (F1/F2/F3 only, ATT/HD1 apps disabled) shows HD1 forwarding a **minority** of Mission data packets
  (≈69 of GCS's ≈718 sends) during **transient AODV route discovery/repair** via the lower branch. In
  an AODV baseline HD1 cannot be guaranteed to carry *zero* Mission packets while remaining part of
  the T3 cycle. This is reported, not hidden. Enforcing strict non-transit would require either
  changing the T3 topology (making HD1 a genuine leaf, contradicting N0) or a custom routing-policy
  module (out of the N1-1 baseline scope) — deferred and documented.

Actual Mission packet-path evidence: `scripts/hop_path_from_eventlog.py` (per-node UDP-data forward
counts from the eventlog) and the route-chain `mission_paths_steady_state` in each run manifest.

## Traffic flows

| Flow | class | src→dst | note |
|---|---|---|---|
| F1 | mission_control | GCS→MD1 | downlink multi-hop |
| F2 | mavlink_telemetry | MD1→GCS | uplink multi-hop |
| F3 | mission_upload | GCS→MD2 | redundant branch (MD3/MD4) |
| F4a | attacker_recon | ATT→MD1 | edge reachability |
| F4b | attacker_recon | ATT→HD1 | edge reachability |

UDP; 512 B (mission) / 256 B (edge); 1 s / 2 s intervals; 10–40 s. Values are simulator-validation
parameters, not calibrated MAVLink rates (calibration deferred — `TBD_MEASURED`/`TBD_PILOT`).

## Seeds and recording

`repeat=3` → seeds 0,1,2 (recorded per trace). Native OMNeT++ `.sca` (app/MAC/IP scalars) + `.vec`
(end-to-end delay vectors) + `.rt` (routing-table recorder). Exported to six normalized JSONL traces
conforming to `docs/schemas/fanet_*` plus a `run_manifest.json`, under the gitignored
`artifacts/simulations/omnetpp/`.

## Results (executed; all three seeds validate)

Flow PDR per seed (received/sent):

| Flow | seed0 | seed1 | seed2 |
|---|---|---|---|
| F1 GCS→MD1 | 0.97 | 0.97 | 0.93 |
| F2 MD1→GCS | 0.59 | 0.52 | 0.69 |
| F3 GCS→MD2 | 0.96 | 0.93 | 0.64 |
| F4a ATT→MD1 | 1.0 | 1.0 | 1.0 |
| F4b ATT→HD1 | 1.0 | 1.0 | 1.0 |

All flows deliver every seed. F2/F3 PDR < 1 reflects AODV on-demand route discovery/repair latency
and re-discovery on route expiry (expected for reactive MANET routing on a sparse mesh) — reported
honestly, not smoothed.

## Graph-layer evidence

- **G_phy / G_neighbor:** `link_trace`/`neighbor_trace` — the 9 T3 edges are `up` (≤250 m), key
  non-edges (GCS-MD2, ATT-GCS, MD1-HD1, MD1-GCS) are `down`.
- **G_route:** `route_trace` (native AODV `RoutingTableRecorder`) — `GCS→MD1` next-hop is **MD4 then
  MD3** (multi-hop through the top mesh, route redundancy), never a 1-hop direct GCS-MD1 link.
- **G_flow:** `flow_trace`/`packet_trace` — telemetry/mission flows traverse the mesh (F1/F2/F3
  deliver end-to-end).

## HD1 evidence summary (removal + path)

- **Removal invariance (non-required relay) — PASS.** Config `T3-M0-AODV-NO-HD1` (HD1
  `communicationRange=0`, off-air): Mission flows F1/F2/F3 still deliver in all three seeds
  (F1 28–30/30, F2 15–16/29, F3 27/28). Mission traffic does not depend on HD1.
- **Steady-state Mission paths avoid HD1 — PASS.** F1 `GCS→MD4→MD2→MD1`, F2 `MD1→MD2→MD4→GCS`,
  F3 `GCS→MD4→MD2` (top branch; `MD3`/`MD4` alternate across seeds).
- **Strict non-transit — NOT guaranteed (AODV baseline).** HD1 forwards ≈69 Mission data packets
  transiently in a mission-only run (degree-2 lower-branch node, not a leaf). Reported honestly.

## Acceptance (N1-1)

Model builds/loads; T3+M0+AODV run; all five flows deliver across 3 seeds; six normalized traces
generated and schema-valid; multi-hop GCS↔MD1 route observed; **HD1 non-required-relay holds**
(removal test) and **steady-state Mission routing avoids HD1** (route-chain), while **strict HD1
non-transit is honestly reported as not guaranteed** in the AODV baseline; the T3 edges/non-edges
match geometry; 124 repo tests pass (109 prior + 15 N1-1 source-contract). Native OMNeT++ simulations
run successfully — this is not a source-test-only claim.

## Limitations

- **AODV, not OLSR** (runtime target). Validates FANET mechanics, not the OLSR protocol.
- **Unit-disk radio**, not calibrated 802.11 SNIR/path-loss. Deterministic reachability only.
- **M0 static** only. Mobility, link degradation, route repair, partition/rejoin are **N1-2+**.
- Offline; **no DVD co-simulation**. Packet trace is flow-level summary (native scalars), not
  per-hop per-packet — sufficient for N1-1 acceptance; finer packet tracing is future work.

## Next

**N1-2 — Quasi-static Formation Shift** (T3 + M1) — controlled link degradation, route repair,
alternative-path selection. See `docs/CLAUDE_HANDOFF_N1_2_MOBILITY.md`.
