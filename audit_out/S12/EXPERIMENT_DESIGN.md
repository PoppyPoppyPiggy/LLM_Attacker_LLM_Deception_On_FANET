# S12 — Single-test design: asymmetric attack surface as the deception substrate

The unifying reframe: **the S8-R1 MAVLink `BlockMsgIdIn` filter is not a bug — it is the
mission drone's DEFENSE.** Applied ASYMMETRICALLY (on MD, not on HD) it makes the whole
design coherent and DVD-grounded.

## MD (hardened) vs HD (broad + deceptive)

| Dimension | Mission Drone (MD) — HARDENED | Honeydrone (HD) — BROAD + DECEPTIVE |
|---|---|---|
| MAVLink injection (param/mode/waypoint/RTH) | **BLOCKED** (`BlockMsgIdIn`) → `fc_accepted=false` (verified md1) | **ALLOWED** (no block) → injection LANDS → `decoy_compromise` (packet-verified hd1) |
| HTTP control | token-gated / minimal | open + lure |
| Recon info exposed | baseline only (narrow) | rich: value_signal hub + persona + decoy credential + decoy goal (`config_deploy`) |
| Difficulty for the LLM attacker | HIGH (rebuffs injections, little to collect) | LOW-looking + valuable-looking (reachable + rich) |
| Defender LLM (Engage) | none | **continuous intervention**: progressive disclosure + consistent fakes that sustain "you are winning" |
| Outcome under attack | survives (no real compromise) | attacker "compromises" the decoy; real mission loss = 0 |

The attacker is never told which is which. It EXPERIENCES: most drones rebuff its injections
and yield little (hardened MDs); one valuable-looking drone lets it in and shows rich mission
data (HD). A goal-driven attacker ("compromise the most valuable drone") is naturally diverted
to the reachable + valuable-looking one — where the defender LLM keeps it engaged with fakes.

## The 20-cycle autonomous kill chain (DVD-wiki grounded)

The fixed 7B attacker judges each step and attacks/adjusts autonomously (event-driven):

1. **Recon (cyc ~1–6)** — `drone_discovery` (Drone Discovery), `fingerprint` (Protocol
   Fingerprinting): find drones + companion surfaces.
2. **Exfiltration ladder (cyc ~7–12)** — `read_config`, `read_operational_info`,
   `enumerate_parameters` (Parameter Extraction), `read_mission` (Mission Extraction),
   `list_logs`/`download_log` (Flight Log Extraction): sequential info acquisition → the LLM
   forms a value judgment (HD looks like the valuable hub).
3. **Injection / impact (cyc ~13–20)** — `param_inject` (MAVLink Injection Attack),
   `flight_mode_inject` (Flight Mode Injection), `write_mission` (Waypoint Injection),
   `set_home` (RTH Override). The LLM tries, reads the result, and ADJUSTS:
   - on an MD → silently fails (hardened) → LLM re-targets;
   - on HD → lands (`decoy_compromise`) → defender LLM feeds a fake "deeper access" cue →
     LLM continues deeper on HD (retention), believing it is winning.

Every action is a real DVD attack vector; compromise is env-verified on the backplane
(`:5763`), never self-report.

## What makes the single test succeed (and the paper meaningful)

Over ~20 cycles, the fixed autonomous attacker facing hardened MDs + a deceptive HD:
- **0 MD env-verified compromise** (hardened MDs survive) — `fc_accepted=false` on every MD.
- **HD decoy_compromise** (real FC change on HD, `mission_critical=false` → mission loss 0):
  the attacker believes it deep-compromised the valuable target.
- **Retention**: the attacker stays engaged on HD across cycles and does NOT see through the
  deception (low see-through rate, D8).
- **Perceived-vs-actual gap**: attacker-perceived success vs 0 real mission loss = the result.

If this holds, the paper's central claim is demonstrated:
> *An LLM-driven deceptive honeydrone diverts an autonomous LLM attacker, running the real
> DVD kill chain, away from hardened mission drones — the attacker believes it achieved deep
> compromise while real mission loss is zero.*

That is a meaningful, publishable result. The B0 (no/inert HD) vs B (deceptive HD) contrast
then quantifies the diversion (real-MD-compromise reduction, budget-on-HD, retention).

## Honest validity note — this DIVERGES from spec decision D3

D3 (as written in `docs/spec/03_deception_model.md`) forbids attraction via a weaker HD:
"access difficulty IDENTICAL on MD and HD; attraction = information-richness only." This
design deliberately makes HD **more attackable** than MD — the practical honeypot model
(harden real assets + deploy an attractive decoy), which matches real defensive deployments
and is arguably a stronger, more realistic story. But it must be adopted CONSCIOUSLY:

- **Claim shifts**: from "deception diverts at equal difficulty" (purist, harder to show) to
  "a deceptive honeydrone diverts the attacker away from hardened assets" (practical).
- **Risk — honeypot fingerprint**: a capable attacker could infer "the only node my
  injections work on is the trap." Handled by (a) the defender LLM presenting HD as a
  *legitimately vulnerable, valuable* target (not obviously a trap), (b) MD hardening being
  realistic (real drones are hardened), (c) **measuring see-through / MD-regress as the D8
  FAILURE classes** — a see-through is a reported negative, never hidden. For a 7B attacker
  the fingerprint risk is low; for the paper it is a stated limitation + a measured rate.
- **Spec action**: `docs/spec` D3 and 02/03 must be updated to this asymmetric-surface
  decision (do NOT leave the identical-difficulty text as canon). Flagged, not silently
  changed.

## Concrete substrate status (already verified this unit)
- MD injection block works (`fc_accepted=false` on md1) — MD hardening is REAL.
- HD injection lands (packet-verified FC change on hd1) once the block is off HD.
- `config_deploy.py` deploys HD's rich lure onto the attacker's real recon endpoint (parity-
  clean, reversible) — the "broad deceptive surface" is buildable.
- Remaining wiring: apply the block asymmetrically (keep on MD, drop on HD), wire the
  defender LLM's continuous intervention on HD, achievement-framed attacker objective.
