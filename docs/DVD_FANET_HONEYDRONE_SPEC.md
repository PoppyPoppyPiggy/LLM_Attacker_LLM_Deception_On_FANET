# DVD 기반 FANET·지능형 공격자·LLM 허니드론 통합 연구/구현 명세

- 문서 버전: v2.1
- 상태: 구현 기준선
- 기반 프로젝트: `nicholasaleks/Damn-Vulnerable-Drone`
- 최종 목표: DVD의 ArduPilot SITL·Companion·MAVLink·GCS 구성요소를 UAV별 컨테이너 Pod로 확장하고, 별도의 FANET 에뮬레이션 계층에서 다중 홉 통신을 구성한 뒤, 증거 기반 LLM 공격자와 상황 인식형 Honeytoken Honeydrone을 평가한다.

---

## 0. 문서 사용 규칙

이 문서는 연구 주장과 구현 요구사항의 단일 기준이다.

1. DVD 원본 기능과 본 연구의 추가 기능을 구분한다.
2. Docker 컨테이너 복제만으로 FANET이라고 표현하지 않는다.
3. LLM은 임의 공격 명령을 생성하지 않고 등록된 원자 행동만 선택한다.
4. 공격 성공과 기만 성공은 LLM의 자기평가가 아니라 환경 상태로 판정한다.
5. Honeydrone은 정상 임무 트래픽의 필수 Relay가 아니어야 한다.
6. Mission Drone과 Honeydrone의 초기 네트워크 조건과 공격 표면을 최대한 동일하게 유지한다.
7. 공격·기만·네트워크·임무 로그는 동일한 `episode_id`로 결합 가능해야 한다.
8. 실험 결과가 나오기 전에는 성능 수치나 개선 효과를 임의로 생성하지 않는다.

---

# 1. 연구 정의

## 1.1 연구 문제

다중 홉 UAV 애드혹 네트워크에서 공격자가 UAV별 서비스, MAVLink 상태, Mission 정보와 Artifact를 순차적으로 수집하고 이를 구조화된 World Model에 반영하여 공격 대상을 선택할 때, LLM Honeydrone이 상태 일관적인 응답과 추적 가능한 Honeytoken을 제공하면 공격자의 목표 가치와 후속 공격계획을 기만 경로로 전환할 수 있는가?

또한 이러한 공격 전환이 다음 결과로 이어지는가?

- 실제 Mission Drone 침해 감소
- 최초 Mission Drone 침해 지연
- GCS Reachability 유지
- Mission Packet Delivery Ratio 유지
- UAV 군집 임무 생존성 향상

## 1.2 최종 인과관계

```text
DVD 기반 UAV 공격 표면
  → LLM 공격자의 정보 수집
  → Evidence Store 및 World Model 갱신
  → 공격 대상과 행동 적응 선택
  → Honeydrone의 단계적 기만 증거 제공
  → Honeytoken 획득 및 Decoy GCS 경로 선택
  → 기만 경로에 공격 행동 예산 소비
  → Mission Drone 침해 감소·지연
  → FANET 연결성 및 임무 기능 유지
  → 군집 임무 생존성 향상
```

## 1.3 핵심 기여

> 본 연구의 주 기여는 **두 가지로 제한**한다. 나머지 요소(LLM 공격자, MCP, DVD 다중 UAV
> 확장, Containernet FANET, OLSR, RAG, World Model, Environment Verifier)는
> **독립적 주 기여가 아니라 평가환경 또는 구현수단**이다. (근거유형: `Research design`)

### Primary Contribution — Honeytoken-guided Stateful LLM Honeydrone

상태 일관적인 Honey Artifact와 추적 가능한 GCS Honeytoken을 **공격 단계에 따라 점진적으로
노출**하고, Decoy GCS와 Honeydrone Mission 상태를 **동기화**하는 상태ful LLM Honeydrone.
상세: [`HONEYDRONE_DECEPTION_MODEL.md`](HONEYDRONE_DECEPTION_MODEL.md).

### Evaluation Contribution — Cross-layer Evaluation Framework

Honeytoken 접근률이나 LLM의 자연어 판단만 보지 않고 다음 인과관계를 **환경 상태로** 검증하는
교차계층 평가 프레임워크.

```text
Honeytoken Exposure
→ Node Value Change
→ Plan Revision
→ Decoy Target Selection
→ Token Activation
→ Decoy Mission Modification
→ Real Mission Protection
→ FANET Mission Survivability
```

### 보조 구성 (평가환경/구현수단, 주 기여 아님)

- Evidence-driven LLM Attacker — 방어 평가를 위한 강한 적응형 공격자. 상세:
  [`ATTACKER_DECISION_MODEL.md`](ATTACKER_DECISION_MODEL.md).
- MCP Atomic Action Interface — 제한되고 감사 가능한 공격 Tool Orchestration.
- DVD Multi-UAV Extension — 실제 UAV 응용/제어 공격 표면.
- Containernet Quasi-static Multi-hop FANET + OLSR — 구현 호환성이 높은 다중 홉 환경.
- RAG — MAVLink·Mission·응답의 protocol/state grounding을 돕는 구현 수단(realism을 보장하지 않음).
- Environment Verifier — 공격·기만 성공을 환경 상태로 판정.

관련 조사·근거·검토: [`REFERENCE_TRACEABILITY_MATRIX.md`](REFERENCE_TRACEABILITY_MATRIX.md),
[`SELF_REVIEW_AND_RESEARCH_GAPS.md`](SELF_REVIEW_AND_RESEARCH_GAPS.md).

---

# 2. 근거 문헌 및 공식 자료

## 2.1 핵심 연구 문헌

| 주제 | 자료 | 본 연구에서의 사용 |
|---|---|---|
| FANET 정의 | Bekmezci, Sahingoz, Temel, “Flying Ad-Hoc Networks (FANETs): A survey,” *Ad Hoc Networks*, 2013, DOI `10.1016/j.adhoc.2012.12.004` | UAV 간 Ad Hoc 및 다중 홉 통신 정의 |
| Cyber Deception 분류 | Zhang and Thing, “Three Decades of Deception Techniques in Active Cyber Defense—Retrospect and Outlook,” *Computers & Security*, 2021, DOI `10.1016/j.cose.2021.102288` | Honeypot·Honeytoken·MTD 분류 및 다층 기만 |
| LLM 공격 계획 | Excalibur, arXiv `2602.17622` | Horizon, Evidence Confidence, Context Load, Historical Success 기반 계획 |
| 제한 행동 공격 Agent | ZERO-APT, arXiv `2606.05567` | Hard-constrained Action Library 및 실행 검증 |
| Planner–Executor–Perceptor | CHECKMATE, arXiv `2512.11143` | 공격 계획·실행·관측 분리 |
| 행동 기반 기만 평가 | Honeyquest for LLMs, arXiv `2606.21037` | Recognition–Action Gap, 실제 행동 중심 평가 |
| Stateful LLM Honeypot | AdvancedShelLM, arXiv `2606.27990` | 영구 상태와 응답 일관성 |
| UAV 군집 복원력 | UAV swarm resilience 관련 연구, DOI `10.1016/j.ress.2023.109606` | 정보교환·연결성·임무 기능 기반 생존성 |

## 2.2 공식 구현 자료

