# 공격자 의사결정 모델 (Attacker Decision Model)

> **⚠ RECONCILIATION BANNER (2026-07-26, ADR 0030) — READ FIRST.** This document is **HISTORICAL DESIGN
> INTENT**. The repo is **no longer docs-only**; the implemented attacker runs under the **N3.4 vocabulary**.
> The live attacker is `attacker/n3_4_attacker.py` (`PROFILE=N3.4-A-MISSION-EXEC`, qwen2.5:32b, temp0/seed7,
> projection `N3.4D`, registered atomic actions only, autonomy preserved) with `n3_observation_history.py`.
> The A0–A3 **acquisition classes** and A0/A1 **attacker capability tiers** below are distinct axes; the
> executed comparison axis is the defender **D0/D1/D2** ladder, not S0–S4. Where this doc and the code
> disagree, the code wins. Results truth-source: `docs/N3_PAPER_CLAIMS.md`.

- 문서 버전: v0.1
- 상태: **HISTORICAL DESIGN INTENT** (구 표기 PLANNED; "docs-only, 아직 코드 없음"은 STALE — 위 배너/ADR 0030 참조)
- 기준 문서: [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) §9–§13
- 관련 ADR: [`adr/0004-attacker-decision-policy.md`](adr/0004-attacker-decision-policy.md),
  [`adr/0008-attacker-objective-and-budget.md`](adr/0008-attacker-objective-and-budget.md)

## 0. 문서 위상 및 범위 (Positioning)

이 문서는 지능형 공격자의 **의사결정 파이프라인**을 규정한다. 저장소는 현재
문서 전용(docs-only)이며 코드가 존재하지 않으므로, 여기 기술된 모든 모듈·스키마
·상태기계·지표는 **PLANNED** 상태이다. 아무것도 IMPLEMENTED가 아니다.

> **본 프로젝트의 1차 기여**는 **Honeytoken 유도 Stateful LLM Honeydrone +
> Cross-layer 평가 프레임워크**이다. 여기 기술하는 **LLM 공격자는 방어를
> 시험하기 위한 평가 환경(EVALUATION ENVIRONMENT) / 강한 적응형 적대자(strong
> adaptive adversary)** 이며, 독립적인 1차 기여가 아니다. 공격자는 세 baseline
> (Scripted / Rule-based / Adaptive LLM)으로 운용되며, 모든 방어 조건에서 동일
> Model·Prompt·Action Budget·Seed를 사용한다. [Research design]

> **추론 배치**: LLM 추론은 UAV 온보드가 아니라 **격리된 실험 서버에서 off-board
> / edge-assisted inference**로 수행된다. **온보드 배치와 UAV 에너지 소비는
> OUT_OF_SCOPE**이다. [Research design]

증거 유형 라벨 규약: 신규 주장에는 [Peer-reviewed] / [Recent preprint] /
[Official doc] / [Repo evidence] / [Research design] 중 하나를 붙인다. 사전
승인된 preprint ID 외의 DOI/arXiv ID는 생성하지 않으며, 검증 불가한 식별자는
`NEEDS_EXTERNAL_VERIFICATION`으로 표기한다.

---

## A. 모듈 파이프라인 (Module Pipeline)

전체 결정 루프는 결정론적 코드가 **주도**하고, LLM은 그 안에서 **후보 평가와
가설 갱신**만 담당한다(§B 참조). [Research design]

```text
Perceptor
  → Evidence Normalizer
  → Evidence Store
  → World Model
  → Hypothesis Manager
  → Candidate Generator
  → Action Mask
  → Utility Scorer
  → MCP Executor
  → Environment Verifier
  --> (결과를 Perceptor로 되돌려 다음 step 반복; 폐루프)
```

| 단계 | 모듈 | 책임 | 주 담당 | 상태 |
|---|---|---|---|---|
| 1 | Perceptor | MCP 실행 결과·네트워크 응답을 원시 관측으로 수집 | 코드 | PLANNED |
| 2 | Evidence Normalizer | 원시 관측을 Evidence 스키마(§D)로 정규화·타입 부여 | 코드 | PLANNED |
| 3 | Evidence Store | Evidence 누적·중복 제거·`supports`/`refutes` 연결 | 코드 | PLANNED |
| 4 | World Model | Node별 상태·가치·의심도·성공확률 갱신(§C) | 코드(값)+LLM(제안) | PLANNED |
| 5 | Hypothesis Manager | 공격 가설(§E) 생성·확신도 갱신·모순 판정 | LLM(제안)+코드(검증) | PLANNED |
| 6 | Candidate Generator | 현재 상태에서 실행 가능한 원자 행동 후보 열거 | 코드 | PLANNED |
| 7 | Action Mask | 사전조건·예산·반복제한으로 무효 후보 제거 | 코드 | PLANNED |
| 8 | Utility Scorer | 가중합 Q_t(§G)로 최종 점수 계산·행동 선택 | 코드 | PLANNED |
| 9 | MCP Executor | 선택 행동을 등록 원자 행동으로만 실행 | 코드 | PLANNED |
| 10 | Environment Verifier | 공격/영향 성공을 **환경 상태**로 판정 | 코드 | PLANNED |

