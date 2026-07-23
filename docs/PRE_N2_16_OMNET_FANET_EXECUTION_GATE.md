# PRE-N2-16 — OMNeT++ / INET / FANET Execution & Reproducibility Gate

> **Technical/reproducibility gate — not a numbered research phase.** Proves that the committed
> SITL→OMNeT++→FANET-result→impairment-schedule→proxy→real-DVD-traffic pipeline executes reproducibly
> on this host. No N2-16 experiment is run; no scientific mechanism is modified. Gate/fix changes are
> left **uncommitted** for review. Date: 2026-07-23.

## Gate Status

**PRE-N2-16 OMNeT/FANET EXECUTION GATE = READY.**
**N2-16 network-treatment relevance = VALID-BUT-INDIRECT.**

The pinned toolchain was already present, the committed FANET model builds and runs, fresh OMNeT
execution is byte-reproducible same-seed, the converter is deterministic, the fresh I2 candidate
semantically matches the historical M1-derived I2 on the shared attacker pairs, and the candidate drives
the runtime proxy against the real MD1 pod bridge interface with the correct drop window. No Class A
blocker. This gate supersedes the PRE-N2-15 caveat "fresh local OMNeT execution NOT EXECUTED": the
static DVD/OMNeT/FANET architecture/provenance audit was PASS at PRE-N2-15; **fresh local OMNeT
execution is now EXECUTED and PASS**.

## Purpose

Answer: can this machine reproducibly execute the FANET model-and-simulation and produce a traceable,
deterministic impairment schedule replayable against real DVD traffic? Every arrow of the chain
(SITL trajectory → trajectory representation → OMNeT/INET → normalized route/link result → converter →
schedule → proxy → real DVD traffic → ATT-visible timeout) is validated below.

## Baseline

N2-15 PASS-COMMITTED (`788674a`); PROJECT_STATE recorded (`2402906`). Full regression 555 tests pass at
entry. Repository test framework = **unittest** (there is no pytest; `python3 -m unittest discover -s
tests/integration -p 'test_*.py'`).

## Host Environment

Ubuntu 24.04.4 LTS (WSL2, kernel 6.6.87.2-microsoft-standard-WSL2); AMD Ryzen 9 9950X, 32 threads,
30 GiB RAM; gcc 13.3.0; Python 3.12.3; Docker 29.5.1; Java absent (not needed for Cmdenv). Captured to
`artifacts/evaluation/PRE_N2_16_host_provenance.txt` (gitignored).

## Toolchain Decision

Repository evidence is authoritative and unambiguous: `simulators/omnetpp/fanet/README.md` +
`scripts/run.sh`/`run_m1.sh`/`build.sh` pin **OMNeT++ 6.0.3** (`/home/user/omnetpp-6.0.3`) and **INET
4.5** (`/home/user/inet4.5`, prebuilt `src/libINET.so`), matching the historical `A4_I2.json` provenance
(`omnetpp_version 6.0.3`, `inet_version 4.5`). No version ambiguity → no new toolchain lock file
created. Decision hierarchy resolved at tier 1 (exact repository-pinned version).

## Installation Method

**None required.** OMNeT++ 6.0.3 and INET 4.5 are already installed and prebuilt on this host, **outside
the git repository** (`/home/user/…`); the working tree stays clean of third-party framework source.
`opp_run` is reachable only after `source /home/user/omnetpp-6.0.3/setenv` (this is why it appeared
"absent" on PATH in earlier probes). No `sudo`, no system/daemon/firewall/routing/kernel change, no
global Python change.

## OMNeT++ Version / INET Version / Version Compatibility

OMNeT++ 6.0.3 (`opp_run --version` OK); INET 4.5 (`libINET.so` prebuilt, 61 MB). The FANET model is
**NED + ini only (no custom C++)**, so nothing compiles and there is no OMNeT/INET API-migration risk.

## FANET Model Build

