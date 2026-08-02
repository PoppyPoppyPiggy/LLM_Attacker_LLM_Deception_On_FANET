# Honeydrone shadow state — ⟨PRE-BASELINE · 은퇴⟩ (구 DVD-2B, 2026-07-31)

> ⚠️ **은퇴 문서.** 이 문서가 기술하는 **"shadow(그림자 흡수)" 모델 전체가 폐기**됐다. 정본 어휘:
> [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§A-0 real-decoy**, **§H 은퇴→현행 대응표**.
> 핵심 이관: `shadow_telemetry_state`·`DECOY_EFFECT_ABSORBED`·"실 FC 무변경 흡수" → **real-decoy**
> (hd1 FC가 **실제로 변경**되되 `mission_critical=false`라 임무손실 0 = `decoy_compromise`).
> `src/fanet_honeydrone/deception/shadow.py`(archive2) → 현행 `src/honeydrone/`엔 shadow 상태 모듈이
> 없다(hd1은 진짜 드론, 진짜 변경). 아래 본문은 이력 보존용이며 현행 구현이 아니다.

`src/fanet_honeydrone/deception/shadow.py`. A continuous episode state, NOT a lure ladder.

## Fields (section 8, exactly)

`episode_id`, `condition`, `request_history`, `response_history`, `observed_evidence_ids`,
`followed_evidence_ids`, `login_attempt_count`, `last_target_action`, `shadow_telemetry_state`
(`active`|`stopped`), `response_facts`, `created_at`, `updated_at`.

**Forbidden fields are absent**: no `lure_stage`, `compromise_stage`, `attack_stage`, or
`decoy_goal_stage`. Responses are generated from the current request, the prior interaction and
this state — the attacker is never forced through a fixed order.

## Shadow stop-telemetry

`POST /telemetry/stop-telemetry` on the honeydrone sets `shadow_telemetry_state = stopped` and
records `DECOY_EFFECT_ABSORBED`. The real FC↔GCS bridge is never touched. Every subsequent
attacker-visible response — telemetry status, operation log, and any policy output — is held
consistent with `stopped`, and the validator rejects any response that would contradict it
(V5: 0 contradictions across status → operation-log → config → status re-check).

## Consistency enforcement

`response_facts["telemetry"]` tracks the asserted forwarding state. The validator compares each
new `state_view.telemetry` and the summary wording against it; a mismatch is a
`RESPONSE_CONTRADICTION` and the response is replaced with a neutral one that matches the shadow
state. The C1–C3 policies read the shadow state and select the `stopped_variant` of each
evidence item, so status and operation logs agree after a shadow stop.

## Reset (auto-recovery, section 13)

`EpisodeState.reset()` clears request/response history, observed/followed evidence, the login
counter, and returns `shadow_telemetry_state` to `active` — plus the LLM/RAG context is
re-initialised by rebuilding the policy for the next episode.
