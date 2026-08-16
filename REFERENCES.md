# REFERENCES — 설계 근거 문헌

**목적**: 구현 편의로 임의 설계하는 것을 막는다.
새 알고리즘·지표·판정 기준을 도입할 때는 여기서 근거를 찾아 인용하거나,
근거가 없으면 `docs/specs/` 에 **우리 설계임을 명시**하고 이유를 적는다.

⚠️ 저자·연도·게재처는 bib 작성 전 원문 대조 필수.
✅ = URL 확인됨 · ⚠️ = 식별자만

---

## A. 테스트베드 구현 방식

### A-1. 컨테이너 기반 UAV 군집 + pcap 캡처
**UAV-CAS: A Calibrated Digital-Twin Dataset for Intrusion Detection in UAV Swarm Networks**
https://arxiv.org/abs/2606.17845 ✅

우리와 가장 가까운 선행 구현. Containernet 기반 디지털 트윈으로 UAV 군집 네트워크
트래픽 데이터셋을 생성하고, **모든 스위치에 네트워크 탭을 두어 전 패킷을 pcap으로 캡처**한다.
실제 테스트베드(AERPAW) 측정치에 대해 4계층 보정 파이프라인(고도 의존 경로손실,
임무 이동성, 링크 성능 체인, 종단간 트레이스 충실도)으로 각각 검증.

**우리가 빌려오는 것**
- 컨테이너 군집 + 스위치 탭 pcap 캡처 구조
- 시뮬레이션을 실측에 대해 보정·검증한다는 방법론
- 향후 확장으로 MAVLink 프로토콜 통합, GPS 스푸핑·재밍을 명시 → 우리 범위와 정합

### A-2. 드론 테스트베드에서의 MAVLink pcap 분석
**A Novel Cipher for Enhancing MAVLink Security (MAVShield)**
https://arxiv.org/abs/2504.20626 ✅

실제 드론 테스트베드에서 UAV→GCS MAVLink를 Wireshark로 pcap 캡처하여 분석.
MAVLink가 평문이므로 가로채어 분석 가능함을 위협 모델로 제시.

**우리가 빌려오는 것**
- MAVLink pcap 캡처를 공격자 관점 분석 근거로 사용하는 방식
- 평문 MAVLink = 정찰·열거가 성립하는 근거 (우리 K1·K2의 정당화)

### A-3. Damn Vulnerable Drone (기반 플랫폼)
https://github.com/nicholasaleks/Damn-Vulnerable-Drone ✅
Attack Scenarios 위키 ✅

공식 시나리오 6분류: Reconnaissance / Protocol Tampering / Denial of Service /
Injection / Exfiltration / Firmware Attacks.
비행 상태 5단계: Initial Boot / Arm & Takeoff / Autopilot Flight / Emergency·RTL /
Post-Flight. lite 모드는 Gazebo 대신 ArduPilot 내장 비행역학 모델 사용.

**우리가 빌려오는 것**: 공격 시나리오 분류 체계. 우리 킬체인 K1~K5는 이 중
Recon / Exfiltration / Protocol Tampering / Injection / DoS 에 대응한다.
**빌려오지 않는 것**: Firmware Attacks, Wifi 계열, 웹UI 로그인 계열.

---

## B. FANET 네트워크 평가

### B-1. 표준 평가 지표
FANET 라우팅·네트워크 평가에서 반복 사용되는 지표 집합:
**Packet Delivery Ratio (PDR) · Throughput · End-to-End Delay ·
Link Broken Count · Packet Error Rate**

출처 예:
- OMNeT++ 기반 FANET 라우팅 평가 (PDR/throughput/E2E delay/link broken/PER) ⚠️
- **Performance Analysis of Typical Routing Protocols for FANETs Under Different
  Mobility Models**, Drones 10(2):145 — https://doi.org/10.3390/drones10020145 ✅
  AODV/OLSR/DSDV 비교, 노드 밀도가 throughput·PDR·E2ED에 크게 영향

**우리가 빌려오는 것**: 네트워크 평가 지표를 임의로 만들지 않고 이 표준 집합을 쓴다.

### B-2. 트레이스 기반 이동성 + OMNeT++/INETMANET
- **An OMNeT++ based Framework for Mobility-aware Routing in Mobile Robotic Networks**
  https://arxiv.org/abs/1609.05351 ✅
  군집 탐사 시나리오, controlled waypoint mobility 로 **토폴로지 변화를 의도적으로 유발**,
  air-to-ground PDR 평가. Friis(교외)·Nakagami(도시) 채널 모델 비교.
