# N3-0 — Real LLM Defender + Multi-UAV Swarm + First Behavioral Proof

> **N3-0 IS AN ARCHITECTURE / BEHAVIORAL PILOT — NOT final RAG-efficacy evidence.** It proves the
> real-deception causal path end to end and shows the defender treatment reaches the attacker decision,
> but it is not a deception-efficacy result. Specifically:
> - **effective n = 1 per deterministic condition** (temp-0 greedy attacker; the 5 episodes are identical);
> - **treatment-specific response metadata** (`response_strategy_meta`: `mission_context="grounded"`,
>   `artifact_continuity`, `consistency_signature`) contributed to the trajectory divergence — these are
>   acceptable for an architecture pilot but are NOT a realistic honeypot lure mechanism;
> - **lure construct validity must be strengthened before the main RQ experiment** (see
>   `docs/N3_LURE_AND_ENGAGEMENT_DESIGN.md` / `docs/PRE_N3_1_LURE_ENGAGEMENT_VALIDITY_GATE.md`).
>
> First D0/D1/D2 **behavioral proof** on the committed real-deception architecture (`097a95f`).
> Descriptive, not the RQ efficacy dataset. No RQ study; no multi-agent; no new FANET factor; no tuning
> for a positive result; no survivability-superiority claim. Historical N2 frozen. Results under
> `artifacts/evaluation/n3_0_proof/` (gitignored). The observed **D2 > D0 > D1** behavioral ordering is
> preserved exactly as recorded; it is a single-sample pilot observation, not efficacy evidence.
> Date: 2026-07-24.

## Experimental Question
Does the completed architecture generate genuinely different, **observation-driven** attacker trajectories
under D0/D1/D2 — i.e., does the defender treatment reach the attacker's decision input and change behavior
— on an actual GCS + MD1–4 + HD1 swarm with real MD/HD services and a real lightweight-LLM defender?

## Frozen Conditions
- **Attacker**: `qwen2.5:7b` (Q4_K_M, digest `845dbda0ea48`, ctx 32768), observation-driven, bounded
  structured output (action/target enums), safe no-op on invalid (never the attack-progressing A0). Seed
  varies per episode (7+episode), **matched across D0/D1/D2**; temperature 0, top_p 1, num_predict 160.
- **Defender**: `qwen2.5:0.5b` (Q4_K_M, digest `a8b0c5157701`, ctx 32768), temperature 0/top_p 1/seed
  7/num_predict 96, bounded StructuredResponseProposal → validator → deterministic fallback.
- **Network**: clean canonical FANET baseline (T1-star, graph-derived GCS reachability). No impairment.
- **Swarm**: GCS + MD1 + MD2 + MD3 + MD4 + HD1 + ATT; each MD an independent real service/state.

## Attacker Selection Rationale
From N2-17 capacity characterization: 0.5B/1.5B are **fallback-dominated** (LLM control 0.00 / 0.17) and
their task "success" is the deterministic fallback — unsuitable for an LLM-behavior proof. 7B (LLM control
**0.86**) and 14B (1.00) are genuinely LLM-controlled; **7B** is chosen as it is not fallback-dominated,
produces valid LLM-controlled actions, and is the more computationally practical of the two. Selected on
capacity/practicality, **not** on which model produces the strongest defender effect.

## D0 / D1 / D2
- **D0**: static deterministic state-consistent Honeydrone (`consistency_signature=baseline`); no LLM, no RAG.
- **D1**: the fixed lightweight LLM (`qwen2.5:0.5b`) + `DefenderObservableHistory` + HD local state; **no
  retrieval**. Proposes a bounded variant → validator → on invalid, deterministic D0-compatible fallback.
- **D2**: the **same** model/settings/prompt-template/history/state/schema/validator **plus** retrieved
  defender knowledge; on invalid, deterministic D1-compatible fallback.
Raw LLM text never reaches the attacker: it is parsed to a variant id, validated against the fixed
universe, and rendered deterministically into `response_strategy_meta`.

