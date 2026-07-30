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

## Current status (2026-07-31)
- **Skeleton only.** `models.py` and `ollama_client.py` are implemented; the
  attacker, Honeydrone, DVD adapter, FANET bridge, and runner are interfaces that
  raise `NotImplementedError`. No attacker prompts, no lure FSM, no RAG, no metrics.
- **OMNeT — STATIC ONLY**: OMNeT++/INET is **not installed** in this environment;
  the project is verified by reading, not by running.
- **DVD — STATIC ONLY**: Docker is present; containers were not run.
- **Ollama — reachable**; `qwen2.5:7b`/`32b` present, the target `qwen2.5:14b`
  (attacker) and `qwen2.5:0.5b` (defender) are **not yet pulled**.

## The target invariant (FANET-mediated service interaction)
A request is injected into the FANET → routed over the current topology →
the DVD service runs **only if it is delivered** → the result is sent back over
the FANET → the attacker observes it **only if the response is delivered**,
otherwise a timeout. Request-loss ≠ response-loss ≠ service failure ≠ deception
success. The reachability-gated shortcut ("check reachable, then call DVD
directly") is **forbidden**. Feasibility and required OMNeT modules:
`docs/spec/FANET_DVD_BRIDGE.md`.

## Not implemented yet
Attacker decision policy, Honeydrone response/lure/RAG, the FANET↔DVD bridge,
time-based metrics, mission/energy models. Implementation is gated on selecting a
bridge architecture and obtaining an OMNeT 6 + INET host — see
`docs/spec/FOUNDATION.md` §7.

## Commands
See the `Makefile` (`make test`, `make compile`, `make ollama-check`,
`make omnet-info`, `make dvd-info`).
