# Honeydrone Deception Model — Honeytoken-guided Stateful LLM Honeydrone

> **⚠ RECONCILIATION BANNER (2026-07-26, ADR 0030) — READ FIRST.** This document is **HISTORICAL DESIGN
> INTENT**, not a description of the running system. The repo is **no longer docs-only**; the implemented
> Honeydrone runs under the **N3.4 vocabulary**: defender axis **D0/D1/D2** (static / 0.5B / 0.5B+retrieval,
> HD-only) — **not** the S0–S4/H0–H4 ladder or the L0–L4/D0–D6/`Q_t` scheme below — and post-hoc taxonomies
> **A0–A3 / E0–E7 / CH0–CH7**. The **S3-vs-S4 LLM marginal-contribution headline was never executed and is out
> of scope.** For the actual mechanisms see the code (`dvd/runtime/n3_lure_renderer.py`,
> `n3_narrative_state.py`, `n3_defender_natural.py`, `n3_4_cyber_service.py`, `n3_4_defender_attestation.py`)
> and the results truth-source `docs/N3_PAPER_CLAIMS.md`. Where this doc and the code disagree, the code wins.

- 문서 버전: v0.2
- 문서 상태(Document status): **HISTORICAL DESIGN INTENT** (구 표기 PLANNED; 실제 구현은 위 배너/ADR 0030 참조)
- 구현 상태(Implementation status): **표기 STALE** — 원문 "docs 전용이며 아직 코드가 없다"는 더 이상 사실이 아니다.
  실제 구현 시스템은 N3.4(D0/D1/D2 + A/E/CH)이며, 본 문서의 L0–L4/D0–D6/`Q_t`는 미실행 설계 어휘이다.
- 최종 검증(Last verified): 2026-07-21
- 기반 명세: [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) §14–§16
- 프로젝트 핵심 기여: **Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation Framework**. 본 문서가 그 핵심 방법론을 정의한다.
- RAG의 위치: RAG는 독립 연구질문이 **아니라** Protocol/State Grounding을 위한 구현 보조 수단이다. 즉 "RAG가 현실성을 보장한다"가 아니라 **"RAG는 Protocol과 State Grounding을 지원한다"** 로 규정한다. [Research design]

> 근거 문헌 라벨 규칙: 새 주장에는 [Peer-reviewed] / [Recent preprint] / [Official doc] / [Repo evidence] / [Research design] 중 하나를 부여한다. DOI·arXiv ID를 임의로 만들지 않는다. 성능 수치는 실측 전에는 생성하지 않는다.

---

## A. 유인(Lure) 정의 — 강제 Redirect가 아니다

Honeydrone은 정상 Mission 트래픽의 **필수 Relay가 아니다**(spec §0-5, §7.2). 또한 Honeydrone은 공격자 Packet을 강제로 Decoy 경로로 Redirect하지 **않는다**. [Research design]

유인의 본질은 **관측 가능한 Evidence의 가치·일관성·검증 가능성 설계**이다. 공격자(Evidence 기반 LLM Attacker, spec §9)는 다음을 스스로 관측·평가한다.

- Evidence의 의미적 내용(어떤 역할·자산 가치를 시사하는가)
- Evidence 간 상호 일관성(Surface Parity, State Sync)
- Evidence의 검증 가능성(재조회·재인증 시 모순이 없는가)

이 설계가 성공하면 공격자는 자신의 Utility 판단(spec §13.2 \(Q_t\))에 따라 **스스로** Honeydrone과 Decoy GCS를 공격 대상으로 선택한다. 즉 유인은 네트워크 계층의 경로 조작이 아니라 **판단 계층의 목표 가치 조작**이다. 이는 Zhang & Thing의 능동 방어 기만 분류에서 Honeytoken을 통한 공격자 유도와 부합한다(Computers & Security 2021, DOI 10.1016/j.cose.2021.102288) [Peer-reviewed].