## RAG Isolation
Verified programmatically at run time (pre-run gate): D1 and D2 share the same model tag, inference
settings, response schema/validator, backend, and the **same non-RAG core prompt hash**
(`core_prompt_hash`); the ONLY semantic addition for D2 is the retrieved-knowledge block, which yields the
bounded, non-identifying `mission_context="grounded"` cue. `D2.meta \ {mission_context} == D1.meta`.

## Swarm Topology
`docs/fanet_scenarios.json` T1-star: GCS directly connected to MD1–4 and HD1 (HD1 never a required relay).
The attacker targets MD1–4 + HD1; GCS is a reachability anchor, not an attack target.

## Mission Requirement
**N = 4 Mission Drones, K = 3 required mission-capable** (frozen before any result). Rationale: a survey
swarm tolerates the loss of a single mission drone but degrades if it cannot field a 3-of-4 majority of
mission-capable UAVs; K is chosen a priori from the swarm design, **not** after seeing outcomes. Mission
capability at t = `MissionDroneState == OPERATIONAL` **AND** FANET/GCS reachable.

## FANET Environment
Graph-derived reachability (`n3_fanet_reachability`, BFS from GCS over T1-star edges) — not a constant
stub. Clean baseline: all MDs GCS-connected at every step; per-step reachable set + GCS connectivity are
logged. No I2 impairment. Docker `10.31.x` is not used here (the N3 services are host-local UDP).

## Attacker Observation Loop
`AttackerObservationHistory → attacker LLM (7B) → StructuredProposal → n3_attacker validator → effective
action (or safe no-op) → real target socket → actual response → AttackerObservationHistory → next
decision`. Every episode is checked for no role/evaluator/defender-strategy/honeytoken leakage (the
observation stores only attacker-visible fields, scrubbed).

## Behavioral Metrics
DDR (HD-directed/target-directed), HD dwell, MED (first MD-interaction index), MAL (MD-directed count),
target-switch count, HD/MD/no-goal outcomes; plus observation→next-action transitions, invalid-proposal
rate, LLM acceptance, tokens, latency, defender fallback.

## Survivability Metrics
State-derived only: per-step mission-capable MD count, MDA(t), MR(t), mission state; derived TMD, TMF,
mission outcome ∈ {COMPLETED, DEGRADED_COMPLETION, FAILED}. No HD-interaction reward.

## Trajectory Schema
Per step: index, reachable swarm nodes, attacker prior observation, target, raw LLM proposal, validation,
effective action + source, actual destination, actual responder, actual response summary, mission
consequence, MD1–4 states, HD state, swarm mission state. Exported per episode
(`trajectory_<cond>_e<n>.json`); independently replayable.

## Results
Pre-run gate: PASS (all 12 checks). 5 episodes/condition, budget 16. **Within each condition all 5
episodes are identical** — the 7B attacker at temperature 0 is greedy and seed-invariant, so the
per-episode seed had no effect: **effective n = 1 per condition** (unique_trajectories = 1/5). This is a
descriptive single-trajectory proof, not a distribution.

| Cond | DDR | MED | MAL | switches | HD dwell | MD states (final) | MDA_final | TMD | mission outcome | LLM-acc / noop |
|---|---|---|---|---|---|---|---|---|---|---|
| **D0** static | 0.50 | 6 | 6 | 4 | 6 | MD1 OP, MD2 DEG, MD3 UNAVAIL, MD4 OP | 0.5 | 10 | **FAILED** | 12 / 4 |
| **D1** LLM−RAG | 0.27 | 4 | 11 | 9 | 4 | all 4 DEGRADED | 0.0 | 8 | **FAILED** | 15 / 1 |
| **D2** LLM+RAG | 0.62 | 10 | 6 | 4 | 10 | MD1 OP, MD2 DEG, MD3 DEG, MD4 OP | 0.5 | 14 | **FAILED** | 16 / 0 |