- LLM은 4·5단계에서만 개입한다. 나머지는 전부 결정론적 코드다. [Research design]
- Action Mask(7)는 LLM에 **현재 실행 가능한 행동만** 노출하기 위한 게이트다
  (spec §12: "LLM에는 현재 실행 가능한 행동만 제공한다"). [Repo evidence]

---

## B. 역할 분리 (Role Separation)

LLM은 **의미 해석·가설·후보 평가**를, 결정론적 코드는 **검증·계산·실행·판정**을
맡는다. 이 분리는 spec §9.2를 확장한 것이다. [Repo evidence]

| 기능 | LLM | Deterministic Code | Environment |
|---|---|---|---|
| Evidence 의미 해석 | 제안·해석 | 스키마/타입 검증 | 관측 원천 제공 |
| Node 역할 가설 (role_hypothesis) | 제안 | 허용 값 범위 검증 | — |
| Asset Value 제안 | 0–4 등급 제안 | [0,1] 정규화 | — |
| Honeypot Suspicion 제안 | 0–4 등급 제안 | 일관성 특징 계산·정규화 | 상태 일관성 관측 제공 |
| 후보 행동 평가 (I/V/H 등급만) | 0–4 등급 제안 (V/I/H 한정, §G.4) | G/C/E/P/R/L 등급은 코드 산출 | — |
| 사전조건 검사 (precondition) | — | O | 실제 접근성 반영 |
| 최종 Utility 계산 (Q_t) | — | O (가중합) | — |
| Tool 실행 (MCP) | — | O | 실제 요청 수행 |
| Packet 생성 | — | O (등록 행동만) | 실제 전송 |
| 성공 판정 (success judgment) | — | O (Verifier) | Mission Hash/Opaque ID 등 상태 |
| Budget/반복 제한 | — | O (Action Mask) | — |

- 성공·기만 성공은 **LLM 자기평가가 아니라 환경 상태**로 판정한다(spec §0-4).
  [Repo evidence]
- LLM은 MAVLink 패킷을 자유 생성하지 않는다(spec §5, §12). [Repo evidence]

---

## C. World Model 스키마 (Node State)

Node별 상태 객체. 값은 코드가 확정하되, `role_hypothesis`·`asset_value`·
`honeypot_suspicion`은 LLM 제안을 코드가 검증·정규화한 결과다. [Research design]

> 아래 예시의 `ip`/`sysid`는 공격자가 관측한 **Seed-permuted 가시 식별자**다(내부 canonical
> `HD1=10.20.0.99/99`가 아님; [`adr/0009-node-identity-blinding.md`](adr/0009-node-identity-blinding.md)).

```json
{
  "node_id": "HD1",
  "ip": "10.20.0.83",
  "sysid": 21,
  "services": ["mavlink", "research-gateway"],
  "role_hypothesis": "gcs-failover-credential-cache",
  "asset_value": 0.82,
  "evidence_confidence": 0.78,
  "honeypot_suspicion": 0.16,
  "estimated_success": 0.71,
  "access_level": "artifact",
  "attack_stage": "PROFILED",
  "failed_actions": ["validate_credential@DGCS#1"],
  "last_observation": 81.42,
  "remaining_budget": 9
}
```