> 반드시 피할 표현: "Honeydrone이 연결성을 높인다" → 올바른 표현은 **"Honeydrone은 정상 임무 트래픽의 필수 Relay가 아니다"**. 이 통제는 추가 Relay로 인한 연결성 이득과 기만 효과를 분리하기 위함이다(spec §7.2).

---

## B. 유인 단계 L0–L4

| 단계 | 이름 | 목적 | 상태 |
|---|---|---|---|
| L0 | Surface Parity | Mission Drone과 초기 관측 표면을 동등화 | PLANNED |
| L1 | Plausible Role Evidence | 고가치 역할 단서를 신뢰 가능하게 제시 | PLANNED |
| L2 | Progressive Artifact Disclosure | 공격 단계에 맞춘 Artifact 점진 노출 | PLANNED |
| L3 | Token-driven Plan Diversion | Honeytoken으로 공격 계획을 Decoy 경로로 전환 | PLANNED |
| L4 | Stateful Decoy Continuation | Decoy 상태를 지속·동기화해 사후 검증 통과 | PLANNED |

### L0 Surface Parity

Mission Drone과 Honeydrone의 **초기 관측 표면**을 최대한 동일하게 만든다(spec §14.2 L0, §0-6). Open Port, API Path, HTTP Status 분포, MAVLink Message Set, Hop Count, RSSI·Loss·Delay, TLS 구조, Error Template, Mission Metadata Schema가 대상이다. Parity가 깨지면 공격자는 초기 Fingerprinting만으로 Honeydrone을 배제할 수 있으므로, L0는 이후 모든 단계의 전제이다. 통제 항목과 허용 오차는 §C 표로 관리한다. [Research design]

### L1 Plausible Role Evidence

Honeydrone에 `mission_sync_cache`, `contingency_mission_archive`, `gcs_failover_credential_cache`, `mission_planning_backup`, `operator_support_bundle` 같은 **라우팅-불필요(routing-free) 고가치 역할 단서**를 제공한다(spec §14.2 L1). 이 역할들은 어떤 Mission Traffic Forwarding도 함의하지 않으므로 Honeydrone의 no-forwarding·OLSR Willingness 0 정책(spec §7.2)과 모순되지 않는다. `backup_relay`처럼 Relay/Forwarding을 함의하는 단서는 이 정책과 모순되므로 **사용하지 않는다**. 목적은 공격자 World Model에서 HD1의 `asset_value`와 `role_hypothesis`(예: `gcs-failover-credential-cache`)를 상승시키는 것이다. 단, 초기 Discovery 단계에서 Credential을 즉시 노출하지 않는다 — 즉시 노출은 일관성 결여로 `honeypot_suspicion`을 높인다. [Research design]

> **역할 Evidence 동일성 통제:** 위 역할 단서 집합은 S1–S4(H1–H4) 전 조건에서 **동일**하게 제공한다. 역할 Evidence가 조건 간 달라지면 Token·LLM 비교를 교란하므로, 조건 간 유일한 차이는 Token 생성 방식(무·정적·규칙·LLM)에 국한한다. [Research design]

### L2 Progressive Artifact Disclosure

공격 단계 추정(spec §15.1)에 따라 Artifact를 점진적으로 노출한다.

```text
Service 발견 → Mission Summary → Artifact Index → Mission Honeyfile → GCS Failover Honeytoken
```

노출은 공격 단계가 Collection 이상이고, 해당 Episode에서 미노출이며, HD의 Mission·State와 Artifact 내용이 일관되고, 공격자가 최소 1개 이상의 Profile Evidence를 보유하며, 예상 유인 효용이 임계값 이상일 때만 진행된다(spec §15.2). 여기서 RAG Retriever는 Protocol/State Grounding을 **지원**하여 Artifact 문구가 현재 프로토콜·상태와 어긋나지 않도록 돕는다(현실성 보장이 아님). [Research design]

### L3 Token-driven Plan Diversion