- **PARRoT: Predictive Ad-hoc Routing Fueled by RL and Trajectory Knowledge**
  https://arxiv.org/abs/2012.05490 ✅
  OMNeT++ + INETMANET, PDR·종단간 지연, 일반·현실 이동성 모델 혼합.

**우리가 빌려오는 것**
- 웨이포인트 이동성으로 **토폴로지 변화를 유발**하고 그 영향을 평가하는 설계
- OMNeT++/INET 위에서 PDR·지연을 재는 관행
- 실제 궤적을 트레이스로 주입하는 방식

### B-3. 우리 범위 한정 (중요)
위 문헌들은 **라우팅 프로토콜 성능**이 목적이다. 우리는 **공격·기만 중 네트워크가
어떻게 변하는가**가 목적이므로, 라우팅 프로토콜을 제안하거나 개선하지 않는다.
지표는 빌려오되 **비교 대상은 공격 조건**(허니드론 유무, 공격 단계)이다.

---

## C. 허니팟 · 허니드론

### C-1. 드론 허니팟
- Daubert 외, **HoneyDrone** (NOMS 2018) ⚠️ — 중상호작용, SITL 텔레메트리, 가짜 취약점
- Wan/Cho, 모바일 허니팟 + RL (MobiHoc 2023 / TOIT 2024) ⚠️

### C-2. 허니팟 식별 가능성 (우리 tell 제거의 직계 선행)
- **Vetterl & Clayton, Bitter Harvest** (USENIX WOOT 2018)
  https://www.usenix.org/conference/woot18/presentation/vetterl ✅
  저·중상호작용 허니팟이 기성 라이브러리로 전송계층을 구현하기 때문에 프로토콜이
  미묘하게 달라 1패킷으로 식별됨. EER 0.0183, 9개 구현 7,605 인스턴스.
  방법: 프로브 응답의 실제 시스템 대비 편차를 코사인 계수로 측정.
- Srinivasa 외, 다단계 허니팟 핑거프린팅, DTRAP 4(3) 2023
  https://dl.acm.org/doi/10.1145/3584976 ✅

**우리가 빌려오는 것**
- **구현 축(프로토콜 응답 형식·지연)은 노드 간 동일해야 한다**는 요구
- 실제 시스템 대비 응답 편차로 식별 가능성을 재는 방법론
- 정적 구현이 구조적으로 식별된다는 것 → **LLM 생성 + RAG 접지의 동기**

### C-3. 유인(lure) 속성론
- Bowen 외, **Baiting Inside Attackers Using Decoy Documents** (SecureComm 2009)
  http://www.cs.columbia.edu/~bmbowen/papers/DecoyDocumentsCameraReadySECCOM09.pdf ✅
  decoy 속성 형식화. **conspicuous**(쉽게 관측되어 발견) ↔ **enticing**(관심사라서 선택) 구분.
- Ben Salem & Stolfo, **Decoy Document Deployment** (DIMVA 2011)
  https://ids.cs.columbia.edu/sites/default/files/Dimva_2011_final.pdf ✅
  6속성 중 앞 3개(detectability / conspicuousness / enticingness)가 중요.
  실증: 눈에 띄는 배치가 내용 관련성보다 접근을 더 유발 (⚠️ 데스크톱 파일탐색 맥락).

**우리가 빌려오는 것**: 유인/식별의 속성 구분과 용어.
**주의**: Ben Salem 결과는 우리 맥락(동질 노드 집합에서 표적 선택)과 조건이 다르다.
동질 군집에서는 특정 노드만의 conspicuousness가 곧 tell로 전환되므로,
우리는 구현 축을 동일화하고 내용 축만 차등한다. 이 차이를 논문에 명시한다.

### C-4. 기만 효과의 실험 설계
- Ferguson-Walter 외, **The Tularosa Study** (HICSS 2019)
  https://www.osti.gov/servlets/purl/1569330 ✅
  전문 레드팀 130명+, 2일. 조건 = 기만 유무 × 존재 고지 유무.
  기만 존재 + 존재한다는 참 고지의 조합이 최대 효과.

**우리가 빌려오는 것**: 실험 조건 설계 (C0 기만 없음 / C1 기만·미고지 / C2 기만·고지).

