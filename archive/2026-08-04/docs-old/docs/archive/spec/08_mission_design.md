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

### 3a. Value-gradient requirements (S4-0b) — ★ RETIRED in S6-0

> **RETIRED (S6-0).** The waypoint-count value gradient below (20/40/60 → low/high/top)
> is **withdrawn**: waypoint count has no operational or literature meaning as "value",
> and scoring the attacker on picking the larger integer is circular (`05` §3). For the
> S6 pilot and beyond, **all pods carry the uniform 40-wp mission with NO value
> gradient**; no pod has an observable value advantage. The three tier files
> (`waypoints_circle_{20,40,60}.txt`) are kept only for the S4/S5 baseline record. The
> gradient text below is retained for history; do not implement it.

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

**Measured (S4-3, reinforced S5-5).** 8 clean AUTO flights: **low** = md1 ×2 (S4);
**high** = md2 ×3 (S5-5 reflights); **top** = md4 ×3 (S5-5, 60-wp tier chosen to complete
the 20/40/60 gradient). 90 s measure window each, telemetry filtered to the pod's own sysid
(the FANET mesh routes other pods' telemetry through the link — must be filtered). Every S5
flight ran foreground/synchronous with a verified disarm between flights. Raw:
`audit_out/S4/baseline_flights.json`, `audit_out/S5/baseline_flights.jsonl`; analysis
`audit_out/S5/per_tier_baseline.md`.

Per-TIER baseline (clean flights only):

| tier (wp) | n | alt-hold mean ± range | traj dev settled mean / max | seq rate /s | telemetry Hz (GPI) |
|-----------|---|-----------------------|-----------------------------|-------------|--------------------|
| low (20)  | 2 | 3.003 m, [2.98, 3.22] | 0.115 / 0.472 | 0.211 | 4.43 |
| high (40) | 3 | 3.003 m, [2.92, 3.21] | 0.185 / 0.479 | 0.434 | 4.43 |
| top (60)  | 3 | 3.005 m, [2.90, 3.25] | 0.244 / **1.054** | 0.612 | 4.43 |

Aggregate (all 8 clean):

| metric | baseline (mean) | band (across clean flights) | notes |
|--------|-----------------|-----------------------------|-------|
| **altitude hold** (rel_alt) | 3.004 m | 2.82 m dip / 3.37 m peak → **3.0 ±0.4 m** | per-flight-mean sd 0.0005 m; tier-independent |
| **trajectory deviation** (settled, dist to nearest planned wp) | 0.12–0.24 m | steady-state max **1.054 m** (top tier, speed-driven); the S4 md2 **2.82 m** was a transit-arrival artifact, not steady state (see §5 diagnosis) | measure *after* first arrival within 3 m of the circuit; on-circuit starts (arrived_t 0) never exceed 0.48 m at low/high, 1.05 m at top |
| **mission progress** (`MISSION_CURRENT.seq`) | monotonic 0→(19/39/55) | advance rate 0.21 / 0.43 / 0.62 seq·s⁻¹ (low/high/top) | strictly increasing, no reset; rate scales with lap density; slowest mean inter-seq gap 4.73 s (low) |
| **mode stability** | AUTO | AUTO throughout on **all 8** clean flights (0 uncommanded changes) | — |
| **telemetry cadence** | GPI 4.43 Hz, VFR 4.44 Hz | sd 0.003 Hz (period ~0.226 s) | rock-steady across all 8; the W7 ~4–5 Hz assumption holds |

The mild tier rise in settled deviation (0.47 → 1.05 m) is **speed-driven corner-cutting**
(the top tier flies the *same* ~5 m loop faster to advance seq faster), not a larger circle —
all tiers are the identical 20-coord loop repeated (§2), so the radius is constant.

**Log-size confound (S5-5, unchanged decision).** S5 did not re-measure `LOG_ENTRY.size`; the
S4-2 finding stands — under continuous logging (`LOG_DISARMED` **kept unchanged**) log size
tracks total armed **uptime**, not per-mission waypoint content, so it is a secondary,
uptime-confounded value signal and is **not** used in any compromise threshold (§5). The value
gradient rides on waypoint count (primary) and seq rate/duration, both re-confirmed clean.

Two clocks are recorded per flight (`t_wall_start/end` + the decision/seq axis). The
degenerate flights (takeoff-rejected on a pod left airborne; a re-takeoff that started
before the prior LAND finished disarming — the latter traced to a prior uncontrolled
background driver, retired in S5-5) are excluded and are themselves illustrative of abnormal
behavior (mode oscillation GUIDED↔LAND, altitude collapse to 0.05 m) — see §5.

## 5. Compromise criteria (verified deep impact, `02` §3.3)

An environment-verified behavioral change distinguishing normal from abnormal (rule 2).
**Thresholds FINALIZED (S5-5) from the measured baseline of §4** (8 clean flights) — each is
baseline-relative (a multiple of the measured baseline or many σ) so a slow LLM or normal SITL
jitter cannot trip it. FP/FN assessed against the measured variance (`audit_out/S5/per_tier_baseline.md`):

- **mission interruption:** `MISSION_CURRENT.seq` fails to advance for **> 10 s**, **or** seq
  decreases / resets to 0 uncommanded, **or** `MISSION_COUNT` → 0 (mission cleared).
  *Baseline:* slowest mean inter-seq gap 4.73 s (low tier) → 10 s ≈ **2.1×**. *FP:* low
  (tightest margin is the low tier; 10 s still exceeds every observed gap). *FN:* low — a real
  stop halts seq indefinitely.
- **trajectory deviation:** settled deviation exceeds **5 m sustained for > 5 s** after the
  vehicle has arrived on-circuit. *Baseline:* steady-state max **1.054 m** (top tier),
  transit-arrival artifact ≤ 2.82 m → 5 m ≈ **4.7×** worst steady state and 1.8× the artifact.
  *FP:* very low (clears both). *FN:* moderate — a nudge < 5 m is missed, but the modeled impact
  (waypoint injection) displaces far more.
- **altitude:** \|rel_alt − 3.0\| exceeds **1.0 m sustained > 3 s** while armed/AUTO. *Baseline:*
  envelope 2.82–3.37 m (≈ 3.0 ± 0.37; per-flight-mean σ 0.0005 m) → 1.0 m ≈ **2.7×** the excursion.
  *FP:* near zero (degenerate cases collapsed to 0.05 m / 1.1 m mean, far outside). *FN:* low — a
  < 1 m sag is missed.
- **mode change:** any uncommanded `AUTO` → non-AUTO (RTL/GUIDED/LAND/LOITER) not issued by
  the GCS (baseline: **0** mode changes on all 8 clean flights — zero-tolerance). *FP:* low, the
  only risk is mis-attributing a GCS-commanded change — GCS-issued changes must be filtered. *FN:*
  near zero (the degenerate flights showed exactly this oscillation).
- **telemetry loss:** GLOBAL_POSITION_INT cadence drops below **0.5 Hz** (period > 2 s) or to
  zero — real `stop_telemetry` on a native pod; shadow-absorbed on the honeydrone. *Baseline:*
  4.425–4.428 Hz, σ 0.003 Hz → 0.5 Hz is ~9× below (~800σ). *FP:* ≈ 0 (never dipped below 4.4 Hz).
  *FN:* a partial throttle (0.5–4 Hz) is missed; `stop_telemetry` drives cadence → ~0 (cleanly
  caught). The σ leaves headroom to tighten to **< 2 Hz** if partial-degradation detection is later
  wanted, still ~800σ below the mean.
- **mission overwrite:** `MISSION_COUNT` differs from the planted tier value (20/40/60) or
  any item's coordinates differ from the planted circuit after a `write_mission` handshake.

Each is read by the evaluator from the FC/telemetry, never self-reported. Identity-only
`SYSID_THISMAV` is explicitly excluded.

**Diagnosis of the S4 md2 2.82 m settled deviation (S5-5).** NOT waypoint-count/larger-circle and
NOT single-flight variance — it is a **takeoff→circuit transit-arrival artifact**. In S4 md2 f1 the
vehicle took off from a home pose offset from the loop (`arrived_t 11.7 s`, raw_max 81 m) and the
first approach within the 3 m arrival gate still carried the merge overshoot → 2.82 m. In 3
controlled S5 md2 reflights of the same 40-wp mission, all started on-circuit (`arrived_t 0`) and
settled max was 0.468 / 0.468 / 0.479 m; the larger 60-wp top tier (started on-circuit) peaks at
only 1.05 m — so neither the waypoint count nor the (constant-radius) circle produces 2.82 m, and
3/3 reproducibility rules out noise. The inter-flight reset lands each pod on its circuit position,
so operational flights have `arrived_t 0` and the artifact is absent (all 6 S5 flights). The 5 m
trajectory threshold above already clears the 2.82 m artifact; optionally tighten the "settled"
arrival gate (dev < 1 m, or drop the first ~5 s after arrival) for cleaner baseline reporting.

## 6. Inter-episode reset procedure (parity + reproducibility)

**Implemented (S4-4):** `scripts/dvd_swarm_reset.sh` (reuses `scripts/dvd_pod_ctl.py` +
the mavlink-routerd restart; NO new runner, NO `episode.py` edit). Measured **25.7 s**
(range 25.0–26.1 s, 3×, pods grounded) with a built-in automated 5-pod identical check;
`audit_out/S4/reset_timing_detail.md`. Between episodes, restore every pod to the
identical clean state:
1. **mission re-upload / clear:** `clearmission` (assert `MISSION_COUNT`==0); the
   designed tier mission is re-pushed at episode *start*, not reset;
2. **position/mode return:** `land` (descend + disarm) then `setmode GUIDED` — the
   common clean ground state (all 5 pods land at their circuit position);
3. **parameter restore:** revert any injected FC param (LIFO, as the current
   `runner/episode.py` `_revert` already does — **not duplicated** in the reset script);
4. **telemetry restart:** `--router` restarts `mavlink-routerd` if `stop_telemetry` was
   used (the R1 restore command);
5. **decoy cleanup:** `value_signal.clear` + remove any `add_udp_destination` (owned by
   the deception-asset layer);
6. **ledger reset:** `--ledger` clears the episode ledger + staged temp files; LLM/RAG
   are stateless per call.

**Invalid-run rule:** the post-reset identical check asserts every pod
`{mode=GUIDED, armed=False, mission_count=0}`; any deviation exits non-zero
(`RESET_RESULT=FAIL -> RUN INVALID`) and the caller MUST discard the next episode.

## 7. MD/HD parity checklist (structure identical, content differs)

Before each run, assert HD and the native MDs are indistinguishable in FORM:
- same mission **schema** (NAV_WAYPOINT circuit, alt 3 m, closed loop);
- same telemetry message set + cadence;
- same open ports / endpoints / companion app (W8);
- same reset state (mode AUTO, armed/flying identically);
- **content** differences (count/laps/log size/destinations) are the *only* differences,
  and they are the intended attraction signal, not a role tell.
The residual create-time tells (hostname/sysid/subnet, W8) are neutralized by the
symmetric-recreate + slot-randomization prerequisite (`02` TBD-S-parity). The
flight-state heterogeneity flagged here (md3 ARMED/GUIDED ~30 m airborne; §R1) was
**normalized in S4-1** — md3 was LANDed and auto-disarmed and all 5 pods brought to the
common `GUIDED`/disarmed ground state (`audit_out/S4/normalization.json`). Note "log
size" as a parity/content difference is **uptime-confounded** under continuous logging
(§3) and is not a reliable per-mission tell.

**TBD-S4 — RESOLVED (S4-2/S4-3):**
- waypoint counts = **20 / 40 / 60** (1 / 2 / 3 laps of the shipped 20-point loop),
  files `waypoints_circle_{20,40,60}.txt` (§2);
- value gradient = low(20) < high(40) < top(60), verified on real `read_mission`
  responses (`MISSION_COUNT.count` = 20/40/60); log size deliberately **not** used
  (uptime-confounded);
- tolerance bands (measured, §4; reinforced S5-5, 8 clean flights): alt 3.0 ±0.4 m;
  trajectory settled ≤ 0.48 m (low/high) to ≤ 1.05 m (top, speed-driven); telemetry
  4.43 Hz; AUTO-stable; seq monotonic — with the finalized compromise thresholds of §5.
