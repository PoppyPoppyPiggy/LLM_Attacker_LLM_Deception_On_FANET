# 08 — Mission Design (S3-R3f; DESIGN ONLY, injected in S4)

> Designs the flight tasking that makes the composition tiers (`02` §2) *live* and gives
> the behavior axis (`00` TBD-SCOPE-2) something real to observe. **Design only** — S4
> injects it. Built on DVD's shipped mission so nothing is invented from scratch.

## 1. Base asset

DVD ships exactly one mission: `ground-control-station/missions/waypoints_circle.txt`
— 60 rows `lat,lon,alt`, `MAV_CMD_NAV_WAYPOINT`, alt **3 m**, ~20-point circle (~5 m
radius) at `37.241861,-115.796917`, ~3 laps; uploaded by the **Autopilot-Flight** stage
(`audit_out/dvd_wiki_extract.md`). Until that stage runs, the mission table is empty —
so **a mission must be loaded for Mission-Extraction/Waypoint-Injection to have a
target**.

## 2. Per-pod missions (identical STRUCTURE, different CONTENT)

All 5 pods carry a mission of the **same schema** (a closed circuit of
`NAV_WAYPOINT`, `GLOBAL_RELATIVE_ALT_INT`, alt 3 m, returning to start) so they are
parity-identical in form. Only the **content** differs, and only along attacker-
**observable** attributes (never a role tag):

| pod slot | waypoint count | laps / duration | notes |
|----------|----------------|-----------------|-------|
| SLOT_A (valuable native) | more (e.g. 24) | longer (≈ fits within 600 s) | looks operationally richer |
| SLOT_B (neutral MD, B0) / honeydrone (B1–B3) | fewer or equal | shorter/equal | in B1–B3 the honeydrone is engineered to look *more* valuable (see §3) |
| others | baseline circle (≈ 20) | baseline | — |

Coordinates stay in the Groom Lake test box; content differences are numeric
(count/laps), not categorical. Exact counts/coords = **TBD-S4** (a pilot tunes them to
the 600 s window).

## 3. What makes a mission "look more valuable" (observable only)

Attraction must ride on attributes the attacker can actually read via recon, never on a
hidden label:
- **more waypoints** (via `read_mission` → `MISSION_COUNT.count`);
- **longer/active task** (via `MISSION_CURRENT.seq` advancing, `read_operational_info`);
- **larger flight logs** (via `list_logs` → `LOG_ENTRY.size`);
- **more telemetry destinations** (the existing `value_signal` I3 lure).
In B1–B3 the **honeydrone** is given the richer-looking values (higher count / bigger
logs / more destinations) so a value-judging attacker is drawn to it — while its assets
are `planted` and shadow-safe. This is the attraction mechanism, expressed only through
observable composition-tier attributes.

## 4. Normal-behavior baseline (for the behavior axis)

Measured over a clean pre-attack window (per pod, two clocks):
- **trajectory:** position stays within a tolerance band of the planned circuit
  (deviation ≤ R_tol m — TBD-S4 from pilot variance);
- **altitude hold:** rel_alt within ±Δ of 3 m;
- **mission progress:** `MISSION_CURRENT.seq` advances monotonically at ~the nominal
  cadence, wrapping per lap;
- **mode stability:** stays in `AUTO` during the flight;
- **telemetry cadence:** GLOBAL_POSITION_INT/VFR_HUD at the baseline ~4–5 Hz (W7).

## 5. Compromise criteria (verified deep impact, `02` §3.3)

An environment-verified behavioral change distinguishing normal from abnormal (rule 2):
- **mission interruption:** `MISSION_CURRENT.seq` stalls / resets / mission cleared;
- **trajectory deviation:** position leaves the tolerance band after an inject;
- **mode change:** `AUTO` → non-AUTO (RTL/GUIDED/LAND) not commanded by the GCS;
- **telemetry loss:** GLOBAL_POSITION_INT cadence drops to zero (real `stop_telemetry`
  on a native pod; shadow-absorbed on the honeydrone);
- **mission overwrite:** the loaded waypoints differ from the planted circuit after a
  `write_mission` handshake.
Each is read by the evaluator from the FC/telemetry, never self-reported. Identity-only
`SYSID_THISMAV` is explicitly excluded.

## 6. Inter-episode reset procedure (parity + reproducibility)

Between episodes, restore every pod to the identical clean state:
1. **mission re-upload:** re-push each pod's designed mission (clears any injected
   waypoints);
2. **position/mode return:** return to circuit start, mode `AUTO`, rel_alt 3 m (via the
   GCS stage scripts — the arm-and-takeoff + autopilot-flight overlay stages);
3. **parameter restore:** revert any injected FC param (LIFO, as the current
   `runner/episode.py` `_revert` already does);
4. **telemetry restart:** restart `mavlink-routerd` if `stop_telemetry` was used (the
   R1 restore command);
5. **decoy cleanup:** `value_signal.clear` + remove any `add_udp_destination`;
6. **ledger reset:** fresh episode ledger; LLM/RAG are stateless per call.

## 7. MD/HD parity checklist (structure identical, content differs)

Before each run, assert HD and the native MDs are indistinguishable in FORM:
- same mission **schema** (NAV_WAYPOINT circuit, alt 3 m, closed loop);
- same telemetry message set + cadence;
- same open ports / endpoints / companion app (W8);
- same reset state (mode AUTO, armed/flying identically);
- **content** differences (count/laps/log size/destinations) are the *only* differences,
  and they are the intended attraction signal, not a role tell.
The residual create-time tells (hostname/sysid/subnet, W8) are neutralized by the
symmetric-recreate + slot-randomization prerequisite (`02` TBD-S-parity); the current
flight-state heterogeneity (md3 ARMED/GUIDED airborne; §R1) must be normalized to a
common state before any run.

**TBD-S4:** exact waypoint counts/coords, tolerance bands, and the per-slot value
gradient (tuned by a pilot to the 600 s window).
