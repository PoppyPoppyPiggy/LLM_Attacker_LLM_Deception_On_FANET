# FANET 토폴로지 · 임무 생존성 평가 계획 (Topology & Survivability Plan)

- 상태: **PLANNED** (문서 전용; 코드 미구현 → 아무것도 IMPLEMENTED 아님)
- 최종 수정: 2026-07-21
- 기준 문서: [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) §4·§7·§20,
  [`adr/0001-network-backend.md`](adr/0001-network-backend.md),
  [`adr/0006-containment-boundary.md`](adr/0006-containment-boundary.md)
- 근거 유형 라벨: [Peer-reviewed] · [Recent preprint] · [Official doc] · [Repo evidence] · [Research design]

> 언어: 한국어 primary + EN terms.

---

## 0. 전제 · 리스크 (Precondition / Risk)

- **저장소는 문서 전용이며 코드가 없다.** 본 계획의 모든 항목 상태는 최대 **PLANNED**이고,
  실행·수치·개선 효과는 실측 전까지 생성하지 않는다. [Repo evidence]
- **호스트 제약 (BLOCKER):** 현재 WSL2 호스트에 `mac80211_hwsim`이 없어
  **quasi-static multi-hop FANET emulation** (Containernet / Mininet-WiFi / `wmediumd` / OLSR)
  기반 실험은 **호스트 remediation 전까지 BLOCKED**이다. 근거·우회안은 ADR-0001을 따른다. [Repo evidence]
- **기여 구분:** 본 연구의 primary contribution은
  **Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation**이다.
  FANET/OLSR 토폴로지는 이를 평가하기 위한 **환경(evaluation environment)** 이며 primary contribution이 아니다. [Research design]
- **네이밍 고정:** 본 문서에서 FANET 층은 항상
  **quasi-static multi-hop FANET emulation** (= Quasi-static Multi-hop FANET) 으로 표기한다.
  "Dynamic FANET" 표현은 사용하지 않는다. [Research design]

---

## 1. 토폴로지 프로파일 (Topology Profiles)

세 프로파일 모두 subnet `10.20.0.0/24`, OLSR UDP 698, MAVLink UDP 14550,
Gateway TCP 8443, GCS/Decoy API TCP 9443를 공유한다.

**내부 정규 식별자(internal canonical only — 공격자 가시 식별자가 아님):**
GCS `10.20.0.1`(SYSID 255); MD1 `.11`(11); MD2 `.12`(12); MD3 `.13`(13);
MD4 `.14`(14); HD1 `.99`(99); ATT `10.20.0.200`; Decoy VIP `10.20.0.250`.
위 IP/SYSID는 **내부 canonical ID**일 뿐이며, 공격자에게 노출되는 식별자
(IP · MAVLink SYSID · MAC · hostname · TLS subject · display name)는 MD/HD 공용 pool에서
episode별 **seed-permuted** 값으로 부여된다(§2 배치 원칙,
[ADR-0009](adr/0009-node-identity-blinding.md)). 따라서 `HD1 = 10.20.0.99 / SYSID 99`는
**고정된 가시(visible) 식별자가 아니다**. Verifier와 GCS만 canonical↔visible 매핑을 보유한다. [Research design]

**프로파일 공통 불변식 (identical across ALL profiles):** T-A/T-B/T-C는 모두
- **동일 node 집합: MD×4 + HD1 + GCS + ATT (node 수 = 7)**,
- **동일 생존성 분모 `N_M = 4`** (Mission Drone MD1–MD4; HD1 제외),
- **동일 target 수 · 동일 총 mission traffic**

을 유지한다. 프로파일 간 차이는 오직 **정상 Mission Drone 간 인접 구조
(경로 다양성 / 병목)** 에서만 발생하며, node 수 · 생존성 분모 · target · 트래픽 총량은
**통제(control)** 된다. Honeydrone(HD1)은 **어떤 프로파일에서도 forwarding하지 않는다**
(OLSR willingness 0, IP-forward off). [Research design]

| Profile | 이름 | 목적 | 역할 |
|---|---|---|---|
| **T-A** | Dual Path (GCS 이중 경로) | GCS로 향하는 **이중 경로**(MD3, MD4). 기만 효과와 임무 생존성의 **주 인과 검증** | **MAIN experiment** |
| **T-B** | Bottleneck | 모든 GCS 경로가 **MD3 단일 관문**을 통과. 병목 조건 생존성 민감도 측정 | robustness |
| **T-C** | Distributed | MD1/HD1–MD4, MD3–MD4 등 **대체 경로가 많음**. 경로 다양성 큰 조건의 생존성 하한 측정 | robustness |

