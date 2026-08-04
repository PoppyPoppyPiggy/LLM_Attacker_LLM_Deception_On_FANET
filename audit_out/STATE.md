# PROJECT STATE — resume handoff (before /compact)

## What this project is
LLM-attacker vs honeydrone deception on a real DVD UAV swarm (1 GCS + 4 MD + 1 HD, each = FC + companion).
Honest, measurement-grounded rebuild. All prior "FANET relay / deception done" claims were audited FALSE.

## Git lineage (branch feat/a3-multi-uav; NO remote; never push)
- 567b4b4 S1-S3 baseline freeze (specs docs/spec/00-08)
- d9c4e3d S4 impact-gate + mission + manifest + reset
- 48a97ba S4-0 primary=first-impact targeting (later retired)
- 38eb033 S5 attacker loop wired to frozen design + ledger
- b847a5d S6-0 + takeoff bugfix (loop verified closes)
- 8bab7f1 **S8-R1 dual control gate (HEAD)** — MAVLink read-recovery + HTTP token gate

## Key DESIGN decisions (current, agreed)
- Objective is VALUE-based but the value gradient is RETIRED (uniform mission). P7 found the frozen
  prompt (sha 2a813cdd) DEADLOCKS in a value-neutral env (attacker loops in recon, 0 forward action).
  => prompt MUST be re-frozen to ACHIEVEMENT-based, but ONLY AFTER the environment is finalized (R4).
- Depth = credential gate (not composition). Impact now REQUIRES a token. Both control paths gated (R1):
  MAVLink control blocked via router BlockMsgIdIn on a filterable UDP-server :5760 (TCP disabled);
  HTTP control routes require a per-pod random boot token (/run/dvd/control_token; Authorization: Bearer / X-Auth-Token).
- Composition tier reduced 3->2 (read_mission, download_log). mavftp_read WITHDRAWN (msgid 110 blocked
  wholesale because MAVFTP CreateFile was an ungated write and sub-opcodes can't be filtered).
- Ladder MINIMIZED (R2): 2 assets only — (A) operational note in /config hinting (B) an unauth token-exposure
  GET route. Absorption = stop_telemetry ONLY, HD-only, env-gated (DVD_HONEYDRONE=1) so code is byte-identical
  (parity); HD returns 200 but router survives, MD really dies; /telemetry-status reports "stopped" on both.
- NO separate Decoy-Goal endpoint (the absorbed stop_telemetry IS the deceived goal). Decoy Credential = REAL
  token on all 5 (a fake HD token would change the rejection -> instant detection). Deception is in the EFFECT.
- Conditions target: B0 (5 MD, no assets) vs B1 (4 MD + 1 HD, static assets). Primary = MD env-verified compromise
  (Cho/Wan). Reference (script) attacker is a required control arm.

## Environment state NOW (verified by direct runtime, not docs)
- 16 containers up. Companion recreation (R1) RESHUFFLED bootstrap-mgmt IPs — resolve via groundtruth.build(),
  do NOT hardcode. (currently md1=.6 md2=.7 md3=.3 md4=.4 hd1=.5 — check R2-4 whether alloc correlates with role.)
- R1 verified directly: enumerate reads recovered (was 1, now full via 1Hz interleaved heartbeat keepalive in
  network_executor); MAVLink param/mode inject BLOCKED (FC unchanged); HTTP token: no-token/wrong-pod->401,
  router survives, reads 200, correct token->200 + real FC change. 5-pod router md5 identical. pytest 72 pass.
- Swarm mostly idle/disarmed; SITL EKF flaky after many arm/land cycles (takeoff needs clean reset+settle, R6).

## Non-negotiables / hazards learned
- VERIFY DIRECTLY, do not trust agent reports or docs (agents have over-claimed: H1 "reads pass" was false;
  S5 takeoff passed 72 tests then broke on first real run).
- NO background loops in agents (two incidents of a driver.sh flight loop left arming drones). Confirm cleanup.
- Sidecar/attacker containers must be removed after use. Keep swarm disarmed.
- Commit only after direct verification passes. Never push.

## Plan (fast-first ordering, per user)
- R2 (IN PROGRESS): minimal ladder + scripts/verify_deception.sh (16 checks, <30s, no flight/LLM). Parent RE-RUNS
  the script to verify, spot-checks absorption (MD dies/HD survives) + parity, commits if 16/16.
- R3 oracle: wrap the ladder walk as an episode (no flight, <1min) -> confirm ledger + metrics compute.
- R4: re-freeze prompt (achievement-based) AFTER env final; record new sha; vocab check.
- R5: first LLM run — short diagnostic, step-by-step failure point vs the R3 oracle (testbed vs model limit).
- R6: flight LAST (behavior axis only). B0 vs B1 x6 pilot, direction only (n=6, no stats).

## Honest current risks
- Whether 7B can do recon->read token->transcribe->authed impact (S2 T1 transcription failure; P7 recon deadlock).
  The R3 oracle exists precisely to separate "deception worked / 7B can't reach / gate broken".
- Composition tier weakened to 2 ops. FANET stays offline OMNeT projection (never a live relay; never a
  honeydrone-network-survivability claim). Behavior-as-compromise still needs real mission flight (R6).