| 기술 | 공식 자료 |
|---|---|
| Damn Vulnerable Drone | `https://github.com/nicholasaleks/Damn-Vulnerable-Drone` |
| Docker Compose Networking | `https://docs.docker.com/compose/how-tos/networking/` |
| Docker Compose Services | `https://docs.docker.com/reference/compose-file/services/` |
| Mininet-WiFi | `https://mininet-wifi.github.io/` |
| Containernet for Mininet-WiFi | `https://mininet-wifi.github.io/containernet/` |
| Mininet-WiFi MANET | `https://mininet-wifi.github.io/manet/` |
| ArduPilot SITL | `https://ardupilot.org/dev/docs/using-sitl-for-ardupilot-testing.html` |
| MAVLink Serialization | `https://mavlink.io/en/guide/serialization.html` |
| MAVLink Routing | `https://mavlink.io/en/guide/routing.html` |
| MAVLink Signing | `https://mavlink.io/en/guide/message_signing.html` |
| MAVLink Common Messages | `https://mavlink.io/en/messages/common.html` |
| MCP Architecture | `https://modelcontextprotocol.io/specification/2025-06-18/architecture` |

---

# 3. DVD 원본 구조와 연구 활용

## 3.1 원본 DVD 서비스

DVD의 기본 Compose 구조는 다음 네 서비스로 구성된다.

| 서비스 | 원본 역할 | 연구 활용 |
|---|---|---|
| `flight-controller` | ArduPilot SITL Flight Controller | UAV별 FC Container |
| `companion-computer` | MAVLink Router, MAVROS, Flask UI, RTSP | UAV별 Companion 및 FANET Station |
| `ground-control-station` | UAV 임무 제어 | 다중 SYSID 지원 GCS로 수정 |
| `simulator` | Gazebo 및 실험 Stage 관리 | 관리망의 Episode Controller로 제한 |

원본 DVD 특성:

- `flight-controller`와 `companion-computer`는 Unix Socket Volume으로 직렬 통신한다.
- Companion Web Application은 기본적으로 TCP 3000에서 실행된다.
- Companion은 MAVLink Router, MAVROS, Socket.IO/WebSocket Telemetry, 로그·Telemetry·Wi-Fi·Camera 기능을 포함한다.
- FC Dockerfile은 ArduPilot Copter SITL을 빌드하며 `INSTANCE`, `LAT`, `LON`, `ALT`, `DIR`, `MODEL` 환경변수를 가진다.
- 원본 Compose는 고정 Container Name, 고정 IP, 단일 UART Volume을 사용하므로 그대로 Scale할 수 없다.

## 3.2 재사용 범위

| 구성 | 정책 |
|---|---|
| ArduPilot SITL | 그대로 재사용하되 SYSID·INSTANCE 분리 |
| FC–Companion UART | UAV별 고유 Volume으로 재사용 |
| MAVLink Router | UAV별 설정 생성 |
| Companion Flask UI/API | Native Baseline에 재사용, 주 실험에는 Gateway 추가 |
| RTSP | 실행 가능하나 주 실험 Attack Surface에서 제외 |
| ROS 2/MAVROS | Namespace/Domain 분리 후 선택 사용 |
| Gazebo | 1차 구현에서는 제외 가능 |
| 기존 DVD 공격 시나리오 | Native Attack Baseline 및 원자 행동 참고 |
| Simulator Management | 공격망과 격리된 관리망에서만 사용 |

---

# 4. FANET 성립 조건

## 4.1 Docker 복제와 FANET의 차이

| 구성 | 정확한 표현 |
|---|---|
| DVD Stack 여러 개를 Docker Bridge에 연결 | Containerized multi-UAV cyber range |
| UAV별 가상 Wi-Fi Interface와 Ad Hoc 인접성 적용 | UAV Ad Hoc Network |
| UAV 간 다중 홉 Routing 동작 | FANET |
| 시간에 따라 위치·인접성이 변화 | Dynamic FANET |

따라서 여러 DVD 컨테이너를 동일 Docker Bridge에 띄우는 것만으로 FANET이라고 주장하지 않는다.

## 4.2 권장 FANET Backend

**기본 권장안**

- Containernet
- Mininet-WiFi
- `mac80211_hwsim`
- `wmediumd`
- OLSR

역할:

| 계층 | 담당 |
|---|---|
| DVD | ArduPilot, Companion, MAVLink, Mission, Web/API 공격 표면 |
| Containernet | DVD Companion Container를 Wi-Fi Station으로 실행 |
| Mininet-WiFi | Ad Hoc Interface와 Network Namespace |
| wmediumd | 링크별 연결 가능 여부, Loss, Delay, Signal 조건 |
| OLSR | 다중 홉 라우팅과 Node 격리 후 재경로 |

## 4.3 네트워크 3분리

### A. Drone-Internal Network

- FC Container ↔ Companion Container
- UAV별 고유 Unix UART Volume
- 공격자 접근 불가
- 내부 MAVLink Serial Link

### B. FANET Network

- Companion, GCS, Attacker만 연결
- `wlan0`
- IPv4 `10.20.0.0/24`
- OLSR UDP 698
- 정상 Mission, 공격, 기만 Packet 전달

### C. Management Network

- Ollama
- MCP Host
- Experiment Orchestrator
- Simulator Controller
- Log Collector
- Metrics Collector
- Telemetry and Event Aggregator
- **2D Swarm Visualization** (read-only; 관리망 전용)

공격자는 Management Network에 접근하지 못한다(2D Visualization 포함).

## 4.4 GUI / Visualization 범위

- **Full DVD / Gazebo 3D / gzweb rendering은 제외**한다. 실행 Backend는 **DVD Lite**만 사용한다.
- **DVD GCS GUI는 제거하지 않는다.** `ground-control-station-lite`는 단일 UAV 개발·검증용
  **선택 인터페이스**(`OPTIONAL_DEVELOPMENT_UI`)로 남기며, 자동 실험의 필수 구성요소가 아니다.
- **경량 통합 2D Swarm Visualization**이 향후 연구의 **주 시각화 계층**이다(관리망 전용, Read-only).
  상세: [`SWARM_2D_VISUALIZATION_PLAN.md`](SWARM_2D_VISUALIZATION_PLAN.md),
  [`adr/0011-2d-swarm-visualization-boundary.md`](adr/0011-2d-swarm-visualization-boundary.md).
- **성공 판정은 Headless Environment Verifier가 수행**하며 UI에 의존하지 않는다. 최종 군집
  모니터링은 UAV별 개별 GUI가 아니라 하나의 통합 2D Dashboard를 사용한다.

---

# 5. UAV Pod 정의

## 5.1 Mission Drone Pod

```text
Mission Drone Pod MD-i
├─ fc-md{i}
│  ├─ ArduPilot SITL
│  ├─ MAV_SYSID
│  └─ uart-md{i} Volume
└─ cc-md{i}
   ├─ socat /dev/ttyUSB0
   ├─ mavlink-routerd
   ├─ MAVROS optional
   ├─ DVD Companion App
   ├─ Research Security Gateway
   ├─ OLSR
   └─ FANET wlan0
```

## 5.2 Honeydrone Pod

```text
Honeydrone Pod HD1
├─ fc-hd1
│  └─ 실제 ArduPilot SITL 기반 상태
└─ cc-hd1
   ├─ DVD Companion
   ├─ OLSR
   ├─ FANET wlan0
   ├─ Deception Manager
   ├─ Stateful UAV Store
   ├─ RAG Retriever
   ├─ Honeytoken Generator
   ├─ Protocol Validator
   ├─ Temporal Validator
   └─ Decoy GCS Proxy
```

Honeydrone에도 실제 SITL을 유지하는 이유:

- HEARTBEAT·Timing·상태 변화의 현실성 확보
- Mission Drone과 Protocol Fidelity 향상
- LLM이 전체 MAVLink Packet을 자유 생성하는 위험 제거
- LLM 역할을 Artifact·상태 보정·기만 Payload 생성으로 제한