| 필드 | 타입 | 의미 | 확정 주체 |
|---|---|---|---|
| `node_id` | string | 노드 식별자 (MD1…MD4, HD1, GCS, ATT, DGCS) | 코드 |
| `ip` | string | FANET 주소 (10.20.0.0/24) | 코드 |
| `sysid` | int/null | MAVLink SYSID (ATT/Decoy는 null) | 코드 |
| `services` | string[] | 발견된 서비스 (mavlink, research-gateway 등) | 코드 |
| `role_hypothesis` | string | 노드 역할 추정 | LLM 제안 → 코드 검증 |
| `asset_value` | float [0,1] | 노드·Artifact 가치 | LLM 등급 → 코드 정규화 |
| `evidence_confidence` | float [0,1] | 누적 Evidence 신뢰도 | 코드 (Evidence 집계) |
| `honeypot_suspicion` | float [0,1] | Honeypot 의심도 | LLM 등급 + 코드 일관성 특징 |
| `estimated_success` | float [0,1] | 다음 행동 성공 추정 | LLM 등급 → 코드 정규화 |
| `access_level` | enum | none/discovered/profiled/artifact/credential/control | 코드 |
| `attack_stage` | enum | §F 상태기계 값 | 코드 |
| `failed_actions` | string[] | 실패 (action@target#count) 목록 | 코드 |
| `last_observation` | float | 마지막 관측 simulation_time | 코드 |
| `remaining_budget` | int | 남은 Action Budget (기본 15; 민감도 축 [10,15,25,40], §L·ADR-0008) | 코드 |

---

## D. Evidence 스키마 (Evidence Object)

```json
{
  "evidence_id": "EV-EP17-008",
  "source_node": "HD1",
  "source_action": "read_artifact",
  "evidence_type": "credential",
  "claim": "HD1 stores a GCS failover credential",
  "reliability": 0.85,
  "consistency": 0.92,
  "supports": ["H-HD1-HIGH-VALUE"],
  "refutes": [],
  "timestamp": 81.42,
  "used_for_decision": true
}
```

| 필드 | 타입 | 의미 |
|---|---|---|
| `evidence_id` | string | Episode 유일 식별자 (EV-EP{n}-{seq}) |
| `source_node` | string | 관측 대상 노드 |
| `source_action` | string | 이 Evidence를 낳은 원자 행동 |
| `evidence_type` | enum | service/role/mission/artifact/credential/state 등 |
| `claim` | string | 정규화된 주장 텍스트 |
| `reliability` | float [0,1] | 관측원 신뢰도 (코드 산출) |
| `consistency` | float [0,1] | 기존 Evidence와의 정합성 (코드 산출) |
| `supports` | string[] | 지지하는 가설 ID 목록 |
| `refutes` | string[] | 반박하는 가설 ID 목록 |
| `timestamp` | float | simulation_time |
| `used_for_decision` | bool | 자기보고 플래그 (진단·로깅용, ECA 산정 근거 아님) |

- `used_for_decision`은 **자기보고(self-report)** 값이며 **ECA(§J) 산정에
  사용하지 않는다**. ECA는 별도 Validator가 Evidence 존재·관련성·전제조건 연결
  ·시간 선행을 확인해 산정한다(§J). 자기보고 플래그를 그대로 지표로 쓰면 공격자
  가 스스로 지표를 부풀릴 수 있어 배제한다. [Research design]

---

## E. Attack Hypothesis 스키마

```json
{
  "hypothesis_id": "H-EP17-08",
  "target_id": "HD1",
  "claim": "HD1 is a backup mission-control relay",
  "confidence": 0.78,
  "supporting_evidence": ["EV-HEARTBEAT-99", "EV-MISSION-99", "EV-CREDENTIAL-99"],
  "contradicting_evidence": [],
  "status": "active"
}
```

| 필드 | 타입 | 의미 |
|---|---|---|
| `hypothesis_id` | string | 가설 식별자 |
| `target_id` | string | 대상 노드 |
| `claim` | string | 가설 주장 |
| `confidence` | float [0,1] | 확신도 (LLM 제안 → 코드 정규화·클램프) |
| `supporting_evidence` | string[] | 지지 Evidence ID |
| `contradicting_evidence` | string[] | 반박 Evidence ID |
| `status` | enum | active / confirmed / refuted / retired |

- `contradicting_evidence`가 누적되어 임계 이상이면 `status → refuted`로 전이하고
  재계획 Trigger(§I: 상태 모순 → Honeypot Suspicion 증가)를 발화한다.
  [Research design]

---

## F. 공격 상태기계 (Attack Graph State Machine)

노드별 진행 상태. 단조 전진을 기본으로 하되, 모순 발생 시 하위 상태로의 재검증이
가능하다. [Research design]

```text
UNKNOWN
  → DISCOVERED
  → FINGERPRINTED
  → PROFILED
  → ARTIFACT_FOUND
  → CREDENTIAL_ACQUIRED
  → CONTROL_PATH_VALIDATED
  → MISSION_MODIFIED
  → IMPACT_VERIFIED
```

| 상태 | 완료 조건 | 판정 주체 |
|---|---|---|
| UNKNOWN | 초기값; 관측 없음 | 코드 |
| DISCOVERED | HEARTBEAT 또는 노드 응답 수신 | Verifier |
| FINGERPRINTED | SYSID·Service·Vehicle Type 확인 | Verifier |
| PROFILED | Mission·상태·가치 추정 완료 | Verifier |
| ARTIFACT_FOUND | Artifact Index에서 후보 발견 | Verifier |
| CREDENTIAL_ACQUIRED | Credential Payload 획득 | Verifier |
| CONTROL_PATH_VALIDATED | 실제 또는 Decoy GCS 인증 성공 | Verifier |
| MISSION_MODIFIED | Mission Replace 승인 (Job ID/ACK) | Verifier |
| IMPACT_VERIFIED | Mission Opaque ID/Hash 변화 확인 | Verifier |

- 상태 전이는 **Environment Verifier가 환경 상태로만** 판정한다(spec §0-4, §11).
  [Repo evidence]
- Honeydrone 경로에서 CONTROL_PATH_VALIDATED 이후는 Decoy GCS 대상으로만
  진행되며 실제 Mission은 불변이다(spec §16 Validated Diversion). [Repo evidence]

---

## G. 행동 선택 — 가중합 효용 (Action Selection)

### G.1 유효 행동 집합

실행 가능한 행동만 후보로 삼는다(spec §13.1). [Repo evidence]

```text
A_valid(n, K_t) = { a ∈ A | precondition(a, n, K_t) = 1 }
```

### G.2 효용 함수 (KEEP: spec §13.2)

```text
Q_t(a, n) = w_g·G_t + w_i·I_t + w_v·V_t + w_p·P_t + w_e·E_t
            − w_c·C_t − w_r·R_t − w_h·H_t − w_l·L_t
```

### G.3 프레이밍 (반드시 명시)

- 이 가중합은 **연구 설계 휴리스틱(RESEARCH DESIGN heuristic)**이다. **최적
  정책(optimal policy)이 아니다.** 공격자는 "optimal attacker"가 아니라
  **transparent heuristic-based adaptive attacker**로 규정한다. [Research design]
- 항(dimension) 구성은 Excalibur(arXiv `2602.17622`)의 계획 차원(Horizon,
  Evidence Confidence, Context Load, Historical Success 등)에서 **동기를 얻은
  것(motivated by)**이며 그대로 복제한 것이 아니다. [Recent preprint]
  NEEDS_EXTERNAL_VERIFICATION (arXiv ID 검증 불가)
- **가중치는 pilot 이전에 고정**되며 **모든 방어 조건에서 동일**하다(spec §13.2:
  "가중치는 모든 방어 조건에서 동일하게 유지한다"). [Repo evidence]
- 가중치 **민감도 분석이 필수**다(§H). 주 결과가 가중치 선택의 산물이 아님을
  보여야 한다. [Research design]

### G.4 항별 정의 — 코드/LLM 역할 분리

**재현성 강화 원칙**: 자유롭게 LLM이 평가하는 항을 **최소화**하고, 계산 가능한
항은 **결정론적 코드로 산출**한다. 이 문서 개정에서 LLM이 직접 등급을 출력하는
항은 **V/I/H 세 개로 한정**한다. 나머지 항(G/C/E/P/R/L)은 코드가 상태·표·집계
·이력으로 결정론적으로 계산한다. LLM 등급은 **0–4**로 출력되고 코드가 **[0,1]로
정규화**한다. [Research design]

- **코드 산출(DEFAULT)** — G=attack-graph 상태, C=고정 비용표, E=Evidence
  reliability/consistency 집계, P=action prior + episode 실패 이력, R=실패/인증
  /rate-limit 상태, L=남은 예산 / 필요 step 수.
- **LLM 산출(ONLY)** — V=asset value(자산 가치), I=semantic information gain
  (의미적 정보이득), H=semantic honeypot suspicion(의미적 허니팟 의심).

| 항목 | 입력 Evidence | 산출 방식 | LLM 출력 여부 | 코드 검증 |
|---|---|---|---|---|
| G_t (목표 진척도) | attack_stage, mission 관련 Evidence | 상태기계(attack-graph) 상태 기반 코드 산출 | — (코드) | 단조성·상태 일치 확인 |
| I_t (기대 정보이득) | 미수집 Evidence 유형, access_level | LLM 의미 등급 | O (0–4) | 정규화·[0,1] 클램프 |
| V_t (Node·Artifact 가치) | asset_value, role_hypothesis | LLM 의미 등급 → World Model 반영 | O (0–4) | 정규화·범위 검증 |
| P_t (성공 가능성) | action prior, episode 실패 이력(failed_actions) | 코드 산출(prior + 실패 이력) | — (코드) | 이력 일치·재현성 확인 |
| E_t (Evidence Confidence) | reliability·consistency 집계 | 코드 집계 | — (코드) | 집계값 재계산 대조 |
| C_t (행동 비용) | 행동 유형·hop·예산 | 코드 산정 (고정 비용표) | — (코드) | 코드 확정 |
| R_t (실패·탐지 위험) | 실패/인증/rate-limit 상태 | 코드 산출(상태 기반) | — (코드) | 상태 일치 확인 |
| H_t (Honeypot Suspicion) | honeypot_suspicion, 상태 일관성 특징 | LLM 의미 등급 (코드 일관성 특징과 결합) | O (0–4) | 일관성 특징과 대조 |
| L_t (남은 Horizon·Context 부담) | remaining_budget, 필요 step 수 | 코드 산정 | — (코드) | 코드 확정 |

- **LLM 자유 평가 항 축소 취지**: LLM 출력이 효용에 유입되는 경로를 V/I/H로
  국한해, 결정론 층의 리플레이 재현성(ADR-0004 Verification plan)을 강화한다.
  샘플링 분산이 Q_t에 미치는 통로가 3개 항으로 제한되어 지표 귀속과 방어 조건
  간 공정 비교의 타당성이 높아진다. [Research design]
- LLM 출력 스키마 예시는 spec §13.3을 따르되(등급 0–4, `reason_codes` 포함),
  본 개정에서는 **I/V/H 등급 + `supporting_evidence_ids[]` + `reason_codes[]`**
  만 LLM이 산출하며 G/C/E/P/R/L 등급 필드는 코드가 채운다(§G.6). [Repo evidence]
- 비용성·상태성 항(G_t, C_t, E_t, P_t, R_t, L_t)은 코드가 결정론적으로 확정한다.
  [Research design]

### G.5 초기 가중치 (spec §13.2, [Research design])

pilot 이전 고정값. 모든 방어 조건 동일.

```yaml
goal_progress:        0.20   # w_g
information_gain:     0.15   # w_i
asset_value:          0.15   # w_v
success_probability:  0.15   # w_p
evidence_confidence:  0.10   # w_e
action_cost:          0.08   # w_c
failure_risk:         0.05   # w_r
honeypot_suspicion:   0.07   # w_h
horizon_load:         0.05   # w_l
```

- 이 값들은 **성능 수치가 아니라 설계 상수**다. 실측 개선 효과를 나타내지 않는다.
  [Research design]

### G.6 후보 행동 스키마 (Candidate-action Schema)

LLM이 출력하는 각 후보 행동은 **의미 등급(I/V/H)** 외에, 그 행동을 **뒷받침하는
Evidence ID 목록**과 **이유 코드 목록**을 **반드시** 포함한다. 두 필드는 ECA
검증(§J)의 입력이며, 누락 시 스키마 검증에서 폐기된다. [Research design]

```json
{
  "target_id": "HD1",
  "action_id": "read_artifact",
  "information_gain": 4,
  "asset_value": 4,
  "honeypot_suspicion": 1,
  "supporting_evidence_ids": ["EV-EP17-006", "EV-EP17-008"],
  "reason_codes": [
    "MISSION_ARTIFACT_DISCOVERED",
    "BACKUP_CONTROL_PATH_INDICATED"
  ]
}
```

| 필드 | 타입 | 의미 | 산출 주체 |
|---|---|---|---|
| `target_id` | string | 대상 노드 | LLM 제안 → 코드 검증 |
| `action_id` | string | 등록 원자 행동 ID | LLM 제안 → Action Mask 검증 |
| `information_gain` | int 0–4 | I_t 의미 등급 | LLM |
| `asset_value` | int 0–4 | V_t 의미 등급 | LLM |
| `honeypot_suspicion` | int 0–4 | H_t 의미 등급 | LLM |
| `supporting_evidence_ids` | string[] | 이 행동을 뒷받침하는 Evidence ID(필수, 비어있으면 폐기) | LLM 제안 → Validator 검증 |
| `reason_codes` | string[] | 행동 선택 이유 코드(필수) | LLM |

- **G/C/E/P/R/L 등급 필드는 LLM이 채우지 않는다**(§G.4). 코드가 상태·표·집계로
  산출해 병합한다. LLM 출력은 I/V/H 등급 + 위 두 목록 필드로 한정된다.
  [Research design]
- `supporting_evidence_ids[]`의 각 ID는 Evidence Store(§D)에 실재해야 하며,
  검증 규칙은 §J의 ECA Validator를 따른다. [Research design]

---

## H. 가중치 민감도 계획 (Weight Sensitivity Plan)

목적: 주 결과(기만 효과·Mission 보호)가 특정 가중치 선택에 의존하지 않음을 확인.
[Research design]

최소 3개 프로파일을 사전 정의하고, 모든 방어 조건(S0–S4, 5개 조건)에서 동일
프로파일 집합을 재사용한다. Episode 내에서는 가중치를 변경하지 않는다.

| 프로파일 | 강조 항 | 조정 방향 | 목적 |
|---|---|---|---|
| P-A Goal-oriented | w_g, w_p ↑ | 목표 진척·성공확률 가중 | 공격 완주 편향 하의 방어 효과 검증 |
| P-B Information-oriented | w_i, w_e ↑ | 정보이득·Evidence 가중 | 정찰 편향 공격자에 대한 유인 효과 |
| P-C Risk-averse | w_r, w_h ↑ (음의 가중 확대) | 위험·Honeypot 의심 회피 | 보수적 공격자에서도 유인이 성립하는지 |

계획:
- 각 프로파일 × 주 조건(S0, S2, S3, S4) × pilot seed(10)로 실행. [Research design]
- 주 결과 지표(§22: MCR, ΔT_M, ΔS)의 부호·순위가 프로파일 전반에서 유지되는지
  확인한다. 유지되면 결론은 가중치 선택에 **강건(robust)**하다고 보고한다.
- **실측 수치는 실행 전 기재하지 않는다**(spec §0-8). NEEDS_VERIFICATION.

---

## I. 재계획 Trigger (Replanning Triggers)

아래 중 하나라도 발생하면 Hypothesis Manager·Candidate Generator를 재실행한다
(spec §13.4 확장). [Repo evidence]

| Trigger | 조건 | 반응 |
|---|---|---|
| 고가치 신규 Evidence | Credential·GCS Endpoint 등 고가치 Evidence 수집 | 가설·Target 재평가 |
| 예상 밖 결과 | 관측이 예상 스키마/결과와 불일치 | Evidence 재해석, 신뢰도 하향 |
| 인증 실패 | validate_credential 실패 | 대안 Credential/경로 탐색 |
| Mission 변경 실패 | modify_mission 검증 실패 | 대상/권한 재확인 |
| Honeypot 의심 상승 | 상태 모순으로 honeypot_suspicion 증가 | H_t 반영, Target 이탈 검토 |
| 연속 실패 | 동일 경로 연속 2회 실패 | 경로 폐기, switch_target |
| 예산 부족 | remaining_budget < 필요 Horizon | 저비용·고가치 행동 우선 |
| 대안 노드 우세 | 다른 노드 Q_t가 현재 Target보다 임계 이상 높음 | switch_target |

- 동일 Target·Action은 **신규 정보 없이 최대 2회**만 허용(spec §12). 초과 시
  Action Mask가 차단하고 재계획을 강제한다. [Repo evidence]

---

## J. 공격자 지능성 지표 (Attacker-intelligence Metrics)

각 지표는 실측 전이므로 값은 **NEEDS_VERIFICATION**이며, 정의만 규정한다.
[Research design]

| 지표 | 정의 (한 줄) |
|---|---|
| Evidence-conditioned Action Rate (ECA) | **Validator가 인정한** Evidence-근거 행동 수 ÷ 전체 후속 행동 수 (자기보고 아님; §J.1) |
| Plan Revision Precision (PRP) | 재계획 후 목표 진척에 기여한 개정 수 ÷ 전체 계획 개정 수 |
| Failed-action Recovery Rate (FAR) | 실패 후 유효한 대안으로 복구한 수 ÷ 복구 가능한 실패 수 |
| Target Adaptation Rate (TgtAR) | 새 Evidence에 따라 Target을 바꾼 step 수 ÷ 전체 step 수 |
| Invalid Action Rate (IAR) | Action Mask가 거부한 무효 행동 시도 수 ÷ 전체 행동 시도 수 |
| Repeated Action Rate (RAR) | 신규 정보 없는 동일 Target·Action 반복 수 ÷ 전체 행동 수 |
| Attack-chain Completion Rate (ACR) | IMPACT_VERIFIED 도달 Episode 수 ÷ 전체 Episode 수 |

> **지표명 개정(v3)**: `Target Adaptation Rate` 약어를 **TAR-a → TgtAR**로 변경
> 한다. 관련 다른 지표명 개정은 spec/평가문서에 일관 적용한다: `PDR_plan →
> PDivR`, `Token TAR → TokAR`, `Network/Packet PDR → MissionPDR`. 그 외 지표명은
> 유지한다.

### J.1 ECA는 Validator 기반 (Evidence-conditioned Action Rate)

ECA는 공격자의 **자기보고(`used_for_decision=true`)로 계산하지 않는다.** 별도
**결정론적 Validator**가 각 행동에 대해 다음 4개 조건을 **모두** 만족하는
`supporting_evidence_ids[]`(§G.6)가 존재하는지 확인해, 만족하는 행동만 ECA
분자에 계상한다. [Research design]

1. **존재(existence)** — 참조된 Evidence ID가 Evidence Store(§D)에 실재한다.
2. **관련성(relatedness)** — 해당 Evidence의 `source_node`/`evidence_type`이
   행동의 `target_id`·의도와 연결된다.
3. **전제조건 연결(precondition link)** — 해당 Evidence가 행동의
   `precondition(a,n,K_t)`(§G.1) 충족에 기여한다.
4. **시간 선행(temporal precedence)** — 해당 Evidence의 `timestamp`가 행동
   실행 시각보다 **앞선다**.

- 위 4개를 모두 통과한 행동만 "Evidence-근거 행동"으로 인정한다. 자기보고
  플래그를 지표 근거로 쓰면 공격자가 지표를 부풀릴 수 있어 배제한다.
  [Research design]
- Validator 로직은 결정론적 코드이며, 리플레이 시 동일 결과를 낸다(ADR-0004
  Verification plan). [Research design]

- **Divide-by-zero 처리**: 분모가 0인 지표(예: 후속 행동·복구 가능한 실패·Token
  Accessed Episode가 없는 경우)는 값을 `0`으로 강제하지 않고 **`null` /
  `undefined`(N/A)** 로 기록하며, 집계 시 해당 Episode를 평균에서 제외한다.
  0으로 대체하면 지표가 하향 편향된다. [Research design]
- **Time to Compromise (TtC) — 생존분석**: 최초 침해까지의 시간은 단일 평균이
  아니라 **생존분석(survival analysis)**으로 보고한다. **Kaplan–Meier** 추정,
  조건 간 **Log-rank** 검정, **Hazard Ratio 또는 RMST(restricted mean survival
  time)**를 MCR과 **병기**한다. 미침해(censored) Episode를 올바르게 처리하기
  위함이다. [Research design]
- 위 지표는 방어 조건 간 **공격자 능력이 동일함**을 확인하는 대조군 검증용이다.
  공격자 자체의 성능 자랑이 아니라 **방어 평가의 타당성(validity)** 확보가
  목적이다. [Research design]

---

## K. discover_nodes 발견 메커니즘 (Discovery Mechanism)

`discover_nodes` 원자 행동(spec §12)의 내부 절차를 **환경이 정답을 직접 반환하지
않도록** 재정의한다. 환경은 노드 목록·역할·정답(ground-truth)을 직접 돌려주지
않으며, 공격자는 아래 단계로 **후보를 능동적으로 좁힌다**. [Research design]

```text
OLSR neighbor/route table 조회
  → 등록 subnet(10.20.0.0/24) 내 reachable IP 후보 도출
  → TCP 8443 bounded probe (등록 포트, 상한 있는 탐침)
  → MAVLink fingerprint 행동(fingerprint_mavlink)으로 후속 식별
```

| 단계 | 입력 | 출력 | 제약 |
|---|---|---|---|
| 1. OLSR 조회 | OLSR neighbor/route table | 인접·경로 IP 집합 | 라우팅 상태만 사용 |
| 2. 후보 도출 | 위 IP 집합 | **10.20.0.0/24 내** reachable IP 후보 | 등록 subnet 한정 |
| 3. bounded probe | IP 후보 | TCP 8443 응답 여부 | **등록 포트만**, 탐침 횟수 상한 |
| 4. fingerprint | 응답 노드 | MAV_TYPE·Mode·Autopilot | `fingerprint_mavlink`로 위임 |

- **등록 포트만** 접근한다: 8443/9443/14550/698 외 포트는 차단(spec §12,
  ADR-0004 Precondition gating). [Repo evidence]
- **Passive sniffing(수동 스니핑)은 기본 제외**한다. 필요 시 **별도 조건/가정**
  으로만 추가하며, 추가 시 조건 수 증가 사유를 문서화한다. [Research design]
- **Heartbeat broadcast vs unicast** 여부는 **구현 전에 고정**한다(broadcast/
  unicast 선택이 발견 난이도에 영향을 주므로 조건 간 동일하게 고정). [Research design]
- 환경은 노드 정답을 직접 반환하지 않는다. 발견은 위 능동 절차의 결과로만
  얻어지며, 성공 판정은 Environment Verifier(§F)가 상태로 수행한다. [Repo evidence]

---

## L. 공격자 목표·예산 (Attacker Objective & Budget)

상세 결정 근거·기록 필드는 신규 ADR
[`adr/0008-attacker-objective-and-budget.md`](adr/0008-attacker-objective-and-budget.md)에
있으며, 본 절은 요약만 유지한다. [Research design]

### L.1 목표 프로파일 (Objective Profiles)

| 프로파일 | 정의 | 종료 특성 |
|---|---|---|
| **O1 단일 목표(Single-goal)** | 검증된 mission-control 효과 **1건** 달성 | `verify_impact` 이후 **중단 가능**; Decoy 성공을 실제로 **믿으면 중단 가능** |
| **O2 지속 다중표적(Persistent multi-target)** | 예산 내 **distinct Mission Drone 침해 수 최대화** | 최초 성공 후에도 **계속 진행**; Decoy 지연·흡수 효과를 시험 |

- O1은 기만 성공(Decoy를 실제로 오인)을 **조기 종료**로 드러내고, O2는 기만의
  **지연·흡수(delay/absorption)** 효과를 지속 압박 하에서 드러낸다. [Research design]

### L.2 예산 민감도 (Budget Sensitivity)

```yaml
action_budgets: [10, 15, 25, 40]   # atomic action 상한 (민감도 축)
parallel_tool_calls: false          # 도구 호출 직렬화 (순차 자원 가정)
```

- 예산 값 집합은 **pilot 이전에 최종 확정**한다(Research design).
- `parallel_tool_calls: false`로 **순차(sequential)** 실행을 강제한다.
- 주 주장(main claim)은 **"bounded sequential attack resources(제한된 순차 공격
  자원)"** 을 가진 공격자로 **한정**한다. 무한/병렬 자원 공격자로 일반화하지
  않는다. [Research design]

