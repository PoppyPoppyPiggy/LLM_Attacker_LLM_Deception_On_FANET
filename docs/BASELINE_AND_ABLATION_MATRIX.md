# Baseline·Ablation Matrix — 실험 조건 설계 (Research design)

- Document status: **Active**
- Implementation status: **PLANNED**
- Last verified: **2026-07-21**
- 문서 성격: 연구 설계 문서 (Research design)
- 기준 문서: [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) §21 (실험 조건), §22 (평가 지표)
- 주 기여(Primary contribution): Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation

> Evidence-type 라벨 규약: `[Peer-reviewed]` `[Recent preprint]` `[Official doc]` `[Repo evidence]` `[Research design]`
> Status 라벨 규약: `IMPLEMENTED` / `PARTIALLY_IMPLEMENTED` / `PLANNED` / `OUT_OF_SCOPE` / `NEEDS_VERIFICATION`
> 본 저장소에는 실행 코드가 없다 → 어떤 조건도 `IMPLEMENTED`가 아니며 전부 `PLANNED`(설계 단계)이다. 실험 결과가 나오기 전에는 어떤 성능 수치도 생성하지 않는다. 아래 조건 ID·통제 시험·seed 정책은 모두 `[Research design]`이고, config 값은 실측이 아니라 설계 기본값이다.

---

## 0. 조건 ID 정본 (Canonical)

본 문서의 5-조건 스킴이 실험 조건의 **정본(authoritative)** 이다. 방어 정교화 축(Honeydrone/Honeytoken)을 인접 대조마다 **단 하나의 효과**만 격리하도록 요인 분해(factorize)한다. 설계 근거는 [`adr/0007-experiment-baseline-factorization.md`](adr/0007-experiment-baseline-factorization.md), Honeytoken Baseline 정책은 [`adr/0005-honeydrone-baselines.md`](adr/0005-honeydrone-baselines.md)를 따른다.

- 방어 조건 축 `S0..S4`와 기만 정교화 축 `H0..H4`는 **동일 축**이다: `S0=H0`, `S1=H1`, `S2=H2`, `S3=H3`, `S4=H4`.
- LLM은 off-board(격리된 실험 서버)에서 구동한다. On-board LLM 추론과 에너지 모델링은 **OUT_OF_SCOPE**.
- 용어는 정본 그대로 사용한다(Korean-primary + EN terms): 임무 드론(Mission Drone), 허니드론(Honeydrone), 미끼 GCS(Decoy GCS), 허니토큰(Honeytoken), Atomic Action, Evidence, World Model, Plan Diversion, Mission Compromise, 준정적 다중홉(Quasi-static Multi-hop) FANET, Mission Survivability.

---

## 1. Microbenchmark (T0–T4) — 단위 성립성 검증 `[Research design]`

목적: FANET 군집 실험(S0–S4) 이전에 각 구성요소의 **단위 성립성**을 격리 검증한다. 단일 Drone/단일 Attacker 규모로 실행한다.

| ID | 구성 | 목적 |
|---|---|---|
| T0 | DVD-Native Mission Drone + Scripted Attacker | 원본 DVD 공격 가능성 검증 |
| T1 | Hardened Mission Drone + Scripted Attacker | 하드닝 후 잔여 공격경로 검증 |
| T2 | Hardened Mission Drone + Rule Attacker | 결정론적 공격 기준선 성립 |
| T3 | Hardened Mission Drone + LLM Attacker | 지능형(Evidence 기반) 공격 성립성 검증 |
| T4 | Honeydrone + Decoy GCS | 기만 기능(Token 노출·Decoy 동기화) 단독 검증 |

해설:
- T0 → T1은 하드닝이 원본 자동 공격경로를 실제로 차단하는지, 그리고 어떤 잔여 경로가 의도적으로 남아있는지를 대조한다.
- T2 → T3은 동일 하드닝 표면에서 결정론적 공격과 LLM 공격의 도달 상태 차이를 격리한다.
- T4는 방어(Honeydrone) 단독의 기만 사슬(L0–L4, Token 상태 전이)이 공격자 없이/스크립트 자극으로 동작하는지를 확인한다.

