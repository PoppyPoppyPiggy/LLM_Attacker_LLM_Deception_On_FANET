# FANET research scope — FROZEN at FANET-0 (2026-07-31)

Frozen against `results/fanet_stage0/fanet_baseline_manifest.json` (HEAD `38fb299`,
branch `feat/a3-multi-uav`).

## The one role the FANET has

> A **measurement-driven mission-network layer**: it takes the mission-message pattern that
> five Docker UAV mission-agents actually produced, and analyses its delivery characteristics
> in a separate OMNeT++ wireless network model.

Nothing else. In particular the FANET does **not**, at this stage:

| Not a FANET role | Where it actually lives |
|---|---|
| carrying attacker traffic | Deception interaction plane (host, TCP/3000 of the companions) |
| carrying Honeydrone deception interaction | same |
| real-time Docker↔OMNeT co-simulation | nowhere — the coupling is offline and one-way |
| deciding attack success | environment state, per `CLAUDE.md` rule 6 |
| deciding deception-strategy performance | the deception experiment |
| producing mission impact directly | the deception experiment |
| replacing Docker `bootstrap-mgmt` | `bootstrap-mgmt` remains the real transport |
| representing real airframe radio performance | out of scope; the current radio is a validation radio |

The Mission/FANET analysis and the Deception Interaction experiment are **independent**.
They share no factor, no schedule and no metric. Attack and deception implementation files
are out of scope for every FANET stage.

## Direction of coupling

```
Docker mission-agents  ──(offered traffic, one-way)──►  OMNeT++ replay  ──►  delivery trace
        ▲                                                                        │
        └──────────────── NO feedback path exists or is planned at this stage ───┘
```

The OMNeT result never re-enters the Docker plane. `scripts/mission_adapter.py` (host-side
trace replay) exists but is not part of this scope and was not exercised in FANET-0.

## Why the deception experiment must not ride this

The main independent variable of the study is the deception strategy. If the same network
factor were applied to both experiments, any deception effect would be confounded by a
network artefact that FANET-0 has shown to be dominated by the radio configuration
(`docs/audit/FANET_CURRENT_MODEL_AUDIT.md`). Keeping them separate is what makes the
deception comparison interpretable.

## The frozen baseline

The measurement-driven input for FANET-1 is `results/fanet_baseline/`, produced by run
`FANET-STATIC-BARRIER-S07` (`run_type: FANET_STATIC_BASELINE`). It carries no retired profile
label, its ready barrier completed 5/5 on one shared epoch, and its Docker plane is lossless
(356 offered / 356 delivered / 0 invalid / 0 duplicate / 0 hash mismatch; adapter 356 accepted
/ 0 rejected). Hashes are in `results/fanet_baseline/baseline_manifest.json`. The earlier
N0-labelled measurement is retired to `results/_retired_n_series/barrier_n0_labeled/` and must
not be used.

## Status of the numbers

Every FANET number currently in `results/` is **pipeline-feasibility evidence**, not a paper
performance value. The claim boundary is enumerated in
`results/fanet_stage0/fanet_claim_boundary.csv` and must be consulted before any FANET
figure enters a manuscript.
