# CLAUDE.md — project guidance

A research testbed for **FANET-mediated** LLM-attacker ↔ Honeydrone interaction
on a Damn-Vulnerable-Drone (DVD) UAV testbed, with an OMNeT++/INET FANET and
off-board Ollama inference. The repository was reset to a clean foundation on
2026-07-31. Start by reading `README.md` and `docs/spec/FOUNDATION.md`.

## Non-negotiable rules
1. **Never restore or import the removed prior implementation.** It is gone from
   the repo (external backup only). New code lives only under `src/fanet_honeydrone/`.
2. **FANET is the medium, not an oracle.** A request AND its response must both
   traverse the OMNeT++/INET FANET. Never implement the FANET as a
   reachability gate.
3. **DVD runs only on delivery.** Call a DVD/Honeydrone service only after the
   request actually arrives at the UAV endpoint.
4. **Response loss ⇒ timeout only.** If the response is not delivered, the
   attacker observes a timeout — even if the service executed. Request-loss,
   response-loss, and service failure are distinct and never merged; a network
   loss is never a deception success.
5. **Verify the FANET–DVD bridge first.** Do not build the attacker or Honeydrone
   behaviour until the bidirectional bridge is designed and validated
   (`docs/spec/FANET_DVD_BRIDGE.md`).
6. **Success is judged by environment state**, never by an LLM/HTTP self-report.
7. **The attacker selects only registered atomic actions** — never free-form
   commands, shells, URLs, or packets.
8. **No fabricated results.** No performance numbers before real runs exist; mark
   things `STATIC ONLY` / `NOT RUN` honestly.
9. **Keep it minimal.** No general EventQueue, no CTMC/SMDP, no speculative
   abstraction. One sequential simulation-time runner.
10. **Upstream DVD stays pristine** (`upstream/Damn-Vulnerable-Drone`, pinned) —
    change it only via `dvd/overlay` / `dvd/patches`.

## Terminology & time (frozen)
See `docs/spec/TERMINOLOGY.md`. Key points: `t` = simulation time; `n` = action
index (not time); LLM wall-clock latency is a cost metric that never advances
`t`; `t_{n+1} = t_n + Delta t_n`. No fixed turn horizon. Lure states L0/L1/L2
transition only on the attacker's verified follow-up actions, never on the
defender LLM.

## Environment facts (2026-07-31)
- OMNeT++/INET is **not installed** here → OMNeT work is `STATIC ONLY`.
- Docker is present; DVD is `STATIC ONLY` until explicitly run.
- Ollama is reachable at `127.0.0.1:11434`; target models `qwen2.5:14b` and
  `qwen2.5:0.5b` are not yet pulled (`qwen2.5:7b`/`32b` are).

## Commands
`make test`, `make compile`, `make ollama-check`, `make omnet-info`, `make dvd-info`.
