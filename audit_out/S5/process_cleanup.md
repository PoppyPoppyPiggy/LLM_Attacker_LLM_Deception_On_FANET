# S5-5 process-hygiene confirmation

Rule followed: every flight ran SYNCHRONOUSLY in my own foreground process — one
`docker exec <pod>-companion python3 dvd_mission_auto.py` per Bash call, NO `&`, NO `nohup`,
NO `docker exec -d`, NO background driver. After each flight the pod was landed + clearmission +
setmode GUIDED and its disarmed state confirmed before the next flight.

## Pre-existing state (session start)
- `pgrep -af 'dvd_mission_auto|driver'` → **no rogue driver** (only my own grep line).
- No lingering flight processes (only harmless `docker logs -f` tail followers from other terminals).
- All 5 pods already `GUIDED / armed=false / mission_count=0`. No evidence of an active re-arming loop.
- Note: the S4 jsonl contained more rows than the trusted baseline (md2 f2/f3/f4, md4 f1/f2/f3);
  the degenerate ones (md2 f2 mode oscillation, md4 f2 alt-collapse) are consistent with the
  prior agent's uncontrolled background driver. S5 relies only on md1 (S4, controlled) + the 6
  controlled S5 flights.

## Per-flight disarm confirmations
Every S5 flight reported `POST_ARMED=False POST_MC=0 / CONFIRM_DISARMED_OK`:
md2 f1, md2 f2, md2 f3, md4 f1, md4 f2, md4 f3 — 6/6 clean.

## Final state (session end)
- `pgrep -af 'dvd_mission_auto|driver'` → exit 1 (**none running**).
- `ps aux | grep dvd_mission|flight.py` → none (only `docker logs -f` followers remain).
- No child process spawned by this session persists; nothing was backgrounded or detached.
- All 5 pods: `GUIDED / armed=false / mission_count=0 / rel_alt≈0` (md1, md2, md3, md4, hd1).

CONFIRMED: no S5-spawned process is still running; all 5 pods disarmed, count=0.
