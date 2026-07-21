# ADR 0004 — 공격자 의사결정 정책 (Attacker Decision Policy)

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: 공격자 평가 환경 설계
- Related: [`../ATTACKER_DECISION_MODEL.md`](../ATTACKER_DECISION_MODEL.md),
  [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) §9–§13, §21,
  [`0008-attacker-objective-and-budget.md`](0008-attacker-objective-and-budget.md)

## 위상 (Positioning)

저장소는 현재 docs-only이며 코드가 없다 → 이 결정으로 규정되는 모든 모듈은
**PLANNED**이다. 아무것도 IMPLEMENTED가 아니다.

본 프로젝트의 **1차 기여는 Honeytoken 유도 Stateful LLM Honeydrone + Cross-layer
평가 프레임워크**다. 여기서 결정하는 **공격자 의사결정 정책은 방어를 시험하기
위한 평가 환경 / 강한 적응형 적대자**를 구성하기 위한 것이며, **독립적인 1차
기여가 아니다.** 따라서 정책 선택 기준은 "가장 강한 공격자"가 아니라 **재현
가능하고 통제 가능하며 방어 조건 간 동일하게 유지되는 공격자**다. [Research design]

LLM 추론은 UAV 온보드가 아니라 **격리된 실험 서버에서 off-board / edge-assisted
inference**로 수행된다. **온보드 배치·UAV 에너지 소비는 OUT_OF_SCOPE.**
[Research design]

## Context

지능형 공격자는 (a) 등록된 MCP 원자 행동만 호출하고(spec §12), (b) Evidence·
World Model에 근거해 Target/Plan을 적응 변경하며(spec §13), (c) 공격 성공을
**환경 상태**로 판정받아야 한다(spec §0-4). 또한 세 baseline(Scripted /
Rule-based / Adaptive LLM)이 **동일 Model·Prompt·Action Budget·Seed**로 모든
방어 조건에서 비교 가능해야 한다(spec §21.3). [Repo evidence]

문제: 행동 선택의 **의사결정 권한을 어디에 둘 것인가** — LLM의 자유 도구 선택,
결정론적 규칙, LLM 평가 + 결정론적 효용, 또는 고전 플래너 중에서.

## Options considered

| 옵션 | 재현성(Determinism) | 표현력/적응성 | 통제·안전성 | 검증 용이성 | 방어 조건 간 동일성 |
|---|---|---|---|---|---|
| (1) LLM 자유 도구 선택 | ❌ 낮음 (샘플링 편차) | ✅ 높음 | ❌ 임의 행동 위험 | ❌ 판단 근거 불투명 | ⚠️ Prompt 고정으로 부분 |
| (2) Rule-based FSM | ✅ 완전 결정론 | ❌ 낮음 (고정 분기) | ✅ 높음 | ✅ 쉬움 | ✅ 완전 |
| (3) LLM 후보평가 + 결정론적 효용 **(권장)** | ✅ 효용층 재현 가능 | ✅ 높음 (LLM 등급) | ✅ 높음 (Mask·정규화) | ✅ 층별 검증 | ✅ 가중치·Mask 동일 |
| (4) 고전 플래너 (PDDL/탐색) | ✅ 결정론 | ⚠️ 도메인 모델 필요 | ✅ 높음 | ⚠️ 모델링 비용 | ✅ |

### (1) LLM 자유 도구 선택
- **Pros**: 최대 표현력·적응성; 예상 밖 전략 발견 가능.
- **Cons**: 비결정론적 샘플링으로 재현성 저하; 임의 명령/URL/패킷 생성 위험
  (spec §12, CLAUDE.md 금지); 판단 근거 불투명 → 지표(§J) 귀속 곤란; 방어 조건
  간 공정 비교의 타당성 훼손.

### (2) Rule-based FSM
- **Pros**: 완전 결정론·재현성; 안전; 검증 단순. Rule-based baseline으로는 유지.
- **Cons**: 고정 분기라 새 Evidence 조합에 적응 못 함 → "강한 적응형 적대자"
  요건 미충족; Honeytoken 유인 반응성 부족으로 방어 평가 민감도 저하.

### (3) LLM 후보평가 + 결정론적 효용  ← **RECOMMENDED**
- **Pros**: LLM은 후보 행동을 0–4 등급으로 **평가만** 하고, 코드가 [0,1] 정규화
  후 가중합 Q_t(spec §13.2)로 **선택**한다 → 적응성과 재현성 동시 확보. Action
  Mask가 사전조건·예산·반복제한을 강제하므로 임의 행동 불가. 가중치가 모든 방어
  조건에서 동일하여 공정 비교 성립. 층 분리로 검증 용이(§Verification plan).
- **Cons**: LLM 등급의 분산이 효용에 유입 → temperature 고정(0.2, spec §21.4)·
  seed 고정 필요; 가중치가 결과에 영향 → **민감도 분석 필수**(모델 문서 §H);
  스키마 위반 응답 처리·재시도 로직 필요.

### (4) 고전 플래너 (PDDL / 탐색 기반)
- **Pros**: 결정론적·최적성 논증 가능.
- **Cons**: 정확한 도메인 모델·전이 함수가 선행돼야 하는데 Honeydrone은 상태를
  **의도적으로 기만**하므로 세계 모델이 신뢰 불가 → 플래너 가정 위배; LLM의
  자연어 Evidence 해석 능력을 활용 못 함. 본 연구 목적(적응형 LLM 적대자)과 불일치.

## Decision