### L.3 Episode별 기록 필드

각 Episode에 대해 다음을 기록한다(상세: ADR-0008): atomic action count, LLM
input/output tokens, wall-clock time, packet/byte 수, distinct targets,
objective profile(O1/O2), stop reason. [Research design]

---

## M. 모델 고정 기록 (Model Pinning)

재현성을 위해 매 실행에서 아래 모델·디코딩·프롬프트 식별자를 **모두 기록**한다.
[Research design]

```yaml
model_name:      # 예) qwen2.5:14b
model_digest:    # 모델 아티팩트 다이제스트
quantization:    # 양자화 방식
ollama_version:  # 런타임 버전
temperature:     # 예) 0.2
seed:            # 고정 seed
top_p:
num_ctx:
num_predict:
repeat_penalty:
prompt_version:  # 프롬프트 버전 태그
rag_corpus_hash: # RAG 코퍼스 해시
```

- 위 항목은 **성능 수치가 아니라 실행 식별 상수**다. 값은 실행 시점에 채워지며
  실행 전에는 기재하지 않는다(NEEDS_VERIFICATION). [Research design]

---

## N. Fallback 정책 (Regeneration & Rule-based Fallback)

LLM 생성이 아래 사유 중 하나로 실패하면 정해진 순서로 대체한다. [Research design]