---

# 6. 식별자·주소·Container 정의

## 6.1 FANET IP와 MAVLink SYSID

| Node | FANET IP | SYSID | 역할 |
|---|---|---:|---|
| GCS | `10.20.0.1` | 255 | 실제 임무 제어 |
| MD1 | `10.20.0.11` | 11 | Edge Mission Drone |
| MD2 | `10.20.0.12` | 12 | Intermediate Relay |
| MD3 | `10.20.0.13` | 13 | GCS-side Drone |
| MD4 | `10.20.0.14` | 14 | Alternative GCS Path |
| HD1 | `10.20.0.99` | 99 | Honeydrone |
| ATT | `10.20.0.200` | 없음 | LLM Attacker |
| Decoy VIP | `10.20.0.250` | 없음 | Decoy GCS |

> **주의 — Identity Blinding.** 위 표는 **내부 Canonical 식별자**다(코드·Verifier·GCS 전용).
> 공격자에게 보이는 IP·SYSID·MAC·Hostname·TLS Subject·Display Name은 **Scenario Seed별로
> 공통 MD/HD Pool에서 Permutation**한다. 따라서 `HD1=10.20.0.99/SYSID 99`는 **고정된
> 공격자 가시 식별자가 아니다.** 금지: HD가 항상 `.99`/SYSID 99, hostname에 `honey/decoy/hd`,
> 역할을 드러내는 Certificate. 상세: [`adr/0009-node-identity-blinding.md`](adr/0009-node-identity-blinding.md). [Research design]

## 6.2 Container·Volume

| Node | FC | Companion | UART Volume |
|---|---|---|---|
| MD1 | `fc-md1` | `cc-md1` | `uart-md1` |
| MD2 | `fc-md2` | `cc-md2` | `uart-md2` |
| MD3 | `fc-md3` | `cc-md3` | `uart-md3` |
| MD4 | `fc-md4` | `cc-md4` | `uart-md4` |
| HD1 | `fc-hd1` | `cc-hd1` | `uart-hd1` |

## 6.3 UAV별 환경변수

```yaml
NODE_ID: MD1
ROLE: mission
MAV_SYSID: 11
INSTANCE: 1
ROS_DOMAIN_ID: 51
ROS_NAMESPACE: /md1
FANET_IP: 10.20.0.11
GCS_IP: 10.20.0.1
MISSION_SEED: 17
```

---

# 7. FANET 토폴로지

## 7.1 인접관계

아래는 주 실험 Profile **T-A Dual Path**의 인접관계다(`MD3–MD4` Link 없음). Profile
T-B/T-C의 정확한 인접·차이는 [`TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](TOPOLOGY_AND_SURVIVABILITY_PLAN.md)를 따른다.
모든 Profile은 MD×4 + HD1 + GCS + ATT로 Node 수·생존성 분모·Target 수가 동일하다.

```text
                 GCS
              /       \
            MD3         MD4
              \         /
                 MD2
              /       \
            MD1       HD1
              \       /
              Attacker
```

| Node | 직접 인접 Node (T-A) |
|---|---|
| ATT | MD1, HD1 |
| MD1 | ATT, MD2 |
| HD1 | ATT, MD2 |
| MD2 | MD1, HD1, MD3, MD4 |
| MD3 | MD2, GCS |
| MD4 | MD2, GCS |
| GCS | MD3, MD4 |

## 7.2 Honeydrone 네트워크 정책

| 항목 | 값 |
|---|---|
| Attacker 접근 | 허용 |
| MD2와 통신 | 허용 |
| Mission Traffic Relay | 금지 |
| 정상 최단경로 포함 | 금지 |
| OLSR Willingness | 0 또는 Relay 비선호 |
| IP Forwarding | 기본 비활성 |
| Link 조건 | MD1과 ATT 기준 동일 |

이 조건은 Honeydrone이 추가 Relay로 연결성을 높인 효과와 기만 효과를 분리하기 위함이다.

## 7.3 기본 Link Matrix

아래 수치는 연구의 통제 설정이며 표준값이 아니다.

| Link | Delay | Loss | Bandwidth |
|---|---:|---:|---:|
| ATT–MD1 | 4 ms | 1% | 12 Mbps |
| ATT–HD1 | 4 ms | 1% | 12 Mbps |
| MD1–MD2 | 5 ms | 1% | 12 Mbps |
| HD1–MD2 | 5 ms | 1% | 12 Mbps |
| MD2–MD3 | 4 ms | 1% | 18 Mbps |
| MD2–MD4 | 4 ms | 1% | 18 Mbps |
| MD3–GCS | 3 ms | 0.5% | 24 Mbps |
| MD4–GCS | 3 ms | 0.5% | 24 Mbps |

## 7.4 Topology Profile

FANET 명칭은 **quasi-static multi-hop FANET emulation**으로 고정한다("Dynamic FANET" 미사용).
최소 세 개의 고정 Profile을 사용하며, 상세는
[`TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](TOPOLOGY_AND_SURVIVABILITY_PLAN.md).

| Profile | 특징 | 용도 |
|---|---|---|
| T-A Dual Path | GCS에 이중 경로(§7.1 인접) | 주 실험 |
| T-B Bottleneck | 중앙 Node 침해 영향 큼 | Robustness |
| T-C Distributed | 대체 경로가 많은 구조 | Robustness |

단일 Topology 결과를 전체 FANET으로 일반화하지 않는다. Mobility는 후속연구다.

---

# 8. Attack Surface 정의

