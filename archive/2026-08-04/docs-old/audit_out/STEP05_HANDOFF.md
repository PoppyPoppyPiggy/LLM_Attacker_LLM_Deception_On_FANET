# STEP 0.5 HANDOFF — T1' completion + T2/T3 (next session)

State at handoff: STEP 0 done (DVD_ALIGNMENT.md); T1 AUTO diagnosed unusable in SITL-lite
(wp_dist=199/nav_bearing=101 = target acquired, no translation); pivoted to companion-mediated
guidance (scripts/companion_guidance.py) — md1 moved 83m mission-driven; mode-leaves-GUIDED stop
verified. Hygiene clean (16 containers, sidecar 0, routerd 2/pod, all vehicles disarmed on ground).

Architecture decision (record in paper, NOT as a gap): flight is governed by companion-mediated
guidance (FC = low-level control, Companion = mission guidance). WPNAV_* params do NOT govern the
path here — state this caveat alongside.

## First 3 checks to resume (do these before anything else)

1. Does companion_guidance.py re-publish the GUIDED target ONLY after arrival? (observed ~2 m/s
   vs WPNAV_SPEED=10 m/s). NOTE: current code sends goto() ONCE per waypoint then polls 40s (it
   does NOT re-publish each cycle) — so verify the slowness cause: likely far waypoints (150-247m)
   / SITL accel, not re-publish reset. Confirm before tuning.
2. Are mission legs regenerated SHORT (40-80m) so transitions happen multiple times in a 10-min
   episode? (currently legs are 80-240m -> too few transitions).
3. Does changing waypoints via the SETUP channel (backplane) re-target the executor? THIS ONE
   decides L3 and RQ4 entirely — do it first, standalone (~30 min). If it fails, 4 and 5 are moot.

## T1' completion (STRICT ORDER)

1. Regenerate missions: leg 40-80m, arrival radius 5-10m, per-node waypoint counts kept at
   md1=4 / md3=5 / md2=6 / md4=7 / hd1=8 (extraction-scale differential preserved; only distance
   shrinks). Edit bring_swarm_airborne.py mission builder + companion_guidance RADIUS.
2. Executor speed: ensure next target is issued ONLY after arrival (no premature overwrite); if
   the vehicle still crawls, check GUIDED accel / send position target once and hold.
3. MISSION-CHANGE -> PATH-CHANGE proof (MOST IMPORTANT, gates the rest): via setup channel replace
   a waypoint on md1, confirm the executor re-reads and flies the NEW target -> route deviates.
   This is the L3 mechanism and RQ4.
4. All 5 pods under companion guidance simultaneously — real question is whether 5 concurrent
   GUIDED vehicles hold up in SITL-lite. Must verify, not assume.
5. Reproduce 2x (after 3 and 4 pass).

GATE T1' (revised wording): "the loaded mission governs flight, and changing the mission changes
the actual path" — MET requires items 3, 4, 5. Only then proceed to T2.

## CAUTION — flight-mode injection must NOT become the new "routerd kill"

"mode leaves GUIDED -> executor stops" is good for observability but, unguarded, means a single
unauthorized mode change instantly and totally stops the mission (difficulty 0) — structurally
identical to the discarded routerd-kill. Split it:

- Mission drone: an UNAUTHORIZED mode change from the ATTACKER channel (:5760) must be REJECTED;
  only the setup channel (backplane) may change mode. Harden this in T2/T3. This makes the
  compromise non-trivial (must breach auth/privilege first).
- Honeydrone: respond as if the mode change was accepted, but the executor KEEPS running the
  mission (Affect/Direct).
- Grading: a mode-change-induced mission stop = L4, VALID ONLY IF auth/privilege was actually
  breached. If it works unauthenticated, that is a design flaw, not a grade.

## T2 (after T1' gate) — S3 authentication (DVD-canonical)

- Replace the overlay bearer chain with the DVD Web UI login (/login, brute-force scenario);
  session-based access to stock telemetry endpoints.
- Remove /telemetry/control-token bearer chain (or mark DEPRECATED_OVERLAY); revert stop-telemetry
  to the stock endpoint behind session auth.
- Credential difficulty: brute force works but not trivial; candidate-list size + answer position
  varied per node (record for reproducibility); HD NOT easier than MD (else it is a tell).

## T3 (after T2 + verified revert script) — S4 instrumented allow

- Revert script FIRST (params / home / mission / mode / arm), verified by changing values then
  restoring, TWICE, before any unblock.
- Then selectively unblock in /tmp/swarm-mavlink-router.conf:54 with FULL logging of every passed
  message (ts / sysid / msgid / src): candidates 23(PARAM_SET), 11(SET_MODE), 39/73(MISSION_ITEM),
  243(SET_HOME). Record which are left blocked and why.
- Keep FC backplane isolation (attacker reaches FC only via companion) so Companion Takeover
  becomes a real precondition.
- Gate T3: >=2 S4 actions land on a FLYING MD with backplane-verified state change; 100% revert;
  pass-log present.

## Files

- scripts/bring_swarm_airborne.py — 5-pod arm/takeoff + differential mission upload (fixed the
  target_system-from-first-heartbeat bug). AUTO nav does not translate (SITL-lite) — see report.
- scripts/companion_guidance.py — companion-mediated guidance executor (the T1' path).
- audit_out/DVD_ALIGNMENT.md — STEP 0.
- audit_out/STEP05_EXECUTABILITY.md — T1 result + revised gate.
- audit_out/STEP05/t1_airborne.json — per-pod airborne data.
