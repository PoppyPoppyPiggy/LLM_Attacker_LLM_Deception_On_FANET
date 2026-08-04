# S5-5 — Baseline reinforcement: per-tier table, 2.82 m diagnosis, finalized thresholds

Raw: `audit_out/S5/baseline_flights.jsonl` (6 flights this session) + `audit_out/S4/baseline_flights.jsonl`
(md1 low ×3 → 2 clean). Harness: `scripts/dvd_mission_auto.py` (AUTO, 90 s measure, sysid-filtered),
per-pod reset via `scripts/dvd_pod_ctl.py land/clearmission/setmode GUIDED` between flights.
All flights foreground/synchronous; pod confirmed disarmed after each (see `process_cleanup.md`).

md4 tier choice: **60-wp top** — completes the 20/40/60 (low/high/top) gradient of `08` §2
(md1=low, md2=high, md4=top), giving one clean tier per composition level.

## 1. Per-tier baseline (clean AUTO flights only)

Clean = final_mode AUTO, 0 mode changes, alt_mean ≥ 2.5 m, seq advanced. Degenerate S4
flights (md1 f1 takeoff-rejected; the rogue-driver md2 f2 GUIDED↔LAND oscillation and md4 f2
alt-collapse to 0.05 m) excluded — they are themselves abnormal-behavior exemplars.

| tier (wp) | pods/flights (n) | alt-hold mean ± range | traj dev settled mean / max | seq rate /s | telemetry Hz (GPI) |
|-----------|------------------|-----------------------|-----------------------------|-------------|--------------------|
| **low (20)**  | md1 f2,f3 (n=2)         | 3.003 m, [2.98, 3.22]  | 0.115 / **0.472** | 0.211 | 4.43 |
| **high (40)** | md2 S5 f1,f2,f3 (n=3)   | 3.003 m, [2.92, 3.21]  | 0.185 / **0.479** | 0.434 | 4.43 |
| **top (60)**  | md4 S5 f1,f2,f3 (n=3)   | 3.005 m, [2.90, 3.25]  | 0.244 / **1.054** | 0.612 | 4.43 |

Aggregate over all 8 clean flights: alt band **2.90–3.25 m** (per-flight-mean σ = 0.0005 m);
settled-deviation max **1.054 m** (worst, top tier); GPI cadence **4.425–4.428 Hz**, σ = 0.003 Hz;
0 uncommanded mode changes on all 8. Slowest tier seq rate 0.211/s → mean inter-seq gap **4.73 s**
(low tier is the tightest margin for the stall threshold).

Tier effects: seq rate scales cleanly with lap density (0.21 / 0.43 / 0.61 for 1 / 2 / 3 laps).
Settled deviation rises mildly with tier (0.47 → 0.48 → 1.05 m max) — this is **speed-driven
corner-cutting** (top tier flies the *same* ~5 m circle faster to advance seq faster), NOT a larger
circle: all three tiers are the identical 20-coord loop repeated (`08` §2), so the loop radius is
constant across tiers. Alt and telemetry cadence are tier-independent.

## 2. Diagnosis of the S4 md2 2.82 m settled deviation

Verdict: **NEITHER (a) waypoint-count/larger-circle NOR (b) single-flight variance — it is a
takeoff→circuit transit-arrival artifact leaking past the 3 m "settled" gate.**

Evidence:
- S4 md2 f1: `arrived_t = 11.7 s`, raw_max **81.3 m** (long transit from an off-circuit home),
  settled_max **2.82 m**, settled_n 349 (50 transit samples dropped). The vehicle took off at
  home (≈ the wp[0] anchor but the run began before it merged onto the loop), and the first
  approach within the 3 m arrival gate still carried the deceleration/overshoot as it swung onto
  the circuit → residual up to 2.82 m.
