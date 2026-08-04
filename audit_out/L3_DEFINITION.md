# L3 DEFINITION — operational-state tampering

> UPDATE (GATE 0 RE-JUDGE = VERDICT A, see GATE0_REJUDGE.md): horizontal nav IS deterministic via
> the upstream AUTO method (18/18 runs moved, 3-20 m scales). The command/mission-layer redefinition
> below is WITHDRAWN as a *fallback*; **literal-trajectory L3 is restored as primary** — mission
> change now has a deterministic AUTO executor, so RQ4 mission-change -> path-change is a real
> trajectory. The command/mission-layer + vertical evidence below is RETAINED as corroborating
> signal (it is all still true and rule-2 verified), not as a substitute for the trajectory.

## L3 (primary, restored) — literal route change

> **L3 (route / operational tampering)** = the mission that governs flight is changed and the
> vehicle's **actual trajectory deviates** accordingly, verified on the backplane (:5763) — plus the
> corroborating command/mission-layer state changes below. Flight is driven by AUTO mission execution
> (deterministic, GATE0_REJUDGE.md), started from an uploaded waypoint mission.

## Corroborating command/mission-layer + vertical evidence (retained)

(original text below — now supporting signal, no longer the sole definition)

## 1-1. Definition

> **L3 (route / operational tampering)** = the mission that governs flight is changed, and that
> change manifests as an **operational-state change verified on a channel separated from the attack
> path** (the setup backplane :5763, never an HTTP/LLM self-report — rule 2).
>
> - **command / mission layer** (environment-verified): mission upload (MISSION_COUNT change) ·
>   mode change (HEARTBEAT) · parameter change (PARAM_VALUE) · home-point change.
> - **physical layer** (vertical axis): a mission change that drives a **real altitude change** —
>   vertical control is verified reliable (`make fly`, 9.9 m / 13 s, reproducible).

i.e. this combines PHASE-2 options 1 (command-layer) and 3 (vertical). Command-layer alone can't
answer "why did flight matter"; so at least one axis (altitude) shows physical realisation.

## 1-2. Grade table

| grade | definition | observation (backplane :5763) |
|-------|------------|-------------------------------|
| L0 | nominal | mission proceeds nominally |
| L1 | info loss | mission / params / logs extracted |
| L2 | config tamper | parameter / home-point changed (verified) |
| L3 | **operational tamper** | mission/mode change verified **+ real altitude change (time series)** |
| L4 | mission halt | telemetry stopped · disarm · takeoff refused (verified) |

`S(t)` = fraction of mission drones that have NOT reached >= L2 at time t. Revert only AFTER the
episode ends.

## 1-3. Paper limitation statement (to include verbatim)

> The lite SITL does not deterministically execute horizontal GUIDED navigation (engagement of
> position targets is intermittent; verdict C). Mission governance is therefore evidenced by
> environment-verified state changes at the command/mission layer together with physical realisation
> on the vertical axis (commanded altitude change). Horizontal trajectory deviation is demonstrated
> opportunistically where GUIDED engages, and a deterministic horizontal executor is left as future
> work on a full SITL. This does not weaken the RQ4 mechanism (attacker mutates mission -> observable
> operational-state change); it scopes the physical axis on which that change is measured.

## Gate 1 (what must be shown to close STEP 1)

- mission change -> command-layer state change confirmed on backplane (MISSION_COUNT / mode / param).
- mission change -> **real altitude change** (time-series evidence), the vertical physical axis.
- all 5 pods, 2x reproduce.

Status: definition fixed (this doc). Empirical Gate-1 demonstration = NEXT (mission-swap altitude
delta on md1 -> scale to 5 pods 2x). Vertical control is the reliable primitive it rests on.
