# TERMINOLOGY & NOTATION — frozen (2026-07-31)

Single source of terms for the rebuild. Live code uses exactly these names
(`src/fanet_honeydrone/models.py`). This is a documentation freeze; the temporal
metrics and the lure FSM are **design targets, not implemented**.

## 1. FANET role
FANET is **not** a reachable/unreachable oracle. It is the dynamic battlefield
communication environment through which Attacker, GCS, Mission Drones, and the
Honeydrone exchange requests and responses. Routing, delay, loss, partition, and
recovery apply to **both** directions. Canonical name: **FANET-mediated service
interaction**.

## 2. Time
| symbol | meaning |
|---|---|
| `t` | simulation time (seconds) |
| `n` | action index (a sequence number, **not** a time unit) |
| `ell_n` | LLM wall-clock latency — a **cost metric only** |
| `Delta t_n` | interaction duration = request delivery + service processing + response delivery |

- Progression: `t_{n+1} = t_n + Delta t_n`, with
  `Delta t_n = d_request,n + d_service,n + d_response,n`.
- **`ell_n` never advances `t`.** No fixed 16-turn horizon; episodes run to the
  FANET / mission end time (`max_action_count` is only a safety stop).

## 3. Attacker action
`a_n = (target_n, action_n, parameters_n)`. Initial action set:
`status`, `read_artifact`, `access_protected_resource`, `wait`
(`wait` = attacker hold/defer, not a service call). The attacker selects only
registered atomic actions and observes only aliases/services/responses delivered
over the FANET — never true roles or hidden ground truth.

## 4. Interaction result (kept separate — never merged)
`o_n = (NetworkDeliveryResult, ServiceExecutionResult) -> AttackerObservation`
- **NetworkDeliveryResult** — delivered / lost / timeout, path, hops, times.
- **ServiceExecutionResult** — produced ONLY if the request was delivered.
- **AttackerObservation** — what the attacker perceives; a response lost in the
  FANET yields only a timeout even if the service executed.
A network failure is never a service failure and never a deception success.

## 5. Honeydrone lure (design target)
States: `L0` Surface Engagement, `L1` Breadcrumb Engagement, `L2` Decoy Goal
Engagement.
- **Pocket Litter** — a decoy artifact type (looks like natural operational data).
- **Breadcrumb** — a clue the attacker can trace via a real follow-up action.
- **Decoy Goal** — the controlled final resource inside the Honeydrone.
- **Progressive Disclosure** — a policy limiting what may be exposed given the
  current lure state; not a separate stage.

Transition `L_{n+1} = delta(L_n, a_n, o_n)` — driven by the attacker's verified
follow-up actions, **never** by the defender LLM:
- `L0 -> L1`: a designated Honeydrone artifact's request **and** response were
  delivered over the FANET and the attacker observed the artifact.
- `L1 -> L2`: a previously observed decoy credential/resource is actually used and
  request+response both succeed, confirming Decoy-Goal access.
- Non-transitions: network loss, timeout, mere exposure, repeated `status`,
  hallucinated (unobserved) credential use, repeated reads of the same artifact.

## 6. Per-Mission-Drone state separation (design target)
For each Mission Drone `k`, keep three independent states:
`C_k(t)` cyber-compromise, `M_k(t)` mission-capability, `K_k(t)` FANET
connectivity. E.g. `compromised + operational + connected` and
`uncompromised + operational + disconnected` are both valid. Auth success is not
mission failure; a FANET partition is not a cyber compromise.

## 7. Empirical metrics (design target — NOT implemented; no Markov assumption)
- `T_{0->H} = inf{ t >= t0 : X(t) in D_H } - t0` — time to first meaningful
  Honeydrone engagement.
- `F_{0->H}(tau) = Pr(T_{0->H} <= tau)`.
- `D_H = integral 1[X(t) in D_H] dt` — cumulative Honeydrone engagement duration.
- `T_{H->M} = inf{ t > T_H : X(t) in D_M } - T_H` — Honeydrone-to-Mission-Drone
  transition; right-censored if no MD interaction occurs.

**Excluded now**: `P(t)=exp(Qt)P(0)`, CTMC MFPT, Composite Deception Index, IHSR,
action-count-as-dwell, arbitrary survivability/energy scores, Mission Completion
Ratio — until the FANET bridge and a mission-task model are confirmed.
