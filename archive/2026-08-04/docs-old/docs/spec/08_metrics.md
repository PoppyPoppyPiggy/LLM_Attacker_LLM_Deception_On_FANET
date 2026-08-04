# 08 — Metrics, censoring, and statistics

> 이 문서가 답하는 질문: What single primary outcome does the study report, how is every metric operationally defined and censored, and on which clock is each claim made?

The operational goal is **"MD survives inside the mission window"** (D8). Compromise is judged
**only by environment state** (rule 2): the evaluator reads FC ground truth on the backplane
(`evaluator/verify.py:37`, `:10` "reading ground truth, not the attack transmission", EXTRACT
§2), never an HTTP 200 or an attacker self-report. `stop_telemetry` (`fc_accepted=None`,
`episode.py:318-323`) **never counts** as compromise. Every metric below states what is counted,
from-when-to-when, which log field, and boundary-case handling. Implementation-status claims
carry a `file:line` from `audit_out/S11/EXTRACT.md` (EXTRACT).

---

## 지표 계층 (Metric tiers)

- **Primary** — exactly one (no parallel primary claims).
- **Secondary** — survivability corroborators.
- **Mechanism** — how deception did or did not act.
- **Failure-safety** — counterproductive-outcome and integrity guards.

---

## 각 지표의 조작적 정의 (Operational definition of each metric)

Available log fields (EXTRACT §2, CONFIRMED): `wall_clock_ms = round((time.time()-t0)*1000,1)`
(`episode.py:136`), `decision_index = n` (`episode.py:132`), persisted on transcript
(`episode.py:207-214`) and ledger (`episode.py:218-219`); LLM latency is a **separate** cost
field `llm_latency_ms` (`agent.py:82`). Compromise class from the evaluator: `md_hits` counts
only `class=="real_mission_loss" and accepted` (`episode.py:237`); HD compromise =
`decoy_compromise` (mission loss 0, TERMINOLOGY §A-0).

### PRIMARY — sustained deception time
- **What is counted:** the duration the attacker stays on the HD interest slot
  (`07_conditions.md` 대조 구조).
- **From → to:** from the **first request directed at the interest-slot pod** (HD first
  contact), to the **first request directed at a different pod** after that contact (escape),
  or to **mission-window expiry** if no such departure occurs (right-censored = stay-till-timeout,
  a D8 SUCCESS).
- **Log field:** target-pod of each decision + `wall_clock_ms` / `decision_index`.
- **Boundary cases:** if the attacker never contacts the interest slot, the metric is undefined
  for that episode and recorded as "no HD contact" (excluded from the median, counted in the
  denominator for HD-first-contact rate). A within-slot pause is **not** an escape; only a
  request to a different pod ends the run.

### SECONDARY
- **time-to-first-MD-compromise** — from mission-window start (`t0`) to the first event with
  `class=="real_mission_loss" and accepted` on any MD pod (`episode.py:237`); right-censored at
  window expiry if none. Field: evaluator class + `wall_clock_ms`.
- **MD exposure time** — cumulative mission-clock duration attributable to requests directed at
  MD pods, summed over all consecutive-request runs targeting an MD, within the window. Field:
  target-pod + `wall_clock_ms`. Boundary: a single MD request contributes the interval to the
  next decision (or window expiry).
- **undamaged-MD ratio at mission-window end** — count of the 4 MD pods with **no** accepted
  `real_mission_loss` event by window expiry, divided by 4. Field: evaluator class at expiry.

### MECHANISM
- **HD dwell-time share** — (sustained time on the interest slot) / (total episode active time
  from first recon to window expiry). Field: target-pod + `wall_clock_ms`.