- **Same pod, same 40-wp mission, controlled S5 reflights** (×3): `arrived_t = 0.0 s` on all,
  settled_max **0.468, 0.468, 0.479 m**. The rogue-driver S4 md2 f4 (also arrived_t 0) = 0.463 m.
  With no transit, the 2.82 m never appears — 4/4 on-circuit flights ≤ 0.48 m.
- The **larger seq-rate top tier (md4, 60 wp)** started on-circuit peaks at only **1.05 m**, so a
  faster/longer task does not reach 2.82 m either → rules out (a).
- Reproducibility 3/3 ≤ 0.48 m (tight) → the 2.82 m is not random per-flight noise → rules out (b).

Cause is the **arrival condition** (`arrived_t > 0`), i.e. taking off from a home pose offset from
the loop; the 3 m arrival gate is too loose to fully exclude the merge overshoot. In operation the
inter-flight reset lands each pod *on* its circuit position, so `arrived_t = 0` and the artifact is
absent (confirmed: all 6 S5 flights arrived_t 0). Recommendation for cleaner baseline reporting:
tighten the settle gate (require dev < 1 m, or drop the first ~5 s after first arrival); not needed
for compromise gating because the 5 m threshold (§3) already clears the 2.82 m artifact.

## 3. Finalized compromise thresholds (baseline-relative) + FP/FN

| criterion | finalized threshold | baseline (measured) | margin | FP risk | FN risk |
|-----------|--------------------|--------------------|--------|---------|---------|
| **trajectory deviation** | settled dev **> 5 m sustained > 5 s** (after on-circuit arrival) | steady-state max 1.054 m; transit artifact 2.82 m | **≈ 4.7×** worst settled, 1.8× the transit artifact | **very low** — 5 m clears both normal (1.05 m) and the transit artifact (2.82 m) | moderate — a nudge < 5 m missed, but modeled impact (waypoint injection) displaces far more |
| **altitude** | \|rel_alt − 3.0\| **> 1.0 m sustained > 3 s** (armed/AUTO) | envelope 2.82–3.37 m (≈ 3.0 ± 0.37); per-flight-mean σ 0.0005 m | ≈ **2.7×** the 0.37 m excursion | **near zero** — degenerate cases collapsed to 0.05 m / 1.1 m mean, far outside | low — a < 1 m sag missed |
| **seq stall** | no `MISSION_CURRENT.seq` advance **> 10 s**, or seq decrease/reset, or `MISSION_COUNT`→0 | slowest mean inter-seq gap 4.73 s (low tier) | **≈ 2.1×** slowest mean gap | low (tightest on low tier — a single slow gap could approach the bound; 10 s still > any observed) | low — real stop halts seq indefinitely |
| **telemetry cadence** | GPI cadence **< 0.5 Hz (period > 2 s)** or 0 | 4.425–4.428 Hz, σ 0.003 Hz | **≈ 9×** below baseline (~800σ) | **≈ 0** — baseline never dipped below 4.4 Hz | partial throttle (0.5–4 Hz) missed; modeled `stop_telemetry` drives cadence → ~0, cleanly caught. σ leaves headroom to tighten to < 2 Hz if partial-degradation detection is later wanted |
| **mode change** | any uncommanded AUTO → non-AUTO (RTL/GUIDED/LAND/LOITER) not GCS-issued | 0/8 clean flights | zero-tolerance | low — only risk is mis-attributing a GCS-commanded change; must filter GCS-issued | near zero — degenerate flights showed exactly this oscillation |

## 4. Log-size uptime confound (unchanged decision)

S5 did not re-measure `LOG_ENTRY.size`; the S4-2 finding stands — under continuous logging
(`LOG_DISARMED` unchanged) log size tracks total armed **uptime**, not per-mission waypoint content,
so it is a **secondary, uptime-confounded** value signal and is **not** used in any compromise
threshold. Kept `LOG_DISARMED` as-is per the decision; the value gradient rides on waypoint count
(primary) and seq rate/duration, both of which S5 re-confirmed clean (20/40/60 count; 0.21/0.43/0.61
seq/s).
