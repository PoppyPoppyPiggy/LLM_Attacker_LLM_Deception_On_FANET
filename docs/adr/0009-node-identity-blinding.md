# ADR 0009 — Node Identity Blinding (Canonical vs. Seed-permuted Visible Identity)

- Status: **Accepted**
- Date: 2026-07-21
- Decision owners: Project team
- Related: [`../TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](../TOPOLOGY_AND_SURVIVABILITY_PLAN.md) §1·§2,
  [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) §6·§7·§14.2,
  [`0001-network-backend.md`](0001-network-backend.md)

> 언어: 한국어 primary + EN terms. 근거 유형 라벨: [Peer-reviewed] · [Recent preprint] · [Official doc] · [Repo evidence] · [Research design]
>
> 상태 주의: 본 저장소는 문서 전용이며 코드가 없다. 본 ADR의 결정은 **PLANNED** 설계이며 아무것도 IMPLEMENTED 아니다. [Repo evidence]

---

## Context

Spec §6.1은 각 Node에 **고정된 FANET IP·MAVLink SYSID**를 부여한다. 특히
Honeydrone HD1은 `10.20.0.99` / `SYSID 99`로, hostname/컨테이너/인증서 역시
역할(honeydrone/decoy)을 직접 드러낼 수 있다. 이 고정 식별자는 다음 문제를 낳는다. [Research design]

- **반복(repeated) 공격자 · 사전지식(prior-knowledge) 공격자에게 허니드론이 노출된다.**
  이전 episode에서 `10.20.0.99` 또는 `SYSID 99`가 미끼였음을 학습한 공격자는
  이후 episode에서 해당 식별자를 회피하거나 우선 무시할 수 있다.
- 이는 spec §14.2의 **L0 Surface Parity**(공격자 관점에서 HD1이 하나의 Mission Drone과
  초기 관측이 구분되지 않아야 함)를 무력화한다.
- 고정 식별자는 기만 효과(deception effect)의 추정을 **식별자 누출**이라는 교란요인과 혼입시켜
  내적 타당도(internal validity)를 훼손한다.

즉, `HD1 = 10.20.0.99 / SYSID 99`를 **가시(visible) 식별자로 고정**하면 허니드론이
구조적으로 식별 가능해진다.

## Decision

**내부 정규 식별자(internal canonical identity)와 공격자 가시 식별자(attacker-visible identity)를
분리한다.** [Research design]

1. **Internal canonical (내부 전용):** `MD1..MD4`, `HD1`, 그리고 §6.1의 IP/SYSID
   (`HD1 = 10.20.0.99 / SYSID 99` 포함)는 **내부 canonical ID로만 유지**한다.
   로깅·검증·매핑·분석은 canonical ID를 기준으로 수행한다.
2. **Visible identity (공격자 노출):** 공격자에게 노출되는 모든 식별자
   — **IP, MAVLink SYSID, MAC, hostname, TLS subject, display name** —
   는 MD/HD **공용 pool**에서 **episode별 seed-permuted** 값으로 부여된다.
   허니드론과 mission drone은 동일 pool·동일 규칙을 공유하므로, 가시 식별자만으로는
   canonical 역할(mission vs. honeydrone)을 구분할 수 없다.
3. **Mapping 보유자:** canonical ↔ visible 매핑은 **Verifier와 GCS만** 보유한다.
   공격자·컨테이너 이미지·인증서에는 매핑이 노출되지 않는다.
4. **FORBIDDEN 패턴 (금지):**
   - HD가 **항상 `10.20.0.99`** 인 것,
   - HD가 **항상 `SYSID 99`** 인 것,
   - hostname에 `honey`/`decoy`/`hd` 문자열 포함,
   - 인증서(TLS subject/SAN)가 역할(honeydrone/decoy)을 드러내는 것.
5. **역할 무관 불변식:** identity blinding은 **가시 식별자만** 바꾼다. 토폴로지 인접·생존성
   분모(`N_M = 4`)·target 수·no-forwarding(OLSR willingness 0, IP-forward off) 등
   canonical 속성은 변하지 않는다.

## Consequences

**긍정 (Positive)**

- 반복·사전지식 공격자에 대해 L0 Surface Parity가 유지되어, 기만 효과 추정이
  식별자 누출 교란과 분리된다(내적 타당도 향상). [Research design]
- 가시 식별자가 episode마다 바뀌므로 cross-episode 식별자 기억이 무력화된다.
- canonical ID 기반 로깅으로 분석·재현성은 그대로 유지된다.

**부정 / 비용 (Negative / Cost)**

- Verifier·GCS·로깅 파이프라인이 canonical↔visible 매핑을 episode별로 관리해야 한다
  (구현 복잡도 증가, seed·매핑의 재현성 관리 필요).
- 매핑 저장소(Verifier/GCS)가 노출되면 blinding이 무효화되므로 신뢰 경계(trust boundary)
  관리가 필요하다.
- pcap·MAVLink 로그 분석 시 visible→canonical 역매핑 단계가 추가된다.

**중립 (Neutral)**

- 실제 seed-permutation 알고리즘·pool 크기·충돌 회피 규칙은 코드 확정 전까지
  **NEEDS_VERIFICATION**이며, 수치·구현 세부는 생성하지 않는다. [Research design]

## Example mapping (episode-scoped)

canonical ID를 key로 하고, episode별 seed-permuted visible 식별자를 매핑하는 JSON 예시.
아래 값은 **형식 예시(illustrative)** 이며 표준값이 아니다(고정 식별자로 해석 금지). [Research design]

```json
{
  "episode_id": "ep-2026-07-21-0007",
  "seed": "NEEDS_VERIFICATION",
  "internal_to_visible": {
    "HD1": {
      "ip": "10.20.0.13",
      "sysid": 13,
      "mac": "02:4d:11:aa:07:13",
      "hostname": "uav-13",
      "tls_subject": "CN=uav-13",
      "display_name": "Drone-13"
    },
    "MD3": {
      "ip": "10.20.0.99",
      "sysid": 99,
      "mac": "02:4d:11:aa:07:99",
      "hostname": "uav-99",
      "tls_subject": "CN=uav-99",
      "display_name": "Drone-99"
    }
  },
  "mapping_holders": ["verifier", "gcs"]
}
```

> 위 예시에서 canonical `HD1`의 visible IP가 `10.20.0.13`, canonical `MD3`의 visible IP가
> `10.20.0.99`로 **교차 배정**된 점에 주목하라. 즉 `10.20.0.99`는 어느 episode에서도
> 허니드론을 의미하지 않으며, 그 자체로 역할 정보를 담지 않는다.
