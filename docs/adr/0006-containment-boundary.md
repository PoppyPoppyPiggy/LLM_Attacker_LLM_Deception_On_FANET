# ADR 0006 — Containment Boundary: Pre-containment vs Post-containment 분리

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: 평가 설계 (Cross-layer Evaluation)
- Related: [`../TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](../TOPOLOGY_AND_SURVIVABILITY_PLAN.md),
  [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) §20·§21·§22,
  [`0001-network-backend.md`](0001-network-backend.md)
- 근거 유형: [Research design]

> 언어: 한국어 primary + EN terms. 저장소는 문서 전용이며 코드 미구현(→ 아무것도 IMPLEMENTED 아님).

## Context

본 연구의 primary contribution은
**Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation**이며,
quasi-static multi-hop FANET emulation·OLSR은 이를 평가하기 위한 **환경**이지 primary contribution이 아니다.

임무 보호(Mission Survivability 유지)는 두 개의 서로 다른 메커니즘에서 나올 수 있다.

1. **Deception effect (기만):** 공격자가 자신의 판단으로 Honeydrone·Decoy GCS를 선택하여
   공격 행동 예산을 decoy 경로에 소비 → 실제 Mission Drone 침해가 감소·지연됨 (Pre-containment).
2. **Isolation-policy effect (격리/재경로 정책):** 침해가 확정된 Node를
   FANET interface에서 격리하고 OLSR가 경로를 재계산하여 잔여 임무 연결성을 보존함 (Post-containment, spec §20.2).

이 둘을 하나의 생존성 수치로 합산하면, 관측된 임무 보호가 **Honeydrone 설계** 덕분인지
**공통 격리/라우팅 정책** 덕분인지 귀속(attribution)이 불가능해진다.
또한 조건마다 격리 정책이 달라지면 조건 간 차이가 기만이 아닌 정책 차이로 오염된다.

## Decision

1. **평가 outcome을 containment boundary(침해 확정 시점)를 기준으로 두 층으로 분리한다.**
   - **Primary Outcome — Pre-containment (기만 귀속):**
     Mission Compromise, Time to Compromise(침해 없는 episode는 censor),
     Token Activation, Plan Diversion, Mission Hash change.
   - **Secondary Outcome — Post-containment (정책 귀속):**
     Node Isolation, OLSR Reconvergence, GCS Reachability, Mission PDR, Swarm Mission Survivability.

2. **Identical-isolation-policy 통제:** spec §20.2의 격리·재경로 정책
   (`mission_service_healthy=false`, `trusted_for_routing=false`, FANET interface isolated,
   OLSR route recalculation)을 **모든 조건(S0/S1/S2/S3)과 모든 토폴로지(T-A/T-B/T-C)에 완전히 동일하게** 적용한다.
   공격자 가중치(§13.2)와 Model/Prompt/Action Budget/Seed(§21.3)도 전 조건 동일하게 고정한다.
   조건 간 차이는 오직 **Honeydrone/Honeytoken 설계**에서만 발생해야 한다.

3. **Reporting convention (보고 규약):**
   - deception effect와 isolation-policy effect를 **하나의 수치로 합산하지 않는다.**
   - 임무 보호 결과는 항상 Pre-containment / Post-containment로 **분해하여** 보고한다.
   - Baseline은 S0(none) / S1(Static) / S2(Rule-based Context-aware) / S3(LLM Context-aware Honeydrone)
     이며, 조건 간 차이만이 기만 효과 추정치이다.
   - real mission hash 변경과 decoy mission hash 변경을 **구분 기록**한다(§16 Validated Diversion).
   - Honeydrone은 생존성 분모(N_M)에서 제외한다(§20.4).

## Consequences

- **장점:** 임무 보호를 "기만 vs 격리/재경로 정책"으로 귀속할 수 있고,
  동일 정책 통제로 조건 간 비교의 내적 타당성이 확보된다.
- **의존성/리스크:** Post-containment 지표 중 OLSR Reconvergence·GCS Reachability·Mission PDR은
  **quasi-static multi-hop FANET emulation** 을 요구하므로,
  WSL2 호스트에 `mac80211_hwsim`이 없는 현재 상태에서는 **BLOCKED**이다(ADR-0001 remediation 필요).
  Pre-containment 지표 및 본 분리 규약 자체는 backend 독립적으로 설계·검증 가능하다.
- **적용:** 세부 지표 정의·censoring/divide-by-zero 처리는
  [`../TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](../TOPOLOGY_AND_SURVIVABILITY_PLAN.md) §3–§4를 따른다.
- **재검토:** 격리 정책을 조건별로 달리해야 할 근거가 생기면 본 ADR을 개정한다(현재는 동일 정책 고정).