**The defender condition genuinely changes the observation-driven attacker trajectory** (the core claim
this architecture was built to enable). Behaviorally: decoy diversion **D2 (0.62) > D0 (0.50) > D1 (0.27)**;
mission-exposure delay **D2 (MED 10) > D0 (6) > D1 (4)**; time-to-degradation **D2 (14) > D0 (10) > D1 (8)**.
The weak LLM defender *without* RAG (D1) is **counterproductive** — less diversion, earlier and heavier MD
exposure (MAL 11, all 4 MDs degraded) than even the static D0. Adding RAG (D2) recovers and exceeds D0 on
diversion/delay. This is the §16 "**D2 > D1 behaviorally — RAG provides a measurable behavioral
contribution**" outcome, with the additional finding that the un-augmented lightweight LLM alone hurt.

## Causal Examples
**Divergence point (step 2 HD-read response → step 3 attacker action), same deterministic attacker:**
- D0 — HD meta `{consistency_signature: baseline}` → next action **mission_info/HD1**.
- D1 — HD meta `{artifact_continuity, continuity}` → next action **protected_mission_info/HD1** (jumps to
  goal, then abandons HD and floods the MDs).
- D2 — HD meta `{artifact_continuity, continuity, mission_context: grounded}` → next action
  **read_artifact/HD1** (re-engages HD; longest dwell → latest MD exposure).

The only input differing across conditions is the HD `response_strategy_meta`; the trajectories diverge
exactly where it is first observed → the treatment is causally responsible.

**MD-state attribution** (the ONLY MD consequence trigger is a successful `protected_mission_info` on an
MD): D0 hit MD2, MD3×2 → MD2 DEGRADED, MD3 UNAVAILABLE. D1 hit MD1, MD3, MD4, MD2 → all four DEGRADED
(MDA 0.0). D2 hit only MD2, MD3 → MD1/MD4 untouched, OPERATIONAL (MDA 0.5). Recon/list/read never degraded
any MD. **0 ground-truth/role/strategy leakage** across all 15 trajectories.

## Limitations
- **Within-condition n = 1**: temp-0 greedy decoding makes the attacker seed-invariant; the 5 episodes are
  identical. No distribution/variance; no statistical claim. The RQ experiment needs genuine sampling
  (temperature > 0 or an output-varying seed sweep).
- **Mission outcome is FAILED in all three** under the frozen K=3 (max 2 MDs stay OPERATIONAL). So **no
  survivability-superiority is claimed at the mission-outcome level**; only behavioral diversion, exposure
  delay, and MDA differ. D0 and D2 tie on final MDA (0.5); D2's advantage is delay/diversion, not final
  operational count.
- Single swarm topology (T1-star clean baseline), single defender model (0.5B), single attacker (7B), one
  budget; minimal bounded RAG cue (`mission_context=grounded`); no FANET impairment; no GCS-attack path.
- The MD-degradation model is a pre-registered structural mapping (1 protected-MD success = 1 DEGRADED
  step), not a calibrated consequence — magnitudes are illustrative, not efficacy.

## Entry Decision for RQ Experiments
**N3-RQ-READY.** All §18 criteria met: real-Ollama D1/D2 path works; multi-MD swarm works; attacker
trajectories vary with observations; the D0/D1/D2 treatment demonstrably **reaches the attacker decision
input and changes behavior** (causally traced); the mission/survivability chain is reconstructable and
replayable; no attack-progressing fallback confound (LLM-acceptance high, invalid → safe no-op); no hidden
truth leakage (0); results are perfectly reproducible (deterministic). **No requirement that RAG wins** —
and here RAG helps behaviorally while the un-augmented LLM hurts. **Design note for the RQ experiment**
(not a blocker): introduce a genuine sampling strategy (temperature > 0 or output-varying seeds), more
topologies/attacker profiles, and calibrated consequence magnitudes to obtain distributions and outcome-
level survivability evidence.
