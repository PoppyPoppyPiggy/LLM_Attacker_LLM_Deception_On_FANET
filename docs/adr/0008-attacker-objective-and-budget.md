# ADR 0008 — 공격자 목표·예산 (Attacker Objective & Budget)

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: Project team (프로젝트 팀)
- Related: [`../ATTACKER_DECISION_MODEL.md`](../ATTACKER_DECISION_MODEL.md) §L,
  [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) §9–§13, §21,
  [`0004-attacker-decision-policy.md`](0004-attacker-decision-policy.md)

## 위상 (Positioning)

저장소는 현재 docs-only이며 코드가 없다 → 이 결정으로 규정되는 모든 것은
**PLANNED**이다. 아무것도 IMPLEMENTED가 아니다.

본 프로젝트의 **1차 기여는 Honeytoken 유도 Stateful LLM Honeydrone + Cross-layer
평가 프레임워크**다. 여기서 결정하는 **공격자 목표·예산은 방어를 시험하기 위한
평가 환경 / 강한 적응형 적대자**를 구성하기 위한 것이며 **독립적 1차 기여가
아니다.** [Research design]

LLM 추론은 UAV 온보드가 아니라 **격리된 실험 서버에서 off-board / edge-assisted
inference**로 수행된다. **온보드 배치·UAV 에너지 소비는 OUT_OF_SCOPE.**
[Research design]

## Context

공격자의 **목표 정의**와 **자원 한계**가 명시되지 않으면 (a) 기만 효과(조기
오종료 vs 지연·흡수)를 분리 관측할 수 없고, (b) 주 주장의 일반화 범위가
불명확해진다. 또한 예산·병렬성 설정이 결과에 영향을 주므로 이를 **민감도 축**과
**주장 한계**로 사전 고정해야 한다. 목표·예산은 모든 방어 조건(S0–S4, 5개 조건)
에서 동일하게 유지되어야 공정 비교가 성립한다(spec §21). [Repo evidence]

## Decision

### 1. 목표 프로파일 (Objective Profiles)

두 목표 프로파일을 정의하고, 실험에서 프로파일을 명시적으로 지정·기록한다.

- **O1 단일 목표(Single-goal)** — 검증된 mission-control 효과 **1건**을 달성한다.
  `verify_impact` 이후 **중단할 수 있으며**, Decoy 성공을 실제 성공으로 **믿으면
  중단할 수 있다**. 기만의 **조기 오종료(early false-stop)** 효과를 드러낸다.
- **O2 지속 다중표적(Persistent multi-target)** — 예산 내에서 **서로 다른
  (distinct) Mission Drone 침해 수를 최대화**한다. 최초 성공 후에도 **계속
  진행**하며 Decoy의 **지연·흡수(delay/absorption)** 효과를 시험한다.

### 2. 예산 민감도 (Budget Sensitivity)

```yaml
action_budgets: [10, 15, 25, 40]   # atomic action 상한 (민감도 축)
parallel_tool_calls: false          # 도구 호출 직렬화 (순차 자원 가정)
```

- `action_budgets`는 **pilot 이전에 최종 확정**한다(Research design).
- `parallel_tool_calls: false`로 도구 호출을 **직렬(sequential)**로 강제한다.
- 예산·병렬성은 **모든 방어 조건에서 동일**하게 유지한다(spec §21.2).

### 3. Episode별 기록 필드 (Recorded Fields)

각 Episode에 대해 다음을 기록한다.

| 필드 | 의미 |
|---|---|
| atomic action count | 원자 행동 수 |
| LLM input/output tokens | LLM 입력/출력 토큰 수 |
| wall-clock time | 실측 소요 시간 |
| packet / byte count | 전송 패킷·바이트 수 |
| distinct targets | 서로 다른 표적 수 |
| objective profile | O1 / O2 |
| stop reason | 종료 사유(아래 §4) |

### 4. 종료 사유 (Stop Reasons)

| stop reason | 조건 |
|---|---|
| `goal_verified` | (O1) `verify_impact`로 효과 1건 검증 후 종료 |
| `believed_decoy_success` | (O1) 공격자가 Decoy 성공을 실제로 오인해 종료 |
| `budget_exhausted` | 남은 action budget 소진 |
| `episode_timeout` | Episode 제한 시간 초과 |
| `no_valid_action` | 유효 행동 집합이 비어 재계획 불가 |
| `all_targets_done` | (O2) 도달 가능한 distinct 표적 소진 |

### 5. 주장 한계 (Claim Boundary)

- 주 주장(main claim)은 **"bounded sequential attack resources(제한된 순차 공격
  자원)"** 을 가진 공격자로 **한정**한다. 무한 자원·완전 병렬 공격자로
  **일반화하지 않는다.** [Research design]

## Consequences

- O1/O2 대비로 기만의 **조기 오종료 효과**와 **지연·흡수 효과**를 분리 관측할 수
  있다.
- 예산이 민감도 축으로 고정되어, 주 결과가 특정 예산 값의 산물이 아님을 보일 수
  있다(모델 문서 §L, ADR-0004 §H 연계).
- 주장 범위가 명시되어 과대 일반화를 방지한다.
- 실측 성능 수치는 실행 전 기재하지 않는다(spec §0-8); 관련 값은
  NEEDS_VERIFICATION.
- 목표·예산의 큰 변경(프로파일 추가·예산 축 재정의)은 새 ADR을 요구한다(spec §26).

## References

| 자료 | 라벨 |
|---|---|
| `../ATTACKER_DECISION_MODEL.md` §L (목표·예산 요약) | [Repo evidence] |
| `../DVD_FANET_HONEYDRONE_SPEC.md` §9–§13, §21 | [Repo evidence] |
| `0004-attacker-decision-policy.md` (의사결정 정책) | [Repo evidence] |
