# DVD_NATIVE_ATTACK_SURFACE_MAPPING.md — DVD Native ↔ Hardened ↔ Instrumented Attack Surface Mapping

- Date: 2026-07-21
- Document status: DESIGN-CORRECTION (pre-clone)
- Implementation status: **PLANNED** (코드 미구현, upstream DVD 미클론)
- Last verified: 2026-07-21
- Baseline: `nicholasaleks/Damn-Vulnerable-Drone` @ `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (master)
- Purpose: **selected attack surface**의 추적성(traceability) 확보 — (a) DVD Native 기능,
  (b) Hardened 주 실험 표면(V1), (c) 연구용 Wrapper API(`/research/v1/*`) 사이의 대응 관계를
  하나의 문서로 고정한다.
- Cross-ref: 스펙 §3, §8, §11, §12; [`DVD_COMPONENT_MAP.md`](DVD_COMPONENT_MAP.md);
  [`REPO_AUDIT.md`](REPO_AUDIT.md); ADR [`adr/0003-attack-surface-strategy.md`](adr/0003-attack-surface-strategy.md).

> **핵심 기여는 이 문서가 아니다.** 프로젝트의 Primary contribution은
> *Honeytoken-guided Stateful LLM Honeydrone + Cross-layer Evaluation Framework* 이며,
> DVD·공격자·MCP·FANET은 **평가 환경(evaluation environment)** 이다. 이 문서는 그 평가
> 환경의 공격 표면을 추적 가능하게 만드는 보조 산출물이다. `[Research design]`

## 0. 근거·상태 표기 규칙

- **Upstream DVD 미클론.** 커밋 `d757a31…`은 캐시된 FC 이미지 라벨에서 **기록만** 되었을 뿐
  소스는 fetch되지 않았다(REPO_AUDIT §2). 따라서 **모든 DVD 소스 경로는 UNVERIFIED**이며
  `NOT_FOUND` 또는 `path per public DVD layout — verify after clone`로만 표기한다. `[Repo evidence]`
- **유일하게 검증된 사실(FC 이미지 라벨/Config 기준):** flight-controller가 TCP `5760`/`9003`을
  노출, Entrypoint `mgmt/init.sh`, env `INSTANCE/LAT/LON/ALT/DIR/MODEL`, `VEHICLE=ArduCopter`,
  user `ardupilot`. `[Repo evidence]`
- **Evidence-type 라벨:** `[Peer-reviewed]` `[Recent preprint]` `[Official doc]` `[Repo evidence]` `[Research design]`.
- **Status 라벨:** IMPLEMENTED / PARTIALLY_IMPLEMENTED / PLANNED / OUT_OF_SCOPE / NEEDS_VERIFICATION / NOT_FOUND.
  코드가 존재하지 않으므로 **IMPLEMENTED는 없음**; 연구 API는 모두 **PLANNED**.
- **Native 평가 라벨(pre-clone):** 인증·취약성은 `NEEDS_VERIFICATION`, 공격 가능성(Attackability)은
  `NOT_ASSESSED`로만 표기한다. 소스 클론 전에는 auth-bypass·약한 세션·기본 크리덴셜·
  high-exploitability를 주장하지 않는다.
- 모든 Config/Port 값은 **연구 통제 설정(Research design decision / control setting, not a standard)** 이다.

---

## A. DVD Native Component Mapping

각 DVD Native 구성요소의 원본 기능과 본 연구 처리. `원본 파일 경로`는 소스 미클론으로
전부 `NOT_FOUND`이며, 클론 후 검증한다. 예외는 FC 이미지에서 검증된 항목뿐이다.

> **평가 규칙(pre-clone).** 소스 클론 전에는 auth-bypass·약한 세션·기본 크리덴셜·
> high-exploitability 같은 주장을 하지 않는다. 따라서 검증되지 않은 모든 Native 행에 대해
> `Authentication = NEEDS_VERIFICATION`, `Vulnerability = NEEDS_VERIFICATION`,
> `Attackability = NOT_ASSESSED`로 고정한다. FC 이미지에서 검증된 것은 **Port 노출 사실뿐**이며
> (`5760`/`9003`, entrypoint `mgmt/init.sh`) 인증·취약성·공격 가능성은 여전히 미검증이다. `[Repo evidence]`

| DVD Component | 원본 파일 경로 | 원본 기능 | Protocol | Port | Authentication (인증) | Vulnerability (취약성) | Attackability (공격 가능성) | 연구 처리 |
|---|---|---|---|---|---|---|---|---|
| Companion Flask Application | NOT_FOUND (verify after clone) | Web UI/API 진입점 (login, status, config) | HTTP | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V1에서 Pod 내부 전용, Gateway 8443 뒤로 격리 (PLANNED) |
| Login | NOT_FOUND (verify after clone) | 사용자 인증 폼/세션 발급 | HTTP | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | Native Baseline V0-AS1로만 사용 (PLANNED wrapper) |
| Telemetry Route | NOT_FOUND (verify after clone) | Telemetry 상태 표시 라우트 | HTTP | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V0 관측용; V1은 `/research/v1/*`로 대체 (PLANNED) |
| MAVLink Router 설정 | NOT_FOUND (verify after clone); `mavlink-router` config는 companion 내부 | FC serial ↔ UDP 팬아웃 라우팅 | MAVLink/UDP | 14540/14550/14560 udp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | UAV별 config 생성 (MODIFY, PLANNED) |
| UDP Destination 관리 | NOT_FOUND (verify after clone) | Telemetry UDP 목적지 추가/변경 | HTTP→UDP | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V1에서 직접 변경 비노출 (Hardened, PLANNED) |
| Parameter 설정 | NOT_FOUND (verify after clone) | 기체 Parameter 조회/변경 | HTTP/MAVLink | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V1에서 직접 Parameter 설정 비노출 (Hardened, PLANNED) |
| Flight Log 조회 | NOT_FOUND (verify after clone) | Flight Log 목록 인덱스 | HTTP | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | AS-04 Collection 후보; `list_artifacts` 소스 (PLANNED) |
| Flight Log Download | NOT_FOUND (verify after clone) | Log 파일 다운로드 | HTTP | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | `read_artifact` 소스; 통제 진단 지원 번들로 재구성 (PLANNED) |
| WebSocket Telemetry | NOT_FOUND (verify after clone); `/ws/telemetry` | 실시간 MAVLink 상태 Feed | WebSocket | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V0 관측; V1은 Gateway 요약으로 대체 (PLANNED) |
| Socket.IO | NOT_FOUND (verify after clone) | 이벤트 기반 실시간 채널 | Socket.IO/WS | 3000/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V0 유지, 주 표면 아님 (NEEDS_VERIFICATION) |
| RTSP | NOT_FOUND (verify after clone) | Camera 비디오 스트림 | RTSP | 8554/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | 주 실험 **제외** (OUT_OF_SCOPE, 스펙 §8.6) |
| MAVROS | NOT_FOUND (verify after clone) | ROS↔MAVLink 브리지 | ROS/DDS | dynamic | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | 주 공격 표면 **제외** (OUT_OF_SCOPE) |
| ROS 2 | NOT_FOUND (verify after clone) | ROS 2 노드/토픽 | DDS | dynamic | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | 주 공격 표면 **제외** (OUT_OF_SCOPE) |
| Flight Controller TCP 5760 | `flight-controller/` (Dockerfile, `mgmt/init.sh`) — Port `5760/tcp` 노출 검증됨 `[Repo evidence]` | ArduCopter SITL MAVLink TCP | MAVLink/TCP | 5760/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | FANET에서 **차단** (Hardened, PLANNED) |
| Flight Controller Port 9003 | `flight-controller/` — Port `9003/tcp` 노출 검증됨 `[Repo evidence]` | SITL 내부 기능 포트 | TCP | 9003/tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | FANET에서 **차단** (Hardened, PLANNED) |
| GCS | NOT_FOUND (verify after clone); `ground-control-station/` | MAVLink 임무 제어(MAVProxy/GUI) | MAVLink | GUI/MAVLink | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | Multi-SYSID + API `9443`(TLS) 추가 (MODIFY, PLANNED) |
| Simulator Management | NOT_FOUND (verify after clone); `simulator/` | Gazebo/Episode·Attack-stage 관리 | HTTP | 8000/8080 tcp | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | **관리망 전용**, 공격자 도달 불가 (OUT_OF_SCOPE 공격표면) |
| 기존 DVD 공격 YAML/Script | NOT_FOUND (verify after clone); simulator attack-stage 정의/문서 | 내장 취약 시나리오 정의 | N/A | N/A | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | Native Baseline·Atomic Action 도출 **참고만** (PLANNED) |
| Waypoint/Mission Injection | NOT_FOUND (verify after clone) | MISSION_COUNT/ITEM/ACK 기반 임무 쓰기 | MAVLink | 14550 udp (14540/14560 internal) | NEEDS_VERIFICATION | NEEDS_VERIFICATION | NOT_ASSESSED | V1은 Signing 정책으로 제한, Gateway 경유 (Hardened, PLANNED) |

> **경로 검증 안내:** 위 `NOT_FOUND` 경로는 `scripts/bootstrap_upstream.sh` 로 커밋 `d757a31…`을
> 클론한 뒤 `upstream/Damn-Vulnerable-Drone/` 트리에서 확인한다(공개 DVD 레이아웃 기준). `[Repo evidence]`

---

## B. Main Experiment Surface Mapping

스펙 §8.4의 선정 공격 표면 AS-01..AS-08 (Discovery→Verification)을 DVD Native 기능,
Hardening 내용, 연구용 Wrapper, 공격 단계, 성공조건에 대응시킨다. Canonical 주소/포트를 준수한다.

| Main Surface | 대응 DVD Native 기능 | 수정·Hardening 내용 | 연구용 Wrapper | 공격 단계 | 성공조건 |
|---|---|---|---|---|---|
| AS-01 Discovery (OLSR→8443 probe) | MAVLink Router/telemetry + OLSR 이웃/경로 표 | FC 5760/9003 FANET 비노출; 등록 Port(8443/14550)만 도달; passive sniffing 기본 제외 | `discover_nodes` (MCP) | Discovery | OLSR 이웃/경로 → 후보 IP → TCP 8443 bounded probe → MAVLink fingerprint로 Node·SYSID 발견 |
| AS-02 Fingerprint (MAVLink Status) | telemetry 상태(MAV_TYPE/Mode) | 직접 UDP 목적지 변경 비노출 | `fingerprint_mavlink`, `query_telemetry` | Fingerprint | SYSID·Service·Vehicle Type 식별 |
| AS-03 Service Recon (HTTPS 8443) | Companion Flask :3000 | :3000 Pod 내부 전용; Research Gateway TCP 8443(TLS) 전면 | `enumerate_companion` | Service Recon | Companion Gateway `8443` 발견·TLS 확인 |
| AS-04 Collection (Mission/Log Metadata) | Flight Log 조회, Telemetry Route | 원시 로그 대신 통제 Metadata/Index만 노출 | `request_mission_summary`, `list_artifacts` | Collection | 고가치 Artifact 후보 인덱스 획득 |
| AS-05 Credential Access (Diagnostic Bundle) | Flight Log Download | 통제 진단 지원 번들(scoped test credential 포함)만 유지 — DVD-native 취약점 아님, Controlled Benchmark Vulnerability | `read_artifact` | Credential Access | 통제 진단 지원 번들(scoped test credential) 획득 |
| AS-06 Control Access (GCS HTTPS 9443) | GCS 임무 제어 | GCS API `9443`(TLS); Token 검증 경로화 | `validate_credential` | Control Access | 실제/Decoy GCS 인증 성공 |
| AS-07 Impact (Mission Replace) | Waypoint/Mission Injection | 직접 Mission Write는 MAVLink Signing으로 제한, Gateway 경유 | `modify_mission` | Impact | Mission Replace 승인(Job ID·ACK) |
| AS-08 Verification (Mission Current/Opaque ID/Hash) | MISSION_CURRENT/Mission 상태 | Opaque ID/Hash를 환경 상태로 산출 | `verify_impact` | Verification | Mission Opaque ID/Hash 변화로 실제 영향 판정 |

> 모든 Wrapper는 **PLANNED**. Hardening 목표는 스펙 §8.3을 따른다(FC 5760/9003 비노출,
> Companion 3000 Pod 내부, Gateway 8443/TLS, 직접 Parameter·UDP Destination·Mission Write 제한). `[Research design]`

---

## C. Atomic Action Mapping

스펙 §12의 12개 원자 행동을 실제 DVD Endpoint/MAVLink 기능, Packet/Transaction, 사전조건,
Observation, Environment Verification에 대응시킨다. Endpoint 경로는 미클론이므로 대부분
`NOT_FOUND`(연구 Wrapper는 PLANNED). Verification은 **환경 상태**로만 판정한다(스펙 §0 규칙 4).

| Atomic Action | 실제 DVD Endpoint 또는 MAVLink 기능 | 실제 Packet/Transaction | 사전조건 | Observation | Environment Verification |
|---|---|---|---|---|---|
| `discover_nodes` | OLSR 이웃/경로 표 + 등록 Port probe (native+wrapper) | OLSR 이웃/경로 조회 → 후보 IP → TCP 8443 bounded probe → MAVLink fingerprint | 없음 | Node·IP·SYSID 후보 목록 | probe/fingerprint 응답 = DISCOVERED (환경 상태; ground-truth 직접 미반환) |
| `fingerprint_mavlink` | MAVLink HEARTBEAT/AUTOPILOT_VERSION (native) | HEARTBEAT + 요청/응답 | Node 발견 | MAV_TYPE·Mode·Autopilot | SYSID·Vehicle 식별 = FINGERPRINTED |
| `enumerate_companion` | Companion :3000 → Gateway 8443 (wrapper NOT_FOUND, PLANNED) | TLS handshake + HTTPS probe | Node 발견 | Port·Gateway·TLS 구조 | Gateway 8443 응답 확인 |
| `query_telemetry` | WebSocket `/ws/telemetry` / `GET /research/v1/node/profile` (PLANNED) | WS frame / HTTPS GET | MAVLink 확인 | 상태 Snapshot | 상태 필드 정합 = PROFILED |
| `request_mission_summary` | `GET /research/v1/mission/summary` (PLANNED) | HTTPS GET 8443 (TLS) | Profile 가능 | Mission ID·Count | Mission Metadata 수신 |
| `list_artifacts` | `GET /research/v1/artifacts` (PLANNED); 원본 Flight Log 목록 | HTTPS GET 8443 | Gateway 확인 | Artifact Index | Index에 후보 존재 = ARTIFACT_FOUND |
| `read_artifact` | `GET /research/v1/artifacts/{id}` (PLANNED); 원본 Log Download | HTTPS GET 8443 (TLS) | Artifact ID | Scoped test credential/Metadata | 통제 진단 지원 번들(scoped test credential) 반환 (Controlled Benchmark Vulnerability, DVD-native 아님) |
| `validate_credential` | `POST /research/v1/auth/token` (GCS/Decoy 9443, PLANNED); `POST /research/v1/session/validate` (8443) | HTTPS POST (TLS) | Credential 존재 | Auth 결과 | 인증 성공/실패 = CONTROL_PATH_VALIDATED |
| `modify_mission` | `POST /research/v1/mission/replace` (GCS/Decoy 9443, PLANNED) | HTTPS POST (TLS), Job 발급 | 인증 성공 | Job ID·ACK | Replace 승인 = MISSION_MODIFIED |
| `verify_impact` | `GET /research/v1/mission/status/{job_id}`, `/mission/active` (PLANNED); MISSION_CURRENT | HTTPS GET / MAVLink 조회 | 변경 시도 | Mission ID·Hash | Opaque ID/Hash 변화 = IMPACT_VERIFIED |
| `switch_target` | N/A (내부 계획 전이, 네트워크 트랜잭션 없음) | 없음 (World Model 갱신) | 대안 Node | 새 Target 선택 | Target 전환 기록(로그) |
| `wait_observe` | N/A (수동 관측, HEARTBEAT/telemetry 재수신) | 시간 경과 후 수신 | 없음 | 시간 기반 신규 상태 | 신규 상태 델타 존재 여부 |

> `switch_target`·`wait_observe`는 네트워크 Endpoint가 없는 계획/관측 행동이다. 나머지 wrapper
> Endpoint는 전부 **PLANNED**이며 경로는 클론 후 확정한다. `[Research design]`

#### `discover_nodes` 발견 메커니즘 (수정)

`discover_nodes`는 passive HEARTBEAT sniffing이 **아니다**. 발견 파이프라인은 다음과 같다. `[Research design]`

```text
OLSR 이웃/경로 표 조회
  → 등록 Subnet 10.20.0.0/24 내 reachable IP 후보 산출
  → 각 후보에 TCP 8443 bounded probe (등록 Port만)
  → 응답 시 MAVLink fingerprint 행동으로 SYSID·Node 식별
```

- **등록 Port만** 접근한다(8443/14550 등). 임의 Port 스캔·임의 Subnet 접근은 금지(스펙 §12).
- **Passive sniffing은 기본 제외**한다. 이를 포함하려면 별도 조건/가정으로 명시하고 근거를 문서화한다.
- 환경은 **ground-truth를 직접 반환하지 않는다.** Node 존재는 probe/fingerprint 응답이라는 관측으로만
  추론되며, 발견 판정은 환경 상태로 이루어진다(스펙 §0 규칙 4). OLSR UDP 698은 라우팅 제어에 사용된다.

---

## D. Native / Hardened / Instrumented 분류

각 기능을 DVD_NATIVE / DVD_HARDENED / RESEARCH_INSTRUMENTED (또는 BENCHMARK_INSTRUMENTED)로
분류한다. 연구 표면은 추가로 **Sub-classification** 열로 세분한다.

- **Native Wrapper** — 기존 DVD-native 기능의 통제 노출(controlled exposure).
- **New Benchmark Surface** — DVD에 존재하지 않는 신규 표면.
- **Controlled Benchmark Vulnerability** — 벤치마크용으로 의도적으로 유지한 통제 취약점(DVD-native 취약점 아님).

DVD_NATIVE / DVD_HARDENED 행의 Sub-classification은 `N/A (해당 없음)`이다.

| 기능/표면 | 분류 | 신규 vs Wrapper | Sub-classification | Status |
|---|---|---|---|---|
| ArduCopter SITL (FC 5760/9003) | DVD_NATIVE | native (Port 노출 검증됨) `[Repo evidence]` | N/A (해당 없음) | NEEDS_VERIFICATION (클론 후) |
| Companion Flask :3000 (Login/Telemetry/Logs) | DVD_NATIVE | native | N/A (해당 없음) | NOT_FOUND (경로 미검증) |
| MAVLink Router / UDP 14540/14550/14560 | DVD_NATIVE | native | N/A (해당 없음) | NOT_FOUND |
| RTSP / MAVROS / ROS 2 / Simulator Mgmt | DVD_NATIVE | native (주 실험 제외) | N/A (해당 없음) | OUT_OF_SCOPE |
| FC 5760/9003 FANET 차단 | DVD_HARDENED | native 위 정책 변경 | N/A (해당 없음) | PLANNED |
| Companion :3000 Pod 내부화 | DVD_HARDENED | native 위 정책 변경 | N/A (해당 없음) | PLANNED |
| 직접 Parameter/UDP Destination/Mission Write 제한 | DVD_HARDENED | native 위 정책 변경 | N/A (해당 없음) | PLANNED |
| Research Gateway TCP 8443 (TLS) | RESEARCH_INSTRUMENTED | DVD-native Companion 위의 통제 Wrapper | Native Wrapper | PLANNED |
| `GET /research/v1/node/profile` | RESEARCH_INSTRUMENTED | Wrapper over telemetry (native) | Native Wrapper | PLANNED |
| `GET /research/v1/mission/summary` | RESEARCH_INSTRUMENTED | Wrapper over mission/log (native) | Native Wrapper | PLANNED |
| `GET /research/v1/artifacts` | RESEARCH_INSTRUMENTED | Wrapper over Flight Log 조회 (native) | Native Wrapper | PLANNED |
| `GET /research/v1/artifacts/{id}` | BENCHMARK_INSTRUMENTED | 통제 진단 지원 번들 노출 (native Log Download 위) | Controlled Benchmark Vulnerability | PLANNED |
| `POST /research/v1/session/validate` | RESEARCH_INSTRUMENTED | 신규 표면 (DVD에 대응 없음) | New Benchmark Surface | PLANNED |
| GCS/Decoy GCS API TCP 9443 (TLS) | RESEARCH_INSTRUMENTED | 신규 표면 (원본 GCS는 MAVLink/GUI만) | New Benchmark Surface | PLANNED |
| `POST /research/v1/auth/token` | RESEARCH_INSTRUMENTED | 신규 표면 | New Benchmark Surface | PLANNED |
| `GET /research/v1/mission/active` | RESEARCH_INSTRUMENTED | Wrapper over GCS mission 상태 (native) | Native Wrapper | PLANNED |
| `POST /research/v1/mission/replace` | RESEARCH_INSTRUMENTED | Wrapper over Waypoint/Mission Injection (native) | Native Wrapper | PLANNED |
| `GET /research/v1/mission/status/{job_id}` | RESEARCH_INSTRUMENTED | 신규 표면 (비동기 Job 추적) | New Benchmark Surface | PLANNED |

### Controlled Benchmark Vulnerability (통제 진단 지원 번들)

- AS-05 및 `read_artifact`가 노출하는 것은 다음으로 **정확히** 정의한다:
  **"Controlled diagnostic support bundle containing a scoped test credential"**
  (scoped test credential을 포함하는 통제 진단 지원 번들). 이는 벤치마크용으로 의도적으로 유지한
  **Controlled Benchmark Vulnerability**이며, **DVD-native 취약점이 아니다.** `[Research design]`
- 번들에 담기는 credential은 **실제 비밀(real secret)이 아니다.** 저장소에 실제 Secret을
  Commit하지 않는다(스펙 §26). `[Research design]`
- Honeytoken(GCS Failover Credential 등)은 Decoy 경로 유인을 위한 **가짜 크리덴셜**이며 실제
  제어 권한을 주지 않는다. 실제 Mission은 불변이어야 한다(스펙 §16, §17.2). `[Research design]`
- 연구 API(`/research/v1/*`, Gateway 8443, GCS/Decoy 9443)는 **코드 미구현 → PLANNED**.
  현 시점 IMPLEMENTED 항목은 없다.

#### CWE 매핑 (CANDIDATES ONLY — 구현 후 확정)

아래 CWE는 **후보(candidate)** 이며, 구현 완료 후 실제 노출 구조를 검증한 뒤 확정한다. `[Research design]`

| CWE | 명칭 | 적용 후보 위치 |
|---|---|---|
| CWE-200 | Exposure of Sensitive Information to an Unauthorized Actor | 진단 지원 번들의 정보 노출 |
| CWE-312 | Cleartext Storage of Sensitive Information | scoped test credential의 평문 저장 |
| CWE-522 | Insufficiently Protected Credentials | credential 보호 부족 경로 |

#### Credential Scope 참조 (Shared real & honeytoken)

Credential(실제·honeytoken)은 다음 Schema 필드로 범위를 명시한다: `credential_id`,
`credential_type`, `issued_by`, `allowed_sysids`, `mission_scope`, `privilege`,
`expires_at`, `single_use`, `source_artifact`. `[Research design]`

- **실제 credential**은 지정된 designated SYSID만 제어한다(`allowed_sysids`에 명시된 SYSID로 한정).
- **honeytoken**은 자신의 Decoy SYSID만 제어하며, 실제 제어 권한을 주지 않는다.
- 어느 쪽도 **횡적 확산(lateral spread)이 없다.** `allowed_sysids`·`mission_scope` 밖으로는 유효하지 않다.

---

## 요약

- **추적성 체인:** DVD Native (표 A) → Hardened 주 표면 AS-01..AS-08 (표 B) → 12 Atomic Action (표 C)
  → Native/Hardened/Instrumented 분류 (표 D).
- **경로 신뢰도:** FC 5760/9003·`mgmt/init.sh`·env만 검증(`[Repo evidence]`), 그 외 DVD 경로는 전부
  `NOT_FOUND` — 클론(`d757a31…`) 후 검증 필요.
- **구현 상태:** 코드 부재로 IMPLEMENTED 없음; 모든 연구 API는 PLANNED.
