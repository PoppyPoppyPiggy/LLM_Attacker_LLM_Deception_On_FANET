# FANET Honeydrone testbed

A research testbed for a **FANET-mediated** attacker ↔ Honeydrone interaction:
an LLM attacker and a stateful Honeydrone exchange service requests and responses
that actually traverse an OMNeT++/INET FANET, on top of a Damn-Vulnerable-Drone
(DVD) UAV testbed, with off-board LLM inference via Ollama.

This repository was reset to a clean foundation on 2026-07-31 (prior research
code was removed; an external safety backup exists outside the tree).

## Layout
| Path | What |
|---|---|
| `simulators/omnetpp/fanet/` | Real OMNeT++/INET FANET project (7 nodes GCS/MD1–4/HD1/ATT, AODV, `10.20.0.0/24`) |
| `upstream/Damn-Vulnerable-Drone/` | Pinned DVD submodule (`d757a31…`) |
| `dvd/` | DVD runtime overlay / patches / compose |
| `src/fanet_honeydrone/` | New Python skeleton (this rebuild) |
| `tests/` | Skeleton tests |
| `configs/` | `models.yaml` (Ollama), `system.yaml` (topology) |
| `docs/spec/` | Foundation, terminology, FANET–DVD bridge design |
| `docs/schemas/` | FANET trace schemas (used by the OMNeT scripts) |

## Current status (updated 2026-08-01 — see `docs/spec/EXPERIMENT_FREEZE.md`)
- **The original top-level skeletons still raise `NotImplementedError`**
  (`attacker.py`, `honeydrone.py`, `dvd_adapter.py`, `fanet_bridge.py`, `runner.py`),
  but the implemented work lives in `src/fanet_honeydrone/deception/` (attacker,
  four defender conditions C0–C3, BM25 RAG, shadow state, validator, metrics) and its
  runners under `scripts/deception/`. The lure FSM was intentionally retired in favour
  of continuous interaction; the FANET↔DVD bridge is **not** implemented.
- **Primary experiment = System A** (real-DVD closed loop); System B (in-process
  benchmark oracle) and `component_eval` are secondary. See the freeze doc.
- **OMNeT — RUNNABLE** (corrected): OMNeT++ 6.0.3 + INET 4.5 are installed/built; the
  FANET project runs in Cmdenv. The FANET is used as an offline, one-way mission-traffic
  analysis (feasibility), not as the attacker/DVD medium.
- **DVD — Docker present**; companion containers are exercised only by System A pilots.
- **Ollama — reachable**; `qwen2.5:14b` (attacker) and `qwen2.5:0.5b` (defender) are
  **present locally** (Q4_K_M), plus `nomic-embed-text`. Inference is **off-board**.

## The target invariant (FANET-mediated service interaction)
A request is injected into the FANET → routed over the current topology →
the DVD service runs **only if it is delivered** → the result is sent back over
the FANET → the attacker observes it **only if the response is delivered**,
otherwise a timeout. Request-loss ≠ response-loss ≠ service failure ≠ deception
success. The reachability-gated shortcut ("check reachable, then call DVD
directly") is **forbidden**. Feasibility and required OMNeT modules:
`docs/spec/FANET_DVD_BRIDGE.md`.

## Not implemented yet
The **FANET↔DVD bridge** (`fanet_bridge.py`/`dvd_adapter.py`/`runner.py` still raise
`NotImplementedError`), so the closed loop is not FANET-mediated; cyber→network coupling
and mission/energy models are absent. The staged lure FSM was retired by design. Attacker
decision policy, Honeydrone response, and RAG **are** implemented in
`src/fanet_honeydrone/deception/`. Remaining bridge work is gated on selecting a bridge
architecture and is optional (Units 10–11) — see `docs/spec/EXPERIMENT_FREEZE.md` and
`docs/spec/FOUNDATION.md` §7.

## Commands
See the `Makefile` (`make test`, `make compile`, `make ollama-check`,
`make omnet-info`, `make dvd-info`).