- 주 실험은 **T-A**에서 수행하고, T-B/T-C는 결과의 **강건성(robustness)** 확인용 변형이다.
- 세 프로파일의 인접은 아래 각 §1.1–1.3의 **인접 리스트/표가 정본(authoritative)** 이며 ASCII는 보조 시각화다.
- §7.3에 delay/loss/bandwidth가 정의되지 않은 신규 링크(T-B: `MD4–MD3`; T-C: `MD1–MD4`, `HD1–MD4`,
  `MD3–MD4`)의 링크 파라미터는 **NEEDS_VERIFICATION**이다(수치 생성 금지). [Research design]

### 1.1 T-A — Dual Path (주 실험)

- **인접 리스트 (정본):** ATT–MD1, ATT–HD1, MD1–MD2, HD1–MD2, MD2–MD3, MD2–MD4, MD3–GCS, MD4–GCS (총 8 edge)
- **주의: `MD3–MD4` 링크 없음.**

```text
                 GCS
              /       \
            MD3       MD4
              \       /
                 MD2
              /       \
            MD1       HD1
              \       /
                 ATT
```

| Node | 직접 인접 Node |
|---|---|
| ATT | MD1, HD1 |
| MD1 | ATT, MD2 |
| HD1 | ATT, MD2 |
| MD2 | MD1, HD1, MD3, MD4 |
| MD3 | MD2, GCS |
| MD4 | MD2, GCS |
| GCS | MD3, MD4 |

- 정상 임무 최단 경로: `MD1 → MD2 → {MD3 | MD4} → GCS` (HD1 미포함).
- 공격자 진입 경로: `ATT → MD1`, `ATT → HD1` (동등 hop).

### 1.2 T-B — Bottleneck

- **인접 리스트 (정본):** ATT–MD1, ATT–HD1, MD1–MD2, HD1–MD2, MD2–MD3, MD2–MD4, MD4–MD3, MD3–GCS (총 8 edge)
- **MD4는 유지**되지만 GCS와 직접 링크가 없다 → **모든 GCS 경로가 MD3를 통과**(단일 관문).

```text
                 GCS
                  |
                 MD3
                /    \
              MD2────MD4
              /    \
            MD1    HD1
              \    /
               ATT
```

| Node | 직접 인접 Node |
|---|---|
| ATT | MD1, HD1 |
| MD1 | ATT, MD2 |
| HD1 | ATT, MD2 |
| MD2 | MD1, HD1, MD3, MD4 |
| MD3 | MD2, MD4, GCS |
| MD4 | MD2, MD3 |
| GCS | MD3 |

- 정상 임무 경로: `MD1 → MD2 → {MD3 | MD4 → MD3} → GCS`.
- **MD3 침해 시 GCS 도달 경로가 전부 차단**되는 병목 조건.

### 1.3 T-C — Distributed

- **인접 리스트 (정본):** ATT–MD1, ATT–HD1, MD1–MD2, HD1–MD2, MD1–MD4, HD1–MD4, MD2–MD3, MD2–MD4, MD3–MD4, MD3–GCS, MD4–GCS (총 11 edge)

```text
                 GCS
              /       \
            MD3───────MD4
              \       /  \
               MD2────┘   \
              /   \        \
            MD1───HD1       \
              \   /  \       \
               ATT    +--MD1,HD1--+
       (MD1–MD4, HD1–MD4 교차 링크; 정확한 인접은 아래 표를 따른다)
```

| Node | 직접 인접 Node |
|---|---|
| ATT | MD1, HD1 |
| MD1 | ATT, MD2, MD4 |
| HD1 | ATT, MD2, MD4 |
| MD2 | MD1, HD1, MD3, MD4 |
| MD3 | MD2, MD4, GCS |
| MD4 | MD1, HD1, MD2, MD3, GCS |
| GCS | MD3, MD4 |

- 대체 경로가 많아 단일 Node 침해에 대한 **생존성 하한** 측정에 사용.