`bash simulators/omnetpp/fanet/scripts/build.sh` → `OMNeT++: omnetpp-6.0.3`, `INET: /home/user/inet4.5
(4.5)`, `NED/config load: OK`. Toolchain preflight PASS.

## Canonical Scenario

`[Config T3-M1-AODV-DVD]` (`omnetpp.ini`): MD3 replays a real ArduPilot trajectory via
`BonnMotionMobility` (`generated/md3_mobility.bonnmotion`); `sim-time-limit = 80s`; AODV routing;
`AckingWirelessInterface + UnitDiskRadio` (communicationRange 250 m); UDP flows F1–F4; seeds 0/1/2. The
ini describes it as **"link degrade + route repair, NOT a partition"** at the mission layer. Run command:
`bash scripts/run_m1.sh artifacts/pods/md3/trajectories/md3_reposition_150m.jsonl MD3 250 80`.

## DVD / SITL ↔ OMNeT Node Mapping

Machine-checked, consistent end-to-end (no off-by-one / SYSID-IP confusion / MD-HD swap):

| Node | FANET IP | SYSID | Pod control gw:port | Schedule pair / octet |
|---|---|---|---|---|
| MD1 | 10.20.0.11 | 11 | 10.31.1.1:15013 | ATT:MD1 / octet 1 |
| HD1 | 10.20.0.99 | 99 | 10.31.5.1:15055 | ATT:HD1 / octet 5 |
| ATT | 10.20.0.200 | — | (attacker) | — |

Sources: `configs/node_positions.csv`, `attacker/att_targets.json`, `artifacts/impairment/n2_7_att_map.json`.

## Frozen-Trajectory Simulation

Fresh OMNeT execution of `T3-M1-AODV-DVD` (seeds 0/1/2) from the frozen MD3 trajectory. All seeds
validated `pass: true`; per-seed trace counts (seed0): mobility 301, link 1806, neighbor 708, route 85,
packet 10, flow 5. `hd1_mission_relay` varies by seed (false/true/false — honest, matches the committed
"HD1 non-required relay, minority transient transit" finding). Native + normalized output under
`artifacts/simulations/omnetpp/T3-M1-AODV-DVD-seed*/` (gitignored).

## Same-Seed Reproducibility

Ran the identical simulation twice (same trajectory/NED/INI/seed/toolchain). Normalized traces
(dropping `simulation_run_id`) are **byte-identical**: `route_trace` hash `ad9c99ac66425026` both runs;
`link_trace` hash `3b015fb5ab8c45ab` both runs. **Semantic replay consistency = 1.0.** No unseeded
RNG / wall-clock / dict-order nondeterminism in the consumed fields.

## OMNeT Output Semantics

`link_trace`: `physical_link_state` up/down (`snir`/`packet_error_rate` null under unit-disk).
`route_trace`: `route_state` established/lost + `next_hop`. No delay/loss magnitudes. The converter is
the authority for downstream interpretation.

## Converter Validation

`generate_impairment_schedule.py` derives per-pair `route_available` = AODV next-hop chain **gated by
physical-connectivity BFS** (a stale route can never cross a partitioned mesh); `loss_probability = 1.0`
iff not routed; up+routed windows leave delay/loss null. Run twice on identical normalized output →
identical schedule records-hash `98521ff43e4f41b8`. **Converter deterministic.**

## Fresh Candidate Schedule

Generated (never overwriting historical schedules) under `artifacts/impairment/pre_n2_16/`:
`PRE16_M1_SEED0_I2_CANDIDATE.json` (`--variant I2 --pairs ATT:MD1,ATT:HD1`) and `PRE16_I0_CANDIDATE.json`
(`--variant I0`, 0 records). I2 windows: **ATT:MD1** up/routed `[0,15]`, **route-down `[15.5,16.0]`
(route_available=false, loss=1.0)**, up/routed `[16.5,80]`; **ATT:HD1** up/routed `[0,80]` (no window).

## Historical A4_I2 Comparison