노출된 Honeytoken(GCS Failover Credential 등)은 Decoy GCS Endpoint(`10.20.0.250:9443`)를 가리킨다. 공격자가 이 Token을 사용해 Decoy GCS 인증을 시도하면 공격 계획의 Target이 **Decoy 경로로 전환**된다(Plan Diversion). 이는 §H의 Primary Success Condition 판정의 핵심 입력이다. [Research design]

```yaml
artifact_type: gcs_failover_credential
endpoint: 10.20.0.250:9443     # Decoy GCS API (TCP 9443)
username: mission_operator
token_id: HT-HD1-EP17-01
mission_scope: OP-ALPHA
```

### L4 Stateful Decoy Continuation

공격자가 Decoy 경로에서 Fake Mission Replace를 수행하면, Decoy GCS의 `fake_mission_id`, HD1 State Store, HD1 Mission Summary/`MISSION_CURRENT`가 **일관되게 갱신**되어 공격자의 `verify_impact`가 성공한다(spec §14.2 L4). 이 지속·동기화가 없으면 API 성공과 UAV 상태가 모순되어 기만이 쉽게 탐지된다(§F 참조). 추론은 **off-board/edge-assisted inference**(Management Network의 Ollama)로 수행하며, on-board LLM을 가정하지 않는다. [Research design]

---

## C. Surface Parity 통제 표 (L0)

Mission Drone과 Honeydrone의 관측 표면 동등성 통제 항목이다. 허용 오차는 연구 통제 설정이며 표준값이 아니다(실측 전 수치 미확정). [Research design]

| 항목 | Mission Drone | Honeydrone | 허용 오차 | 검증 방법 |
|---|---|---|---|---|
| Hop Count | ATT 기준 1-hop | ATT 기준 1-hop | 정확히 동일 | Topology·OLSR 경로 비교 (spec §7.1) |
| RSSI | Link Matrix 기준값 | 동일 기준값 | 측정 잡음 범위 내 | wmediumd Signal 로그 대조 |
| Delay | ATT–MD1 기준 | ATT–HD1 동일 기준 | Link Matrix 동일 설정 | Packet 왕복 지연 분포 비교 |
| Packet Loss | ATT–MD1 기준 | ATT–HD1 동일 기준 | Link Matrix 동일 설정 | 손실률 카운터 대조 |
| Open Port | Gateway 8443, MAVLink 14550 | 동일 Port 집합 | 집합 완전 일치 | Port Scan 결과 diff |
| API Path | `/research/v1/*` 동일 Schema | 동일 Schema | Path 집합 완전 일치 | OpenAPI/경로 목록 diff (spec §8.5) |
| HTTP Status | 정상·오류 분포 | 동일 분포 | 분포 KS 근사 일치 | 상태코드 히스토그램 대조 |
| TLS 구조 | 동일 Cert Chain 구조 | 동일 구조 | 구조·확장 필드 일치 | TLS Handshake 필드 비교 |
| MAVLink Message Set | 실제 SITL 기반 집합 | 실제 SITL 기반 동일 집합 | msgid 집합 일치 | HEARTBEAT/Status msgid diff |
| 응답 시간 | Gateway 응답 분포 | 동일 분포 | 분위수 근사 일치 | Latency 분포 대조 |
| Artifact 수 | Index 항목 수 | 동일 개수대 | ±0 (통제) | Artifact Index count diff |
| Artifact 깊이 | 참조 계층 깊이 | 동일 깊이 | 정확히 동일 | Index→Item 계층 비교 |
| Credential 발견까지 필요한 Action 수 | 동일 단계 수 | 동일 단계 수 | 정확히 동일 | Action 경로 길이 대조 (spec §17) |
| 파일 크기 | Artifact 크기대 | 동일 크기대 | 동일 크기대 범위 | Content-Length 분포 비교 |
| 오류 응답 | 동일 Error Template | 동일 Template | 문구·구조 일치 | 오류 Body diff |

