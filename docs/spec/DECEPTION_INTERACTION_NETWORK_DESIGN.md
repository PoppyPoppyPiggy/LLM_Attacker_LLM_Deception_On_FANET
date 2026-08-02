# Deception interaction network — design (not built)

DVD-1, 2026-07-31. Design only; no network is created in this stage.

## Principle

```
Attacker ──► dedicated deception interaction network ──► five companion computers only
```

The attacker reaches only the companion HTTP entry surface of five aliased UAVs, and nothing
else. `bootstrap-mgmt` is NOT handed to the attacker as-is.

## What the attacker must not see

Real container names, `md1..md4`, `hd1`, SYSID, ground-truth role, the per-drone backplane
(10.31.x), flight-controller IPs, simulator IPs, the GCS evaluator interface, the mission-agent
UDP/14601, and the docker socket.

## Aliases

The attacker sees only `uav-01 … uav-05`. The alias→platform map is **evaluator-only** and
**seed-randomised per episode**, so `uav-03` is not always HD1. This composes with the existing
evaluator role manifest (`config/evaluator/deception_node_roles.json`) from FANET-0R.

## Exposed endpoints

Only the entry surface selected in this audit: the companion **HTTP 3000** surface (and,
if the study chooses, RTSP 554 for the banner). **Not** exposed: MAVLink 5760, simulator 8000,
the GCS, 14601, the backplane, docker.sock, SSH 22.

The internal peer IPs that `/telemetry/udp-destinations` currently returns (10.13.0.x,
10.31.250.1) are infrastructure-revealing; the attacker-facing network must alias or rewrite
them, or the response must be normalised, before that endpoint is exposed.

## Parity requirement carried into the network

Because the five companions are byte-identical, the network must not add any per-node
distinguisher — no differing hostname banner, TLS cert, latency shim or header injection.
Reverse-proxy or NAT config must be identical for all five aliases. Any HD-specific behaviour
belongs to the deception responses and decoy assets (next stage), never to the transport or
the initial surface.

## Not built here

No network, proxy, alias map or NAT is created in this stage. This document fixes the design
so the next stage can implement it without re-litigating exposure decisions.