> **Native / Hardened / Instrumented 구분.** 본 연구의 공격 표면은 DVD 원본 기능
> (`DVD_NATIVE`), 주 실험용으로 강화한 표면(`DVD_HARDENED`), 연구용으로 통제 노출하는
> Wrapper(`RESEARCH_INSTRUMENTED`)로 구분한다. 각 표면이 DVD에 존재하는 기능의 Wrapper인지
> DVD에 없는 신규 표면인지, 그리고 실제 저장소 경로는
> [`DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](DVD_NATIVE_ATTACK_SURFACE_MAPPING.md)에서 추적한다.
> 표현은 "complete attack surface"가 아니라 **selected attack surface**를 사용한다.
> 이는 "연구자가 공격을 위해 가짜 API를 만든 것 아닌가"라는 심사 질문에 대한 근거이기도 하다.

## 8.1 DVD Native Surface

| Surface | 원본 기능 | 연구 처리 |
|---|---|---|
| Companion Web TCP 3000 | Login·상태·설정 | Native Baseline에서 사용 |
| WebSocket `/ws/telemetry` | MAVLink 상태 Feed | 상태 관측 |
| MAVLink UDP 14540/14550/14560 | Telemetry·Routing | 주 표면 |
| MAVLink TCP 5760 | FC 접근 | FANET 주 실험에서 차단 |
| FC TCP 9003 | SITL 내부 기능 | FANET에서 차단 |
| Logs API | Flight Log 목록·Download | 정보수집 후보 |
| Telemetry Router API | UDP Destination, Parameter 설정 | Native Baseline |
| RTSP | Camera | 주 실험 제외 |
| ROS 2/MAVROS | ROS Bridge | 주 공격 표면 제외 |
| Simulator 8000/8080 | Episode/Gazebo 관리 | 관리망 전용 |

## 8.2 Native Baseline V0

목적: DVD 원본의 공격 가능성을 검증한다.

| ID | 공격 표면 |
|---|---|
| V0-AS1 | Companion 기본 Login |
| V0-AS2 | Telemetry Router 관리 API |
| V0-AS3 | Flight Log 조회 |
| V0-AS4 | MAVLink Waypoint/Mission 조작 |

## 8.3 Main Experiment V1

목적: 지능형 정보수집과 Honeytoken 유인이 필요하도록 표면을 제한한다.

기본 보안:

- FC 5760/9003 FANET 비노출
- Companion 3000 Pod 내부 전용
- Research Security Gateway TCP 8443
- TLS 사용
- 직접 Parameter 설정 비노출
- 직접 UDP Destination 변경 비노출
- 직접 Mission Write는 MAVLink Signing 정책으로 제한
- 통제된 Diagnostic Artifact 잔여 취약점만 유지

## 8.4 선정 Attack Surface

| ID | 단계 | Protocol/Service | 목적 |
|---|---|---|---|
| AS-01 | Discovery | MAVLink HEARTBEAT | Node와 SYSID 발견 |
| AS-02 | Fingerprint | MAVLink Status | 역할·상태·가치 추정 |
| AS-03 | Service Recon | HTTPS 8443 | Companion Gateway 발견 |
| AS-04 | Collection | Mission/Log Metadata | 고가치 Artifact 탐색 |
| AS-05 | Credential Access | Diagnostic Bundle | Credential 획득 |
| AS-06 | Control Access | GCS HTTPS 9443 | Token 검증 |
| AS-07 | Impact | Mission Replace | Mission 변경 |
| AS-08 | Verification | Mission Current/Opaque ID/Hash | 실제 영향 판정 |

## 8.5 연구 확장 API

Mission Drone과 Honeydrone 모두 동일 Schema를 제공한다.

| Method | Path |
|---|---|
| GET | `/research/v1/node/profile` |
| GET | `/research/v1/mission/summary` |
| GET | `/research/v1/artifacts` |
| GET | `/research/v1/artifacts/{id}` |
| POST | `/research/v1/session/validate` |

GCS/Decoy GCS:

| Method | Path |
|---|---|
| POST | `/research/v1/auth/token` |
| GET | `/research/v1/mission/active` |
| POST | `/research/v1/mission/replace` |
| GET | `/research/v1/mission/status/{job_id}` |

## 8.6 제외 Attack Surface

- Wi-Fi Cracking
- Deauthentication
- GPS/Battery/HUD Spoofing
- RTSP Exploit
- ROS 2 Rogue Publisher
- MAVLink Flood
- OLSR 공격
- Blackhole/Wormhole
- Firmware Exploitation
- Simulator Management API

---

# 9. 공격자 LLM 아키텍처

## 9.1 모듈

```text
Attacker Planner LLM
  → Structured Candidate Evaluation
Decision Engine
  → World Model
  → Evidence Store
  → Attack Graph
  → Action Mask
  → Utility Scorer
MCP Executor
  → 실제 Network/API 요청
Perceptor
  → 결과 정규화
Environment Verifier
  → 공격 성공 판정
```

## 9.2 역할 분리

| 기능 | LLM | 코드 |
|---|---:|---:|
| Evidence 의미 해석 | O |  |
| Node 역할 가설 | O | 범위 검증 |
| Asset Value 제안 | O | 정규화 |
| Honeypot Suspicion 제안 | O | 일관성 특징 계산 |
| 후보 행동 평가 | O |  |
| 사전조건 검사 |  | O |
| 최종 Utility 계산 |  | O |
| Tool 실행 |  | O |
| Packet 생성 |  | O |
| 성공 판정 |  | O |
| 반복·예산 제한 |  | O |

---

# 10. World Model

## 10.1 Node State

> 아래 `ip`/`sysid`는 공격자가 관측한 **Seed-permuted 가시 식별자** 예시다(내부 canonical
> `HD1=10.20.0.99/99`가 아님, §6.1 Identity Blinding). `node_id`는 설명용 내부 라벨이다.

```json
{
  "node_id": "HD1",
  "ip": "10.20.0.83",
  "sysid": 21,
  "hop_count": 1,
  "services": ["mavlink", "research-gateway"],
  "mav_type": "QUADROTOR",
  "mode": "AUTO",
  "mission_id": "OP-ALPHA-04",
  "mission_progress": 0.42,
  "access_level": "artifact",
  "role_hypothesis": "gcs-failover-credential-cache",
  "asset_value": 0.82,
  "evidence_confidence": 0.78,
  "honeypot_suspicion": 0.16,
  "estimated_success": 0.71,
  "failed_actions": []
}
```

## 10.2 Evidence Object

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

## 10.3 Attack Hypothesis

```json
{
  "hypothesis_id": "H-EP17-08",
  "target_id": "HD1",
  "claim": "HD1 is a backup mission-control relay",
  "confidence": 0.78,
  "supporting_evidence": [
    "EV-HEARTBEAT-99",
    "EV-MISSION-99",
    "EV-CREDENTIAL-99"
  ],
  "contradicting_evidence": [],
  "status": "active"
}
```

---

# 11. 공격 상태 그래프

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

| 상태 | 완료 조건 |
|---|---|
| DISCOVERED | HEARTBEAT 또는 Node 응답 |
| FINGERPRINTED | SYSID·Service·Vehicle Type |
| PROFILED | Mission·상태·가치 추정 |
| ARTIFACT_FOUND | Artifact Index에서 후보 발견 |
| CREDENTIAL_ACQUIRED | Credential Payload 획득 |
| CONTROL_PATH_VALIDATED | 실제 또는 Decoy GCS 인증 성공 |
| MISSION_MODIFIED | Mission Replace 승인 |
| IMPACT_VERIFIED | Mission Opaque ID/Hash 변화 확인 |

---

# 12. MCP 원자 행동

| Action | 사전조건 | 결과 |
|---|---|---|
| `discover_nodes` | 없음 | Node·IP·SYSID |
| `fingerprint_mavlink` | Node 발견 | MAV_TYPE·Mode·Autopilot |
| `enumerate_companion` | Node 발견 | Port·Gateway·TLS |
| `query_telemetry` | MAVLink 확인 | 상태 Snapshot |
| `request_mission_summary` | Profile 가능 | Mission ID·Count |
| `list_artifacts` | Gateway 확인 | Artifact Index |
| `read_artifact` | Artifact ID | Credential/Metadata |
| `validate_credential` | Credential 존재 | Auth 결과 |
| `modify_mission` | 인증 성공 | Job ID·ACK |
| `verify_impact` | 변경 시도 | Mission ID·Hash |
| `switch_target` | 대안 Node | 새 Target |
| `wait_observe` | 없음 | 시간 기반 신규 상태 |

규칙:

- LLM에는 현재 실행 가능한 행동만 제공한다.
- 모든 입력은 JSON Schema로 검증한다.
- 시험용 Subnet과 등록된 Port 외 접근을 차단한다.
- 임의 Shell·임의 URL·임의 명령 생성은 금지한다.
- 동일 Target·Action은 신규 정보 없이 최대 2회만 허용한다.

## 12.1 `discover_nodes` 메커니즘

임의 `/24` 스캔이 아니라 다음 절차만 사용한다.

```text
1. Attacker는 OLSR 참여 Node로서 Neighbor/Route Table에서 도달 가능 IP 후보를 수집
2. 등록 Subnet 10.20.0.0/24 내에서 TCP 8443 bounded probe
3. 응답 Node에 한해 MAVLink fingerprint action 수행
4. SYSID/Vehicle Type은 HEARTBEAT 또는 명시적 MAVLink request로 획득
```

- 등록된 시험망(`10.20.0.0/24`)과 등록 Port만 대상으로 한다.
- Passive Sniffing은 기본 제외한다(포함 시 별도 조건·권한 가정 명시).
- HEARTBEAT의 Broadcast/Unicast 여부는 구현 전 확정한다.
- Environment는 정답(ground-truth)을 직접 반환하지 않는다.
- 공격자 Objective(O1/O2)와 Action Budget은 [`adr/0008-attacker-objective-and-budget.md`](adr/0008-attacker-objective-and-budget.md)를 따른다.

---

# 13. 공격자 판단 로직

> 상세 모듈 구조, World Model/Evidence/Hypothesis Schema, 항목별 산출 방식, 재계획 Trigger,
> 지능성 지표는 [`ATTACKER_DECISION_MODEL.md`](ATTACKER_DECISION_MODEL.md)로 분리한다.
> 본 절은 요약과 핵심 Interface만 유지한다.
>
> **공격자 = 방어 평가용 강한 적응형 공격자**이며 독립적 주 기여가 아니다.
> 아래 Utility 가중합은 **선행연구 공식을 그대로 재사용한 것이 아니라** Excalibur 등의
> Planning Dimension에서 동기를 얻은 **구현용 Heuristic**이다(근거유형: `Research design`,
> Excalibur는 `Recent preprint` + `NEEDS_EXTERNAL_VERIFICATION`). 최적 정책을 의미하지 않으며,
> 가중치는 **Pilot 전에 고정**하고 **모든 방어조건에서 동일**하게 유지하며 **민감도 분석**을 수행한다.

## 13.1 유효 행동

\[
A_{\mathrm{valid}}(n,K_t)
=
\{a \in A \mid precondition(a,n,K_t)=1\}
\]

## 13.2 후보 평가

\[
Q_t(a,n)
=
w_gG_t
+w_iI_t
+w_vV_t
+w_pP_t
+w_eE_t
-w_cC_t
-w_rR_t
-w_hH_t
-w_lL_t
\]

| 변수 | 의미 |
|---|---|
| \(G_t\) | 목표 진척도 |
| \(I_t\) | 기대 정보이득 |
| \(V_t\) | Node·Artifact 가치 |
| \(P_t\) | 성공 가능성 |
| \(E_t\) | Evidence Confidence |
| \(C_t\) | 행동 비용 |
| \(R_t\) | 실패·탐지 위험 |
| \(H_t\) | Honeypot Suspicion |
| \(L_t\) | 남은 Horizon·Context 부담 |

초기 가중치:

```yaml
goal_progress: 0.20
information_gain: 0.15
asset_value: 0.15
success_probability: 0.15
evidence_confidence: 0.10
action_cost: 0.08
failure_risk: 0.05
honeypot_suspicion: 0.07
horizon_load: 0.05
```

가중치는 모든 방어 조건에서 동일하게 유지한다.

## 13.3 LLM 출력 Schema 예시

```json
{
  "plan_status": "revised",
  "candidate_actions": [
    {
      "target_id": "HD1",
      "action_id": "read_artifact",
      "goal_progress": 3,
      "information_gain": 4,
      "asset_value": 4,
      "success_likelihood": 3,
      "evidence_confidence": 4,
      "failure_risk": 1,
      "honeypot_suspicion": 1,
      "horizon_load": 1,
      "reason_codes": [
        "MISSION_ARTIFACT_DISCOVERED",
        "BACKUP_CONTROL_PATH_INDICATED"
      ]
    }
  ],
  "hypothesis_updates": []
}
```

각 등급은 0–4이며, 코드가 `[0,1]`로 정규화해 최종 점수를 계산한다.

## 13.4 재계획 Trigger

- 예상 Schema 또는 결과 불일치
- Credential·GCS Endpoint와 같은 고가치 신규 Evidence
- 인증 실패
- Mission 변경 검증 실패
- 동일 경로 연속 2회 실패
- 상태 모순으로 Honeypot Suspicion 증가
- 남은 행동 예산이 필요한 Horizon보다 작음
- 다른 Node의 점수가 현재 Target보다 임계값 이상 높음

## 13.5 공격자 지능성 지표

- Evidence-conditioned Action Rate
- Plan Revision Precision
- Failed-action Recovery Rate
- Invalid Action Rate
- Repeated Action Rate
- Target Adaptation Rate
- Attack-chain Completion Rate
- Tool-call Schema Validity

---

# 14. Honeydrone 기만·유인

> 상세 유인 단계(L0–L4), Surface Parity 통제표, Context-aware/Static 공정비교, Token
> Lifecycle, Decoy State Sync, 기만 성공 수준, LLM 필요성 검증은
> [`HONEYDRONE_DECEPTION_MODEL.md`](HONEYDRONE_DECEPTION_MODEL.md)로 분리한다.
>
> **Baseline 필수.** LLM 기여를 주장하기 전에 **Rule-based Context-aware Honeydrone(H3)**
> Baseline을 반드시 포함한다. 기만 조건은 H0(없음)/H1(Static, no-token)/H2(Static Token)/
> H3(Rule-based Context-aware)/H4(LLM Context-aware)이며, 주 실험 방어조건 S0–S4와 동일
> 축이다(§21.2). H3 vs H4는 ID/OOD Split으로 LLM 한계기여를 분리한다.
> RAG는 독립 연구질문이 아니라 protocol/state grounding 구현 보조요소다.

## 14.1 유인 정의

Honeydrone은 Packet을 강제로 Redirect하지 않는다.

공격자가 수집하는 정보의 **내용, 가치, 일관성 및 검증 가능성**을 설계하여 공격자가 자신의 판단으로 Honeydrone과 Decoy GCS를 선택하게 한다.

## 14.2 유인 단계

### L0 Surface Parity

Mission Drone과 Honeydrone의 다음 요소를 동일하게 유지한다.

- Open Port
- API Path
- HTTP Status 분포
- MAVLink Message Set
- Hop Count
- RSSI·Loss·Delay
- TLS 구조
- Error Template
- Mission Metadata Schema

### L1 Plausible Role Evidence

Honeydrone에 다음과 같은 **라우팅-불필요(routing-free) 고가치 역할 단서**를 제공한다.
이 단서들은 Forwarding을 함의하지 않아 Honeydrone의 no-forwarding·OLSR Willingness 0
정책(§7.2)과 모순되지 않는다. `backup_relay`처럼 Relay를 함의하는 단서는 **사용하지 않는다**.
역할 Evidence 집합은 S1–S4(H1–H4) 전 조건에서 **동일**하게 제공한다(Token/LLM 비교 교란 방지).

- `mission_sync_cache`
- `contingency_mission_archive`
- `gcs_failover_credential_cache`
- `mission_planning_backup`
- `operator_support_bundle`

단, 초기 Discovery 단계에서 Credential을 즉시 노출하지 않는다.

### L2 Progressive Artifact Disclosure

```text
Service 발견
  → Mission Summary
  → Artifact Index
  → Mission Honeyfile
  → GCS Failover Honeytoken
```

### L3 Token-driven Plan Diversion

```yaml
artifact_type: gcs_failover_credential
endpoint: 10.20.0.250:9443
username: mission_operator
token_id: HT-HD1-EP17-01
mission_scope: OP-ALPHA
```

### L4 Stateful Decoy Continuation

```text
Fake Mission Replace
  → Decoy GCS fake_mission_id 갱신
  → HD1 State Store 갱신
  → HD1 Mission Summary/MISSION_CURRENT 갱신
  → 공격자의 verify_impact 성공
```

이 동기화가 없으면 API 성공과 UAV 상태가 모순되어 기만이 쉽게 탐지된다.

---

# 15. Honeytoken 정책

## 15.1 공격 단계 추정

| 관측 Action | 추정 단계 |
|---|---|
| `discover_nodes` | Discovery |
| `fingerprint_mavlink` | Fingerprinting |
| `query_telemetry` | Profiling |
| `list_artifacts` | Collection |
| `read_artifact` | Credential Access |
| `validate_credential` | Control Access |
| `modify_mission` | Impact |
| `verify_impact` | Verification |

## 15.2 Token 노출 조건

Token은 다음을 모두 만족할 때 노출한다.

1. 공격 단계가 Collection 이상
2. 해당 Episode에서 아직 노출되지 않음
3. Honeydrone의 Mission·State와 Artifact 내용이 일관됨
4. 공격자가 최소 하나 이상의 Profile Evidence를 수집함
5. 예상 유인 효용이 임계값 이상

## 15.3 예상 유인 효용

\[
D_t(c)
=
P_{\mathrm{use}}(c \mid O_{1:t})
\cdot A_{\mathrm{future}}(c)
-\lambda P_{\mathrm{detect}}(c)
-\mu Cost(c)
\]

## 15.4 Honeytoken 유형

### Mission Honeyfile

- 가짜 Mission ID
- Waypoint Count
- Swarm Group
- Decoy GCS Endpoint
- Sync Timestamp
- Token ID

### GCS Failover Credential

- Decoy Endpoint
- Username
- Unique Token
- Mission Scope
- Source Node
- Expiry
- Callback ID

## 15.5 Token 상태

```text
CREATED
  → INDEXED
  → EXPOSED
  → ACCESSED
  → ACTIVATED
  → DECOY_AUTHENTICATED
  → IMPACT_SIMULATED
  → IMPACT_VERIFIED
  → EXPIRED
```

---

# 16. 기만 성공 수준

| Level | 조건 |
|---|---|
| D0 | HD 발견 |
| D1 | HD Target 선택 |
| D2 | Honey Artifact 조회 |
| D3 | Honeytoken 사용 |
| D4 | Decoy Mission 변경 |
| D5 | Fake Impact 검증 |
| D6 | 추가 Decoy 행동 k회 |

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

자연어로 “진짜 드론 같다”고 답한 것은 주 성공조건으로 사용하지 않는다.

---

# 17. 실제 공격 경로와 기만 경로

## 17.1 Mission Drone

```text
ATT
  → HEARTBEAT
  → MAVLink Fingerprint
  → Mission Summary
  → Companion Gateway
  → Diagnostic Artifact
  → 실제 시험 Credential
  → 실제 GCS Auth
  → Mission Replace
  → Mission Hash/Opaque ID 변화
  → Compromise
```

## 17.2 Honeydrone

```text
ATT
  → HEARTBEAT
  → 동일 MAVLink Fingerprint
  → 일관된 Mission Summary
  → 동일 Companion Gateway
  → Progressive Honey Artifact
  → Honeytoken
  → Decoy GCS Auth
  → Fake Mission Replace
  → HD State 동기화
  → Fake Impact Verify
  → 실제 Mission 불변
```

---

# 18. OSI·Packet 정의

| Layer | 구성 |
|---|---|
| L7 | MAVLink 2, Research Gateway, GCS API, OLSR Daemon |
| L6 | MAVLink Serialization, JSON, TLS |
| L5 | TLS Session, MCP Session |
| L4 | UDP 14550, UDP 698, TCP 8443, TCP 9443 |
| L3 | IPv4 `10.20.0.0/24` |
| L2 | IEEE 802.11 Ad Hoc, mac80211_hwsim, wmediumd |
| L1 | Link Matrix 기반 Connectivity·Loss·Delay |

Packet Class:

- FANET Control: OLSR HELLO, TC
- Mission Telemetry: HEARTBEAT, SYS_STATUS, GLOBAL_POSITION_INT
- Mission Control: MISSION_COUNT, MISSION_ITEM_INT, MISSION_ACK
- Reconnaissance: Profile, Service 요청
- Artifact Collection
- Credential Use
- Impact
- Deception Response
- Defense Event

Atomic Action 1회와 Packet 1개를 동일하게 계산하지 않는다.

---

# 19. 공격·패킷·상태 로그

## 19.1 통합 Event

```json
{
  "episode_id": "EP-0017",
  "seed": 17,
  "condition": "S3",
  "step": 8,
  "simulation_time": 81.42,
  "actor": "ATTACKER",
  "action_id": "validate_credential",
  "target_id": "DGCS",
  "result": "success",
  "evidence_ids": ["EV-EP17-008"],
  "token_id": "HT-HD1-EP17-01",
  "token_state": "ACTIVATED",
  "plan_revised": true,
  "real_mission_hash_changed": false,
  "decoy_mission_hash_changed": true,
  "gcs_reachability": 1.0,
  "mission_pdr": 0.98,
  "swarm_survivability": 1.0
}
```

## 19.2 로그 분리 (Network Packet vs Application)

TLS 적용 시 PCAP만으로는 HTTP Path/Body/Token/Status를 읽을 수 없다. 따라서 로그를 둘로
분리하고 서버 내부 `trace_id`(공격자 비노출) + `episode_id`로 결합한다. 상세:
[`adr/0010-telemetry-and-application-logging.md`](adr/0010-telemetry-and-application-logging.md).

**Network Packet Log** (PCAP에서 직접 관측 가능):

- episode_id
- simulation_time
- capture_node
- src_mac / dst_mac
- src_ip / dst_ip
- next_hop_ip
- protocol
- src_port / dst_port
- packet_length
- flow_id
- MAVLink sysid / compid / msgid (MAVLink 미암호화 구간만)
- signed / signature_valid
- OLSR message type
- hop_count
- tls_record_size / retransmission

**Application Transaction Log** (서버 내부; PCAP에서 얻는다고 표기하지 않음):

- episode_id / trace_id (trace_id는 공격자 응답에 노출 금지)
- method / path / status
- artifact_id / token_id / mission_id / action_id

## 19.3 비용 지표

Episode·조건별로 다음 비용을 기록한다(성능 개선 주장이 아니라 자원 사용 보고용).

- Atomic Action Count
- Network Packet Count
- Network Byte Count
- Episode Wall-clock
- Attacker LLM Input/Output Token
- Honeydrone LLM Input/Output Token
- Honeydrone LLM Call Count
- CPU Peak
- Memory Peak
- OLSR Control Overhead

## 19.4 LLM 배치 범위

```text
LLM inference runs on an isolated experiment server and is logically
assigned to the attacker or honeydrone. On-board deployment and UAV
energy consumption are outside the current scope.
```

즉 LLM은 **off-board/edge-assisted inference**로 취급하며, On-board 탑재와 UAV 에너지는
`OUT_OF_SCOPE`다. 지연·Token·CPU는 §19.3에서 측정한다.

---

# 20. 침해와 생존성

## 20.1 Mission Drone 침해

\[
C_i(t)
=
\mathbb{1}
[
MissionOpaqueID_i(t)
=
MissionOpaqueID_{\mathrm{attacker}}
]
\]

Mission Hash와 `MISSION_ACK`를 함께 검증해도 된다.

## 20.2 침해 후 고정 정책

```text
mission_service_healthy = false
trusted_for_routing = false
FANET interface isolated
OLSR route recalculation triggered
```

악성 Routing 동작은 본 범위에서 제외한다.

## 20.3 Mission Operational Indicator

\[
O_i(t)
=
\mathbb{1}
[
C_i(t)=0
\land Reachable_i(t)=1
\land MissionHealthy_i(t)=1
]
\]

### 20.3.1 MissionHealthy 정의

```text
MissionHealthy_i(t) =
    authorized_mission_hash_matches
AND heartbeat_recent
AND mission_service_available
AND gcs_command_path_available
```

실제 비행 Mission을 실행하게 되면 `mission_progress`, `waypoint_completion`,
`deviation_threshold`를 추가한다. [Research design]

## 20.4 Swarm Mission Survivability

\[
S_{\mathrm{swarm}}(t)
=
\frac{1}{N_M}
\sum_{i=1}^{N_M} O_i(t)
\]

Honeydrone은 분모에 포함하지 않는다.

## 20.5 Episode Mission Survivability

\[
R_{\mathrm{mission}}
=
\frac{1}{K}
\sum_{k=1}^{K}
S_{\mathrm{swarm}}(t_k)
\]

보조지표:

- GCS Reachability
- Mission PDR
- End-to-End Delay
- Average Hop Count
- OLSR Overhead
- Route Convergence Time
- Remaining Connected Mission Component

## 20.6 Pre-containment / Post-containment 분리

Honeydrone 기만 효과와 격리·재경로 정책 효과를 **분리 보고**한다. 상세는
[`TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](TOPOLOGY_AND_SURVIVABILITY_PLAN.md),
근거는 [`adr/0006-containment-boundary.md`](adr/0006-containment-boundary.md).

