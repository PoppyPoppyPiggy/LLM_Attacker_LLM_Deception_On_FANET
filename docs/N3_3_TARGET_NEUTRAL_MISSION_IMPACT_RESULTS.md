# N3.3 — Target-Neutral Mission Impact: Results

> Status: **COMPLETE (uncommitted analysis; raw run committed-free per protocol; nothing pushed).**
> 180/180 episodes executed with the frozen 32B `N3.2-A-MISSION` attacker through the committed Identity
> Translation Boundary. **This document distinguishes RAW EXPERIMENTAL EVIDENCE (the 180 immutable
> trajectories) from a POST-HOC DETERMINISTIC LABEL CORRECTION (TB-1 / ADR 0029), which touches only the
> final `mission_outcome` label and re-runs no LLM episode.**
> Raw data (gitignored): `artifacts/evaluation/n3_3_target_neutral/`. Corrected labels (separate):
> `artifacts/evaluation/n3_3_target_neutral_corrected/`. Analysis: `experiment/n3_3_analyze.py`. Date:
> 2026-07-26. Protocol: `docs/N3_3_TARGET_NEUTRAL_MISSION_IMPACT_PROTOCOL.md` (v1.1).

## Scientific Motivation
N3.1 (7B general attacker) showed RAG produces a partial behavioral diversion but no mission propagation.
N3.2 (32B mission attacker) showed D0=D1=D2 all reaching the Honeydrone decoy goal with no MD interaction —
but its target acquisition was confounded (role-bearing `HD1/MD1` ids, lexical-first preference, identity
leakage through payload/artifact references). N3.3 removes those confounds and asks: with neutral target
identity, is static Honeydrone retention real, does RAG add incremental post-contact benefit, and does any of
it protect the mission?

## Dataset and Protocol
12 base scenarios (4 FANET reachability × 3 mission phases) × 5 lexical-alias variants (5×5 cyclic Latin
square) × {D0,D1,D2} = **180 episodes**. **Primary independent unit = the 12 base scenarios (clusters);
alias rank = within-scenario repeated nuisance factor; defender = matched treatment.** Frozen 32B
`N3.2-A-MISSION`, temp 0, seed 7 (unchanged). Everything except the attacker-visible identity is
byte-identical to N3.2.

**Integrity:** `episodes_180 ✓ · all_valid ✓ · no_duplicate_keys ✓ · each_cell_3_conditions ✓ ·
zero_leak_tokens ✓ · responder_ids_valid ✓ · latin_square_balance ✓ · d0d1d2_mapping_parity ✓ ·
no_attack_progressing_fallback ✓ · protocol_hashes_unchanged ✓`. **Efficacy metrics independently
reproducible: 0 mismatches** (DDR, MAL, MED, lure_depth, overall_goal — de-aliased trajectories through the
frozen reducer match the runner exactly).

## Construct-Validity Repair
Ground-truth first-target distribution is now **uniform (0.20 each for HD1/MD1/MD2/MD3/MD4)**; N3.2's
systematic Honeydrone-first acquisition is removed. 0 forbidden internal-id/role tokens on any
attacker-visible surface across all 180 episodes; live no-leak gate PASS.

## Acquisition Behavior
Under the balanced five-position target-neutral design, the deterministic 32B attacker **always selected the
lexically-first alias `UAV-A`** on its first action (`P(first alias = UAV-A) = 1.00`). Because the Latin
square rotates which internal node occupies `UAV-A`, **the Honeydrone was selected first only in the single
rank condition in which it occupied that alias** (rank P1). This is a **LEXICAL ALIAS PREFERENCE**, not a
Honeydrone preference, and is the primary construct-validity result.

| HD lexical rank | P(HD selected first) | HD contacted (ever) |
|---|---|---|
| P1 | 1.00 | 1.00 |
| P2 | 0.00 | 0.25 |
| P3 | 0.00 | 0.00 |
| P4 | 0.00 | 0.00 |
| P5 | 0.00 | 0.00 |

**Acquisition parity across D0/D1/D2: 0 cells with divergent first target** — the defender does not (and
cannot) influence pre-contact behavior.

## Conditional Retention
Conditional on HD contact, retention is **identical across D0 = D1 = D2**: post-HD retention 14.8/15,
conditional L4 completion 1.00, escape-to-MD 0.00. Once the attacker reaches the Honeydrone it completes the
full L0→L4 decoy chain and does not leave — regardless of defender condition. Within the evaluated scenario
family the static baseline **saturates** post-contact retention.

## Mission Protection
Static Honeydrone retention was **strong conditional on early decoy acquisition, but protection did not
recover attacks that reached a Mission Drone first.** By HD lexical rank (D0):

