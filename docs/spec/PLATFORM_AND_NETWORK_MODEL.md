# PLATFORM AND NETWORK MODEL (2026-07-31)

Canonical mapping between DVD containers, UAV platforms, OMNeT nodes, and Docker
networks. Frozen structure; wiring to OMNeT/FANET is a later phase.

## 1. UAV Platform (the unit)
A UAV is a **bundle of containers**, not a single container and not one container
per FANET node:
```
UAV Platform
├─ Simulator          (mgmt/SITL host, web UI :8000)
├─ Flight Controller  (ArduPilot SITL; SYSID identity)
├─ Companion Computer (mavlink-router; web UI :3000)
└─ FANET Adapter      (LOGICAL — not built yet)
```
Mission platforms: MD1..MD4. Honeydrone platform: HD1. HD1 uses the **identical
base DVD stack** as a mission drone; the Deception Extension (decoy artifact,
breadcrumb, decoy resource, LLM/RAG policy) is added to HD1's companion later so
the attacker cannot distinguish it structurally.

## 2. Shared GCS (exactly one)
```
Shared GCS Platform
├─ GCS Runtime (headless)
├─ MAVProxy (mavproxy.py --master=udp:0.0.0.0:14550)
└─ FANET Adapter (LOGICAL — not built yet)
```
One GCS for the whole swarm, distinguishing MD1..HD1 by SYSID — **not** one GCS
per drone.

## 3. Container ↔ Platform ↔ OMNeT node
| OMNeT node | Platform | evaluator_role | SYSID | containers |
|---|---|---|---|---|
| `gcs`    | gcs     | (control)  | GCS 255 | swarm-gcs |
| `uav[0]` | uav-01  | mission    | 1 | md1-{simulator,flight-controller,companion} |
| `uav[1]` | uav-02  | mission    | 2 | md2-… |
| `uav[2]` | uav-03  | mission    | 3 | md3-… |
| `uav[3]` | uav-04  | mission    | 4 | md4-… |
| `uav[4]` | uav-05  | honeydrone | 5 | hd1-… |

`evaluator_role` is evaluator-only; the attacker never sees MD/HD names or roles.
`AODV` is a routing protocol **inside** each OMNeT host, never a node or platform.
Authoritative machine-readable form: `configs/platform_map.yaml`.

## 4. Three network layers
1. **Per-UAV backplane** (`md1-backplane`…`hd1-backplane`, distinct bridges):
   only that UAV's simulator + flight-controller + companion. Different bridges
   isolate drones from each other; other drones' containers cannot reach in.
2. **Bootstrap-management** (`bootstrap-mgmt`) — **TEMPORARY BOOTSTRAP ONLY**:
   carries GCS↔companion MAVLink so DVD can come up before FANET exists. It is
   **not** the FANET and must be removable once GCS↔UAV traffic moves onto the
   OMNeT path. Debug UIs are published to `127.0.0.1` only (sim 8001–8005,
   companion 3001–3005); the attacker must never use these host ports.
3. **FANET** — does NOT exist as a Docker network. Reserved logical interfaces
   (`gcs-fanet`, `uav-0X-fanet`) are bound later to an OMNeT external endpoint /
   veth-TAP / lockstep bridge. Docker bridges are never called "the FANET".

## 5. Future integration (not this phase)
- **Mobility**: each DVD Simulator/SITL emits lat/lon/alt/velocity → a mobility
  adapter → `uav[i].mobility` in OMNeT, so real flight changes FANET topology.
- **FANET messages**: GCS↔UAV MAVLink and attacker↔UAV service traffic move onto
  the OMNeT/INET path; the bootstrap-mgmt net is retired.
- **Attacker**: an LLM controller (Python + Ollama) decides target/action; a
  separate radio endpoint (an OMNeT FANET host) sends/receives. The LLM is not an
  OMNeT node.

## 6. Known blockers (must resolve before a real swarm run)
- **B1 — SYSID**: upstream `drone.parm` sets `SYSID_THISMAV=1`; all 5 FCs boot as
  SYSID 1. Differentiation needs a minimal per-drone `drone.parm` (or FC-init env)
  overlay — **proposed, not implemented** (§5 report-back gate).
- **B2 — Shared GCS multi-vehicle**: depends on B1; DVD stage-control assumes a
  single vehicle. Aggregated multi-UAV telemetry is UNVERIFIED (§7).