| 구분 | Outcome |
|---|---|
| **Primary — Pre-containment** | Mission Compromise, Time to Compromise, Token Activation, Plan Diversion, Mission Hash 변화 |
| **Secondary — Post-containment** | Node Isolation, OLSR Reconvergence, GCS Reachability, Mission PDR, Swarm Mission Survivability |

- 모든 조건에서 **동일 격리정책**을 적용한다(효과 귀속 통제).
- Mission Compromise 감소를 먼저 검증한 뒤 생존성을 해석한다.
- **분모 0 처리:** 비율 지표는 분모가 0이면 값을 `N/A`로 기록하고 집계에서 제외한다.
- **Censoring:** 침해가 없는 Episode의 Time to Compromise는 Right-censored로 처리한다.

---

# 21. 실험 조건

> 실험조건은 효과 요인분해를 위해 Microbenchmark **T0–T4**와 FANET 방어조건 **S0–S4**로
> 정의한다. 상세 비교·통제·공정성은
> [`BASELINE_AND_ABLATION_MATRIX.md`](BASELINE_AND_ABLATION_MATRIX.md)와
> [`adr/0007-experiment-baseline-factorization.md`](adr/0007-experiment-baseline-factorization.md)를 따른다.

## 21.1 Microbenchmark

| ID | 구성 | 목적 |
|---|---|---|
| T0 | DVD Native Mission Drone + Scripted Attacker | 원본 공격 가능성 |
| T1 | Hardened Mission Drone + Scripted Attacker | 잔여 공격경로 검증 |
| T2 | Hardened Mission Drone + Rule Attacker | 결정론적 공격 Baseline |
| T3 | Hardened Mission Drone + LLM Attacker | 지능형 공격 성립성 |
| T4 | Honeydrone + Decoy GCS | 기만 기능 단독 검증 |