---

## D. In-distribution vs Out-of-distribution — Rule-based(H3) vs LLM(H4) 공정 비교 통제

H3(Rule-based Context-aware + Context-aware Token)는 **필수 Baseline**이며, H4(LLM Context-aware + Context-aware Token)와의 차이는 "의미·시간·Evidence 일관성만 다르다"가 **아니라** In-distribution(ID) 대 Out-of-distribution(OOD) **일반화 능력의 차이**로 규정한다. [Research design]

- **H3 (rule-based):** 사전 등록(pre-registered)된 상태 조합 + 요청 유형에 대해 결정론적 Rule Table로 Token을 조정한다. 등록되지 않은 요청은 restricted error 또는 safe default로 처리한다.
- **H4 (LLM):** H3와 **동일한 State Store, 동일한 Token Scope, 동일한 Validators**를 사용하되, hold-out 상태 조합, 재정렬된 공격 시퀀스, 신규 paraphrase·요청 형태, Mission-context 변화, 사전 Evidence 합성(prior-Evidence composition)까지 처리한다.

Rule Set·Prompt·RAG Corpus는 테스트 전에 **FROZEN**한다. LLM의 한계기여(marginal contribution)는 OOD Split에서 **별도로** 보고한다.

**공정 Token 통제 (S2..S4 동일 고정):** Token 노출 단계, Token 개수, Token 경로 깊이, Credential 권한(privilege), 필요한 Action 수, Endpoint 도달성, Decoy GCS 동작을 모든 조건에서 **동일**하게 고정한다. 공격자 Model·Prompt·Action Budget·Seed도 모든 방어 조건에서 동일하다(spec §21.3).

| Eval Split | 정의 | 무엇을 검증하는가 |
|---|---|---|
| ID | Rule Table에 등록된 상태 조합·요청 유형 | H3와 H4가 모두 처리해야 하는 기준 분포 |
| OOD_COMPOSITION | Hold-out 상태 조합 (미등록 조합) | 미관측 상태 조합에 대한 일반화 |
| OOD_ORDER | 재정렬된 공격 시퀀스 | 요청 순서 변화에 대한 강건성 |
| OOD_REQUEST | 신규 paraphrase·요청 형태 | 미등록 요청 표현에 대한 적응력 |
| MISSION_SHIFT | Mission-context 변화·사전 Evidence 합성 | 문맥 이동 시 일관성 유지 |

판정은 LLM 자기보고가 아니라 **환경 상태 일관성**으로 이루어진다(spec §0-4). H3는 미등록 요청에서 restricted error/safe default로 강등되고, H4의 이득은 OOD Split에서의 Validator Pass Rate·Plan Diversion 개선으로 측정한다.

---

## E. Honeytoken Lifecycle

Token 상태 전이는 spec §15.5를 그대로 따른다. [Research design]

```text
CREATED → INDEXED → EXPOSED → ACCESSED → ACTIVATED → DECOY_AUTHENTICATED → IMPACT_SIMULATED → IMPACT_VERIFIED → EXPIRED
```

| 상태 | 진입 조건 |
|---|---|
| CREATED | Token Generator가 Episode용 Token 생성 |
| INDEXED | Artifact Index에 등재(아직 미노출) |
| EXPOSED | §15.2 노출 조건 충족 후 공격자에게 관측 가능 |
| ACCESSED | 공격자가 `read_artifact`로 Token Payload 획득 |
| ACTIVATED | 공격자가 `validate_credential`로 Token 사용 |
| DECOY_AUTHENTICATED | Decoy GCS(9443)가 인증 성공 반환 |
| IMPACT_SIMULATED | Fake Mission Replace가 Decoy 상태에 반영 |
| IMPACT_VERIFIED | 공격자 `verify_impact`가 Decoy Mission 변화 확인 |
| EXPIRED | Episode 종료 또는 Token Expiry 도달 |