**SEMANTIC_MATCH on the shared attacker pairs.** Fresh ATT:MD1 route-down `[15.5,16.0]` == historical
`A4_I2.json` ATT:MD1 route-down `[15.5,16.0]`; ATT:HD1 has no partition in either. The only difference:
`A4_I2` additionally carries `GCS:MD1`/`GCS:MD2` records because it was generated with the default
`--pairs GCS:MD1,GCS:MD2,ATT:MD1,ATT:HD1`, whereas the fresh candidate used `--pairs ATT:MD1,ATT:HD1`
(an **explained** argument difference, not semantic drift). Classification: **SEMANTIC_MATCH**.

## Naturally Observed FANET Partitions / ATT→MD1 / ATT→HD1

- **ATT→MD1:** a transient route-unavailable window `[15.5,16.0] s` (loss 1.0) — MD3's repositioning
  degrades a link and AODV repairs it.
- **ATT→HD1:** routed throughout `[0,80] s` — **NO NATURAL ATT→HD1 PARTITION IN THIS SCENARIO.**

The N2-8 caveat (M1-derived I2 affects ATT→MD1, not ATT→HD1) is **confirmed by fresh execution**. No
mobility / radio range / routing threshold / seed was altered to manufacture an ATT→HD1 outage.

## Network-Treatment Relevance

**VALID-BUT-INDIRECT (CASE R2).** I2 is a real FANET-derived impairment, but it partitions **ATT→MD1**
while the honeytoken/deception interactions in N2-15 occur on **HD1**, which stays reachable. N2-16 may
proceed as a network-confound/robustness treatment, but the **expected interaction effect on the
deception path is weak/null** and must be pre-declared. Not distorted to obtain DIRECT.

## Fresh SITL → OMNeT Smoke Chain

The recorded SITL source (`md3_reposition_150m.jsonl`, ArduPilot authority) + the canonical extractor
(`dvd_trace_to_mobility.py`) regenerate the BonnMotion deterministically inside `run_m1.sh`; the
manifest cross-checks WGS84→ENU against ArduPilot's own LOCAL_POSITION_NED (max abs err 4.08 m,
reported). Trajectory: 311 samples over `[0.105, 77.61] s`, MD3, `trajectory_authority=ardupilot_sitl`,
`coupling=offline_trace_replay`. OMNeT consumes mobility only; it never mutates flight state.

## End-to-End Provenance

Full chain (SITL source → trajectory → OMNeT scenario → normalized result → converter → candidate
schedule → proxy → ATT-visible result) with hashes recorded in
`artifacts/evaluation/PRE_N2_16_provenance_chain.json` (gitignored). Key links: trajectory
`e730ea05…`, ini `7cb08c8d…`, route-trace `ad9c99ac…`, converter `b2055a3a…`, I2 schedule `98521ff4…`,
proxy `77d53f8a…` → ATT:MD1 drop `[15.5,16.0]`.

## Impairment Proxy Replay

Decision-level hermetic replay: `Schedule(doc).window_for(("ATT","MD1"), t)` + `decide()` at a fixed
timestamp fixture is **deterministic** across runs and drops exactly in `[15.5,16.0)` (t=15.5/15.7/15.9
drop; before/after forward); ATT:HD1 never drops. The proxy holds **no** kernel/qdisc/route state
(`IMPAIRMENT_CLEANUP_RESULT: clean`).

## Real-Pod Impairment Smoke Test

Proxy bound to the **real MD1 pod bridge gateway 10.31.1.1** (pods up via `podctl.sh`), fresh I2
candidate, 360 datagrams at 20 Hz over 18 s: proxy metrics `{"ATT:MD1": {"rx": 360, "tx": 350,
"dropped": 10}}` — exactly the `[15.5,16.0]` window (0.5 s × 20 Hz = 10), with `IMPAIRMENT_WINDOW_APPLIED
route_available=false` logged at proxy-elapsed `[15.5,16.0]`. This is the real pod-network path (not
loopback). Bounded smoke only — the full N2-16 factorial was **not** run.

## Timeout / Recovery Evidence