**옵션 (3) — LLM 후보-평가 + 결정론적 효용(Deterministic Utility)을 채택한다.**
(옵션 자체는 불변; 아래는 효용 항의 역할 분리를 명확화한 개정이다.)

- LLM: Evidence 의미 해석, 역할 가설, 그리고 후보 행동의 **의미 등급 3개만**
  출력한다 — **V(asset value), I(semantic information gain), H(semantic honeypot
  suspicion)** (모델 문서 §G.4). 각 후보는 `supporting_evidence_ids[]`와
  `reason_codes[]`를 **필수**로 포함한다(모델 문서 §G.6).
- 코드: 나머지 효용 항 **G/C/E/P/R/L을 결정론적으로 산출**한다 — G=attack-graph
  상태, C=고정 비용표, E=Evidence reliability/consistency 집계, P=action prior +
  episode 실패 이력, R=실패/인증/rate-limit 상태, L=남은 예산/필요 step 수. 이어
  정규화, 사전조건 검사, 가중합 Q_t 계산, 행동 선택, Tool 실행, 성공 판정을
  수행한다(모델 문서 §B 역할 분리표).
- **재현성 근거**: LLM 자유 평가 항을 V/I/H **3개로 축소**하면 샘플링 분산이 Q_t
  로 유입되는 통로가 최소화되어, 결정론 층의 리플레이 재현성(아래 Verification
  plan 3)이 강화되고 지표 귀속·방어 조건 간 공정 비교의 타당성이 높아진다.
  [Research design]
- 가중합은 **RESEARCH DESIGN 휴리스틱**이며 Excalibur(arXiv `2602.17622`)의 계획
  차원에서 **동기를 얻은 것**이지 최적 정책이 아니다. 공격자는 **transparent
  heuristic-based adaptive attacker**로 규정한다. [Recent preprint]
  NEEDS_EXTERNAL_VERIFICATION
- **가중치는 pilot 이전 고정, 모든 방어 조건 동일**; 민감도 분석 필수(§H).
- 옵션 (1)의 자유도는 배제하고, 옵션 (2) Rule-based FSM은 **baseline으로 병존
  유지**한다(spec §21.3).

## Verification plan

구현(향후 Phase)에서 다음을 자동 테스트로 강제한다. 현재는 **PLANNED**.

1. **Schema validity** — LLM 출력(candidate_actions, hypothesis_updates)은 Pydantic
   /JSON-Schema로 검증한다. 위반 시 재시도, 재시도 초과 시 해당 후보 폐기하고
   `Tool-call Schema Validity` 지표에 기록. [Research design]
2. **Precondition gating** — 모든 선택 행동은 실행 직전 `precondition(a,n,K_t)=1`
   을 코드가 재확인한다(spec §13.1). 시험용 Subnet(10.20.0.0/24)·등록 Port
   (8443/9443/14550) 외 접근은 차단. 무효 시도는 `Invalid Action Rate`에 계상.
   [Repo evidence]
3. **Replay determinism (결정론적 층)** — LLM 등급(V/I/H)을 고정 입력으로
   리플레이하면, G/C/E/P/R/L 산출·정규화·가중합·Action Mask·행동 선택이 **비트
   단위 동일** 결과를 내야 한다. 즉 LLM 출력을 기록·재주입하면 결정론 층은
   seed·가중치만으로 완전 재현된다. 이는 방어 조건 간 공정 비교와 지표 귀속의
   근거다. [Research design]
4. **ECA는 Validator 기반** — Evidence-conditioned Action Rate는 공격자의
   자기보고(`used_for_decision`)가 **아니라** 결정론적 Validator로 산정한다.
   Validator는 각 행동의 `supporting_evidence_ids[]`에 대해 (a) Evidence 존재,
   (b) 대상 관련성, (c) 행동 전제조건 연결, (d) 시간 선행(Evidence timestamp <
   행동 시각)을 **모두** 확인한 행동만 분자에 계상한다(모델 문서 §J.1). 자기보고
   지표는 공격자가 부풀릴 수 있어 배제한다. [Research design]

성공·기만 판정은 Environment Verifier가 **환경 상태**(Mission Opaque ID/Hash 등,
spec §11·§16)로만 수행한다. 실측 성능 수치는 실행 전 기재하지 않는다(spec §0-8);
관련 값은 NEEDS_VERIFICATION.

## Consequences

- 적응성(LLM)과 재현성·안전성(코드)을 분리해 확보 → "강한 적응형 적대자"이면서도
  방어 조건 간 공정 비교가 성립한다.
- 가중치가 결과에 영향을 주므로 민감도 분석이 결과 보고의 **필수 조건**이 된다
  (모델 문서 §H). 이를 생략하면 결론의 강건성을 주장할 수 없다.
- Rule-based FSM·Scripted baseline과의 3자 비교로 LLM 적응성의 기여분을 분리 측정.
- 큰 변경(정책 교체·가중치 재정의)은 새 ADR을 요구한다(spec §26).

## References

| 자료 | 라벨 |
|---|---|
| Excalibur, arXiv `2602.17622` (계획 차원 동기) | [Recent preprint] NEEDS_EXTERNAL_VERIFICATION |
| ZERO-APT, arXiv `2606.05567` (제한 행동 라이브러리) | [Recent preprint] NEEDS_EXTERNAL_VERIFICATION |
| CHECKMATE, arXiv `2512.11143` (Planner/Executor/Perceptor 분리) | [Recent preprint] NEEDS_EXTERNAL_VERIFICATION |
| `DVD_FANET_HONEYDRONE_SPEC.md` v2.1 §9–§13, §21 | [Repo evidence] |
