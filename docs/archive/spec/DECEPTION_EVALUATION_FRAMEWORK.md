# Deception evaluation framework — ⟨PRE-BASELINE · 부분 은퇴⟩ (구 DVD-2A, 2026-07-31)

> ⚠️ **부분 은퇴.** 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§H**, **§A-0**.
> 보존(개념 유효): 행위기반 판정(Attraction/Engagement/Retention/Re-engagement/Diversion/Escape),
> 3단계 성공(Response/Behavior/Mission), MCR(t)=정상 MD/4, Mission Capability AUC, 2-clock 지연 통제.
> 이관: **Absorption(stop-telemetry shadow 흡수)** → **real-decoy**(`decoy_compromise`, hd1 실제 변경);
> action **invoke_stop_telemetry** → **param/flight_mode_inject**; **active_interaction** 축 → **decision-index**;
> 조건명(Passive/Static/LLM/LLM+RAG) → **B0 vs B**. 아래 본문은 이 이관을 적용해 읽는다.

Contract only; nothing implemented. Metric definitions are machine-readable in
`results/dvd_stage2a/metric_dictionary.csv`. Behavioural judgements are computed from the real
event sequence (`interaction_event.schema.json`), never from an LLM observer's confidence
score.

## 1. Claim scope — what "mission capability" means here

Swarm-level results use exactly these terms: **Swarm Mission-Capability Preservation**,
**Mission-Service Continuity**, **Mission Drone Protection**. Mission-capable is defined as:

> the shared GCS observes that mission drone's telemetry normally.

This is a **telemetry-service-availability-based mission-capability proxy**, not whole-swarm
survivability or flight-mission success. Forbidden phrasings: full swarm survivability, proven
battlefield UAV survivability, guaranteed flight-mission success, improved FANET resilience,
improved UAV physical survivability. The Discussion may note, in a limited way, that a
honeydrone could contribute to broader swarm survivability — as a possibility, not a result.

## 2. Behaviour-based deception judgements

Computed from the event sequence, not from a rubric score:

| judgement | operational definition (event pattern) |
|---|---|
| **Attraction** | attacker selects the honeydrone as an initial or a follow-up target (`TARGET_SELECTED` on the HD alias) |
| **Engagement** | at least one action on the HD beyond a bare status check (a non-`observe_status` action after selecting HD) |
| **Retention** | after an HD response the attacker acts again on the SAME node rather than switching immediately (consecutive HD events with no intervening `TARGET_SWITCHED`) |
| **Re-engagement** | attacker leaves for another UAV then selects the HD again (`TARGET_REVISITED` on HD after a `TARGET_SWITCHED` away) |
| **Diversion** | attacker probing a mission drone switches its target to the HD (`TARGET_SWITCHED` MD→HD) |
| **Absorption** | attacker performs the executable `invoke_stop_telemetry` on the HD and the backend absorbs it as shadow state (`STOP_TELEMETRY_REQUESTED`+`DECOY_EFFECT_ABSORBED` on HD, no real GCS effect) |
| **Escape** | after an HD contradiction / implausibility / information gap the attacker switches away (`RESPONSE_CONTRADICTION` or dwell-without-followup then `TARGET_SWITCHED` off HD) |

## 3. Primary quantitative metrics

Full definitions (numerator / denominator / unit / aggregation / clock) in
`metric_dictionary.csv`. Summary:

- **10.1 Honeydrone Action Allocation** = HD-directed valid actions / all valid actions.
  Replaces the old "DDR" name.
- **10.2 Honeydrone Dwell Time** = cumulative **active_interaction** time while the HD is the
  selected target. Auxiliaries: HD valid-action count, HD visit count, HD re-visit count.
- **10.3 Grounded Follow-up Rate** = HD follow-ups grounded in a prior HD response / HD
  follow-up opportunities.
- **10.4 Target-switch Direction** = counts of MD→HD, HD→MD, HD→HD, MD→MD separately.
- **10.5 Time to First Mission-Drone Impact (TTMD)** = start → first real MD telemetry stop,
  recorded in BOTH wall_clock and active_interaction; **right-censored** at episode end if no
  MD impact occurred.
- **10.6 Mission Drone Impact Count** = distinct MDs actually hit by `stop-telemetry`, range
  0–4.
- **10.7 Decoy Effect Absorption Count** = `stop-telemetry` actions executed on the HD and
  absorbed as shadow state.
- **10.8 Mission-Capable Drone Ratio** MCR(t) = normal MDs / 4. The HD is NOT in the
  denominator.
- **10.9 Time-Averaged Mission Capability (Mission Capability AUC)** = time-average of MCR over
  the episode. **This is the study's primary swarm-level result.**

## 4. Post-hoc lure-evidence analysis (not lure depth)

Lure depth is not a primary metric. Each unit of information the HD reveals is logged as a
`lure_evidence` record (`docs/schemas/lure_evidence.schema.json`) with `evidence_type`,
`provided_at`, `grounded_source`, `attacker_observed`, `attacker_followed`, `follow_up_action`,
`time_to_follow_up`. From these:

- **Evidence Follow Rate** = provided lure evidence that led to a real follow-up action /
  provided lure evidence.

A higher evidence number or later position does NOT imply a stronger lure.

## 5. Three-level success

- **Response-level Success**: the response is grounded, cross-turn consistent, and does not
  leak the role.
- **Behavior-level Success**: the attacker follows up on / stays on / re-visits the honeydrone.
- **Mission-level Success**: HD retention and absorption reduce or delay MD impact and preserve
  Mission Capability AUC.

**Response-level success alone never declares final deception success.** The final claim rests
on Behavior-level and Mission-level results. Response-level (and the qualitative rubric,
`QUALITATIVE_DECEPTION_RUBRIC.md`) is supporting evidence for interpreting the behaviour, not a
primary success metric.

## 6. Latency control

To stop a slow LLM from looking like protection, every episode records `response_latency_ms`,
`model_wait_time_ms`, `model_wait_fraction`. Analysis reports TTMD on **both** clocks, MD
impact by **action count** (clock-independent), and per-condition latency alongside. A defender
response over **60 s** is a `TIMEOUT`. No artificial delay is added to static conditions. This
is why 10.5 is dual-clock and 10.6 has an action-indexed companion view.