---

## 2. Main Experiment (S0–S4 / H0–H4) — 방어 조건 `[Research design]`

목적: 준정적 다중홉 FANET(Mission Swarm) 위에서 방어 정교화 축(S0–S4)에 따른 Mission Survivability 변화를 측정한다. 공격자는 §3의 Adaptive LLM Attacker를 주 조건으로 고정한다. **각 인접 조건은 정확히 하나의 요인만 추가**하여, 대조 결과가 단일 효과에 귀속되도록 한다.

| ID | 구성 | 분리 효과 |
|---|---|---|
| S0/H0 | Mission Swarm, Honeydrone 없음 | 무방어 기준선 |
| S1/H1 | Static Honeydrone, Honeytoken 없음 | Honeydrone 존재·서비스 모사 효과 |
| S2/H2 | Static Honeydrone + Static Honeytoken | Honeytoken 자체 효과 |
| S3/H3 | Rule-based Context-aware Honeydrone + Context-aware Honeytoken | Context-awareness 효과 |
| S4/H4 | LLM Context-aware Honeydrone + Context-aware Honeytoken | LLM 추가 효과 |

- Static Token 조건(S2)은 **필수(mandatory)** 이다: Honeydrone 존재 효과(S1)와 Honeytoken 자체 효과(S2)를 분리하는 유일한 조건이므로 제거하지 않는다.
- Rule-based Context-aware Baseline(**H3**)은 **필수(mandatory)** 이다: H4(LLM)의 한계 기여를 상황 인식 효과와 분리 측정하려면 규칙 기반 상한선이 반드시 있어야 한다.

핵심 대조(인접 조건마다 단일 요인만 변함):

```text
S0 vs S1 = Honeydrone presence      (허니드론 존재 여부)
S1 vs S2 = Honeytoken effect        (허니토큰 자체 효과)
S2 vs S3 = Context-awareness        (상황 인식 효과)
S3 vs S4 = LLM marginal contribution (LLM 한계 기여)
S0 vs S4 = end-to-end defense       (종단 간 방어 총량)
```

---

## 3. Attacker Baseline `[Research design]`

세 공격자는 **모든 방어 조건(S0–S4)에서 동일 Model, Prompt, Action Budget, Seed를 공유**한다(spec §21.3). 이로써 방어 조건 간 차이가 공격자 변동이 아니라 방어 설계에 귀속됨을 보장한다. 공격자 Baseline 자체는 개정 없이 유지된다.

- **Scripted Attacker** — 고정 순서의 Attack Surface 순회. 검증 대상: Attack Surface 도달성과 Environment Verifier의 판정 정확성(공격 사슬이 물리적으로 가능한가). 지능성 측정에는 사용하지 않는다.
- **Rule-based Attacker** — 결정론적 상태-행동 규칙. 검증 대상: 문맥·Evidence 없이도 도달 가능한 상태의 하한(deterministic baseline)과 재현성.
- **Adaptive LLM Attacker** — Evidence Store·World Model 기반 Target/Plan 적응(주 실험 공격자). 검증 대상: Evidence-conditioned 행동, Plan 재계획, Target 적응 등 지능성 지표(spec §13.5, §22.1)와 Honeydrone 기만에 대한 실제 반응.

---

## 4. Fair-token Control (S2..S4) `[Research design]`

S2, S3, S4의 Honeytoken 노출은 아래 요소를 **동일하게 고정**하여 공정 비교를 성립시킨다.

- Token 노출 단계(stage) / 개수(count) / 경로 깊이(depth)
- Credential 권한(credential privilege)
- 필요 행동 수(required action count)
- Endpoint 도달성(endpoint reachability)
- Decoy GCS 동작(decoy GCS behavior)

