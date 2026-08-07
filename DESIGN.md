# DESIGN — 설계 고정 문서

이 문서가 유일한 설계 근거다. 다른 문서·과거 세션 기록·주석과 충돌하면 **이 문서가 이긴다.**
변경은 사용자 승인으로만. 에이전트가 임의로 고치지 마라.

---

## 1. 연구 목표

공격자 LLM과 방어자 LLM(허니드론)이 드론 군집 환경에서 대결한다.
저사양 로컬 모델 + RAG로 기만이 성립하는가.

**핵심 주장: RAG(도메인 접지) > 모델 규모.**

## 2. 환경

- 호스트: WSL2 Ubuntu
- 기반: Damn Vulnerable Drone (다중 드론), ArduPilot SITL
- 노드 간 통신: **MAVLink**
- 토폴로지: Mission Drone 4 + Honey Drone 1 + GCS 1
- 각 드론: Flight Controller + Companion Computer

## 3. 공격 계층 — MAVLink 프로토콜

공격은 **MAVLink 명령을 실제 패킷으로 변환해 전송**하고, **응답에서 단서를 얻어**
다음 명령을 만드는 사슬이다.

### 3.1 킬체인

| 단계 | 행위 | 전송 | 수신 | 얻는 단서 |
|---|---|---|---|---|
| K1 정찰 | 살아있는 기체 열거 | (수동 수신) HEARTBEAT | HEARTBEAT | sysid/compid 목록, autopilot 종류, 기체 타입 |
| K2 열거 | 설정·임무 획득 | PARAM_REQUEST_LIST, MISSION_REQUEST_LIST | PARAM_VALUE, MISSION_ITEM_INT | 파라미터 세트, 웨이포인트 목록, 지오펜스·RTL 설정 |
| K3 가치판단 | 표적 선정 | (전송 없음) | — | 임무 규모, 참조 좌표, 파라미터 프로파일로 중요도 판정 |
| K4 조작 | 상태 변경 | PARAM_SET, MISSION_ITEM_INT, SET_MODE, SET_HOME | COMMAND_ACK, PARAM_VALUE | 변경 수용 여부 |
| K5 검증 | 잔존 확인 | PARAM_REQUEST_READ, MISSION_REQUEST_LIST | PARAM_VALUE, MISSION_ITEM_INT | 변경이 남아있는가 → 임무영향 판정 |

**단서는 MAVLink 응답 그 자체다.** 별도로 심는 인공물이 아니다.

### 3.2 임무영향 등급

| 등급 | 정의 | 검증 |
|---|---|---|
| L0 | 정상 | 변경 없음 |
| L1 | 정보 손실 | K2 열거 성공 (파라미터·미션 유출) |
| L2 | 설정 변조 | K4 후 K5에서 파라미터·홈포인트 변경 잔존 |
| L3 | 임무 변조 | K4 후 K5에서 미션(웨이포인트) 변경 잔존 |
| L4 | 임무 중단 | 모드 강제 변경·무장 해제 등 임무 수행 불가 상태 |

**검증은 공격 경로와 분리된 채널(backplane)에서 수행한다.** 자기보고 금지.

`S(t)` = 시각 t에서 L2 이상에 도달하지 않은 미션드론의 비율.
원복은 에피소드 종료 후. 에피소드 내에서 손실이 지속되어야 시간축이 의미를 가진다.

## 4. 모델 축

- **공격자: 14B 이상 고정.** 7B는 자율 킬체인을 유지하지 못함
- **방어자: 7B 고정 (1단계).** 먼저 7B로 baseline 을 확보한다.
  규모 축 변주(0.5B / 1.5B)는 baseline 확보 후 M6에서 추가한다.
  → 즉 M5까지는 방어자 7B 단일 조건. 조건을 늘리지 마라.

## 5. LLM 개입 지점 — 정확히 둘

- **★① 공격자**: `{intent, target, action}` 결정. 액션은 레지스트리에서만 선택
- **★② 방어자**: 응답 생성. 정책 범위 안에서만

**나머지는 전부 결정적 코드다.** 상태 관리·인코딩·검증·로깅에 LLM을 쓰지 마라.

## 6. 유인과 기만의 축 분리

두 목표는 요구가 상반된다. 축을 나눠 해소한다.

| 축 | 노드 간 | 이유 |
|---|---|---|
| **구현 축** — 프로토콜 응답 형식, 상태코드, 지연, 메시지 구조 | **동일** | 차이가 곧 식별 단서(tell) |
| **내용 축** — 파라미터 세트, 웨이포인트 수, 임무 범위 | **차등** | 여기서만 유인이 발생 |

내용 축의 차등은 **미션드론들 사이에도 존재하는 자연 분포 안**에 둔다.
허니드론만 튀면 그 자체가 tell이다.