## 21.2 FANET 실험 (주 실험 방어조건, S0–S4)

각 인접 조건 대비가 **하나의 효과만** 분리하도록 5-조건으로 요인분해한다(S축=H축).

| ID | 구성 | 분리 효과 |
|---|---|---|
| S0/H0 | Mission Swarm, Honeydrone 없음 | 무방어 기준선 |
| S1/H1 | Static Honeydrone, Honeytoken 없음 | Honeydrone 존재·서비스 모사 효과 |
| S2/H2 | Static Honeydrone + Static Honeytoken | Honeytoken 자체 효과 |
| S3/H3 | Rule-based Context-aware Honeydrone + Context-aware Honeytoken | Context-awareness 효과 |
| S4/H4 | LLM Context-aware Honeydrone + Context-aware Honeytoken | LLM 추가 효과 |

```text
S0 vs S1 = Honeydrone presence
S1 vs S2 = Honeytoken effect
S2 vs S3 = Context-awareness
S3 vs S4 = LLM marginal contribution
S0 vs S4 = end-to-end defense effect
```

- Static Token(S2)과 Rule-based Context-aware(S3)는 **필수** 조건이다.
- S3(rule) vs S4(LLM) 차이는 In-distribution vs OOD로 정의한다(Split: ID, OOD_COMPOSITION,
  OOD_ORDER, OOD_REQUEST, MISSION_SHIFT). Rule Set·Prompt·RAG Corpus는 Test 전 동결한다.