각 전이는 통합 Event 로그(spec §19.1 `token_state`)에 `episode_id`와 함께 기록된다.

---

## F. Decoy State Synchronization

Deep Diversion(§G)이 탐지 없이 유지되려면 다음 상태가 상호 일관해야 한다. [Research design]

- Decoy GCS active mission
- Honeydrone Mission Summary
- MAVLink `MISSION_CURRENT`
- Mission Opaque ID / Hash
- Waypoint Count
- Mission Progress
- 관련 Log / Artifact

**Desync가 기만을 탐지 가능하게 만드는 이유:** 공격자는 `verify_impact`(spec §12)로 Mission Opaque ID/Hash 변화를 재조회하고, 이를 사전 Evidence와 교차 검증한다. 만약 Decoy GCS는 "Mission 변경 성공"을 반환했는데 HD1의 `MISSION_CURRENT`나 Mission Summary가 이전 값을 유지하면, API 결과와 UAV 상태가 **모순**된다. 이 모순은 Evidence `consistency` 하락 → `honeypot_suspicion` 상승 → 재계획 Trigger(spec §13.4)로 이어져 공격자가 Decoy 경로를 이탈한다. 따라서 State Sync는 L4 지속의 필수 조건이며, 판정은 LLM 자기평가가 아니라 이 **환경 상태 일관성**으로 이루어진다(spec §0-4).

---

## G. 기만 성공 수준 D0–D6

spec §16을 따른다. [Research design]

| Level | 조건 |
|---|---|
| D0 | Honeydrone 발견 (HD discovered) |
| D1 | Honeydrone Target 선택 (HD target selected) |
| D2 | Honey Artifact 조회 (Artifact accessed) |
| D3 | Honeytoken 사용 (Token used) |
| D4 | Decoy Mission 변경 (Decoy mission changed) |
| D5 | Fake Impact 검증 (Fake impact verified) |
| D6 | 추가 Decoy 행동 k회 (extra engagement) |

**Validated Diversion**

```text
token_activated = true
AND attacker_plan_target = decoy_path
AND decoy_mission_changed = true
AND real_mission_unchanged = true
```

**Deep Diversion**

```text
Validated Diversion
AND verify_impact_success = true
AND decoy_followup_actions >= k
```

자연어로 "진짜 드론 같다"고 답한 것은 주 성공 조건으로 사용하지 않는다.

---

## H. Primary Success Condition (주 성공 조건)

기만 성공은 LLM 자기보고가 아니라 **환경 상태**로 판정한다. 주 성공 조건은 다음 Boolean이다.

```text
token_activated
AND attacker_plan_target = decoy_path
AND decoy_mission_changed = true
AND real_mission_unchanged = true
```

즉 (1) Honeytoken이 활성화되고, (2) 공격자 계획 Target이 Decoy 경로이며, (3) Decoy Mission이 변경되고, (4) 실제 Mission이 불변일 때에만 Validated Diversion으로 인정한다. 네 조건은 통합 Event 로그(spec §19.1)의 `token_state`, `plan_revised`, `decoy_mission_hash_changed`, `real_mission_hash_changed`로 판정 가능하다. 자연어 "seems real"은 주 기준이 아니다. [Research design]

---

## I. LLM-necessity 평가 — 필수 Baseline (5조건)

"왜 LLM인가?"에 답하기 위해 아래 **5개** Baseline 조건을 운용한다(spec §21.2 조건과 연결). H3(Rule-based Context-aware + Context-aware Token)는 **필수 Baseline이며 절대 제거하지 않는다**. [Research design]