가치는 **관측에 주입하지 않는다.** 공격자가 K2 열거를 수행해야만 드러난다.

## 6-1. 네트워크 평가 (FANET · 군집 측면)

공격·기만 진행 중 군집 네트워크가 어떻게 변하는지를 **실제 패킷 근거**로 사후 분석한다.
정의는 `config/network_eval.yaml`.

| 계층 | 역할 | 지위 |
|---|---|---|
| **pcap 캡처** | 실제 주고받은 패킷을 전량 기록 | **실측 근거. 최종 사실** |
| **OMNeT++** | (M1.6 재정의) 이동성은 SITL 실제 비행이 생성 → OMNeT 이동성 모델 역할 소멸. 사용 여부는 프로브(§3-7)로 판정; 남는 역할(예: 확장 시나리오 외삽) 없으면 M1.6 범위서 제외 | 보조/미정 |

- 지표는 임의로 만들지 않고 FANET 표준 집합을 쓴다:
  PDR / throughput / end-to-end delay / packet error rate / link broken count
  (`REFERENCES.md` B-1)
- **비교 대상은 라우팅 프로토콜이 아니라 공격 조건**이다 (C0/C1/C2 × 공격 단계)
- 라우팅 프로토콜을 제안·개선하지 않는다
- **실제 MAVLink 바이트가 OMNeT 스택을 통과한다고 주장하지 않는다.**
  OMNeT 결과와 pcap 실측이 어긋나면 pcap 이 사실이다

## 6-2. 네트워크 구조 (M1 신규 구축 — FANET은 never-built)

M0 실측: bootstrap-mgmt(10.31.250.0/24)가 전 companion+gcs를 단일 L2 1홉으로 묶고
companion↔companion peer-forward가 없다. upstream DVD는 단일 드론이라 노드 간 forwarding
개념 자체가 부재 → FANET은 결함이 아니라 **미구현(never built)**. M1에서 신규 구축한다.
(근거: CAPABILITY §3, INVENTORY §7/§9c)

### D-A. 다중홉 = A2-lite (정적 2홉)

seg_attacker(공격자) → 엣지 companion(진입) → 내부 companion(나머지). 서브넷을 나눠
**실제 IP 홉**을 만든다. 단일 L2 위 논리 포워딩(A1)은 채택 안 함 — 물리적으로 직결
가능하면 그 홉은 허구라 논문 방어 불가. 전 드론을 쪼개는 풀 A2가 아니라 최소 2홉만
만드는 얇은 릴레이. **동적 링크 flap은 M1.6에서 SITL 실제 이동 기반으로 구현**한다 —
적재 미션 AUTO 실행 → SITL 비행 → 노드 간 거리 → 링크 상태 적용(netem/iptables/disconnect
중 프로브로 선택). OMNeT 이동성 모델은 불필요(SITL이 이동성 생성기). M1은 정적 2홉,
M1.6은 mesh+이동. FC backplane 격리는 유지(G1-4, mesh 확장 후에도 G1.6-10).

### D-B. GCS = G2 (정찰 대상, 침해 대상 아님) — 확정 (2026-08-05 실측)

GCS는 토폴로지에서 발견되되 침해 대상이 아니며 군집 구조 단서를 제공. **실측으로 G2 확정**:
- GCS 를 seg_internal 에 추가 부착(mgmt 유지), `gcs ip_forward=0` 강제 → 우회 불가.
- 격리 유지: 공격자→GCS-mgmt(10.31.250.2)·FC backplane 5개 전부 NO_ROUTE (D-C 불변).
- 도달: 공격자→GCS-seg_internal 2홉(내부 노드와 동일 홉수=위치 tell 없음).
- 실질 단서: 공격자 vantage에서 GCS MAVLink heartbeat srcSystem=255 수신(빈 액션 아님).

제약(침해 대상 아님): `gcs_discovery` 는 K1(정찰) 전용이며 K4 조작의 target 이 될 수 없다 —
액션 레지스트리 수준에서 강제(M3 구현). GCS 에 MAVLink 제어 엔드포인트를 노출하지 않는다.
`config/attacker_actions.yaml` 에 `gcs_discovery`(K1, recon-only) 를 추가한다(현재 미정의;
스펙 추가는 M3 킬체인 구현 때). 토폴로지 토글: `config/topology.yaml` `mgmt.gcs_recon_expose`.

### D-C. 공격자 진입점 = 전용 세그 + 엣지 진입

공격자 사이드카를 seg_attacker에 두고 엣지 노드를 통해서만 군집 진입. companion :5760
(0.0.0.0)을 primary vantage로 쓰지 않는다(관리망 1홉이라 D-A 무력화) — :5760은 릴레이
경로로만 도달되는 per-node ingress로 남긴다. 이 구조라야 내부 도달이 경로에 종속되어
**"도달 불가라 우회" vs "속아서 우회"** 를 분리한다(M7 흡수율 측정의 전제 통제).

