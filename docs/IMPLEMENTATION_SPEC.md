# IMPLEMENTATION_SPEC — 현재 코드 구조

이 문서는 **지금 저장소에 있는 것**만 기술한다. 무엇을 연구하는지는
`RESEARCH_CONTRACT.md`(사용자 승인 정본), 어떻게 실행하는지는 `RUNBOOK.md` 가 규정한다.
코드가 바뀌면 이 문서를 고친다. 이 문서로 연구 범위를 바꾸지 않는다.

2026-08-15 Stack A 퇴역 이후 기준.

---

## 1. 유일한 과학적 실행경로

```
scripts/d1_live.py                      orchestrator (조건·순서·게이트·evidence)
  └─ make fanet-up                      wf_plane.py + gcs_trusted_hub.py + wf_scientific.py
  └─ run_interceptor.py --condition     hd1 컴패니언 안에서 데이터평면 + 정책평면
  └─ scripts/a1_attacker.py             Qwen 14B, wf-attacker-ingress 네임스페이스
  └─ make fanet-down                    endpoint rollback → hub → plane down
```

관리평면(`swarm-net`)을 지나는 공격 경로는 존재하지 않는다.

## 2. 방어자

| 모듈 | 역할 |
|---|---|
| `defender/state.py` | 실제 event → 방어자 가시 shape(`d1_event`), 규칙 reducer(`exposure_state`) |
| `defender/contract.py` | retrieval · parse · selectable assets · 선행조건 · 거부 코드 |
| `defender/policy.py` | C0~C3, 5필드 decision schema, validate/apply/decide, `PolicyPlane` |
| `defender/catalog.py` | 검증된 자산과 `effects()`, atomic `write_snapshot()` |
| `defender/interceptor.py` | 요청 경로 데이터평면. snapshot 을 mtime 으로 소비 |

```
interceptor._observe → PolicyPlane.observe → state.d1_event → trace 누적
  → state.exposure_state → EngageRag.retrieve → Qwen 7B(DECISION_SCHEMA)
  → policy.validate → policy.apply → catalog.validate → catalog.effects
  → catalog.write_snapshot → interceptor._policy → HD1 실제 :5760 응답
```

조건은 **누가 고르는가**만 바꾼다: C0 정책 없음 · C1 고정 자산(`C1_FIXED_ASSET`) ·
C2 모델, 검색 없음 · C3 모델 + Engage 검색. C1 은 비교조건이며 fallback 이 아니다.

## 3. 공격자

`scripts/a1_attacker.py` 단일 정본. `dispatch.validate_card_call` → canonical argv →
`wf-attacker-ingress` 네임스페이스 실행 → 실제 packet → observation → 다음 판단.
`--authorized-target-node` 는 orchestrator 인터페이스이며 모델에는 alias 와 주소 하나만 간다.

## 4. Ground truth 와 metrics

| 모듈 | 역할 |
|---|---|
| `honeydrone/groundtruth/` | 결정론적 FC·Companion 판독, event ledger, 증거 helper |
| `honeydrone/metrics/reducer.py` | immutable artefact → JSON. 모델 호출 없음. null 에는 사유 |

runtime LLM evaluator·observer·judge 는 **코드에 존재하지 않는다.**

## 5. 퇴역

`archive/2026-08-15-stack-a-retirement/` 에 원본 그대로 보존한다. 삭제하지 않았다.

| 대상 | 사유 |
|---|---|
| `test_attacker.py` · `campaign_report.py` · `experiment_preflight.py` · `hd_surface_probe.py` | Stack A: 관리평면 공격경로 |
| `policy_plane.py` · `d1_simple.py` · `d1_contract.py` · `d1_stage.py` | policy/contract/state 로 대체 |
| `d1_offline_gate.py` · `d1_simple_gate.py` | offline ledger replay |
| `attacker/killchain.py` | 고정 kill chain |
| `runner/{hygiene,ledger}.py` · `spec/ledger_schema.py` · `deception_assets/progressive_disclosure.py` · `fanet_honeydrone/*` | 참조 0 |
| 진단·WSL2 네트워크 도구 13종 · `unit_u13.py` | 현재 경로에서 도달 불가 |

기존 결과·manifest·`logs/**`·`data/**`·`results/**` 는 이동하지 않았다.
`logs/evaluator/**` 는 이름이 부적절하지만 과거 증거이므로 그대로 둔다.