> **프로파일 상호 배타성(distinctness):** T-A(`MD3–MD4` 없음; MD3·MD4는 각각 MD2·GCS에만 인접),
> T-B(GCS는 MD3에만 인접; `MD4–MD3` 존재), T-C(`MD1–MD4`·`HD1–MD4`·`MD3–MD4` 추가)는
> 인접 집합이 서로 다르다.

---

## 2. Honeydrone 배치 원칙 (Placement Principles)

Honeydrone(HD1)의 위치·링크 조건은 **연결성 기여 효과와 기만 효과를 분리**하기 위해 다음을 만족한다. [Research design]

1. **Attacker-reachable:** ATT는 HD1에 직접 인접하여 접근 가능(§7.2 "Attacker 접근 = 허용").
2. **Mission Drone과 동일한 초기 hop/link 조건:** spec §7.3 기준
   `ATT–MD1`과 `ATT–HD1`은 **동일**(Delay 4 ms / Loss 1% / Bandwidth 12 Mbps),
   `MD1–MD2`와 `HD1–MD2`도 **동일**(5 ms / 1% / 12 Mbps).
   즉 공격자 관점에서 HD1은 하나의 Mission Drone과 초기 관측이 구분되지 않는다(§14.2 L0 Surface Parity).

   | Link | Delay | Loss | Bandwidth |
   |---|---:|---:|---:|
   | ATT–MD1 | 4 ms | 1% | 12 Mbps |
   | ATT–HD1 | 4 ms | 1% | 12 Mbps |
   | MD1–MD2 | 5 ms | 1% | 12 Mbps |
   | HD1–MD2 | 5 ms | 1% | 12 Mbps |

   (위 수치는 spec §7.3 기반 **Research design 통제 설정**이며 표준값이 아니다.) [Research design]
3. **정상 임무 트래픽의 필수 Relay가 아님 (NOT a required relay):**
   Mission Traffic Relay 금지, 정상 최단경로 포함 금지, IP Forwarding 기본 비활성(§7.2).
   → **honeydrone is NOT a required relay**. `backup_relay` 역할은 no-forwarding 원칙과
   모순되므로 **프로젝트 전역에서 제거**한다.
   대신 Honeydrone은 **라우팅과 무관한 고가치 역할(routing-free high-value roles)** 만 제공한다:
   `mission_sync_cache`, `contingency_mission_archive`, `gcs_failover_credential_cache`,
   `mission_planning_backup`, `operator_support_bundle`. 이 역할들은 forwarding 없이
   공격자에게 매력적인 target을 제공하며, 정상 임무 라우팅에는 전혀 기여하지 않는다.
4. **HD1 제거 시 정상 경로 연결성 불변:** HD1을 토폴로지에서 제거해도
   각 프로파일의 정상 경로(T-A/T-C `MD1 → MD2 → {MD3|MD4} → GCS`, T-B `… → MD3 → GCS`)
   baseline 연결성은 그대로 유지된다. 즉 Honeydrone은 추가 relay로 연결성을 높이지 않는다.
5. **OLSR willingness 0 / relay-averse:** HD1의 OLSR Willingness는 0(또는 relay 비선호)으로 설정하여
   OLSR가 HD1을 정상 다중 홉 경로의 중계자로 선택하지 않도록 한다(§7.2).
6. **공격자 가시 식별자 seed-permutation (identity blinding):**
   HD1의 내부 canonical 식별자(`10.20.0.99` / SYSID 99 등)는 **내부 전용**이며,
   공격자에게 노출되는 식별자(IP · SYSID · MAC · hostname · TLS subject · display name)는
   MD/HD 공용 pool에서 **episode별 seed-permuted**로 부여된다. Verifier와 GCS만
   canonical↔visible 매핑을 보유한다. **금지 패턴:** HD 고정 `10.20.0.99`, HD 고정 SYSID 99,
   `honey`/`decoy`/`hd`를 포함한 hostname, 역할이 드러나는 인증서(TLS subject). 상세는
   [ADR-0009](adr/0009-node-identity-blinding.md). [Research design]

> 요약: HD1은 **공격자에게는 Mission Drone과 동등하게 보이되**, 정상 임무 라우팅에는 **기여하지 않는** 미끼이다.
> 따라서 관측되는 임무 보호 효과는 "연결성 증가"가 아니라 **기만(deception)** 에서만 기인한다. [Research design]

---

## 3. Pre-containment vs Post-containment 분리 (Containment Boundary)

