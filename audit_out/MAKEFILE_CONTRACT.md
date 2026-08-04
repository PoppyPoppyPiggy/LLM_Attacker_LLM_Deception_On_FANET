# MAKEFILE_CONTRACT — environment control surface

All environment operations go through `make` targets. One-off `docker` commands against the
swarm are prohibited (they caused the STEP-0.5 env damage). Two primitives are BANNED and must
never appear in the env surface: (1) `docker restart`/recreate of an FC container (it kills the
SITL — init.sh only runs socat; ArduCopter is launched by dvd_swarm_boot.sh via docker exec),
(2) force-disarm (magic 21196). `make _guard-danger` greps for both and fails if present.

## Common conventions (every env target)

- Idempotent: running twice converges to the same state; already-correct = no-op.
- preflight -> run -> VERIFY -> non-zero exit on FAIL.
- Emits a machine-readable VERIFY block (see below) and tees to `audit_out/logs/<target>-<ts>.log`.
- POD-targeted goals guard on `POD` (fail if unset). `make -n <target>` dry-runs.

## VERIFY block format

```
VERIFY target=<name> ts=<iso8601>
containers=16 sidecar=0
pod=md1 sitl=up routerd=2 mode=STABILIZE armed=false rel_alt=0.0
... (all 5 pods)
RESULT=PASS|FAIL
```
Produced by scripts/env_verify.py <target> <mode>. mode: status | hygiene | baseline.
- hygiene PASS = containers==16, sidecar==0, each pod sitl up + routerd>=2 + disarmed.
- baseline PASS = hygiene AND mode==STABILIZE AND rel_alt~0 (STANDBY on ground).
FC state is read over the backplane tcp:<fc_ip>:5763 (setup channel; never the attacker :5760).

## Targets

Lifecycle:
- `make status` — VERIFY (status). PASS if all pods readable.
- `make up` — ensure SITL running on all pods (dvd_swarm_boot.sh; idempotent).
- `make boot POD=md1` — clean SITL relaunch for ONE pod: `docker exec <fc> pkill arducopter`
  then dvd_swarm_boot.sh. Does NOT restart the FC container (verified: StartedAt unchanged).
- `make reset` — 5-pod baseline via scripts/dvd_swarm_reset.sh (pkill+boot+backplane verify) then
  VERIFY (baseline). FIX: the old reset used dvd_pod_ctl.py -> tcp:127.0.0.1:5760, but :5760 is a
  UDP router now -> empty status -> FAIL. New reset uses backplane :5763.
- `make down` — `docker compose ... stop`.
- `make hygiene` — VERIFY (hygiene) only.

Flight (backends wired; some implemented in later STEPs):
- `make mission-load POD=` `make fly POD= ALT=` `make fly-all N= STAGGER=` `make guide POD=`
  `make mission-swap POD=` `make land POD=` `make land-all`

Diagnostics:
- `make diag-clock POD= DUR=` (sim_time/wall_time) `make diag-thrust POD=` `make diag-scale`
  `make probe-endpoints`

Experiment / gates:
- `make revert` `make gate-t1` `make gate-t2` `make gate-t3` `make audit`

Legacy (unchanged): `make test compile ollama-check omnet-info dvd-info`.

## GATE 0 evidence (this session)

- `make _guard-danger` -> GUARD=PASS (no FC-restart / force-disarm; false-positive on the guard's
  own grep line fixed by excluding `grep -RnE`).
- `make status` / `make hygiene` -> RESULT=PASS at baseline (16 containers, sidecar 0, all pods
  STABILIZE / disarmed / routerd 2).
- `scripts/dvd_swarm_reset.sh` run twice consecutively -> RESET_RESULT=PASS both; `make reset`
  -> RESET_RESULT=PASS + VERIFY baseline PASS.
- `make boot POD=md1` -> SITL relaunched, FC container StartedAt UNCHANGED (before==after),
  0 `docker restart` in the recipe (dry-run inspected).

## Status of non-lifecycle backends

Implemented: env_verify.py, dvd_swarm_reset.sh (fixed), diag_clock.py (STEP 1-1),
diag_thrust.py (STEP 1-2), fly_pod.py (`make fly` — robust takeoff, verified reproducible).
BLOCKED by SITL-lite horizontal-nav ceiling (see STEP1_RESULT.md), so deferred pending the
command-layer redefinition decision: guide_run.sh, mission_swap.py, diag_scale.py (multi-pod
scale is moot until the L3 substrate is fixed). Still to implement in their STEP: mission_load.py,
fly_all.py, land_pod.sh, probe_endpoints.py, revert_state.py, gate_t1/2/3.py, build_audit.py.
Until implemented, their target FAILs (script missing) rather than silently passing.
