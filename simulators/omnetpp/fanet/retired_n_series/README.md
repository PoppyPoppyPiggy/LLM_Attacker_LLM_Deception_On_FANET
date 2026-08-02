# Retired N-series OMNeT configurations

**These files are archived, not active. Do not run them.**

Retired 2026-07-31 at commit `38fb299`. File hashes and original paths are in
`manifest.json`. The full evidence is in `docs/audit/N_SERIES_RETIRED.md`.

## What is here

| archived file | original path | configs it defined |
|---|---|---|
| `dynamic.retired.ini` | `simulators/omnetpp/fanet/dynamic.ini` | `N1-EDGE-INSTABILITY`, `N3-PARTITION-RECOVERY` |
| `lab_scientific.retired.ini` | `simulators/omnetpp/fanet/lab_scientific.ini` | `LAB-N0`, `LAB-N1`, `LAB-N2`, `LAB-N3` |
| `gen_dynamic_trajectories.retired.py` | `simulators/omnetpp/fanet/scripts/gen_dynamic_trajectories.py` | generated the BonnMotion traces the above consumed |

## Why they are retired

* The N series is withdrawn from the current study. It **did not produce distinguishable
  FANET states** — the radio configuration and seed noise dominated every difference that was
  reported from it.
* For the mission-plane variant, propagating the mobility against the 250 m
  `communicationRange` showed N1 crossed **no** link threshold inside the measurement window
  at all, N2 broke one link over the last 18 %, and N3 *gained* a link before losing one so it
  never partitioned despite being labelled a partition profile.
* Over 10 seeds the profile ranking inverted relative to 3 seeds, and within-profile spread
  exceeded every between-profile difference.

## Rules

1. **Do not use any result derived from these configs as a performance value.**
2. **Do not execute them.** The runner wrappers reject the retired profile names with
   `RETIRED_NETWORK_PROFILE`; that guard exists deliberately and must not be bypassed.
3. **Do not restore them as-is.** If network conditions are needed again, redesign them
   around verifiable manipulations (route-change count, reachability outage window, connected
   component count) and report the manipulation check *before* any outcome — see the
   "redefine, do not reuse" section of `docs/audit/N_SERIES_RETIRED.md`.
4. These files are kept solely so the retirement decision can be audited.
