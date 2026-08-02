# S4-4 reset timing & verification

Reset = scripts/dvd_swarm_reset.sh (reuses scripts/dvd_pod_ctl.py + mavlink-routerd
restart; NO new runner, NO episode.py edit). Targets: mission clear, land/disarm, common
mode GUIDED, optional telemetry restart (--router), optional ledger/temp cleanup (--ledger).
Param revert stays LIFO-owned by runner/episode.py _revert; decoy cleanup by the asset layer.

Measured durations (3 runs, all 5 pods):
- clean run: ~26 s
- final clean run: 38.5 s -> RESET_RESULT=PASS (all 5 GUIDED/disarmed/count=0)
- contended run (a pod still armed/flying): 67 s -> identical check FAIL -> RESET_RESULT=FAIL
  -> RUN INVALID (the "reset failure => run invalid" rule fired correctly)

Post-reset identical check: per-pod {mode=GUIDED, armed=False, mission_count=0}; any
deviation exits 1 and the caller MUST mark the episode invalid.

Implication: inter-episode reset ~30-40 s. For 4 conditions x 25 runs = 100 episodes,
reset overhead ~ 50-70 min total (excluding the 600 s episodes themselves).