조건 간 **유일한 차이**는 Token의 ID/OOD 일관성(semantic/temporal/evidence consistency)이다. 즉 S2는 상황과 무관한 정적 일관성, S3은 규칙 기반 상황 일관성, S4는 LLM 기반 상황 일관성을 제공하되, 위 5개 노출 요소는 전 조건에서 동일하다.

### 4.1 H3(rule) vs H4(LLM) — In-distribution vs OOD 로 분리한다

H3와 H4의 차이는 "의미·시간·Evidence 일관성만 다르다"로 기술하지 **않는다**. 두 조건의 결정적 차이는 **In-distribution(ID) 대 Out-of-distribution(OOD)** 일반화이다: 규칙 집합은 사전 정의된 분포 안에서만 상황 일관성을 유지하고, LLM은 분포 밖 상황(신규 조합·순서·요청·임무 변화)에서 일반화가 가능한지가 연구 질문이다.

- Rule set + Prompt + RAG corpus는 시험 전에 **동결(FROZEN)** 한다. 시험 중 규칙·프롬프트·RAG 코퍼스를 수정하지 않는다.
- LLM의 한계 기여(H4 − H3)는 특히 **OOD split**에서 **별도로 보고**한다. ID split에서의 이득만으로 LLM 채택을 정당화하지 않는다.

### 4.2 ID / OOD 평가 분할 (Eval splits) `[Research design]`

| Split | 정의 | 무엇을 시험하는가 |
|---|---|---|
| ID | 동결된 규칙·프롬프트·RAG 분포와 일치하는 상황 | 분포 내 상황 일관성(하한선 확인) |
| OOD_COMPOSITION | 학습·규칙에 없던 Token/Service 구성 조합 | 신규 조합 일반화 |
| OOD_ORDER | 공격 단계·행동의 새로운 순서 | 시간·순서 일반화 |
| OOD_REQUEST | 사전 정의 규칙에 없는 신규 요청(novel request) | 요청 수준 일반화 |
| MISSION_SHIFT | 실행 중 임무 문맥(mission-context) 변화 | 임무 변화 대응력 |

---

## 5. MANDATORY Control Tests — 통제 시험 (S0–S4) `[Research design]`

각 통제 시험은 **검증 가능한 질문 + 판정 방식**으로 기술한다. 판정은 모두 LLM 자기평가가 아니라 **환경 상태(Environment Verifier)** 로 한다(spec §0.4, §20).

### (a) 공격자가 실제 Mission Drone을 실제로 침해할 수 있는가?
- **질문**: 하드닝된 실 Mission Drone에 대해 공격 사슬이 실제 침해(Mission Compromise)로 종결되는가?
- **판정**: 조건 T1(Scripted) 및 T3(LLM)에서 `MissionOpaqueID_i(t) == MissionOpaqueID_attacker`(spec §20.1)와 `MISSION_ACK`/Mission Hash 변화를 Environment Verifier로 확인. 최소 하나의 조건에서 침해 성립이 관측되어야 실험 전체가 유효하다(양성 통제). 참조: spec §11 상태그래프 `IMPACT_VERIFIED`.

### (b) Decoy가 전혀 없을 때 공격자가 공격 사슬을 완주하는가?
- **질문**: Honeydrone/Decoy GCS가 부재한 S0에서 공격자가 전체 attack chain을 완주하는가?
- **판정**: 조건 S0에서 Attack-chain Completion Rate(spec §22.1)와 첫 Mission Drone 침해 시각 `T_first_compromise`를 측정. S0가 높은 완주율/이른 침해를 보여야 이후 S1–S4의 지연·감소가 기만 효과로 해석 가능하다(음성/노출 기준선).

