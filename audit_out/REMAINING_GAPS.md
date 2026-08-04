# REMAINING_GAPS

Open items with honest status. No fabricated numbers; unfinished = listed, not hidden.

## Flight / L3
- **Horizontal GUIDED nav is achievable but non-deterministic** (GATE 0 verdict C). Real 37 m
  translation observed; engagement of position targets is ~50%, velocity targets never engage. Root
  cause = GUIDED post-takeoff target-engagement state. Needs a deterministic sub-mode transition
  (pin engage condition: takeoff_result 0 vs 4; try LOITER->GUIDED reset or DO_REPOSITION-with-
  confirm). Until then, L3 rests on command/mission layer + vertical axis. Literal horizontal
  trajectory = future work (full SITL). See GATE0_HORIZONTAL_NAV.md, L3_DEFINITION.md.
- **Gate 1 empirics NOT RUN**: mission-change -> command-layer state change + real altitude change,
  5 pods, 2x reproduce. Definition fixed (L3_DEFINITION.md); demonstration pending. Backends still
  to build: guide_run.sh, mission_swap.py, land_pod.sh, fly_all.py, diag_scale.py.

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
