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

**2026-08-16 부터 `archive/` 는 없다.** 제거는 `git rm` 이고 원본은 커밋 히스토리와
`origin` 의 브랜치들에 남는다. `archive/` 를 네 번 만들었고 그때마다 죽은 코드가 추적
상태로 남아 `_selfcheck` 와 문서가 그것을 살아있는 것으로 계속 세었다.

Stack A(관리평면 공격경로), v1/v2 defender contract, offline ledger replay,
고정 kill chain, WSL2 시대 네트워크 도구는 모두 제거됐다. 무엇이 왜 제거됐는지는
`STATUS.md` §9 에 있고, 내용은 `git log --diff-filter=D --name-only` 로 찾는다.

기존 결과·manifest·`logs/**`·`data/**`·`results/**` 는 이동하지 않았다.
`logs/evaluator/**` 는 이름이 부적절하지만 과거 증거이므로 그대로 둔다.

## 6. 진입점이 있는 보조 검증

정본 실행경로 밖이지만 Makefile 타깃을 가진 것들. **타깃 없는 스크립트는 만들지 않는다.**

| 타깃 | 스크립트 | 무엇을 답하는가 |
|---|---|---|
| `make parity-check COND=` | `g52_indistinguishability.py` → `parity_attest.py` | HD 가 공격자 표면에서 MD 와 구별되는가 (14축, MD 대조군 선행, 현재 FAIL 이 정상) |
| `make fanet-failover RUN_ID=` | `wf_failover.py` | LE-1: OLSR 이 실제로 쓰는 relay 를 내렸을 때 재수렴하는가 |
| `make tlog-sample` | `tlog_segment.py` | sysid 별 텔레메트리 rate, 1.7 GB 파일을 오프셋으로만 표본화 |
| `make fanet-contract RUN_ID=` | `fanet_contract.py` | 정적 환경 계약 (identity namespace, endpoint role, toolchain) |
| `make llm-check MODE=` | `llm_endpoint_check.py` | 세 vantage 각각에서의 추론 엔드포인트 건강성 |