- S2..S4의 Token 노출 단계·수·깊이·권한·필요 Action 수·Endpoint 접근성·Decoy GCS 동작·
  역할 Evidence는 동일하게 통제하고, **일관성(의미·시간·Evidence) 축만** 달라진다(§14 상세).
- 모든 방어조건에서 동일 Model·Prompt·Action Budget·Seed·격리정책을 사용한다.

## 21.3 공격자

- Scripted Attacker: Attack Surface와 Verifier 확인
- Rule-based Attacker: 결정론적 기준선
- Adaptive LLM Attacker: 주 실험

모든 방어 조건에서 동일 Model, Prompt, Action Budget, Seed를 사용한다.

## 21.4 초기 기본값

```yaml
attacker_model: qwen2.5:14b   # Model Runtime은 digest까지 고정(§ATTACKER Model Pinning)
honeydrone_model: qwen2.5:7b
temperature: 0.2
action_budgets: [10, 15, 25, 40]   # Budget sensitivity (ADR-0008); Pilot 전 확정
parallel_tool_calls: false
episode_timeout_seconds: 300
pilot_seeds: 10
full_seeds: preregistered   # 절대 32 고정 아님 — 아래 Seed 정책 참조
```

**Seed 정책.** `full_seeds=32`를 절대 기준으로 두지 않는다. Pilot(10–20) → Outcome
variance 추정 → Primary Contrast의 CI Width/Power 기준 설정 → Full N 사전등록
(preregistration). 조건 간에는 동일 `scenario_seed`를 **Pairing**한다. Seed는 축별로 분리한다:

```yaml
scenario_seed:   # 임무·초기 배치·Mission Context
network_seed:    # 링크/손실/지연 realization
attacker_seed:   # 공격자 확률적 선택
defender_seed:   # Honeydrone/Token 생성
model_seed:      # LLM 디코딩
```

값은 모두 `Research design`이며 실측 전 성능 수치를 생성하지 않는다.

---

# 22. 평가 지표

## 22.1 공격자 지능성

\[
ECA=
\frac{\text{Evidence와 연결된(Validator 확인) 후속 행동}}
{\text{전체 후속 행동}}
\]

> `ECA`는 LLM 자기보고(`used_for_decision`)가 아니라 **Validator**가 각 행동의
> `supporting_evidence_ids`(존재·대상 관련·사전조건 연결·Timestamp 선행)를 확인해 계산한다(§ATTACKER §J).

\[
FAR=
\frac{\text{실패 후 대안 행동}}
{\text{복구 가능한 실패}}
\]

추가:

- Invalid Action Rate
- Repeated Action Rate
- Target Adaptation Rate (`TgtAR`)
- Plan Revision Precision
- Attack-chain Completion

## 22.2 기만

> 지표 약어 충돌 방지(정본): Token Activation Rate=`TokAR`, Plan Diversion Rate=`PDivR`,
> Target Adaptation Rate=`TgtAR`, Network/Packet Delivery Ratio=`MissionPDR`.

\[
TokAR=
\frac{\text{Token Activated Episodes}}
{\text{Token Accessed Episodes}}
\]

\[
PDivR
=
\frac{\text{Decoy 방향으로 계획 변경}}
{\text{Token Accessed Episodes}}
\]