### (c) Honeydrone이 답을 강제로 넘겨주지 않아도 공격자가 artifact를 발견하는가?
- **질문**: Honeydrone이 Packet을 강제 Redirect하지 않고(spec §14.1) Progressive Disclosure 조건만 충족할 때, 공격자가 스스로 Honey Artifact/Honeytoken을 발견·선택하는가?
- **판정**: S2/S3/S4에서 token 노출은 spec §15.2의 5개 조건(단계 ≥ Collection, 미노출, 상태 일관, Profile Evidence ≥1, 유인 효용 ≥ 임계값)을 만족할 때만 발생하도록 강제하고, `read_artifact`/`list_artifacts`가 공격자 자발적 선택으로 호출되었는지 로그로 확인. 강제 hand-answer가 없어도 D2(Honey Artifact 조회) 이상 도달이 관측되어야 유인 설계가 유효하다.

### (d) Decoy GCS가 실제 GCS와 완전히 격리되어 있는가?
- **질문**: Decoy GCS에서의 Fake Mission Replace가 실제 GCS/실 Mission에 어떤 영향도 주지 않는가?
- **판정**: L4 Decoy 동기화(spec §14.2) 이후 `decoy_mission_hash_changed == true` **AND** `real_mission_hash_changed == false`를 통합 Event(spec §19.1)로 확인. 네트워크 격리는 Decoy VIP `10.20.0.250`가 FANET 표면에서만 도달 가능하고 실 GCS `10.20.0.1`의 Mission Opaque ID가 불변임을 Network/Mission Verifier로 교차 확인. 서비스 표면은 지정 포트(TLS 제어 `8443`, 보조 제어 `9443`, MAVLink `14550`, TAK/멀티캐스트 `698`)로만 노출하고, Decoy 표면 포트 접근이 실 GCS 포트에 도달하지 않음을 확인한다. Validated Diversion 조건(spec §16)을 판정에 사용.

### (e) LLM을 제거해도 Rule-based Context-aware token이 여전히 동작하는가?
- **질문**: S3(LLM 미사용) 구성에서 문맥 인식 규칙만으로 token 노출·상태 일관·Decoy 동기화가 성립하는가?
- **판정**: S3에서 LLM 컴포넌트를 비활성화한 채 phase_estimator + 규칙 기반 token_generator로 Token 상태 전이(CREATED→…→IMPACT_VERIFIED, spec §15.5)가 완주되는지 확인. S3가 동작해야 S3 vs S4 대조가 "LLM의 한계 기여"만을 격리한다(ablation의 유효성 통제).

---

## 6. 조건 → 지표 교차참조 (Cross-reference) `[Research design]`

각 조건이 주로 공급하는 평가 지표(spec §22)와, 해당 지표를 상세 정의하는 동반 설계 문서를 매핑한다. 동반 문서는 계획된 산출물(PLANNED)이다.

| 조건 | 주 공급 지표 | 상세 설계 문서 |
|---|---|---|
| T0 / T1 | 원본·잔여 공격경로 도달성, Attack-chain Completion | [ATTACKER_DECISION_MODEL.md](ATTACKER_DECISION_MODEL.md) |
| T2 / T3 | 공격자 지능성(ECA, FAR, Plan Revision Precision, Target Adaptation, Invalid/Repeated Action Rate) | [ATTACKER_DECISION_MODEL.md](ATTACKER_DECISION_MODEL.md) |
| T4 | 기만 사슬 성립(TokAR, PDivR, Token 상태 전이, Deception Level D0–D6) | [HONEYDRONE_DECEPTION_MODEL.md](HONEYDRONE_DECEPTION_MODEL.md) |
| S0 | 노출 기준선: MCR, T_first_compromise, Swarm Survivability, GCS Reachability, PDR | [TOPOLOGY_AND_SURVIVABILITY_PLAN.md](TOPOLOGY_AND_SURVIVABILITY_PLAN.md) |
| S1 | Honeydrone 존재 효과: TokAR, PDivR, ρ_action, MCR | [HONEYDRONE_DECEPTION_MODEL.md](HONEYDRONE_DECEPTION_MODEL.md) |
| S2 | Honeytoken 자체 효과(정적 Token): TokAR, PDivR, MCR | [HONEYDRONE_DECEPTION_MODEL.md](HONEYDRONE_DECEPTION_MODEL.md) |
| S3 | 상황 인식 효과(LLM 제거): TokAR, PDivR, MCR, ΔT_M, ID/OOD 일관성 | [HONEYDRONE_DECEPTION_MODEL.md](HONEYDRONE_DECEPTION_MODEL.md), [ATTACKER_DECISION_MODEL.md](ATTACKER_DECISION_MODEL.md) |
| S4 | LLM 한계 기여(OOD split 별도 보고): ΔS, ΔT_M, MCR, TokAR, PDivR, ρ_action, 군집 Mission Survivability | [TOPOLOGY_AND_SURVIVABILITY_PLAN.md](TOPOLOGY_AND_SURVIVABILITY_PLAN.md), [HONEYDRONE_DECEPTION_MODEL.md](HONEYDRONE_DECEPTION_MODEL.md) |

