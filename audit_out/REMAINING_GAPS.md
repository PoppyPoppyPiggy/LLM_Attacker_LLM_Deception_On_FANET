# REMAINING_GAPS

Open items with honest status. No fabricated numbers; unfinished = listed, not hidden.

## Flight / L3
- **RESOLVED (GATE 0 RE-JUDGE = A):** horizontal nav is deterministic via the upstream AUTO method
  (18/18 moved, 3-20 m). Literal-trajectory L3 restored. See GATE0_REJUDGE.md.
- **Velocity targets (SET_POSITION_TARGET_LOCAL_NED) never engage** — worked around by using AUTO
  missions (position/waypoint path). Root cause UNPINNED. Low priority (AUTO is the path executor).
- **GUIDED reposition (SET_POSITION_TARGET_GLOBAL_INT) is non-deterministic** (0/6/37 m) — do NOT use
  it as the path primitive; use AUTO missions. Root cause unpinned; not needed given AUTO works.
- **AUTO speed is modest (~0.3-0.4 m/s)** — at radius 20 m only ~12 m covered in 30 s. Tuning item
  (WPNAV_SPEED / mission spacing / observation window), not a determinism issue.
- **landed_state not driven** by the lite build (EXTENDED_SYS_STATE never IN_AIR) — use altitude/mode
  for airborne detection, not landed_state.
- **Channel choice for the swarm**: STEP C used clean backplane :5763; upstream uses shared GCS
  MAVProxy :14550 (merges 5 drones). Decide per-drone command channel when wiring the AUTO backend.
- **PROPOSED (not executed)**: replace fly_pod.py/companion_guidance.py with the upstream sequence
  (GUIDED takeoff + AUTO mission) as make fly/guide backends. See GATE0_REJUDGE.md consequence 2.
- **Gate 1 empirics NOT RUN**: mission-change -> path change (now literal trajectory via AUTO) + the
  corroborating command-layer state changes, 5 pods, 2x. Backends still to build (on the AUTO
  executor): guide_run.sh, mission_swap.py, land_pod.sh, fly_all.py, diag_scale.py.

## Auth (T2) — NOT STARTED
- web_ui_bruteforce action; session auth; remove control-token / stop-telemetry OVERLAY chain;
  node-varied brute-force difficulty with HD inside the MD distribution. gate-t2.

## Deception (T3) — NOT STARTED
- `make revert` (2x verify) FIRST. Auth-layer SYMMETRY (MD & HD identical at auth layer; asymmetry
  only AFTER auth breach: MD real change, HD absorbed). shadow_state (deterministic delta store) +
  disclosure_ledger + stage_state; LLM verbalises, does not invent state. Engage RAG only on stage
  transition. msgid unblock (23/11/39/73/243) with full logging; MD hardening first. gate-t3.

## Measurement (T4) — NOT STARTED
- Role-blindness restore (drop MD-only filter, include hd1 in candidates, 0 role vocab by grep,
  randomise node order). Observation: give history/loot/budget/last-result; withhold
  SUGGESTED-NEXT / value-labels / role-vocab / contradiction-oracle. Content-axis lure inside MD
  natural distribution; verify MD-vs-HD discriminability ~ MD-vs-MD. Conditions C0/C1/C2. Context-rot
  control (turn index on every action; C0 baseline residence distribution). gate-t4.

## Backends implemented so far
env_verify.py, dvd_swarm_reset.sh (fixed), diag_clock.py, diag_thrust.py, diag_hnav.py,
fly_pod.py (`make fly`, reliable takeoff), mission_load.py (`make mission-load`).