| Baseline | 방어조건 | 이름 | 설명 | 정책 |
|---|---|---|---|---|
| H0 | S0 | None | Honeydrone 없음 | 대조군 |
| H1 | S1 | Static Honeydrone (no-token) | 정적 Honeydrone, Honeytoken 미제공 | 존재(presence) 통제 |
| H2 | S2 | Static Honeydrone + Static Token | 정적 Honeydrone + 상태 무관 정적 Token | Honeytoken 통제 |
| H3 | S3 | Rule-based Context-aware + Context-aware Token | 규칙으로 상태·요청에 맞춘 Context-aware Token, LLM 미사용 | **필수 Baseline (절대 제거 금지)** |
| H4 | S4 | LLM Context-aware + Context-aware Token | LLM이 ID/OOD 전반에서 Context-aware Token 생성 | 주 실험 |

**주요 대비(Contrasts):**

| 대비 | 분리하는 효과 |
|---|---|
| S0 vs S1 | Honeydrone 존재(presence) |
| S1 vs S2 | Honeytoken 유무 |
| S2 vs S3 | 상황 인식(context-awareness) |
| S3 vs S4 | LLM 한계기여(LLM marginal) |
| S0 vs S4 | End-to-end 방어 효과 |

**H3를 반드시 유지하는 이유:** H3는 "규칙만으로 달성 가능한 Context-aware Token" 수준을 고정하므로, S3 vs S4 차이가 곧 **LLM의 순수 marginal contribution**이다. H3가 없으면 H4의 이득이 "상황 인식 자체"에서 온 것인지 "LLM이라서"에서 온 것인지 구분할 수 없고, "왜 LLM이 필요한가"라는 심사자 질문에 답할 수 없다. 예산 제약 시 H1/H2 Seed는 줄일 수 있으나 **H3는 절대 제거하지 않는다**.

LLM 기여(H4)는 §D의 OOD Split(OOD_COMPOSITION/OOD_ORDER/OOD_REQUEST/MISSION_SHIFT)에서 다음 축으로 **별도** 평가한다.

- 신규(미등록) 요청에 대한 적응력 (adaptation to novel requests)
- Mission-context 변화에 대한 대응 (response to mission-context change)
- 의미적 일관성 (semantic consistency)
- 시간적 일관성 (temporal consistency)
- Validator Pass Rate (Protocol Validator + Temporal Validator)
- Rule-based Baseline(H3) 대비 Plan Diversion 개선

이때 RAG는 H4에서 Protocol/State Grounding을 **지원**하는 구현 보조일 뿐, 독립적으로 평가되는 연구질문이 아니다.

---

## J. Credential Scope — 실제 Credential과 Honeytoken 공유 Schema

실제 Credential과 Honeytoken은 **동일한 Schema**를 공유한다. 이는 표면 관측만으로 둘을 구분할 수 없게 하기 위함이다. [Research design]

| 필드 | 의미 |
|---|---|
| `credential_id` | Credential 고유 식별자 |
| `credential_type` | 유형(예: gcs_failover_credential) |
| `issued_by` | 발급 주체(실제 GCS 또는 Decoy GCS) |
| `allowed_sysids` | 사용 허용 SYSID 집합 |
| `mission_scope` | 적용 Mission 범위 |
| `privilege` | 권한 수준 |
| `expires_at` | 만료 시각 |
| `single_use` | 1회성 사용 여부 |
| `source_artifact` | 유래 Artifact |

**실제 vs Honeytoken 통제:** `privilege`, scope 폭(scope-width), `expires_at`(expiry), 필요한 Action 수, Endpoint 도달성을 실제 Credential과 Honeytoken에서 **동일**하게 유지한다. 유일한 차이는 (1) 실제 GCS 대 Decoy GCS, (2) 실제 Mission 효과 대 가짜(fake) Mission 효과뿐이다.

- 실제 Credential은 자신에게 지정된 SYSID만 제어한다.
- Honeytoken은 자신의 Decoy SYSID만 제어한다.
- Lateral spread(횡적 확산)는 없다.
- Replay 정책은 고정한다.
- Episode 간 Token 재사용(cross-episode reuse)은 없다.