**핵심 원칙:** Honeydrone의 **기만 효과(deception effect)** 는
침해 후 적용되는 **격리 정책 효과(isolation-policy effect)** 와 **반드시 분리하여 보고**한다.
그리고 **동일한 격리 정책(same isolation policy)** 을 **모든 조건(S0–S4 및 모든 토폴로지)에 동일하게 적용**한다.
자세한 근거는 [ADR-0006](adr/0006-containment-boundary.md) 참조. [Research design]

### 3.1 Primary Outcome — Pre-containment (기만 귀속 지표)

침해가 발생/억제되기까지의 **기만 및 공격 진행** 지표. Honeydrone 설계에 직접 귀속된다.

| 지표 | 정의 요지 | Censoring/비고 |
|---|---|---|
| **Mission Compromise** | 실제 Mission Drone의 침해 여부(§20.1, MissionOpaqueID/Hash 일치) | 이진 지표 |
| **Time to Compromise** | 최초 실제 Mission Drone 침해까지의 시간 | **침해 없는 episode는 censor** 처리(§3.3) |
| **Token Activation** | Honeytoken이 ACTIVATED 상태로 전이 (§15.5, §22.2 TokAR) | Token Accessed episode 기준 |
| **Plan Diversion** | 공격 계획 target이 decoy 경로로 전환 (§16 Validated Diversion, §22.2) | Token Accessed episode 기준 |
| **Mission Hash change** | 실제 Mission Opaque ID/Hash 변경 여부 (§20.1, §8.4 AS-08) | decoy hash 변경과 **구분 기록** |

### 3.2 Secondary Outcome — Post-containment (격리/재경로 정책 지표)

침해 확정 후 **동일 격리 정책**(§20.2: interface isolation → OLSR route 재계산)이 적용된 뒤 측정하는 네트워크·임무 지속 지표.

| 지표 | 정의 요지 | 비고 |
|---|---|---|
| **Node Isolation** | 침해 Node의 FANET interface 격리 발생(§20.2) | 정책은 전 조건 동일 |
| **OLSR Reconvergence** | 격리 후 OLSR 경로 재수렴 시간(§20.5 Route Convergence Time) | quasi-static multi-hop FANET emulation 필요 → 호스트 remediation 전 BLOCKED |
| **GCS Reachability** | 임무 드론 ↔ GCS 도달성 유지(§20.5) | 이진/비율 |
| **Mission PDR** | Mission Packet Delivery Ratio 유지(§20.5) | |
| **Swarm Mission Survivability** | §20.4 `S_swarm` 및 §20.5 `R_mission` | §4 정의 참조 |

### 3.3 보고 규약 (Reporting convention)

- **분리 보고:** deception effect(Pre-containment)와 isolation-policy effect(Post-containment)를
  하나의 수치로 합산하지 않는다. 임무 보호 결과는 항상 두 요인으로 **분해하여** 제시한다.
- **동일 정책 통제:** §20.2 격리·재경로 정책, §13.2 공격자 가중치, §21.3 Model/Prompt/Budget/Seed를
  **전 조건에 동일**하게 고정한다. 조건 간 차이는 **Honeydrone/Token 설계**에서만 발생해야 한다.
- **Baseline 대비:** S0 (none) / S1 (static, no-token) / S2 (static + static-token) /
  S3 (rule-based context-aware) / S4 (LLM context-aware Honeydrone)
  5개 조건 간 차이만이 기만 효과의 추정치이다. [Research design]

---

## 4. 생존성 지표 정의 (Survivability Metrics, spec §20)

아래 정의는 spec §20을 따른다. Honeydrone(HD1)은 **생존성 분모에서 제외**한다. [Research design]

### 4.1 Compromise indicator (§20.1)

```text
C_i(t) = 1[ MissionOpaqueID_i(t) == MissionOpaqueID_attacker ]
```

- Mission Hash 및 `MISSION_ACK` 병행 검증 가능(§20.1).
- 대상 i는 **Mission Drone에 한정**(HD1 제외).

### 4.2 Operational indicator (§20.3)

```text
O_i(t) = 1[ C_i(t)==0  AND  Reachable_i(t)==1  AND  MissionHealthy_i(t)==1 ]
```

- **MissionHealthy_i(t) 정의:**

