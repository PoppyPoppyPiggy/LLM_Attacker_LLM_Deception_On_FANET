# 0014 — Deterministic Impairment Replay Before Live OMNeT++ Network-in-the-Loop

- Status: Accepted
- Date: 2026-07-22
- Context phase: N1-3 (Deterministic FANET Impairment Replay)
- Supersedes/relates: [0013](0013-omnetpp-inet-offline-fanet-validation.md) (offline OMNeT++/INET
  FANET validation), builds on N1-2 (`docs/N1_2_DVD_GPS_MOBILITY_REPLAY.md`).

## Context

N1-1/N1-2 established the FANET analysis Level 1: a real DVD/ArduPilot trajectory replayed
offline through OMNeT++/INET, producing normalized traces (link/neighbor/route/flow/packet +
run manifest). We now need Level 2: convert those OMNeT++ results into a **deterministic,
time-indexed impairment schedule** that can be replayed against the **actual DVD runtime
application traffic**, so later S0–S4 / H0–H4 attack/deception baselines all experience the
**same** mobility, seed, link availability, delay, jitter, loss, and bandwidth conditions.

Two questions had to be decided before writing runtime code:

1. **Live vs. offline coupling.** Should the DVD runtime be impaired by a live OMNeT++
   co-simulation (Network-in-the-Loop, `RealTimeScheduler`/TAP/TUN), or by a pre-computed
   schedule replayed without OMNeT++ running?
2. **Injection mechanism.** `tc/netem` (kernel qdisc) vs. a research-owned application-layer
   impairment proxy.

## Decision 1 — Offline deterministic schedule, not live co-simulation

The main experiment replays a **pre-computed schedule**; OMNeT++ does **not** run while the DVD
runtime is impaired. Rationale:

- **Reproducibility.** A frozen schedule (fixed windows + parameters + recorded seed and source
  hashes) makes every baseline condition byte-comparable. A live co-sim reintroduces
  wall-clock/scheduler nondeterminism into the very control we want held constant.
- **Separation of authority.** ArduPilot SITL remains the trajectory authority; OMNeT++ is the
  network-consequence simulator; the schedule is the *frozen record* of that consequence. The
  runtime impairment layer consumes the record and never feeds anything back to the flight
  controller or to OMNeT++.
- **Safety and cost.** No TAP/TUN, no `RealTimeScheduler`, no emulation bridge, no OMNeT++
  process co-resident with the live pods.

Live OMNeT++ Network-in-the-Loop is reserved for a later, explicitly-scoped **representative
end-to-end validation** (FANET analysis Level 3), not the main matched-baseline experiment.

## Decision 2 — Research-owned deterministic impairment proxy (Option B), not tc/netem

The runtime injection mechanism is a **research-owned, typed UDP impairment proxy** with a
PRNG seeded from the schedule's `network_seed`. `tc/netem` is documented as the future
higher-fidelity (Level 3) mechanism but is **not** implemented in N1-3.

| Criterion | tc/netem (A) | Research proxy (B) | Winner |
|---|---|---|---|
| Seed-reproducible per-packet realization (§4) | netem PRNG not seedable in stock iproute2 | PRNG seeded from `network_seed` | **B** |
| Safe cleanup / no residual host state (§12) | qdisc/filter state, host-route risk on WSL2 | process teardown only; never touches kernel/routes/qdisc | **B** |
| Logical-node mapping (§10) — current pods are not the final shared FANET GCS/ATT | interface-bound, needs a mapping shim anyway | mapping is the proxy's endpoint table (natural fit) | **B** |
| Structured event logging (§14) | external tooling | native, per-window | **B** |
| Fidelity to arbitrary real traffic | kernel-level, all protocols | UDP datagram relay (fits MAVLink UDP); TCP is future | A |

The only axis where A wins is raw fidelity; N1-3's V1–V5 validation measures logical-flow PDR,
delay, jitter, and timeout behavior, for which a UDP relay is sufficient. The **determinism**
requirement of §4 is dispositive: impairment *parameters* come from the schedule, and the
per-packet loss/jitter *realization* is a stochastic process **seeded from `network_seed`**, so
a replay is bit-reproducible given the same schedule — a property stock netem cannot offer.

## Honesty constraints carried into the implementation

- **No invented radio measurements.** The N1-1/N1-2 source is unit-disk: `snir` and
  `packet_error_rate` are `null`. Derived schedules (I1/I2/I3) therefore carry only what is
  actually derivable — `link_up`, `route_available`, and `loss_probability = 1.0` on a down
  link — and leave `delay_ms`/`jitter_ms`/`bandwidth_kbps` **null (unavailable)** on up links,
  never silently zeroed (§8). Configured magnitudes appear **only** in the I4 synthetic
  validation scenario, which is labelled `derived_validation_scenario`, never presented as
  measured.
- **Direct-link vs end-to-end.** The schema records both `source_link_state` (per-hop) and
  `source_route_state` (end-to-end). The initial proxy applies impairment at the **logical
  source→destination flow** (end-to-end) because per-hop enforcement across the current
  pod-local runtime is not yet practical; this abstraction is stated explicitly, not hidden.
- **Allowlist + dry-run + explicit cleanup** are mandatory before any live application, and a
  standalone emergency cleanup tool is provided.

## Consequences

- New static artifacts (all overlay/research-owned; upstream untouched): schedule JSON schema,
  deterministic generator, schedule validator, dry-run-capable proxy, emergency cleanup tool,
  logical-pair mapping/allowlist config, contract tests, phase doc.
- The impairment proxy never becomes a required relay and never touches HD1's role (§11/§17).
- Generated schedules and replay logs are gitignored under `artifacts/impairment/`.
- A later ADR is required before introducing tc/netem or live OMNeT++ Network-in-the-Loop.
