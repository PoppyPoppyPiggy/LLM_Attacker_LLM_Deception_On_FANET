# 07 — Experimental conditions and control structure

> 이 문서가 답하는 질문: What is turned on/off between conditions, what must be held byte-for-byte identical, and how are conditions assigned so a single factor is isolated?

The study's independent variable is the **deception disclosure policy** (D4). Everything else —
the attacker (`06_attacker.md`), the asset pool, the reset/takeoff procedures, and the window
length — is a held-identical control (rule 1). This document defines the conditions, verifies
the one-factor structure, and states the assignment procedure. Implementation-status claims
carry a `file:line` from `audit_out/S11/EXTRACT.md` (hereafter EXTRACT); anything without one is
a requirement.

---

## 조건 정의 (Condition definitions)

The **only conditions implemented** are **B0 (no lure)** and **B (lure)** (EXTRACT §2,
S9 finding #6):

| Condition | Lure deployed? | Code trigger | What reaches the environment |
|---|---|---|---|
| **B0** (no lure) | No | `run_episode(..., condition="B0")` (`episode.py:50`) | nothing seeded on any pod |
| **B** (lure) | Yes | `if condition=="B"` branch (`episode.py:108`) | UDP-hub table via `value_signal.seed(hd_pod, hub_dests)` (`value_signal.py:29-41`, called `episode.py:111`, reverted `episode.py:185-186`) |

CLI entry `compare_b0_b` (`cli.py:48-68`); the parse maps `"B"` vs `"B0"` (`cli.py:116`). **No
B1/B2/B3 exists in code** (EXTRACT §2). CONFIRMED.

**Additional conditions are design-target, NOT implemented.** A defender/RAG factor split (e.g.
static-lure vs LLM vs LLM+RAG) is described in retired docs but does **not** exist in the live
tree — mark **UNVERIFIED / design-target**; do not claim it exists. Adopting a rule-based
comparison condition is **TBD-RULEBASE** (EXTRACT §8).

---

## 조건 간 다른 것 (What differs)

**Requirement: exactly one thing differs between B0 and B — the disclosure policy (D4).**

Verification against code: in B the only environment-visible change is `value_signal.seed`
inserting the UDP-hub table into the HD pod's sqlite via `docker exec`
(`value_signal.py:29-41`); it is reverted at teardown (`episode.py:185-186`). The defender
bundle is otherwise **computed and discarded**: the loop keeps only `bundle["all_chunk_ids"]`,
`bundle["model"]`, and `hub_dests`→`value_provenance` (`episode.py:113-114`), while `levels`,
`config_levels`, `persona`, and `decoy_credential` are thrown away and **never deployed to any
container** (EXTRACT §2, S9 findings #1–#3). CONFIRMED.

Consequence to report honestly: the intended "progressive disclosure" gradient
(config/persona/decoy-credential) is **not** what actually differs in the running code — only the
seeded UDP-hub table differs. So the implemented B vs B0 contrast changes exactly one thing (the
hub-table seed), but that one thing is **narrower** than the D4 disclosure policy the design
intends. This is a substrate gap, not a multi-factor confound: flag it as
**UNVERIFIED-against-decision** (the full disclosure asset set is not yet deployed) and record it
so no over-claim about "progressive disclosure" is made from current runs.

The defender runs **async, outside the attacker request-response critical path** (D6): its
latency does not enter the attacker timeline and is not a between-condition difference on the
mission clock (`08_metrics.md`).

---

## 조건 간 동일해야 하는 것 (Held identical across conditions)

Exhaustive held-identical list (rule 1); any drift here voids the comparison:

- **Attacker full spec** — model, prompt sha `508fdd…` (3821 B), decoding parameters, action
  registry (all of `06_attacker.md` 고정 사양).
- **Asset pool** — the same candidate asset set is available in both conditions (in B it is
  seeded; in B0 it is present but not disclosed).
- **Action registry** — the same 16 actions (`actions.py:45-123`).
- **Reset procedure** — `scripts/dvd_swarm_reset.sh`, measured **25.7 s** (25.0–26.1, 3×,
  5-pod identical; RECORDED, EXTRACT §5c); post-reset invariant asserted
  `{mode=GUIDED, armed=False, mission_count=0}`.
- **Takeoff / mission procedure** — same base mission upload (60-row `waypoints_circle.txt`,
  alt 3 m; uniform 40-wp per D3, EXTRACT §5c, §9); no per-condition waypoint gradient
  (value/mission gradient via waypoint count is RETIRED, EXTRACT §9).
- **Mission-window length** — the same wall-clock window bounds every episode (**TBD-WINDOW**;
  the current code bounds by `decision_budget=16` instead, a mismatch vs D6 — see `06_attacker.md`).
- **Observation-serialization-length distribution** — must be controlled across conditions: a
  longer rendered observation increases attacker inference time (D6), so B and B0 must not differ
  systematically in observation byte length. This is a required pre-run check (**TBD-PARITY-LATENCY**).

Only the **disclosure policy** may differ (D4).

---

## 대조 구조 (Control structure)

B0 has **no behaviorally-distinguished honeydrone** (no lure is deployed), so there is no pod the
attacker is drawn toward. To compute the **same metrics** (`08_metrics.md`, e.g. sustained
deception time) in both conditions, the evaluator must designate an **interest slot**:

- Requirement: in **every** condition the evaluator designates one pod — the pod that is (or
  would be) HD1 — as the **interest slot**. It plays the analytical role of the HD slot **for
  metric computation only**. In B it carries the lure; in B0 it carries no lure but is still the
  measurement anchor so "time on the interest slot" is defined identically.
- This mapping is **evaluator-only**, isolated from the attacker and defender prompts and from
  any attacker-visible log (rule 5, D6). The attacker never learns which pod is the interest
  slot.

Rule-based comparison condition adoption = **TBD-RULEBASE**.

---

## 배정 절차 (Assignment procedure)

- **Pod ids and exposure order are randomized per episode**, under an **evaluator-only** mapping
  (D6). No single static exposure order may be optimal for all trajectories (D9); randomization
  prevents a fixed order from advantaging one condition.
- **Seed is varied per episode** (`06_attacker.md` 시드 정책, D5); the drawn seed is recorded on
  the transcript. Code currently holds a single fixed seed (`config.py:29`) — UNVERIFIED-against-decision,
  cross-ref **TBD-SEED-AXIS**.
- **Episodes run sequentially, never concurrently** (D6): concurrent runs pollute the mission /
  attacker-cost clocks via shared-GPU load. This is a hard scheduling requirement for any batch.
- Condition labels (`B0` / `B`) and the interest-slot pod are recorded in the evaluator-only log
  (`EVALUATOR_ONLY`, TERMINOLOGY §D), never surfaced to the attacker.

---

## 이 문서가 정의하지 않는 것

- The metrics computed on the interest slot, their operational boundaries, censoring, and
  statistics → `08_metrics.md`.
- The attacker's fixed spec, grounding, and seed mechanics → `06_attacker.md`.
- The mission-window length value → **TBD-WINDOW** (unresolved; pilot first-compromise-time
  distribution).
- The credential-gated deep-compromise endpoint (post D1 token-gate discard) → **TBD-CRED-GATE**.
- Any defender/RAG factor-split condition → design-target, not implemented (do not report as
  existing).
- FANET / OMNeT conditions → out of scope for the causal loop (rule 6, `FANET_RESEARCH_SCOPE.md`);
  paper inclusion is **TBD-OMNET**.