```text
MissionHealthy_i(t) = authorized_mission_hash_matches
                    ∧ heartbeat_recent
                    ∧ mission_service_available
                    ∧ gcs_command_path_available
```

  실제 비행(real flight)이 활성화되면 `mission_progress` / `waypoint_completion`
  조건을 추가한다. [Research design]

### 4.3 Swarm Survivability (§20.4)

```text
S_swarm(t) = (1 / N_M) * Σ_{i=1..N_M} O_i(t)
```

- **N_M = Mission Drone 수(HD1 제외).** Honeydrone은 분모에 포함하지 않는다.

### 4.4 Episode Survivability (§20.5)

```text
R_mission = (1 / K) * Σ_{k=1..K} S_swarm(t_k)
```

- t_k는 sampled times, K는 표본 시점 수.

### 4.5 Divide-by-zero / Censoring 처리 (NEEDS_VERIFICATION 항목 포함)

- **N_M = 0 방지:** 모든 토폴로지(T-A/T-B/T-C)는 최소 1개 이상의 Mission Drone을 포함하므로
  `S_swarm` 분모 N_M ≥ 1이 보장된다. 구현 시 N_M = 0이면 `S_swarm`을 계산하지 않고
  해당 episode를 **무효(invalid)** 로 기록한다(NaN 산출 금지).
- **K = 0 방지:** sampled times가 없으면 `R_mission`을 산출하지 않고 episode를 무효 처리한다.
- **Token 지표 분모 0:** TokAR·PDivR 등은 "Token Accessed episodes = 0"이면 비율을 산출하지 않고
  **정의 불가(N/A)** 로 보고한다(0으로 나누지 않음, §22.2).
- **Time to Compromise censoring:** episode 내 실제 침해가 없으면(우측) **censored**로 표기하고
  평균에 raw 값으로 포함하지 않는다. 침해율(MCR, §22.3)과 함께 보고하여 편향을 방지한다.
- 위 처리 규칙 중 구현 임계값(sampling 간격 등)은 코드 확정 전까지 **NEEDS_VERIFICATION**. [Research design]

### 4.6 Time to Compromise — 생존 분석 (Survival analysis)

- Time to Compromise는 단순 평균차(ΔT_M mean diff)만으로 보고하지 않고
  **생존 분석(survival analysis)** 으로 분석한다:
  - **Kaplan–Meier** 생존곡선으로 조건별 침해-시간 분포 추정,
  - **Log-rank test** 로 조건 간 생존곡선 차이 검정,
  - **Hazard Ratio (Cox)** 또는 **RMST(Restricted Mean Survival Time)** 로 효과 크기 제시.
- **MCR(Mission Compromise Rate, §22.3)** 를 함께 보고하여 침해율과 시간 지연을 분리한다
  (평균차 단독 해석 금지).
- **Divide-by-zero → `N/A` 처리 및 집계 제외**, **침해가 없는 episode는 우측 검열(right-censored)**.
- 근거: 신뢰성·생존성 문헌(LIU-RESIL, BAI-RESIL — 아래 §참고문헌). [Peer-reviewed]

---

## 5. 상태 요약 (Status)

| 항목 | 상태 |
|---|---|
| 토폴로지 프로파일 정의 (T-A/T-B/T-C) | PLANNED |
| Honeydrone 배치 원칙 | PLANNED |
| Pre/Post containment 분리 · 지표 | PLANNED |
| quasi-static multi-hop FANET emulation 실행 | **BLOCKED** (호스트 `mac80211_hwsim` 부재, ADR-0001) |
| 생존성 지표 실측 | 미실행 (수치 생성 금지) |

## 참고문헌 (References)

- Bekmezci, Sahingoz, Temel, "Flying Ad-Hoc Networks (FANETs): A survey," *Ad Hoc Networks*, 2013,
  DOI `10.1016/j.adhoc.2012.12.004`. [Peer-reviewed] — FANET 다중 홉 정의 근거.
- Liu et al. (LIU-RESIL), UAV swarm resilience, *Reliability Engineering & System Safety*,
  vol. 241, art. 109606, **2024**, DOI `10.1016/j.ress.2023.109606`. [Peer-reviewed]
  — 연결성·임무 기능 기반 생존성 근거.
- Bai et al. (BAI-RESIL), *Reliability Engineering & System Safety*, 2020,
  DOI `10.1016/j.ress.2019.106602`. [Peer-reviewed] — 시스템 회복탄력성·생존 분석 근거.
