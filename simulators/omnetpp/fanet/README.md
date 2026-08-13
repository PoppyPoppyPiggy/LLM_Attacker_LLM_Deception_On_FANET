# N1-1 — Static OMNeT++/INET FANET baseline (T3 + M0 + AODV)

Validates Ad Hoc multi-hop FANET mechanics for the honeydrone research substrate. **Not** a
calibrated radio model and **not** OLSR-equivalent (runtime target is OLSR; this uses AODV). No DVD
co-simulation, no attacker/deception. See `docs/N1_OMNETPP_STATIC_FANET_VALIDATION.md`.

## Toolchain (discovered, never assumed — A-22 (T))

Required: OMNeT++ 6.0.3 and INET 4.5 (`src/libINET.so` prebuilt).

`scripts/toolchain.sh` locates them in one order and one place — `OMNETPP_ROOT`, then
`opp_run` on `PATH`, then `config/toolchain.yaml` — by asking
`src/honeydrone/environment.find_omnetpp()`. If none answers, every script here exits with
`RESULT=TOOLCHAIN_MISSING` and reports what it tried. It does not guess a path and it does
not fall back to another version.

The three scripts used to default to `/home/user/omnetpp-6.0.3`, a directory on the retired
WSL2 host; on any other machine that turned "the toolchain is not installed" into a
`No such file or directory` on line 10.

The model is **NED + ini only** (no custom C++), so nothing compiles; INET's library is loaded at
run time.

## Layout

```text
ned/FanetT3Network.ned   7 AodvRouter nodes (GCS, MD1-4, HD1, ATT) + UnitDiskRadioMedium + configurator + RoutingTableRecorder
omnetpp.ini              T3 diamond, M0 static coords, AODV, AckingWirelessInterface+UnitDiskRadio (250 m), UDP flows F1-F4, 3 seeds
configs/node_positions.csv   node identities + 3D coordinates
scripts/build.sh         toolchain/NED preflight
scripts/run.sh           run a config for 3 seeds + export normalized traces
scripts/export_traces.py native .sca/.rt -> 6 N0 JSONL traces + run_manifest.json
scripts/validate_results.py  validate traces vs docs/schemas + acceptance invariants
```

## Run

```bash
bash scripts/build.sh                       # verify toolchain
bash scripts/run.sh T3-M0-AODV 250          # 3 seeds -> artifacts/simulations/omnetpp/... (gitignored)
python3 scripts/validate_results.py artifacts/simulations/omnetpp/T3-M0-AODV-seed0
bash scripts/run.sh T3-M0-AODV-NO-HD1 250   # HD1 removal (non-relay invariance)
```

## Key configuration facts (empirically established)

- Adjacency comes from positions + `communicationRange=250m` (unit-disk). The intended T3 edges
  (≤219 m) are in range; non-edges (≥300 m) are out. The host `mobility` must be scoped
  (`*.*.mobility`) so the radio antenna tracks the host — a global `**.mobility.*` wildcard gives the
  antenna its own random position (a subtle failure mode that was hit and fixed).
- INET's AODV route discovery requires IP forwarding **enabled** on all nodes; disabling it breaks a
  node's own delivery. So all nodes are forwarding-capable.
- HD1 is **not** a T3 leaf — it has degree 2 (`ATT`, `MD2`) on the lower diamond branch. The
  invariants that hold: **HD1 non-required relay** (removal test: mission delivers without HD1) +
  **steady-state mission routing via the top branch** (route-chain avoids HD1). Strict non-transit is
  **not** guaranteed — AODV transits a minority of mission packets via HD1 during transient discovery
  /repair (honestly reported). See `docs/N1_OMNETPP_STATIC_FANET_VALIDATION.md §HD1`.
