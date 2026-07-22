# 0015 — ATT Runtime as a Research-Owned Host Process (not a UAV Pod)

- Status: Accepted
- Date: 2026-07-22
- Context phase: N2-1 (ATT Runtime Node)
- Relates: ADR 0014 (deterministic impairment replay), spec §6 attacker terminology, CLAUDE.md
  canonical registry (`attacker/`).

## Context

N1-3 deferred "ATT-originated live-flow validation" because no attacker runtime node existed. N2-1
builds a minimal ATT node that generates real bounded traffic toward MD1/HD1 and records structured
observations, so N1-3 impairment can be validated on real ATT flows. Two deployment forms were
possible: (a) a Docker container modeled on the five-pod template, or (b) a research-owned host
process.

## Decision

**ATT is one research-owned host process** (`attacker/att_runtime.py`), not a UAV pod.

- ATT is **not** a UAV: it must contain no Flight Controller, SITL, MAVProxy GCS, or Simulator
  Stage Controller. Reusing the pod template would drag all of these in and duplicate the pod
  compose (forbidden). A host process is the smallest thing that produces reproducible live
  traffic and a clean logical-pair mapping.
- A host process binds directly to the pod bridge gateways (`10.31.<octet>.1`) that the N1-3
  impairment proxy already uses, so ATT flows traverse the **existing** deterministic proxy with no
  new networking machinery. (V3/V5 already proved the host↔gateway↔pod path.)
- Cleanup is trivial and safe: stop the process; it holds no kernel/qdisc/route/container state.

## Logical vs. runtime identity

The ATT **logical FANET identity** is fixed and distinct from its runtime host address:

```
node_id = ATT   fanet_ip = 10.20.0.200   forwarding_enabled = false   mavlink_sysid = null
```

The runtime binds pod-local control-net addresses (`10.31.x`) and a loopback HTTP control port.
`10.20.0.200` is the logical graph identity for later FANET analysis; it is never equated with the
Docker control-plane address.

## Flow model

ATT flows reuse the N1-3 impairment pair proxy (ADR 0014):

- `probe_endpoint` — ATT sends a tagged datagram to the pair's proxy listener; the proxy forwards
  it to ATT's sink. A round-trip that measures the ATT→target path; a partition window drops it →
  timeout. Needs no target cooperation.
- `query_telemetry` — ATT observes the target's real telemetry, teed to ATT through the same proxy
  via the companion `/add-udp-destination` API (does not disturb the GCS control path).
- `wait_observe` — passive observation window.

## Consequences

- New research-owned dir `attacker/` (CLAUDE.md canonical for Attacker), authorized by this ADR.
- No belief/planning/LLM/RAG/deception in N2-1 — observations only (spec §6, later N2 phases).
- ATT exposes no arbitrary shell/URL/port/raw-packet/host-FS/Docker-socket; only registered actions
  against an explicit Target Registry.
- The impairment mapping's ATT pairs point their upstream at the ATT sink; `live_source` flips to
  true (was false in N1-3). Generated observations live under gitignored `artifacts/attacker/`.