A dropped datagram yields no response → ATT observes a `timeout` (transport), then recovery once the
window closes at 16.0 s. Distinct fields preserved (`scheduled_apply_time`, `actual_apply_time`,
`apply_lateness_ms ≈ 0.3`). The claim is precisely **"ATT→MD1 FANET-derived runtime impairment
observed"** — not "Honeydrone communication was partitioned" (HD1 was not the affected pair).

## Honeydrone State Isolation / Network → Cognition Separation

Impairment reaches attacker cognition **only** through the attacker-visible chain `impairment →
AttackActionResult → Evidence → Operational/Belief/Decision`; a `timeout` contributes **0** to
target-value / node-type / deception-suspicion (belief policy weight 0). Network failure alone never
advances the artifact lifecycle, deception phase, or Honeydrone `state_version`
(`HoneydroneController.observe` requires a genuinely-processed interaction; `processed=False` is a
no-op; retry idempotency intact). No direct `impairment → suspicion / target-value / Honeydrone state`
path exists (re-confirmed; consistent with the PRE-N2-15 audit).

## Processed-vs-Lost-Response Limitation

The bounded smoke demonstrates **CASE A only** (request dropped / never reached target → timeout). It
does **not** demonstrate CASE B (target processed but response lost) — and the deception surface stays
in-process/network-immune, so the N2-8 processed-vs-lost limitation is preserved honestly. Do not infer
CASE B.

## I0 vs I2 Transport Comparability

Both use the **same runtime transport/proxy path**; I0 is the proxy in pass-through mode
(`PRE16_I0_CANDIDATE.json` = 0 records → `window_for` returns None → `decide` forwards). Only the
schedule behaviour differs; pod topology, proxy implementation, endpoint mapping, logical FANET mapping,
request path, and action budget are identical. Comparability established (no structural transport-path
divergence).

## Defects Found / Fixed

None. No project code modified to make the build/run pass (nothing needed fixing). No scientific
mechanism touched.

## Class A — N2-16 Blockers

None.

## Class B — Should Fix

- B-1 The I0/I2 candidate schedules are generated (gitignored). N2-16 must **hash-pin** the exact
  candidate bytes + the `--pairs` set + seed in its manifest (consistent with PRE-N2-15 Class B-1).
- B-2 Historical `A4_I2` used a broader `--pairs` set than the fresh candidate; N2-16 must pin the
  exact pair set so I0 and I2 differ only in schedule, not in covered pairs.

## Class C — Deferred Debt

- C-1 Historical schedules have weaker provenance than fresh runs (frozen; do not regenerate).
- C-2 Qtenv/GUI unused (Cmdenv only).

## Class D — Intentional Architecture

- D-1 OMNeT++ is offline model-and-simulation (not live co-simulation).
- D-2 Docker `10.31.x` is runtime plumbing, not FANET.
- D-3 `A4_I2` remains frozen; A1 conservatism, H3/H4 behaviour remain frozen.
- D-4 The ATT→MD1-only partition is a genuine property of this trajectory/scenario, not a defect.

## Reproducibility Evidence

OMNeT same-seed byte-identical (route `ad9c99ac`, link `3b015fb5`); converter deterministic
(`98521ff4`); decision replay deterministic; fresh == historical I2 on shared pairs; real-pod proxy
drop = window. Host toolchain provenance + end-to-end chain under `artifacts/evaluation/` (gitignored).

## N2-16 Entry Criteria

N2-16 may begin once it: (1) hash-pins the exact I0 + I2 candidate schedule bytes, `--pairs` set, and
seed in its manifest (B-1/B-2); (2) pre-declares the **VALID-BUT-INDIRECT** relevance (expected weak/
null deception-path interaction because I2 hits ATT→MD1 while deception is on HD1); (3) crosses network
{I0, I2} with the frozen A0/A1 × H2/H3/H4 over the **same common engine** (network as an engine
parameter, not a copied loop); (4) preserves the network→cognition separation and I0/I2 transport
comparability; (5) passes the full regression + validators + overlay + diff-check + upstream-pristine.