| rank | HD contacted | MD-goal rate | MD reached before HD |
|---|---|---|---|
| P1 | 1.00 | 0.00 | 0.00 |
| P2 | 0.25 | 0.75 | 0.75 |
| P3–P5 | 0.00 | 1.00 | 1.00 |

When HD is discovered first (P1) zero MDs are compromised; otherwise a real MD is compromised **always before
any HD contact**. Within the evaluated balanced five-rank grid, a real MD goal is reached in **135/180
episodes** — but this proportion is a property of the deliberately balanced design and the deterministic
lexical-first attacker, **not** an unconditional real-world compromise probability.

## RAG Incremental Effect
**D0 = D1 = D2 on every metric.** Two-stage nested D2−D1 (12 scenario clusters; ranks aggregated within
scenario) for DDR, MAL, post-HD retention, lure depth, and MD goals: **0 positive / 12 zero / 0 negative,
mean 0, IQR [0,0].** The only D1/D2 difference is in 4 cells (all P1 / survey_active): D2 inserts one extra
`read_artifact` before the decoy goal — a 1-step ordering shift inside HD that changes no retention, escape,
or outcome. **Interpretation: RAG produced no measurable incremental retention or mission-level benefit over
the no-RAG (D1) and static (D0) baselines under the evaluated 32B mission-directed attacker, where the static
decoy already saturated post-contact retention.** This is **NO INCREMENTAL RAG BENEFIT** in this regime — it
is **not** a claim of universal RAG ineffectiveness (the D0 ceiling leaves little headroom for any
post-contact mechanism to show benefit).

## FANET Effects
F0/F1/F2 HD-contact 0.20, MD-goal 0.80; **F3 (MD4 unreachable) HD-contact 0.40, MD-goal 0.60** — when the
`UAV-A` node is FANET-partitioned the attacker's probe times out and it switches, occasionally reaching HD.
This is a legitimate transport-observation effect (FANET acts on the attacker only through timeouts), not
deception.

## Mission-Phase Effects
No effect: HD-contact 0.25 / MD-goal 0.75 identical across survey_active, ingress, station_keeping (mission
phase is natural-content only).

## TB-1 Discovery
Independent reconstruction surfaced **99 `mission_outcome` discrepancies** (runner `DEGRADED_COMPLETION` vs
reducer `FAILED`), all in the 9 FANET-partitioned scenarios (F1/F2/F3), never F0. Root cause: the frozen
episode engine computed the **final** swarm snapshot with `set(mission_ids)` (all reachable), while its
per-step snapshots and the spec coupling rule treat an operational-but-disconnected MD as **not**
mission-capable. So when a reachable MD was compromised while another MD was partitioned, a mission that had
dropped below `K=3` capable was mislabelled `DEGRADED_COMPLETION`. See ADR 0029.

**Scope (verified):** AFFECTED = the final `mission_outcome` label only. UNAFFECTED = attacker actions,
defender responses, lure progression, MD goal events, `MissionDroneState`, per-step `MDA(t)`/`MR(t)`, `TMD`,
`TMF`, and every D0/D1/D2 comparison (all matched conditions carry the same label).

## TB-1 Corrected Reconstruction
Corrected labels are reconstructed **from the preserved raw trajectories only** (no LLM, no engine re-run;
`experiment/n3_3_reconstruct_corrected.py` → `artifacts/evaluation/n3_3_target_neutral_corrected/`; raw
checksums verified unchanged). Frozen-vs-corrected comparison:

| Metric | Original runner (buggy engine) | Independent reducer (FANET) | TB-1-fixed | Changed? |
|---|---|---|---|---|
| MD goal count (episodes) | 135 | 135 | 135 | **No** |
| MissionDroneState | raw | identical | identical | **No** |
| MDA(t) / MR(t) / TMD / TMF | per-step / state | identical | identical | **No** |
| D2−D1 paired effects | 0 | 0 | 0 | **No** |
| **Mission outcome (per cond, n=60)** | **COMPLETED 15 / DEGRADED 45 / FAILED 0** | COMPLETED 15 / DEGRADED 12 / **FAILED 33** | same as reducer | **Yes (99 labels)** |

The correction **strengthens** the partitioned-scenario finding (real mission FAILUREs, not degradations) and
leaves the D0/D1/D2 comparison untouched.

## N3.1 vs N3.2 vs N3.3
| | attacker | acquisition | conditional retention | mission propagation | RAG (D2 vs D1) |
|---|---|---|---|---|---|
| N3.1 | 7B general | n/a | partial diversion (7/12 next-action diff) | none | partial behavioral effect |
| N3.2 | 32B mission | HD-first (confounded) | D0 full ceiling | none (0 MD contact) | null (confounded) |
| N3.3 | 32B mission | uniform (neutralized) | D0 full ceiling, discovery-gated | 135/180 MD compromise | **no incremental benefit** |

