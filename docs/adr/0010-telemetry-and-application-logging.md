# ADR 0010 — Telemetry and Application Logging (Two-log Split)

- Status: **Accepted**
- Date: 2026-07-21
- Decision owners: Project team
- Related: [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) (§18, §19), [`../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md)

> 상태 주의: 본 저장소는 docs 전용이며 실행 코드가 없다 → 로깅 파이프라인을 포함한 모든 구성요소는
> `IMPLEMENTED`가 아니라 전부 **PLANNED**이다. 성능 수치는 실측 전에 생성하지 않는다. 본 ADR의
> 필드·조인 정의는 `[Research design]`이다.

## Context

실험은 공격·기만·네트워크·임무 로그를 동일 `episode_id`로 결합할 수 있어야 한다(spec §0.7, §19).
그러나 연구 표면은 TLS로 보호된다 — Research Gateway TCP `8443`, GCS/Decoy GCS API TCP `9443`
(spec §8.3, §18 L4~L6). 여기서 핵심 제약이 발생한다.

- **TLS 때문에 PCAP 단독으로는 HTTP 내부 필드(path/body/token/status)를 추출할 수 없다.**
  네트워크 캡처는 암호화된 TLS 레코드만 관측하므로, application-layer 의미(어떤 `path`를 호출했고,
  어떤 `status`가 반환됐으며, 어떤 `token_id`/`artifact_id`가 오갔는지)는 패킷에서 복원되지 않는다.
- 따라서 단일 로그(패킷 캡처)에 application 의미를 기대하면 안 되고, 반대로 application 로그에
  네트워크 계층 사실(retransmission, hop, byte count 등)을 기대해서도 안 된다.
- 두 계층을 억지로 한 로그에 합치면, 암호문에서 평문 필드를 "관측했다"는 잘못된 주장이 문서·코드에
  스며들 위험이 있다. 공격자에게 노출되면 안 되는 상관관계 식별자가 응답에 새어나갈 위험도 있다.

기만 성공과 공격 성공은 LLM 자기평가가 아니라 환경 상태로 판정한다(spec §0.4). 로깅은 그 판정을
가능케 하는 근거 수집 계층이며, 계층 간 사실을 정직하게 분리해 기록해야 한다.

## Decision

로그를 **두 개로 분리**하고, 두 로그를 **서버 측 HIDDEN 식별자**로만 조인한다.

### 1. Network Packet Log (네트워크 패킷 로그)

패킷 캡처/네트워크 계층에서 관측 가능한 사실만 기록한다(암호화된 TLS 레코드 관점).

| 필드 | 설명 |
|---|---|
| 5-tuple | `src_ip` / `dst_ip` / `src_port` / `dst_port` / `protocol` |
| packet length | 패킷 길이 |
| timestamp | 캡처 시각 |
| retransmission | 재전송 여부/횟수 |
| hop | hop count |
| byte count | 바이트 수 |
| TLS record size | TLS 레코드 크기 |

- 이 로그는 **HTTP path/body/token/status를 담지 않는다.** TLS 하위에서는 관측 불가하기 때문이다.
- OLSR/MAVLink/게이트웨이 트래픽의 5-tuple·크기·타이밍·재전송·hop만으로 흐름을 특성화한다.

### 2. Application Transaction Log (애플리케이션 트랜잭션 로그)

Gateway/GCS 서버가 TLS **종단(termination) 이후** application 계층에서 기록한다.

| 필드 | 설명 |
|---|---|
| method | HTTP method |
| path | 요청 path |
| status | 응답 status |
| artifact_id | 접근 Artifact 식별자 |
| token_id | Honeytoken 식별자 |
| mission_id | Mission 식별자 |
| action_id | MCP 원자 행동 식별자 |

- 이 필드들은 **PCAP가 아니라 서버 측 로깅**에서만 나온다. 문서·코드 어디에서도 "PCAP 단독으로
  path/body/token/status를 얻었다"고 주장하지 않는다.

### 3. Join: server-side HIDDEN `trace_id` + `episode_id`

두 로그는 **서버 측에서만 아는 HIDDEN `trace_id`** 와 `episode_id`로 결합한다.

```text
Network Packet Log ──┐
                     ├─(server-side join)──> episode_id + trace_id ──> 통합 분석
Application Txn Log ──┘
```

- `trace_id`는 **서버 측 상관관계 식별자**이며, TLS 종단에서 발급되어 두 로그에 동시에 기입된다.
- **`trace_id`는 공격자 응답(attacker-visible response)에 절대 노출하지 않는다.** 응답 헤더·본문·
  에러 템플릿 어디에도 포함하지 않으며, 공격자는 이를 관측·추론할 수 없어야 한다. 이는 상관관계를
  통한 honeypot 식별 단서를 차단하기 위함이다.
- `episode_id`는 spec §19의 통합 Event/Packet 필드와 동일한 결합 키로 사용한다.

## Consequences

- **정직한 관측 경계.** 네트워크 계층 사실과 application 계층 사실이 각자의 로그에만 존재하므로,
  암호문에서 평문 필드를 복원했다는 잘못된 주장이 원천 차단된다. Cross-layer 분석은 반드시
  `episode_id`+`trace_id` 조인을 거친다.
- **공격자 비가시성.** `trace_id`가 응답에 새지 않으므로, 공격자는 로깅 상관관계를 통해 Honeydrone과
  Mission Drone을 구별할 수 없다(spec §14 Surface Parity 정합).
- **구현 요구(PLANNED).** Gateway/GCS 서버는 TLS 종단 후 Application Transaction Log를 기록하고,
  동일 요청에 대해 HIDDEN `trace_id`를 발급·기입해야 한다. 패킷 캡처 파이프라인은 5-tuple·크기·
  타이밍·재전송·hop·TLS record size만 기록한다.
- **필드 고정.** 두 로그의 필드 집합은 위 표로 고정하며, 결과 CSV/JSON Schema를 동결한다(spec §26).
- **한계.** 순수 PCAP만 사용하는 분석은 application 의미를 복원할 수 없다. Application 의미가 필요한
  지표(예: token/artifact 접근, status)는 반드시 Application Transaction Log에 의존한다.

## References

| 자료 | 라벨 | 위치 |
|---|---|---|
| 통합 Event / Packet 필드 / 비용 지표 | [Research design] | spec §19 |
| OSI·Packet 계층 정의(L4 TCP 8443/9443, L5/L6 TLS) | [Research design] | spec §18 |
| Native/Hardened/Instrumented 공격 표면 추적 | [Research design] | [`../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](../DVD_NATIVE_ATTACK_SURFACE_MAPPING.md) |