### C-5. MITRE Engage
공식 Goal: Prepare / Expose / Affect / Elicit / Understand.
Affect = 공격자의 **비용-가치 관계**를 바꾼다 (비용 상승 또는 가치 하락).
Affect 활동은 **방어자 네트워크로 제한**되며 해크백은 범위 밖.
Motivate = 공격자가 행동하고 TTP를 드러내도록 유도하는 안전한 표적 풍부 환경 조성.

**우리가 빌려오는 것**: 기만 전략 분류와 흡수(비용 상승)·가짜 목표(가치 하락)의 정의.
**우리 위치**: 프롬프트 인젝션을 쓰지 않으므로 Engage의 Affect 범위 내에 있다.

---

## D. LLM 공격자

### D-1. 자율 공격 에이전트의 한계
완전 자율 LLM 펜테스트 에이전트의 실환경 성공률은 낮게 보고된다.
컨텍스트 관리(장주기 의존성, 초기 정보 망각)가 알려진 병목이다.

**우리가 빌려오는 것**
- 공격자에게 **관측 이력을 구조화해 제공하는 것은 표준 아키텍처**이지 인위적 도움이 아니다
- 낮은 침해율은 예상된 결과 → 유인·기만 효과는 침해 성공이 아니라 **행동 배분**으로 측정
- 턴이 쌓이며 발생하는 성능 저하가 흡수율을 오염시킬 수 있으므로 **기저율 통제** 필요

**주지 말아야 할 것**: 응답 간 모순 탐지기(기만 탐지 오라클), 다음 행동 제안, 가치 라벨.

### D-2. LLM 공격자 대상 기만
- Pasquini 외, **Mantis: Prompt Injection as a Defense**
  https://arxiv.org/abs/2410.20911 ✅
  취약해 보이는 decoy로 유인 + 동적 프롬프트 인젝션. 저자 설명: LLM은 목표에 근접했다고
  믿는 한 같은 루프를 계속 돈다 → 이 greedy 접근을 취약점으로 악용.
- Ayzenshteyn 외, **Cloak, Honey, Trap** (USENIX Security 2025) ⚠️
  프롬프트 인젝션에 의존하지 않는 기법군.

**우리가 빌려오는 것**: "성공에 근접했다는 인식을 유지하면 잔류한다" → Decoy Goal 근거.
**우리는 프롬프트 인젝션을 쓰지 않는다** → Ayzenshteyn 계열에 위치.

---

## E. 근거가 없는 것 (우리 설계임을 명시할 것)

아래는 선행연구에서 직접 근거를 찾지 못했다. 논문에서 **우리 설계**로 제시하고
검증 대상으로 삼는다. 근거가 있는 것처럼 서술하지 마라.

| 항목 | 상태 |
|---|---|
| 구현 축 / 내용 축 분리로 유인·기만 상충을 해소 | 우리 설계 (조각은 C-2·C-3에 있음) |
| 목표 달성으로 인식하면 이탈한다 | 가설. 실험으로 검증 |
| 진척감이 없으면 이탈한다 | 가설. 실험으로 검증 |
| 임무영향 L0~L4 등급 정의 | 우리 설계 |
| 단계 전이 시에만 RAG 검색 | 우리 설계 (비용·일관성 근거) |

## F. 테스트베드 타당성 (docs/RESEARCH_CONTRACT.md §10-11 근거)

보안 테스트베드 문헌의 표준 속성으로 본 테스트베드의 타당성을 채점하는 근거.
⚠️ 저자·연도·게재처는 bib 작성 전 원문 대조 필수 (아래는 링크 기준 미확정 표기).

| 문헌 | 링크 | 역할 |
|---|---|---|
| Gotham Testbed | https://arxiv.org/pdf/2207.13981 | 5속성(fidelity/heterogeneity/scalability/reproducibility/measurability) 분류 기준 |
| BYOT-CPS | https://arxiv.org/html/2605.23059 | node fidelity 정의(진짜 OS·펌웨어·서비스), 6요구 |
| Credible Security Testbeds (ICS) | https://arxiv.org/pdf/1911.01471 | fidelity 정의, 신뢰성 논거, safe execution/isolation |
| NetSecBed | https://arxiv.org/html/2604.04121v1 | 컨테이너 네이티브 + 통합 pcap 수집 선례 (우리와 가장 가까움) |
| ICSSIM | Computers in Industry 2023 | Docker 기반 재현성 |