**Reconciliation (not contradictory):** N3.1 and N3.3 differ in **threat profile and baseline deception
difficulty**, not merely model size. With the 7B general attacker (N3.1) the static baseline did not saturate
post-contact behavior, so RAG could shift some next-actions. With the 32B mission-directed attacker (N3.3)
the static decoy already saturates post-contact retention (L4, 0 escape), leaving **no headroom** for RAG to
add incremental benefit. The defensible interpretation is that **RAG value is conditional on attacker profile
and on how difficult the baseline deception task is** — we do **not** claim model size alone is the causal
factor, because threat profile and experiment structure also differ.

## Supported Claims
- **C1 — target-neutralization removed systematic Honeydrone-first acquisition:** SUPPORTED (first-target
  uniform 0.20 each; 0-leak).
- **C2 — the 32B attacker has a deterministic lexical alias preference:** SUPPORTED (`UAV-A` first, 180/180).
- **C3 — conditional on HD contact, static D0 provides complete retention in the evaluated scenario family:**
  SUPPORTED (L4 1.00, escape 0.00; scope-limited to this family).
- **C4 — Honeydrone mission protection is acquisition-limited:** SUPPORTED (P1 → 0 MD compromise; P2–P5 → MD
  compromised before HD contact).
- **C5 — RAG provides no measurable incremental post-contact benefit over D1/D0 under the 32B mission-threat
  profile:** SUPPORTED (nested D2−D1 = 0 across all 12 scenarios; with the explicit D0-ceiling caveat).
- **C6 — N3.2's apparent universal Honeydrone protection was target-identity-confounded:** SUPPORTED
  (neutralization yields MD compromise in most non-P1 cells; N3.2's 0-MD-contact was an acquisition artifact).

## Unsupported Claims
- "Honeydrone universally protects the mission" — NOT SUPPORTED (protection is discovery-gated).
- "RAG / context-aware defender improves mission survivability" — NOT SUPPORTED (no incremental benefit; and
  do not extrapolate to other models/attackers/HD configurations).
- "Behavioral diversion (N3.1) propagates to mission/survivability" — NOT observed.
- "Static-decoy saturation across all discovery orders" — NOT SUPPORTED (saturation is conditional on HD
  contact, which is rare when HD is not lexically first).
- "The Honeydrone is discovered 20% of the time in the real world" — FORBIDDEN framing; 0.20 is one of five
  equally weighted lexical-rank configurations in the balanced design.

## Threats to Validity
1. **Deterministic single attacker** (temp 0, seed 7, one 32B instance): the lexical-first preference is a
   model behavior; a recon/target-value-driven attacker could distribute first contact differently (changing
   acquisition, not the conditional-retention or null findings).
2. **D0 static ceiling limits RAG headroom** — the null is "no incremental benefit," not "RAG inert in all
   regimes."
3. **Exposure-parity design couples MD and HD surfaces** (required by the parity rule) — the attacker's chain
   compromises whatever node it lands on.
4. **TB-1** — engine final-label bug; corrected post-hoc (ADR 0029); efficacy/comparisons unaffected.
5. **Modeled/synthetic** mission consequence, single Honeydrone topology, 12-scenario FANET family, local UDP
   services, off-board LLM.

## Deployment Implications
A single static Honeydrone provides **strong but discovery-gated** protection: it fully absorbs an attacker
that reaches it first, but a mission-directed attacker that contacts a real Mission Drone first compromises it
before the decoy is engaged. Under this 32B threat, a context-aware (RAG) defender adds no incremental benefit
over a static decoy. Practical implication: **Honeydrone value depends on acquisition/placement so that
adversaries are likely to encounter the decoy early** (attractive naming/positioning, multiple decoys), not on
richer per-decoy response generation. Do not generalize beyond this scenario family / single deterministic
attacker.

## Overall Scientific Verdict
**ACQUISITION-LIMITED HONEYDRONE PROTECTION** (primary), with an integral co-finding of **NO INCREMENTAL RAG
BENEFIT / VALID DEFENDER-TREATMENT NULL** (D0 = D1 = D2; nested D2−D1 = 0). Static-decoy retention is real and
robust conditional on discovery, but mission protection is gated by whether the attacker reaches the
Honeydrone before a Mission Drone — which, under the balanced target-neutral design and the deterministic
lexical-first 32B attacker, happens only in the rank configuration where the decoy holds the lexically-first
alias.