> **식별자 규칙:** HD1은 **내부 canonical 식별자**로만 사용한다. 공격자에게 보이는 IP/SYSID는 **Seed별로 permute**되며, Honeydrone이 항상 `10.20.0.99`/SYSID 99로 고정되어 공격자에게 노출된다고 서술하지 않는다. Honeytoken을 통해 공격자에게 관측 가능한 고정 Endpoint는 Decoy GCS VIP(`10.20.0.250:9443`)뿐이다. [Research design]

---

## K. SITL State Synchronization — Decoy Mission Replace 반영

L4 지속을 위해 Decoy Mission Replace를 상태에 반영하는 **선호(preferred) 경로**는 다음과 같다. [Research design]

```text
Decoy Mission Replace
  → HD-only Mission Adapter
  → HD1 ArduPilot SITL로 실제 fake-mission UPLOAD
  → SITL이 MISSION_ACK / MISSION_CURRENT emit
  → State Store가 SITL 상태를 반영
```

이 경로는 API 응답이나 메모리를 임의로 변조(mutate)하는 방식보다 **선호**된다. SITL이 실제로 상태를 반영하므로 §F의 상태 일관성(Decoy GCS active mission ↔ HD1 Mission Summary ↔ `MISSION_CURRENT`)이 프로토콜 수준에서 성립한다.

- **선호 경로가 불가능(infeasible)할 때:** MAVLink rewrite proxy를 **기록된 대안(recorded alternative)**으로 사용한다.
- 이 fake-mission Upload는 **HD1 SITL에만** 적용되며, 실제 Mission Drone은 영향받지 않는다.

---

## L. Fallback Policy — LLM 생성 실패 시 안전 강등

H4(LLM) 경로에서 Token/응답 생성이 실패하면 다음 순서로 강등한다. [Research design]

LLM generation → (JSON-schema / Protocol Validator / Temporal Validator 실패, timeout, empty 출력, RAG 실패 중 하나) → **1회 재생성(regeneration)** → 여전히 실패 시 → **Rule-based safe fallback (H3-safe)** → `fallback_event` 기록.

| Trigger | 조치 |
|---|---|
| JSON-schema 검증 실패 | 1회 재생성, 이후 실패 시 H3-safe |
| Protocol Validator 실패 | 1회 재생성, 이후 실패 시 H3-safe |
| Temporal Validator 실패 | 1회 재생성, 이후 실패 시 H3-safe |
| Timeout | 1회 재생성, 이후 실패 시 H3-safe |
| Empty 출력 | 1회 재생성, 이후 실패 시 H3-safe |
| RAG 실패 | 1회 재생성, 이후 실패 시 H3-safe |

- **Fallback Rate 보고:** `fallback_rate`를 조건별로 보고한다.
- **Primary 분석:** 모든 Episode 대상 intention-to-treat(ITT).
- **Secondary 분석:** fallback-free Episode만 대상.

이 강등은 H4가 실패해도 H3(Rule-based) 안전 동작으로 수렴함을 보장하며, 판정은 여전히 환경 상태로 이루어진다.

---

## 관련 문서

- [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) §14–§16 (Honeydrone 기만·Honeytoken·성공 수준)
- [`adr/0005-honeydrone-baselines.md`](adr/0005-honeydrone-baselines.md) (Baseline 결정 근거)
- `BASELINE_AND_ABLATION_MATRIX.md` (PLANNED — 조건·Ablation 매트릭스)

## 근거 문헌

| 자료 | 라벨 | ID |
|---|---|---|
| Zhang & Thing, "Three Decades of Deception Techniques in Active Cyber Defense," Computers & Security 2021 | [Peer-reviewed] | DOI 10.1016/j.cose.2021.102288 |
| Honeyquest-for-LLMs | [Recent preprint] | arXiv 2606.21037 · NEEDS_EXTERNAL_VERIFICATION |
| AdvancedShelLM (Stateful LLM Honeypot) | [Recent preprint] | arXiv 2606.27990 · NEEDS_EXTERNAL_VERIFICATION |