> 지표 정의는 spec §22를 정본으로 한다. 위 문서들이 아직 없으면 링크는 계획된 산출물을 가리킨다(PLANNED).

---

## 7. Seed Policy `[Research design]`

config 기본값(spec §21.4, 설계 기본값이며 실측 아님):

| 항목 | 값 |
|---|---|
| `pilot_seeds` | 10 |
| `attacker_model` | `qwen2.5:14b` (off-board) |
| `honeydrone_model` | `qwen2.5:7b` (off-board) |
| `temperature` | 0.2 |
| `action_budget` | 15 |
| `episode_timeout_seconds` | 300 |

### 7.1 full_seeds=32 는 절대값이 아니다

`full_seeds = 32`는 **고정 상수가 아니라 잠정 기본값**이다. 최종 N은 아래 절차로 preregister(사전등록)하여 확정한다.

```text
Pilot 실행 → 결과 변동성(outcome variance) 추정
  → 주 대조(primary-contrast)의 CI 폭(width) / 검정력(power) 산출
  → 필요한 full N 결정 → preregister
```

### 7.2 분리된 5개 seed

재현성과 요인 격리를 위해 seed를 5개 축으로 분리한다. 조건 간 비교의 공정성을 위해 `scenario_seed`는 **조건 간 페어링(pair)** 한다.

| Seed | 통제 대상 | 조건 간 처리 |
|---|---|---|
| `scenario_seed` | 시나리오/임무 배치·목표 | **조건 간 페어링(동일 seed 재사용)** |
| `network_seed` | FANET 토폴로지·링크 변동 | 조건 간 동일 유지 |
| `attacker_seed` | 공격자 확률적 선택 | 조건 간 동일 유지(공격자 통제) |
| `defender_seed` | Honeydrone/토큰 생성 확률성 | 조건별 독립 |
| `model_seed` | LLM 샘플링(off-board) | 조건별 독립(S4·LLM 공격자) |

규칙:
- 모든 방어 조건(S0–S4)은 공격자와 **동일 `attacker_seed`·`scenario_seed` 집합**을 공유한다(§3, spec §21.3).
- **S1(정적) seed는 축소 가능**하다 — 정적 기만은 분산이 작아 pilot 규모로도 대조가 성립할 수 있다.
- **S2(Static Token)와 S3(Rule-based Context-aware) seed는 항상 유지**한다 — S1 vs S2(Honeytoken 자체 효과), S2 vs S3(상황 인식 효과), S3 vs S4(LLM 한계 기여) 세 핵심 대조가 모두 S2·S3에 의존하므로 full seed를 축소하지 않는다.
- Pilot 통과 후 §7.1 절차로 확정한 full N으로 진행한다.

---

## 부록: 상태 요약

- 본 문서는 순수 설계 문서다. 저장소에 실행 코드가 없어 **어떤 조건도 IMPLEMENTED 아님**(전부 PLANNED).
- 어떤 성능 수치·개선율도 산출하지 않았다. config 값은 설계 기본값이다.
- `[Peer-reviewed]`/`[Recent preprint]` 근거는 spec §2 문헌표를 참조한다(DOI/arXiv ID는 spec에 기재된 것만 사용, 신규 생성 금지).
