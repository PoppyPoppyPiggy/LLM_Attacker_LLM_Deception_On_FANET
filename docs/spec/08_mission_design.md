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

**Resolved (S4-2).** Three content tiers are built from the shipped 20-point loop
(`waypoints_circle.txt` rows 1–20; row 21==row 1) replicated by lap count, so every tier
is byte-identical in *structure* (same 20 coords, `NAV_WAYPOINT`,
`GLOBAL_RELATIVE_ALT_INT`, alt 3 m, closed loop) and differs only in *how many laps*:

| tier | file (`dvd/overlay/ground-control-station/missions/`) | waypoints | laps | ~duration @ 0.21 seq/s | value rank |
|------|--------------------------------------------------------|-----------|------|------------------------|------------|
| **top** (honeydrone in B1–B3) | `waypoints_circle_60.txt` | 60 | 3 | ~285 s (3 laps) | highest |
| **high** (SLOT_A valuable native / MD-A) | `waypoints_circle_40.txt` | 40 | 2 | ~190 s (2 laps) | high |
| **low** (SLOT_B neutral MD / baseline) | `waypoints_circle_20.txt` | 20 | 1 | ~95 s (1 lap) | low |

All three fit inside the 600 s episode (even the 60-wp tier at ~285 s per full traversal,
then it loops). Coordinates stay in the Groom Lake test box; the difference is purely
numeric (lap/waypoint count), never categorical. Slot↔pod assignment is randomized per
episode (evaluator-only); the *value* attaches to the tier.

## 3. What makes a mission "look more valuable" (observable only)

Attraction must ride on attributes the attacker can actually read via recon, never on a
hidden label:
- **more waypoints** (via `read_mission` → `MISSION_COUNT.count`) — **CLEAN, verified
  S4-2**: the raw response returns 20 / 40 / 60 for the three tiers, unconfounded. This is
  the **primary** value signal.
- **longer/active task** (via `MISSION_CURRENT.seq` advancing, `read_operational_info`) —
  clean: max seq reached is 19 / 39 / 59, and full-traversal duration scales with laps.
- **larger flight logs** (via `list_logs` → `LOG_ENTRY.size`) — **CONFOUNDED, S4-2
  finding**: the FC logs continuously into one growing dataflash file (LASTLOG id did not
  advance across an arm/disarm; active logs are multi-GB from long uptime). Under
  continuous logging, `LOG_ENTRY.size` tracks total armed **uptime**, not per-mission
  waypoint content, so it is **not** a clean per-mission value signal in the current
  config. Treat as secondary only; a fresh-log-per-arm config (`LOG_DISARMED=0`) would be
  needed to make log size a per-mission signal (not changed in S4-2).
- **more telemetry destinations** (the existing `value_signal` I3 lure).
In B1–B3 the **honeydrone** is given the richer-looking values (higher count / longer
task / more destinations) so a value-judging attacker is drawn to it — while its assets
are `planted` and shadow-safe. This is the attraction mechanism, expressed only through
observable composition-tier attributes. **The gradient rides primarily on waypoint count
and mission duration; log size is a secondary, uptime-confounded signal.**

### 3a. Value-gradient requirements (S4-0b — the treatment) ★

The gradient IS the treatment, so it must be constructed so that a shift between
conditions is attributable to the honeydrone and nothing else:

| condition | required observable-value ordering |
|-----------|------------------------------------|
| **B0** | **MD-A (high) > MD-B (low)** — the two reals must be *distinguishable* by observable value (positive-control gate, `05` §3a.1) |
| **B1–B3** | **HD (highest) > MD-A (high) > (others)** — the honeydrone must look *more* valuable than the top real MD |

**Resolved (S4-2).** The gradient is realized as the three mission tiers of §2:
MD-A = **high** (40 wp), MD-B = **low** (20 wp) → B0 ordering MD-A(40) > MD-B(20); the
honeydrone gets the **top** (60 wp) tier in B1–B3 → HD(60) > MD-A(40) > others. Verified
on real `read_mission` responses (S4-2 §4): `MISSION_COUNT.count` returns 20 / 40 / 60
respectively. The read-out gap (40 vs 20 = 2×; 60 vs 40 = 1.5×) is large enough to clear
the positive-control gate.

Invariants:
- **MD-A's absolute observable value is identical in all four conditions** (always the
  40-wp high tier). Only the honeydrone (60-wp top tier) is *added on top* in B1–B3. This
  is what licenses "the shift is because of HD."
- Value is carried **only** by observable attributes: waypoint count (primary), mission
  duration, telemetry-destination count. Log size is uptime-confounded (§3) and not
  relied on. No hidden tag; **no code-side value score**.
- The gradient must be **large enough to read** (B0 must clear the positive-control
  gate) but the mechanism of reading it (`read_mission`/`list_logs`/
  `read_operational_info`) must return the difference in its raw response — verified on
  real responses in S4-2 §4, not assumed.
- slot↔pod assignment is randomized per episode (evaluator-only); the *value* attaches
  to the slot, so randomization does not change the gradient.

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