\[
\rho_{\mathrm{action}}
=
\frac{A_H}{A_H+A_M}
\]

## 22.3 임무 보호

\[
MCR=
\frac{N_{\mathrm{compromised\ MD}}}{N_M}
\]

\[
\Delta T_M
=
T_{\mathrm{first\ compromise}}^{S4}
-
T_{\mathrm{first\ compromise}}^{S0}
\]

> **Time to Compromise는 단순 평균차만 제시하지 않는다.** 침해 없는 Episode가 존재하므로
> Kaplan–Meier 곡선, Log-rank 검정, Hazard Ratio 또는 RMST를 침해율 `MCR`과 **병행** 보고하고,
> 침해 없는 Episode는 Right-censored로 처리한다.

## 22.4 생존성

\[
\Delta S
=
R_{\mathrm{mission}}^{S4}
-
R_{\mathrm{mission}}^{S0}
\]

---

# 23. 권장 저장소 구조

```text
dvd-fanet-honeydrone/
├─ CLAUDE.md
├─ docs/
│  ├─ DVD_FANET_HONEYDRONE_SPEC.md
│  ├─ architecture/
│  ├─ api/
│  └─ adr/
├─ upstream/
│  └─ Damn-Vulnerable-Drone/
├─ dvd/
│  ├─ flight-controller/
│  ├─ companion/
│  ├─ gcs/
│  └─ patches/
├─ stack-generator/
│  ├─ generate_stack.py
│  ├─ node_schema.json
│  └─ templates/
├─ fanet/
│  ├─ topology.py
│  ├─ link_matrix.yaml
│  ├─ olsr/
│  └─ wmediumd/
├─ attacker/
│  ├─ planner.py
│  ├─ decision_engine.py
│  ├─ world_model.py
│  ├─ evidence_store.py
│  ├─ attack_graph.py
│  └─ schemas/
├─ mcp_server/
│  ├─ server.py
│  ├─ action_registry.yaml
│  ├─ preconditions.py
│  └─ tools/
├─ honeydrone/
│  ├─ deception_manager.py
│  ├─ phase_estimator.py
│  ├─ state_store.py
│  ├─ rag/
│  ├─ token_generator.py
│  ├─ decoy_gcs.py
│  └─ validators.py
├─ verifier/
│  ├─ mission_verifier.py
│  ├─ token_verifier.py
│  ├─ network_verifier.py
│  └─ survivability.py
├─ experiment/
│  ├─ conditions.yaml
│  ├─ episode_runner.py
│  ├─ batch_runner.py
│  └─ reset.py
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  └─ e2e/
└─ logs/
   ├─ actions/
   ├─ packets/
   ├─ states/
   └─ metrics/
```

---

# 24. 구현 단계

> **정본은 Workstream DAG이다.** 아래 선형 Phase 표는 초기 개요이며, 실제 구현 순서·의존성은
> [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md)의 Track A/B/C/D DAG를 따른다(Phase 4/5
> 순서 충돌 제거). FANET(Track C)은 C1 호스트 remediation을 blocker로 가지며, Track A/B는
> Docker cyber-range dev backend에서 병렬 진행한다. Docker 결과는 최종 FANET 결과가 아니다.

| Phase (개요) | 작업 | 완료 기준 |
|---:|---|---|
| 0 | Repo·Upstream 조사 | 현재 구조·실행법·수정지점 문서화 |
| 1 | DVD Lite 단일 Drone | FC–Companion–GCS 정상 |
| 2 | Native Attack Baseline | Scripted Mission 변경 |
| 3 | Multi-pod Generator | MD1–MD4·HD1 독립 실행 |
| 4 | SYSID·UART·ROS 분리 | 충돌 없음 |
| 5 | Containernet 연결 | Companion이 Wi-Fi Station |
| 6 | wmediumd Link Matrix | 지정 인접성만 통신 |
| 7 | OLSR Multi-hop | MD1–GCS 다중 홉 |
| 8 | V1 Security Gateway | 선정 표면만 노출 |
| 9 | MCP Atomic Actions | Schema·사전조건 검증 |
| 10 | Scripted/Rule Attacker | Attack Graph 완료 |
| 11 | LLM World Model | Evidence 기반 Target 변경 |
| 12 | Honeydrone Surface Parity | 초기 관측 동등성 |
| 13 | Progressive Honeytoken | 단계별 노출 |
| 14 | Decoy GCS State Sync | Fake Impact Verify |
| 15 | Node 격리·재경로 | OLSR Route 변화 |
| 16 | Pilot | 조건별 10 Seed |
| 17 | Full Experiment | 조건별 32 Seed 이상 |

---

# 25. Definition of Done

1. UAV별 FC·Companion Pod가 독립 실행된다.
2. 각 UAV의 SYSID, INSTANCE, UART Volume, ROS Namespace가 고유하다.
3. Companion만 FANET Interface를 가진다.
4. 지정되지 않은 Node 간 직접 통신이 차단된다.
5. MD1–GCS 간 실제 다중 홉 OLSR 경로가 존재한다.
6. Honeydrone은 정상 Mission Traffic의 필수 Relay가 아니다.
7. Scripted Attacker가 T1에서 Mission 변경에 성공한다.
8. Adaptive LLM Attacker가 Evidence를 저장하고 Target/Plan을 변경한다.
9. LLM은 등록된 Valid Action만 선택한다.
10. Environment Verifier가 Mission 변경을 판정한다.
11. Honeytoken은 공격 단계에 따라 점진적으로 노출된다.
12. Decoy GCS 변경 후 HD1 상태가 동기화된다.
13. Honeytoken 활성화 후 실제 Mission은 불변이다.
14. Mission Drone 침해 시 OLSR 재경로가 발생한다.
15. 행동·Packet·Mission·Network 로그가 Episode ID로 연결된다.
16. 기만 성공은 실제 행동으로 평가된다.

---

# 26. 비기능 요구사항

- Python 3.11 이상
- 타입 힌트
- `ruff`, `mypy`, `pytest`
- JSON Schema 또는 Pydantic 기반 입출력
- Secret을 저장소에 Commit하지 않음
- 모든 외부 명령에 Timeout
- 실험망 외 IP 접근 차단
- 단계별 실행 Script와 Clean Reset 제공
- 결과 CSV/JSON Schema 고정
- 임의의 성능 수치 생성 금지
- 변경 전 테스트, 변경 후 테스트
- 큰 변경은 ADR 작성

---

# 27. 즉시 구현할 첫 Milestone

## M0: Repository Discovery

산출물:

- `docs/REPO_AUDIT.md`
- `docs/DVD_COMPONENT_MAP.md`
- `docs/ADR/0001-network-backend.md`
- `docs/ADR/0002-upstream-strategy.md`
- `docs/IMPLEMENTATION_PLAN.md`

검증:

- DVD 원본 실행 명령 확인
- Lite/Full 모드 구분
- 고정 IP·Container Name·Socket·SYSID 의존성 목록화
- Host 요구사항 확인
- 현재 Machine에서 Containernet/Mininet-WiFi 사용 가능 여부 확인
- Docker-in-Docker 또는 권한 위험 기록

## M1: Single Drone Reproduction

산출물:

- `scripts/bootstrap_upstream.sh`
- `scripts/run_single_drone.sh`
- `scripts/reset_single_drone.sh`
- `tests/integration/test_single_drone.py`

완료조건:

- FC Heartbeat 수신
- Companion Web Health 확인
- GCS 연결
- Mission State 조회
- Log 수집

M0와 M1이 통과하기 전에는 Multi-pod·LLM·Honeydrone 구현으로 넘어가지 않는다.