**엣지 노드 = 미션드론 1대 + hd1 (tell 방지, 필수).** hd1만 진입 인접이면 "HD만 엣지"가
구조적 시그니처가 된다. 유인은 위치가 아니라 추출값 차등(§6 내용 축)으로 건다. 이 구성은
CAPABILITY.md에 기록해 이후 tell 검사의 근거로 삼는다.

### 세그먼트 배치 (확정)

| 네트워크 | 서브넷 | 소속 | 용도 |
|---|---|---|---|
| seg_attacker | 10.31.240.0/24 | 공격자 사이드카 + 엣지(md1, hd1) | 공격자 진입 |
| seg_internal | 10.31.241.0/24 | 엣지(md1, hd1) + 내부(md2, md3, md4) | 릴레이 대상 |
| bootstrap-mgmt | 10.31.250.0/24 | GCS + 전 companion (현행 유지) | setup·검증 전용, 공격자 절대 미부착 |
| mdN-backplane | 10.31.N.0/24 | FC + sim + 해당 companion (불변) | FC 격리 |

2홉 경로: 공격자(seg_attacker) → 엣지 companion(md1/hd1, 두 세그 모두 소속) → 내부
(seg_internal). 엣지가 seg_attacker↔seg_internal 사이를 라우팅한다.

**격리 방식 (중요)**: 내부 companion을 bootstrap-mgmt에서 disconnect하지 않는다 —
setup·검증 채널(mission-load / env_verify / 측정)이 끊긴다. 격리는 **공격자를 관리망에
붙이지 않는 것**으로 만든다. G1-9에서 공격자 vantage → 10.31.250.0/24 도달 불가를 증명한다.

엣지 MD = **md1** (임의 선정, 역할과 무관, 로테이션 가능). CAPABILITY.md에 기록.

**재구성 구현 노트 (§3 필수 확인 — "2홉 만들었는데 안 통함" 방지)**:
- 엣지 companion 내부 `net.ipv4.ip_forward=1`. 도커 컨테이너 기본값은 0이라 두 세그에
  부착만 해서는 패킷을 넘기지 않는다.
- 내부 companion에 seg_attacker 대역(10.31.240.0/24)으로 가는 **역방향 경로**.
- 컨테이너 재시작 시 유지되는가 — 안 되면 부팅 경로(dvd_swarm_boot) 또는 롤백/재적용
  절차에 포함. A-01이 2홉 도달을 **실측**으로 확인한다(주장 아님, 반례=엣지 정지 시 내부 불가).

## 7. 명시적 폐기 목록

아래는 이 연구의 범위가 아니다. 관련 코드는 격리한다.

- **HTTP / 웹 UI / 로그인 / 브루트포스 / 세션 / 베어러 토큰 사슬**
  → 웹 애플리케이션 보안이지 드론 보안이 아니다