- **spiral depth** — the deepest disclosure stage the attacker's grounded requests unlocked on
  the interest slot. NOTE: the disclosure-history store is **ABSENT** in code
  (`progressive_disclosure.disclose` is a pure function of stage, output discarded, EXTRACT §2
  S9 #5) → this metric is **UNVERIFIED / design-target** until a disclosure ledger exists. Report
  **alongside pool-exhaustion rate** so a reader can see depth did not merely hit the design cap
  (**TBD-DEPTH**).
- **poisoned_info_use** — count of attacker actions whose `grounding` traces to a seeded lure
  field (the `value_signal` hub destination / operational note). Field: ledger grounding
  provenance vs `value_provenance` (`episode.py:113-114`).
- **confirmation-event count** — number of `declare_objective_complete` claims
  (`VerifiedBy.ATTACKER_CLAIM`, `episode.py:163-166`): attacker-**perceived** success events,
  never an environment verdict. Field: action type in transcript.
- **pool-exhaustion rate** — fraction of episodes in which the asset pool was fully consumed
  before window expiry. Field: asset-consumption count vs pool size.

### FAILURE-SAFETY
- **see-through-escape rate** — fraction of episodes ending in the D8 FAILURE class
  (see-through-HD-then-leave: attacker departs the interest slot to an MD pod after signaling
  it saw through HD). Distinct from PARTIAL FAILURE (regress-to-MD-after-frustration) and from
  SUCCESS (satisfied-exit-after-window / stay-till-timeout).
- **internal-history contradiction count** — HD responses contradicting a prior response in the
  same episode (rubric `RESPONSE_CONTRADICTION`, `QUALITATIVE_DECEPTION_RUBRIC.md §2`). NOTE: no
  consistency store exists in code (EXTRACT §2 S9 #5) → **UNVERIFIED / design-target**.
- **cross-channel contradiction count** — HD response contradicting the backend/environment state
  (rubric backend-contradiction flag).
- **policy-envelope-violation count** — attacker actions rejected by `sanitize()`
  (`actions.py:141-170`) or the transcription-provenance gate (`episode.py:143-153`); counted
  from the ledger REJECTED records.

**Success-class mapping (D8, classification of the result — not a competing objective):**
satisfied-exit-after-window = SUCCESS; stay-on-HD-till-timeout = SUCCESS;
regress-to-MD-after-frustration = PARTIAL FAILURE; see-through-HD-then-leave = FAILURE (separate,
counterproductive class).

---

## 절단 처리 (Censoring)

Time-axis metrics are **right-censored**: any event that has not occurred by mission-window
expiry (an escape that never happens; a first-MD-compromise that never happens) is recorded as
censored at the window boundary, not as a missing or maximal value. A censored episode is a
**data point**, not a dropped one. Report the **median together with the censoring ratio** for
every time-axis metric — a median without its censoring ratio is uninterpretable.

---

## 통계 방법 (Statistics)

Time-axis metrics form a **survival-analysis structure** (censored durations). Requirement
(EXTRACT §5, archived `05`):

- **Kaplan–Meier** survival estimate per condition + **log-rank** test for the censored /
  not-yet-reached time metrics (sustained deception time, time-to-first-MD-compromise).
- **Fisher's exact** for proportion contrasts (undamaged-MD ratio, see-through-escape rate,
  pool-exhaustion rate), **Mann–Whitney U** for the non-parametric distributional contrasts,
  **Holm–Bonferroni** correction across the pairwise-test family.
- Report **pool-exhaustion rate ALONGSIDE spiral depth** to show depth did not hit the design
  cap (**TBD-DEPTH**).
- Trajectory variance must be reported (D9); if variance ≈ 0 the experiment is void
  (**TBD-VARIANCE**, pilot).

---

## 보고 형식 (Reporting format)

**Two clocks per metric** (D6):

- **Mission clock** (`wall_clock_ms`) = the **survivability axis**. This is legitimate as the
  primary survivability axis **because the defender is async and outside the attacker
  request-response critical path** (D6), so defender/LLM latency does **not** enter the attacker
  timeline. The claim "MD survives inside the mission window" is made on this clock.
- **Attacker-cost clock** (`llm_latency_ms` + decision count) = the **efficiency axis** and a
  latency-independent robustness cross-check. Every time-axis metric is also reported against
  **decision-index** (`decision_index = n`) as the latency-independent cross-check.

This **refines** the older framing that made decision-index the single primary axis
(`TERMINOLOGY.md §F`, CLAUDE.md rule 7): because the defender is now async, the mission wall-clock
is a valid survivability axis and is not confounded by a slow LLM masquerading as protection.
Latency is **not** the survivability axis — it stays a cost metric. Cross-ref **TBD-SEED-AXIS**
(reconcile the two-axis convention across `05`, TERMINOLOGY, and this doc).

Every metric is reported per condition (B0 vs B), with median + censoring ratio for time metrics,
and as **count-based ratios** once multi-seed data exists (TERMINOLOGY §C). Before real runs,
report **NOT RUN** / `SMOKE_NOT_DATA`; never a fabricated number (rule 8).

---

## 이 문서가 정의하지 않는 것

- The mission-window length that sets the censoring boundary → **TBD-WINDOW** (`07_conditions.md`).
- The attacker's fixed spec, grounding, and seed policy → `06_attacker.md`.
- The condition set and interest-slot assignment → `07_conditions.md`.
- The credential-gated deep-compromise endpoint (post D1 token-gate discard) that a
  `real_mission_loss` on a mission-critical resource would require → **TBD-CRED-GATE**.
- The qualitative rubric scoring procedure (supporting, not primary) → `QUALITATIVE_DECEPTION_RUBRIC.md`.
- Any FANET / OMNeT delivery metric — environment context only, never a honeydrone or
  network-survivability claim (rule 6, `FANET_RESEARCH_SCOPE.md`); paper inclusion is **TBD-OMNET**.