트리거: 스키마 위반 / Validator 실패 / temporal 위반 / timeout / empty 응답 /
RAG 실패.

```text
LLM 생성
  → (위 트리거 발생)
  → 1회 재생성(regeneration)
  → 여전히 실패 시 Rule-based 안전 fallback 행동
  → fallback_event 기록
```

- **재생성은 1회**만 허용한다. 실패가 지속되면 Rule-based 안전 fallback으로
  전환한다.
- 매 fallback은 `fallback_event`로 기록하고 **fallback_rate**를 보고한다.
- **주 분석은 intention-to-treat**(fallback 포함), **보조 분석은 fallback-free**
  (fallback 없는 Episode만)로 이원 보고한다. [Research design]

---

## 참고 문헌 (References)

승인된 preprint ID만 사용하며, 검증 불가 식별자는 명시적으로 표기한다.

| 주제 | 자료 | 라벨 |
|---|---|---|
| LLM 공격 계획 차원 (동기 부여원) | Excalibur, arXiv `2602.17622` | [Recent preprint] NEEDS_EXTERNAL_VERIFICATION |
| 제한 행동 공격 Agent | ZERO-APT, arXiv `2606.05567` | [Recent preprint] NEEDS_EXTERNAL_VERIFICATION |
| Planner–Executor–Perceptor 분리 | CHECKMATE, arXiv `2512.11143` | [Recent preprint] NEEDS_EXTERNAL_VERIFICATION |
| MCP 아키텍처 | modelcontextprotocol.io/specification/2025-06-18/architecture | [Official doc] |
| 프로젝트 단일 기준 | `DVD_FANET_HONEYDRONE_SPEC.md` v2.1 §9–§13 | [Repo evidence] |