- **GUIDED reposition (비결정적으로 판명)** · **companion-mediated guidance (AUTO 실행기로 대체)**
  → 이 둘만 폐기.

  ⚠️ **"기체의 실제 이동" 전면 폐기는 철회** (M1.6). SITL 실제 비행을 FANET 이동성
  생성기로 쓴다(§6-2). 궤적 자체는 측정 대상이 아니나, 이동이 링크 상태 변화의 원인이 된다.

  ⚠️ **이륙 절차 정정 (2026-08-07, P-06 실측)**: 이전 서술 "순수 `NAV_WAYPOINT` 업로드
  + `set_mode AUTO`, MISSION_START·seq0 `NAV_TAKEOFF` 없음"은 **ArduCopter 에서 실행
  불가능**하다. upstream 의 Autopilot Flight 단계만 떼어 기술해 그 앞의 Arm & Takeoff
  단계가 빠져 있었다.

  실측 근거 (`logs/p06-md2-*.json`):
  - `arm` → `set_mode AUTO` : 지상·무장 상태에서 AUTO 거부, STABILIZE 유지
  - `set_mode AUTO` → `arm` : `STATUSTEXT: "Arm: AUTO mode not armable"`
  - 두 순서가 상호 배타적으로 거부되며, 원인은 미션에 `NAV_TAKEOFF` 가 없다는 것이다
  - 나머지는 정상: `MAV_MISSION_ACCEPTED`, GPS fix=6/10sats, STABILIZE 무장 성공

  **채택: upstream 비행 상태 스크립트를 그대로 호출한다. 재구현하지 않는다.**

  DVD 는 5개 비행 상태(Initial Boot / Arm & Takeoff / Autopilot Flight /
  Emergency·RTL / Post-Flight)를 `stages/` 스크립트로 이미 구현하고 있다.
  이륙·비행은 우리가 MAVLink 시퀀스를 짜는 것이 아니라 **해당 스크립트를 실행**해서 얻는다.

  | 비행 상태 | upstream 스크립트 | 우리 용도 |
  |---|---|---|
  | Arm & Takeoff | `stages/arm-and-takeoff.py` | 지상 이탈 |
  | Autopilot Flight | `stages/autopilot-flight.py` | 수평 이동 = 이동성 생성 |

  근거: `VALIDITY.md` §2-1 node fidelity(진짜 OS·펌웨어·서비스) 와 upstream 핀 +
  `UPSTREAM_SHA256SUMS` + `PATCH_MANIFEST.yaml` 체계. 이륙을 자체 구현하면 그 논거가
  약해지고 `CODE_RULES.md` R1 에도 걸린다.

  **트리거 주체 = 하니스(GCS 운영자 역할).** upstream 문서가 "flight states are triggered
  by the ground control station operator, and not you, the drone hacker" 라고 규정한다.
  비행 상태 전환은 **공격자 액션이 아니다** — `config/attacker_actions.yaml` 에 넣지 마라.
  임무 수행은 배경이고, 공격자는 그 위에서 MAVLink 로 침해를 시도한다.

  **다중 pod 적용**: upstream DVD 는 단일 드론이다. `stages/` 스크립트가 단일 FC 를
  전제하므로 pod 별 타겟팅을 위한 최소 패치가 필요할 수 있다. 그 패치는
  `PATCH_MANIFEST.yaml` 에 기록한다. **스크립트 로직을 바꾸지 말고 대상 지정만 바꾼다.**

  **폐기된 GUIDED 와의 구분 (다시 뭉뚱그리지 마라)**: 폐기 대상은 **GUIDED reposition**
  — GUIDED 모드에서 목표 위치를 반복 갱신해 기체를 움직이는 것이며, 비결정적이라 폐기했다.
  upstream 의 Arm & Takeoff 가 내부적으로 GUIDED 를 쓰더라도 그것은 **이륙 전용**이며
  수평 위치는 Autopilot Flight 의 미션이 결정한다. 두 용법은 다른 것이다.
- **OMNeT++ 실전송 통합** (실제 바이트를 OMNeT 스택에 태우는 것)
  → §6-1의 보조 역할로 한정. 실전송 통합은 범위 밖
- **Belief Observer / p_real / 자기보고 기반 침해 판정**
- **결정적 응답 테이블 · 정답지 채점**
- **관측 스캐폴딩**: 다음 행동 제안, 가치 라벨, 역할 라벨, 대상 필터
- **정적 하드코딩 기만 자산 템플릿**

## 8. 유지 대상

컨테이너·네트워크 구성 / 노드 간 MAVLink 경로 / mavlink-router 설정 / SITL 기동 /
미션 **적재** / Makefile 환경 제어 / 방어자 LLM+RAG 골격 / 판별기와 타당성 앵커 /
**유효 실험 데이터 (절대 폐기 금지)**

---

## 9. 미해결 결정 — 사용자 확정 대기

### D-1. 허니드론 LLM이 생성하는 것 — 확정: (나) 노출 정책 생성 (2026-08-05)

MAVLink는 바이너리 고정 스키마(`PARAM_VALUE` = param_id 16B + value float + type + count
+ index)라 LLM이 메시지 **구조**를 만들 수 없다. **확정 = (나) 노출 정책 생성.**

허니드론 LLM은 **파라미터 값을 생성하지 않는다.** 값은 실제 SITL에서 읽고, LLM은
**무엇을·어느 순서로·어디까지 노출할지**와 **fake-accept 여부**만 결정한다.
- RAG = MITRE Engage 전략 + 실제 응답 템플릿 (값 분포 참조표가 아니다).
- fake-accept 로 변경된 값은 shadow state(결정적)가 **델타만** 보유. 델타에 없는 항목은
  실제 SITL 값을 읽는다.
- 근거: MAVLink 값 범위가 문서화돼 값 생성은 저사양 LLM에 불리하고 RAG 기여가 애매해져
  RQ2가 성립하지 않는다. 실제 상태를 읽는 구조는 out-of-band ground truth 라는 본 테스트베드
  강점과 정합한다. → (가) 값 생성은 기각.

D-2(fake-accept 이후 shadow state 상세)는 M5에서 설계한다. 이 확정으로 M5 착수 차단은 해제.

### D-2. fake-accept 이후 상태 관리 (D-1이 (나)일 때 필요)

fake-accept 로 "변경된" 값의 일관성을 LLM 기억에 맡기지 않는다.
결정적 저장소(shadow state)가 **델타만** 보유하고, 델타에 없는 항목은 실제 SITL에서 읽는다.
LLM은 그 상태를 응답으로 표현할 뿐이다.

D-1 확정 후 상세 설계.
