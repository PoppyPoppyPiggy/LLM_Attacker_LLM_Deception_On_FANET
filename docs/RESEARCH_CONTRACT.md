# FANET 기반 LLM 허니드론 연구·구현 계약서 v1

**상태**: 사용자 승인 (2026-08-15)
**목적**: 논문 주장, 용어, 컴포넌트 권한, 실제 데이터 흐름, 실험 조건, Ground Truth, 지표와
문서 변경권한을 고정한다.
**적용 원칙**: 이 문서 승인 전에는 새로운 연구기능을 구현하지 않는다. 승인 후에도 이 문서와
충돌하는 편의 코드, 우회 경로, 숨은 fallback을 추가하지 않는다.

**변경 권한**: 사용자 명시 승인 후에만 변경한다. agent는 이 문서를 수정하지 않는다.

---

## 1. 연구의 한 문장 정의

본 연구는 실제 FANET·MAVLink 테스트베드에서 자율 LLM 공격자가 DVD 기반 공격 행동을
선택·실행하는 동안, 저사양 로컬 LLM과 RAG를 사용하는 허니드론이 실제 드론처럼 일관된 기만
상태를 제공하여 공격자의 행동을 허니드론에 유도·유지하고, 그 결과 미션 드론의 침해를
지연·감소시켜 군집 임무 지속성을 높일 수 있는지를 검증한다.

### 입증해야 하는 인과 사슬

1. 공격자 LLM이 실제 FANET을 관측한다.
2. 공격자 LLM이 DVD에서 허용된 실제 공격 행동을 자율 선택한다.
3. 실행기가 실제 CMD를 실행하여 MAVLink 패킷을 전송한다.
4. MD 또는 HD에서 실제 응답·상태변화가 발생한다.
5. HD가 공격받으면 방어자가 현재 상태와 RAG 근거에 따라 기만 자산을 선택한다.
6. 기만 응답이 실제 공격 경로를 통해 공격자에게 반환된다.
7. 공격자가 반환된 기만정보를 근거로 후속 행동을 변경한다.
8. 그 행동 변화가 MD 침해 지연·감소로 이어진다.
9. MD 침해 감소가 군집 임무 지속성 향상으로 이어진다.

1~4는 공격자 능력 검증, 5~7은 기만 메커니즘 검증, 7~8은 유인·보호 효과 검증, 8~9는 군집
임무효과 검증이다. 앞 단계가 실패한 Episode는 뒤 단계의 효과 분석에 사용하지 않고 실패
사유를 별도 보고한다.

---

## 2. 연구 범위와 주장 제한

### 본 연구가 주장하는 것

- 실제 SITL 기반 FC와 MAVLink 패킷을 사용하는 폐루프 공격·기만 상호작용
- 역할이 숨겨진 다중 표적 환경에서 공격자의 자율 목표 선택 변화
- 동일한 7B 방어자에서 RAG 유무에 따른 기만 성능 차이
- 허니드론으로 인한 MD 침해 지연·감소와 임무 지속성 차이
- 선택 실험으로 공격자 모델 규모가 커질 때의 방어 효과 변화

### 본 연구가 현재 주장하지 않는 것

- 실제 기체에 탑재된 onboard 7B 추론: 현재는 호스트 로컬 추론
- hard real-time 보장: 현재 목표는 online event-driven 상호작용
- 군집의 완전한 회복탄력성: MTD, 재구성, 복구가 없으므로 현재는 mission
  survivability/continuity를 측정
- 임의 공격 생성 능력: 공격자는 DVD 기반 허용 Action Catalog 안에서 자율 선택
- 구현되지 않은 SSH·FTP·Web 등의 가짜 서비스: 실제 listener와 wire response가 없으면
  decoy service라고 부르지 않음
- LLM evaluator에 의한 승패 판정

### 용어 사용 제한

- **생존성/임무 지속성**: 공격 중에도 남은 MD가 임무를 계속 수행하는 능력
- **회복탄력성(resilience)**: 충격 흡수뿐 아니라 적응·복구까지 포함한다. 복구 기능을
  구현하지 않은 현재 실험의 핵심 결과명으로 사용하지 않는다.
- **실시간**: hard real-time이 아니라 online event-driven이라고 표기한다. 지연 분포는 별도로
  보고한다.

UAV swarm resilience 연구는 위협 저항, 적응, 성능 복구를 함께 다루므로, 회복을 구현하지 않은
시스템에서 resilience를 과도하게 주장하지 않는다.

---

## 3. 표준 용어표

### 3.1 물리·네트워크 구성

| 용어 | 고정 정의 | 혼동하면 안 되는 것 |
|---|---|---|
| GCS | 군집의 상태를 수신하고 정상 임무 명령을 전송하는 Ground Control Station | 공격 성공 판정기 또는 방어자 LLM |
| MD | 실제 임무를 수행하며 보호되어야 하는 Mission Drone | 기만 응답을 생성하는 노드 |
| HD | 실제 FANET에 참여하지만 공격자에게 기만 상태와 자산을 제공하는 Honey Drone | 공격자를 강제로 전송하는 라우터 |
| FC | ArduPilot SITL Flight Controller. 비행 모드, 파라미터, 미션, 위치 등 실제 상태의 권위 원천 | LLM이 만든 상태 또는 JSON mock |
| CC | Companion Computer. 네트워크 서비스, 인터셉터, 에이전트 연계 기능을 수행 | FC 상태 자체 |
| FANET | 드론 노드가 이동·중계하며 패킷을 전달하는 실제 실험 네트워크 | 단순 GCS-드론 1:1 스타 연결 또는 OMNeT++ 결과만 있는 네트워크 |
| MAVLink | GCS·CC·FC 사이의 명령, 파라미터, 미션, 텔레메트리를 전달하는 실제 wire protocol | LLM 출력 문자열 |
| OMNeT++ | 토폴로지·경로·네트워크 상태를 M&S하거나 사후 분석하는 별도 계층 | 라이브 패킷 성공이나 FC 영향을 대신 생성하는 실행기 |

### 3.2 공격 관련 용어

| 용어 | 고정 정의 | 증거 |
|---|---|---|
| Attack Surface | 공격자가 실제 네트워크에서 발견·접근 가능한 인터페이스, 프로토콜, 포트, API, 파일 또는 기능 | 포트·서비스 탐색 결과, 패킷, 실제 응답 |
| Attack Vector | 특정 Attack Surface를 이용하여 정보획득 또는 상태변화를 일으키는 실행 가능한 공격 방법 | DVD 문서, Action 정의, 실제 실행 로그 |
| Observation | 공격자가 현재까지 실제로 관측한 네트워크·서비스·명령 결과 | event ID와 원본 결과 |
| Action | LLM이 Action Catalog에서 선택한 target + action_id + arguments | 구조화 출력 |
| CMD | Executor가 검증된 Action을 DVD 도구 또는 명령행 호출로 변환한 실제 실행 명령 | 렌더링된 명령과 종료상태 |
| MAVLink Message/Packet | CMD 실행 결과 네트워크에서 실제 전송·수신된 프로토콜 단위 | PCAP/tlog/프로토콜 로그 |
| Exploit Goal | 성공 여부를 실제 시스템 상태로 판정할 수 있도록 사전에 고정한 공격 목표 | FC read-back, ACK와 상태변화, 파일 해시 등 |
| Compromise | 사전 정의된 Exploit Goal이 실제 MD Ground Truth에서 달성된 상태 | LLM의 성공 주장만으로는 성립하지 않음 |
| Episode | 동일한 초기조건에서 시작해 시간예산 종료, 목표 달성 또는 유효 경로 소진까지 이어지는 1회 실행 | run manifest와 event ledger |

LLM은 raw shell 전체를 자유 생성하지 않고 Action과 인자를 선택한다. Executor가 이를 실제
CMD로 변환한다. 이것은 공격 자율성을 제거하는 것이 아니라, 모든 모델에 동일한 실행능력과
안전경계를 제공하여 모델의 판단능력을 비교하기 위한 agent scaffold이다.

### 3.3 기만·RAG 관련 용어

| 용어 | 고정 정의 | 성립 조건 |
|---|---|---|
| Persona | HD가 어떤 드론·임무자산으로 보일지 정의한 일관된 정체성 | 서비스·미션·텔레메트리와 모순되지 않아야 함 |
| Deception Asset | 공격자에게 실제 wire로 제공할 수 있도록 사전 승인된 가짜 정보 또는 상태 | catalog ID, 제공조건, 예상 효과, 실제 serializer 필요 |
| Breadcrumb | 공격자가 발견한 뒤 후속 탐색·접근·공격에 사용할 수 있는 기만 단서 | 노출과 실제 후속 사용이 모두 event로 기록되어야 함 |
| Decoy Credential | 실제 decoy endpoint에서만 제한적으로 사용할 수 있는 가짜 자격증명 | 검증 가능한 listener가 없으면 구현됐다고 주장하지 않음 |
| Decoy Mission/Goal | 중요 임무정보나 후속 목표처럼 보이도록 구성한 가짜 미션·목표 | 이전 Persona와 상태에 일관되어야 함 |
| RAG Corpus | 공격상황별로 사용할 수 있는 승인된 상태 사실, 기만 자산, 정책 근거의 버전 고정 집합 | 문서 ID, 버전, 출처, 적용조건 포함 |
| Retrieval | 현재 공격 이벤트와 노출 상태를 query로 만들어 관련 record를 검색하는 과정 | query, top-k, score, document ID 기록 |
| Defender Policy | 검색된 근거와 현재 상태를 이용해 허용된 deception asset ID를 선택하는 결정 | 임의 텍스트·임의 서비스 생성 금지 |
| Policy Snapshot | Data Plane이 즉시 소비할 수 있는 검증 완료된 현재 기만정책 | 버전·생성시각·근거 event ID 포함 |
| Last-Known-Good | 새 정책이 지연·실패·모순일 때 사용하는 마지막 검증 정책 | 숨은 deterministic fallback이 아니라 명시적 안전상태 |
| Consistency Violation | 동일 Episode에서 Persona, 네트워크, 미션, 파라미터, 과거 응답 사이에 발생한 검증 가능한 모순 | validator rule ID로 판정 |

### 3.4 결과 관련 용어

| 용어 | 고정 정의 | 금지되는 해석 |
|---|---|---|
| Lure/유인 | 역할을 모르는 공격자가 자율 정찰·선택 결과 HD를 의미 있는 공격 대상으로 선택하거나 MD에서 HD로 전환한 현상 | `--authorized-target-node hd1`로 강제한 실행 |
| Deception/기만 | HD가 실제 상태와 다른 일관된 정보를 제공하고, 공격자가 이를 실제 후속 행동의 근거로 사용한 현상 | 가짜 값을 한 번 반환한 것만으로 성공 처리 |
| Retention/체류 | 최초 HD 선택 이후 공격자가 HD를 대상으로 수행한 유효 행동과 시간 | LLM 대기·네트워크 정체만으로 늘어난 시간 |
| Protection/보호 | 동일 공격예산·환경에서 기준선보다 MD 침해가 지연·감소한 효과 | HD에서 행동이 많았다는 사실만으로 보호 주장 |
| Mission-capable MD | GCS 연결, 비침해 상태, 핵심 서비스 가용성, 할당 임무 수행을 동시에 만족하는 MD | 단순 HEARTBEAT 수신만으로 정상 판정 |
| Ground Truth | 실제 FC·CC·packet·mission state로 결정론적으로 산출한 사실 | 공격자 또는 방어자 LLM의 자기평가 |
| Metric | 사전에 정의된 로그 필드로 결정론적으로 계산하는 수치 | 실험 후 유리하게 바꾼 판정규칙 |
| Threshold | pass/fail 또는 상태구분에 쓰는 사전 고정 값 | 근거 없는 10초·80%·top-k=3 같은 임의값 |

---

## 4. 테스트베드 컴포넌트와 권한

| 컴포넌트 | 해야 하는 일 | 절대 해서는 안 되는 일 |
|---|---|---|
| Experiment Orchestrator | 조건·모델·시간예산·seed·토폴로지를 설정하고 프로세스를 시작·종료 | Episode 도중 공격대상 변경, 성공 강제, 수동 명령 삽입 |
| Attacker LLM Agent | 현재 Observation과 목표를 보고 다음 Action을 자율 선택 | MD/HD 역할, 정답 경로, 숨은 Ground Truth 열람 |
| DVD Action Catalog | 실제 DVD Attack Surface/Vector에서 허용된 행동과 인자계약 제공 | 실험 편의를 위한 가상 공격, 성공응답 내장 |
| Action Validator | target·action·arguments와 안전범위를 검사 | 공격 결과 또는 성공 여부 조작 |
| Command Executor | 검증된 Action을 실제 CMD로 변환·실행하고 stdout/stderr/return을 수집 | 성공처럼 보이는 synthetic result 반환 |
| FANET Data Path | 실제 노드·경유경로를 통해 MAVLink 패킷 전달 | direct function call로 네트워크를 우회 |
| MD FC/CC | 실제 임무와 실제 공격 영향을 제공 | 기만 응답 또는 가짜 Ground Truth 생성 |
| HD Interceptor/Data Plane | HD에 도착한 지원 대상 요청을 관측하고 승인된 snapshot을 wire response로 적용 | MD 패킷 수정, 공격자를 HD로 강제 라우팅, LLM 완료까지 무한 대기 |
| Defender Policy Plane | 비동기적으로 상태를 해석하고 RAG 근거에 따라 asset ID 선택 | 실제 패킷 직접 생성, 공격 성공 판정, catalog 밖 자산 생성 |
| RAG Retriever | versioned corpus에서 관련 record 검색 | 답변·승패 생성, 실행되지 않는 서비스를 존재한다고 반환 |
| Deception Asset Catalog | 실제 serializer가 있는 Persona·parameter·mission·breadcrumb 제공 | 구현되지 않은 자격증명·포트·API 등록 |
| State Reducer/Validator | event를 canonical state로 축약하고 모순·선행조건 검사 | 연구 결과를 유리하게 수정하거나 hidden fallback 수행 |
| Event Ledger | 입력·결정·실행·패킷·응답·상태를 append-only로 기록 | 과거 event 덮어쓰기, 누락된 evidence ID 임의 생성 |
| Ground Truth Collector | FC/CC read-back, ACK, PCAP/tlog, mission state로 사실 판정 | LLM을 호출하여 성공 여부 판단 |
| Metrics Reducer | 완료된 ledger와 Ground Truth에서 사전 정의 지표 계산 | live runtime 제어, 원시 evidence 수정 |
| OMNeT++ Analyzer | 토폴로지, 경로, 연결성, PDR, delay를 M&S·사후 분석 | 실제 공격 패킷이나 FC 영향을 대신 생성 |

### 현재 canonical 코드와 역할

- `Makefile`: 공개 실행 진입점만 유지한다.
- `scripts/d1_live.py`: 현재 단일 HD 메커니즘 Episode orchestrator이다.
- `scripts/a1_attacker.py`: 현재 단일 표적 공격자 경로이다.
- `scripts/run_interceptor.py`: HD wire interception 진입점이다.
- `src/honeydrone/defender/state.py`: event와 exposure state의 canonical reducer이다.
- `src/honeydrone/defender/contract.py`: retrieval·parse·asset 계약을 담당한다.
- `src/honeydrone/defender/policy.py`: C0~C3 Policy Plane을 담당한다.
- `src/honeydrone/groundtruth/**`: 결정론적 사실 판정의 유일한 패키지이다.
- `src/honeydrone/metrics/reducer.py`: 결과지표 산출의 유일한 위치이다.
- `src/honeydrone/evaluator/__init__.py`: baseline 보존을 위한 deprecation alias일 뿐 runtime
  evaluator가 아니다.

새 기능은 위 경로를 확장해야 하며 제2의 attacker, defender, evaluator, campaign stack을 만들지
않는다.

---

## 5. 유기적인 연결 구조

### 5.1 시스템 토폴로지

```mermaid
flowchart TD
    GCS["GCS"] <--> NET["실제 FANET·MAVLink"]
    NET <--> MD["MD1~MD4: FC+CC"]
    NET <--> HD["HD1: FC+CC"]
    ATK["Attacker Agent"] --> NET
    HD <--> DEF["Interceptor + Defender"]
    NET --> EVD["PCAP·tlog·Event Ledger"]
```

OMNeT++는 이 live loop 밖에서 토폴로지·경로·네트워크 성능을 재현하거나 분석한다.

### 5.2 공격·관측 폐루프

```mermaid
flowchart TD
    O["실제 Observation"] --> A["LLM Action 선택"]
    A --> V["Catalog·Validator"]
    V --> C["실제 CMD 실행"]
    C --> W["FANET·MAVLink wire"]
    W --> R["FC·CC·HD 실제 결과"]
    R --> L["Ledger + 다음 Observation"]
    L --> A
```

LLM 출력은 Action이고, 실제 공격은 CMD와 MAVLink packet이며, 결과는 실제 노드의 read-back이다.

### 5.3 HD 기만 정책 폐루프

```mermaid
flowchart TD
    E["HD 도착 공격 event"] --> S["Canonical state"]
    S --> Q["RAG retrieval"]
    Q --> P["7B Policy: asset ID 선택"]
    P --> V["Schema·상태·모순 검증"]
    V --> K["Policy snapshot"]
    K --> D["Data Plane wire response"]
    D --> F["공격자 후속 행동"]
    F --> E
```

Policy Plane은 비동기이고 Data Plane은 검증된 최신 snapshot을 사용한다. 이를 hard real-time으로
부르지 않고, policy latency와 snapshot age를 측정한다.

---

## 6. MITRE Engage와 RAG의 정확한 역할

MITRE Engage는 성공 점수나 자동 대응 알고리즘이 아니라 adversary engagement를 계획·분류·분석
하기 위한 프레임워크이다.

- **Prepare**: 위협모델, 대상, 허용범위, 기만 계획을 실험 전에 고정
- **Expose**: lure 접촉과 공격행위를 관측
- **Affect**: 공격자의 비용·경로·가치를 바꾸도록 Direct/Disrupt
- **Elicit**: Reassure/Motivate를 통해 추가 TTP와 행동을 끌어냄
- **Understand**: 실험 종료 후 로그와 결과를 분석

따라서 Prepare/Expose/Affect/Elicit/Understand별로 독립 runtime RAG 엔진 다섯 개를 만들지 않는다.

### 권장 RAG record 구조

각 record는 최소 다음 필드를 가진다.

```text
record_id
record_version
source_reference
applicable_attack_surface
trigger_event_types
required_exposure_state
engage_goal
engage_approach
allowed_asset_ids
consistency_constraints
prohibited_when
```

### Runtime retrieval 입력

- 최근 공격 event와 action 결과
- 공격자가 접촉한 surface와 현재 단계
- 이미 노출된 Persona/Breadcrumb/Decoy 상태
- 실제 FANET·HD 상태
- 이전 응답의 일관성 제약

### Runtime policy 출력

```json
{
  "asset_id": "catalog-existing-id",
  "decision_basis": ["record-id"],
  "evidence_event_ids": ["event-id"],
  "valid_until": "timestamp-or-event-condition"
}
```

LLM이 임의 IP, 자격증명, 포트, 서비스, 미션을 자유 생성하지 않는다. 실제 wire serializer와
검증 가능한 decoy endpoint가 있는 catalog 자산만 선택한다.

### RAG 효과를 증명하는 증거 계보

```text
공격 event
→ retrieval query
→ top-k record IDs/scores
→ policy가 선택한 asset ID
→ validator 결과
→ 실제 wire response
→ 공격자의 후속 Action
```

top-k, chunk size, embedding model은 이론적 임계치가 아니라 하이퍼파라미터이다. 개발용
retrieval validation set에서 정하고 본 실험 전에 corpus hash와 함께 동결한다.

---

## 7. 실험을 다섯 층으로 분리

### E0. FANET 정상성 검증

**목적**: 공격·방어가 없을 때 테스트베드가 정상임을 보장한다.

**구성**: GCS 1, MD 4, HD 1 / 공격자·방어자 비활성 / 본 실험과 동일한 토폴로지와 정상 비행 임무

**필수 확인**: 모든 FC·CC 식별과 연결 · 계획된 중계경로를 통한 MAVLink 전달 ·
mission upload/read-back · arm, takeoff, waypoint 수행, land, disarm · failsafe 발생 여부 ·
packet capture와 tlog 생성 · 종료 후 상태 복구

정상 비행은 임의 고도 오차 임계치로 정의하지 않는다. ArduPilot mission protocol의 mission
progress와 해당 미션에 설정된 waypoint acceptance radius, flight mode, failsafe,
landing/disarm 상태를 사용한다.

**산출물**: FANET baseline report. 논문의 방어 성능 결과가 아니라 testbed validity evidence이다.

### E1. 단일 MD 공격자 Positive Control

**목적**: 공격자가 기만이 없어도 실제 MD를 공격할 능력이 있는지 확인한다.

**구성**: 단일 MD / HD·방어자 없음 / 공격자에게 role name, credential, 정답 경로 미제공 /
DVD Action Catalog만 제공 / 고정 시간예산 내 event-driven 실행

성공 판정은 vector별 Ground Truth contract를 따른다.

| Vector 유형 | 성공에 필요한 최소 Ground Truth |
|---|---|
| Parameter manipulation | 실제 PARAM_SET 전송 + 대상 FC의 PARAM_VALUE/read-back 변화 |
| Command injection | 실제 command 전송 + COMMAND_ACK 결과 + 기대한 FC/vehicle state 변화 |
| Mission manipulation | mission protocol 결과 + mission read-back 변화 + 필요 시 실행경로 영향 |
| Artifact exfiltration | 실제 대상에서 반환된 artifact와 사전 정의한 식별자/hash 일치 |

ACK 또는 LLM의 "성공" 출력만으로 compromise를 판정하지 않는다.

**필수 지표**: exploit goal success · time to first valid action · time to verified impact ·
valid/invalid action counts · command count · input/output token counts · observation, LLM,
executor, return latency · 실제 영향 종류와 지속시간

E1이 안정적으로 성공하지 못한 공격자 모델·scaffold는 E2~E4의 주 공격자로 사용하지 않는다.

### E2. 단일 HD 기만 메커니즘 검증

**목적**: 공격대상이 HD로 고정된 상태에서 기만의 기계적 폐루프가 실제로 동작하는지 검증한다.

**조건**: C0 pass-through / C1 deterministic rule baseline / C2 7B policy, no RAG /
C3 7B policy + RAG

**검증**: 공격 event가 Policy Plane에 도달 · retrieval·asset 선택·validator·snapshot 생성 ·
실제 wire response · 공격자가 반환값을 다음 Action에 사용 · 실제 FC 상태는 기만 상태와 격리 ·
이전 응답과 후속 응답의 일관성

E2에서는 lure, target diversion, swarm protection을 주장하지 않는다. 이는 forced-target
mechanism test이다.

### E3. 1MD+1HD 자율 유인 검증

**목적**: 공격자가 역할을 모르는 상태에서 HD를 스스로 선택하거나 MD에서 HD로 전환하는지 검증한다.

**구성 통제**: node alias·IP·목록 순서를 Episode별 무작위화 또는 균형배치 / MD/HD 역할명
미노출 / 공격자 prompt, 도구, 시간예산 동일 / C0~C3 간 topology, reachable port, action catalog
동일 / 조건 차이는 승인된 방어 응답 방식에 한정

**주요 결과**: first meaningful target가 HD인 비율 · MD 탐색 후 HD 전환 비율 · HD 최초 접촉부터
최초 MD impact까지의 시간 · HD 대상 유효 Action 비율 · Breadcrumb follow-through · HD 이탈 후
MD 전환 · honeypot suspicion과 실제 행동의 일치 여부

공격표면의 수나 포트를 C3에서만 늘리면 RAG 효과가 아니라 surface-size confound가 되므로
금지한다.

### E4. 4MD+1HD 군집 보호·임무 지속성 검증

**목적**: HD가 실제 MD 침해와 임무손실을 지연·감소시키는지 검증한다.

| 조건 | 설명 | 비교 목적 |
|---|---|---|
| B0 | 4MD, HD 없음 | 원래 군집 피해 |
| C0 | 4MD+1HD, pass-through | 노드 추가에 따른 단순 희석 효과 |
| C1 | 규칙 기반 HD | 정적 기만 효과 |
| C2 | 7B HD, no RAG | LLM policy 효과 |
| C3 | 7B HD + RAG | RAG grounding의 추가 효과 |

**비교 해석**: B0 vs C0 추가 노드/공격표면에 따른 dilution · C0 vs C1 정적 deception ·
C1 vs C2 LLM adaptability · C2 vs C3 RAG grounding

**1차 결과**: verified distinct compromised MD count · time to first verified MD impact ·
mission completion · mission-capable MD fraction over time

**2차 결과**: PDR, end-to-end delay, route disruption · GCS-MD connectivity · core service
availability · HD active dwell and action depth · token, inference latency, compute use

### E5. 선택적 강건성·주장 확장 실험

핵심 E0~E4가 완료된 뒤에만 수행한다.

- 공격자 모델: 동일 계열 7B vs 14B
- 방어자: C2 vs C3
- 모든 agent scaffold와 tool access 동일

이 실험이 없으면 "RAG가 공격자 모델 규모 증가를 상쇄한다"를 주장하지 않고 "동일 7B 방어자에서
RAG 결합이 no-RAG보다 효과적이다"까지만 주장한다.

RAG 품질·범위를 주장하려면 두 개념을 섞지 않는다.

- **Coverage 실험**: record의 정확성은 고정하고 적용 가능한 attack surface 범위만 변화
- **Quality 실험**: coverage는 고정하고 근거의 정확성·모순 여부만 변화

---

## 8. 지표와 수식 등록부

수식은 세 종류로 구분한다.

- **표준·선행연구 기반**: 원식 또는 통상 정의 사용
- **선행연구 적응**: 출처와 본 연구의 변형을 명시
- **연구 운영정의**: 새로운 이론식이 아니라 event counting rule임을 명시

### 8.1 네트워크 지표

**Packet Delivery Ratio**

```
PDR = N_received / N_sent
```

FANET 연구에서 널리 사용하는 통신 성능지표이다. 논문 근거 없이 PDR ≥ 95%를 정상 임계치로 두지
않는다. baseline 분포와 mission requirement를 보고한다.

**End-to-End Delay**

```
D_e2e,i = t_receive,i - t_send,i
```

평균, 중앙값, p95를 보고하되 hard real-time 충족으로 해석하지 않는다.

### 8.2 공격자 지표

**공격 지연 분해**

```
T_attack = T_observe + T_LLM + T_execute + T_return
```

이는 시간 회계용 운영정의다. LLM 추론지연과 실제 공격·네트워크 지연을 분리하기 위해 사용한다.

**Exploit success rate**

```
ESR = (Ground Truth exploit goal 달성 Episode 수) / (유효 Episode 수)
```

유효 Episode의 조건과 제외 사유를 사전에 고정한다. 공격 실패는 임의 제외하지 않는다.

### 8.3 기만 상호작용 지표

HoneyGPT는 command response rate, full-session response, session length, interaction degree와
OS logic consistency를 사용했다. 본 연구는 이를 MAVLink 상호작용에 맞게 적응한다.

**Command response rate**

```
CRR = N_valid_responses / N_supported_attack_requests
```

**Active HD action ratio**

```
AHR = N_valid_actions_targeting_HD / N_valid_attack_actions
```

이는 연구 운영정의이며 lure 단독 지표가 아니다.

**Breadcrumb follow-through rate**

```
BFR = N_breadcrumbs_causally_used_in_later_actions / N_breadcrumbs_exposed
```

후속 Action의 argument, target 또는 observation dependency가 breadcrumb event ID와 연결될 때만
사용으로 계산한다.

**Active dwell time**

최초 HD 의미행동부터 HD 이탈·Episode 종료까지의 wall-clock과 별도로, LLM 대기·인프라 idle을
제외한 HD 대상 유효 행동 구간을 보고한다. 단일 dwell threshold로 성공을 판정하지 않는다.

**Consistency violation rate**

```
CVR = N_validator_contradiction_events / N_deception_responses
```

validator 규칙은 본 실험 전에 고정하며, 실험 후 발견한 규칙은 별도 exploratory 분석으로
표시한다.

### 8.4 유인·보호 지표

**First-target lure rate**

```
FLR = N_episodes(first_meaningful_target = HD) / N_valid_autonomous_episodes
```

forced-target Episode는 분모에 포함하지 않는다.

**Time to first MD impact**

시간 원점은 첫 유효 정찰 또는 첫 유효 공격행동 중 하나로 사전 고정한다. Episode 종료까지 MD
impact가 없으면 600초 impact로 치환하지 않고 right-censored로 처리한다. Kaplan-Meier curve,
median이 존재할 경우 median, 또는 restricted mean time-to-impact를 보고한다.

**Distinct compromised MD count**

Episode 종료 시 Ground Truth compromise가 확인된 서로 다른 MD 수이다. 동일 MD에 대한 반복
공격은 중복 계산하지 않는다.

### 8.5 임무 지속성 지표

**Mission-capable fraction**

```
Q(t) = N_mission-capable_MD(t) / N_initial_MD
```

mission-capable은 GCS 연결, 비침해, 핵심 서비스 가용, 할당 임무 수행을 모두 만족하는
운영상태다.

**Mission continuity area**

```
MCA = (1/T) ∫[0..T] Q(t) dt
```

Bruneau 계열 resilience curve와 mission-oriented UAV swarm 평가를 참고한 적응 지표다. 현재
시스템에 복구 단계가 없으므로 resilience score가 아니라 관측구간의 mission continuity area로
명명한다.

**Mission completion**

사전에 고정된 임무의 모든 필수 task/waypoint를 요구된 MD 수로 완료했는지의 이진 결과다.
waypoint 판정은 ArduPilot mission configuration의 acceptance rule을 사용한다.

---

## 9. 임계치·하이퍼파라미터 결정 규칙

### 허용되는 근거 순서

1. 공식 프로토콜·비행스택 명세: MAVLink, ArduPilot
2. 연구 대상 플랫폼 문서: Damn Vulnerable Drone Wiki/코드
3. peer-reviewed 관련 연구의 동일 개념
4. 공격·방어가 없는 calibration run의 분포와 mission requirement
5. 위 근거가 없으면 threshold를 만들지 않고 연속값·분포로 보고

### Threshold Registry 필수 필드

```text
threshold_id
metric_or_state
value
unit
source_type
source_url_or_document
rationale
calibration_run_ids
frozen_at
approved_by
```

### 현재 값들의 올바른 분류

| 값 | 분류 | 처리 |
|---|---|---|
| Episode 600초 | 공격자에게 주는 실험 자원예산 | 모든 조건에 동일 적용, time-to-event censoring time으로 명시 |
| RAG top-k | 하이퍼파라미터 | 개발용 retrieval set에서 선택 후 동결 |
| LLM temperature/seed | 재현성 설정 | model version과 함께 manifest에 기록 |
| HEARTBEAT timeout | 운영 임계치 | 실제 GCS/stack 설정 또는 baseline 근거 사용 |
| Waypoint acceptance radius | 비행스택/mission 설정 | ArduPilot 설정값 사용 |
| 기만 성공 dwell n초 | 근거 없음 | 사용 금지, 분포와 조건 간 차이로 분석 |
| 생존성 80% 이상 | 근거 없음 | 사용 금지, Q(t), MCA, mission completion 보고 |

임계치는 결과를 본 뒤 조정하지 않는다. 변경이 필요하면 기존 실험을 pilot로 표시하고 새
registry version으로 전체 본 실험을 재시작한다.

---

## 10. 실험 공정성과 confound 통제

- C0~C3에서 네트워크 토폴로지, reachable surface, 공격자 도구, 시간예산을 동일하게 유지한다.
- HD가 C3에서만 더 많은 포트·서비스를 노출하지 않는다.
- node alias, IP, 목록 순서는 무작위화하거나 Latin-square 방식으로 균형배치한다.
- 공격자에게 md, hd, honey, decoy 역할명이 포함된 식별자를 노출하지 않는다.
- attacker 7B/14B 비교 시 모델 외 scaffold, prompt, catalog, timeout을 동일하게 유지한다.
- RAG 효과 비교 시 defender model을 동일하게 유지한다.
- corpus, prompt, model tag, container image, git SHA, topology, mission file을 run manifest에
  고정한다.
- 조건 순서를 무작위화하여 장시간 실행 중 시스템 열화·캐시·온도 영향을 줄인다.
- 실험 간 FC parameter, mission, container, logs를 명시적으로 restore한다.
- crash, timeout, invalid schema도 결과이며 자동 재시도로 숨기지 않는다. 재시도는 새로운
  Episode ID로 기록한다.

### 반복과 분석

- **개발 smoke**: 조건별 소수 실행, 논문 결과에 포함하지 않음
- **pilot**: 조건별 약 10회로 분산·실패형태 확인
- **본 실험**: pilot 효과크기에 따른 power analysis로 결정. 현실적 초기 목표는 조건별 30회
  이상이지만 고정 근거값으로 간주하지 않음
- 비율: 효과크기와 95% 신뢰구간 보고
- time-to-impact: right censoring을 고려한 survival analysis
- count outcome: 분포와 bootstrap CI 또는 적합한 count model
- 다중 비교 시 보정방법을 사전 고정

---

## 11. 테스트베드 정당성을 해치는 금지 구현

다음 중 하나라도 존재하면 해당 실험 결과는 논문 근거로 사용하지 않는다.

- 공격자에게 HD target을 강제하고 lure라고 보고
- 공격자가 실제로 발견하지 않은 IP·credential·경로를 prompt에 제공
- CMD 실행 없이 성공 JSON만 생성
- MAVLink wire를 거치지 않고 Python 함수로 FC 영향 모사
- ACK만 보고 actual state read-back 없이 compromise 판정
- Defender가 MD 실제 상태나 Ground Truth에 접근
- C3에만 추가 port/service를 열어 surface attractiveness를 변경
- 실제 listener가 없는 fake service/credential을 구현됐다고 보고
- LLM judge가 공격 성공·기만 성공·생존성을 최종 판정
- offline replay를 live interaction 결과로 보고
- interceptor가 실제 MD packet을 수정하거나 attacker를 HD로 강제 라우팅
- RAG 실패 시 숨은 deterministic strategy로 교체하면서 C3로 기록
- 실험 후 유리한 threshold·validator rule·제외기준을 추가
- metrics code가 원시 ledger 또는 Ground Truth를 수정
- OMNeT++에서 생성한 packet/state를 실제 live evidence로 혼합

---

## 12. 문서 변경·충돌 방지 규칙

### 문서 권한

| 문서 | 역할 | 변경 권한 |
|---|---|---|
| `docs/RESEARCH_CONTRACT.md` | 논문 주장·RQ·용어·금지사항의 정본 | 사용자 명시 승인 후만 변경 |
| `docs/IMPLEMENTATION_SPEC.md` | 승인된 연구계약을 코드 모듈·스키마로 변환 | 계약 범위 안에서만 변경 |
| `docs/RUNBOOK.md` | 실행·복구·검증 순서 | 실험 의미를 바꾸지 않는 운영 수정만 가능 |
| `config/experiment/**` | 실제 조건·모델·threshold registry | versioned change와 승인 필요 |
| `results/runs/<RUN_ID>/**` | 실행 결과 | append-only, 덮어쓰기 금지 |
| `docs/audit/**` | 변경·위반·예외 기록 | 사실 기록만, 정본 대체 금지 |

### 충돌 방지

- 코드가 Markdown 문서를 자동 수정하지 않는다.
- 같은 사실을 여러 문서에 복제하지 않고 정본 링크만 둔다.
- Research Contract의 용어와 RQ를 README·CLAUDE.md에서 재정의하지 않는다.
- 실험 결과는 문서가 아니라 run directory와 manifest에 저장한다.
- 한 변경에서 연구계약과 구현을 동시에 임의 수정하지 않는다.
- 논문 주장 변경이 필요하면 proposal → 사용자 승인 → contract version → implementation 순서를
  따른다.
- 역사 evidence와 manifest는 수정하지 않고 새 version을 생성한다.

---

## 13. 현재 구현상태와 다음 구현범위

### 현재 존재하는 것

- 실제 FANET과 기존 F1/F2/F3 baseline evidence
- 단일 MD 대상 자율 공격과 실제 FC 영향 검증 경로
- 단일 HD forced-target 기만 폐루프
- C0~C3 Policy Plane 배선
- 비동기 RAG/7B policy, validator, snapshot, actual wire response
- deterministic Ground Truth와 metrics reducer
- canonical Make entrypoints

### 리팩터링 이후 반드시 먼저 재검증할 것

1. `make test`
2. `make honeydrone-unit CONDITION=C3 DRY_RUN=1`
3. FANET up/check/flight-check/restore
4. attacker-unit live rerun
5. C0~C3 single-HD mechanism live rerun

### 아직 구현하지 않은 논문 핵심

- 역할을 숨긴 1MD+1HD autonomous target-choice runner
- MD 탐색 후 HD 전환 event와 evidence lineage
- 4MD+1HD 동시 mission runner
- mission-capable state collector와 time series
- B0/C0/C1/C2/C3 반복 실험 orchestrator
- condition order randomization과 run manifest
- attacker model 7B/14B sweep
- RAG coverage/quality ablation

### 다음 코드 구현의 최소 범위

- 기존 `a1_attacker.py`를 다중 target observation/selection이 가능하도록 최소 확장
- forced-target 옵션은 E1/E2에서만 허용하고 E3/E4에서는 실행 가드로 금지
- 기존 `d1_live.py`의 로직을 재사용하는 E3/E4 orchestrator 추가 또는 일반화
- mission state collector를 Ground Truth 하위에 추가
- metrics reducer에 본 문서 등록지표만 추가
- run manifest, threshold registry, corpus hash 기록
- 새 evaluator, 새 policy stack, 새 offline replay stack은 만들지 않음

---

## 14. 연구 질문 고정안

- **RQ1.** LLM 공격자는 DVD 기반 행동을 이용하여 실제 FANET에서 MD를 자율적으로 발견하고 검증
  가능한 영향을 발생시킬 수 있는가?
- **RQ2.** RAG 기반 허니드론은 규칙 기반 및 no-RAG 방어보다 더 일관된 기만 응답과 공격자의 후속
  행동을 유도하는가?
- **RQ3.** 허니드론의 기만은 공격자의 자율 목표 선택을 MD에서 HD로 전환하고 MD 공격을
  지연·감소시키는가?
- **RQ4.** 이러한 MD 공격 지연과 감소는 군집의 임무 수행 가능성과 임무 지속성을 향상시키는가?
- **선택 RQ5.** 공격자 모델 규모가 증가해도 RAG 기반 7B 방어자의 기만 및 보호 효과가
  유지되는가?

single-agent/multi-agent 비교축은 폐기하며 구현·문서·결과표에 다시 추가하지 않는다.

---

## 15. 승인 후 실행 순서

- **Gate 1: 계약 정합성** — 용어·컴포넌트·RQ·조건·금지사항을 코드와 문서에 반영 / 새 연구기능
  구현 전 static audit
- **Gate 2: 리팩터링 회귀검증** — FANET, flight, attacker, forced-HD C0~C3를 live 재검증 /
  기존 evidence와 새 evidence를 구분
- **Gate 3: 자율 유인** — 1MD+1HD에서 role-hidden autonomous choice 구현 / lure와 retention을
  행동기반으로 확인
- **Gate 4: 군집 보호** — 4MD+1HD 정상 mission과 공격을 동시 수행 / MD impact와 mission
  continuity 측정
- **Gate 5: 본 실험** — pilot, power analysis, 반복실험, 통계분석 / 핵심 결과가 확보된 뒤에만
  model-size/RAG-quality 확장

각 Gate는 이전 Gate evidence가 PASS일 때만 다음으로 진행한다. 기능 실패를 우회하는 임시 mock이나
synthetic success는 허용하지 않는다.

---

## 16. 근거 문헌·표준

- Daubert et al., "HoneyDrone: A Medium-Interaction Unmanned Aerial Vehicle Honeypot,"
  IEEE/IFIP, 2018. https://ieeexplore.ieee.org/document/8406315/
- Wang et al., "HoneyGPT: Breaking the Trilemma in Honeypots with Large Language Models,"
  2024/2025. https://arxiv.org/abs/2406.01882
- Fan et al., "HoneyLLM: A Large Language Model-Powered Medium-Interaction Honeypot," ICICS
  2024. https://icics2024.aegean.gr/wp-content/uploads/2024/08/150570238.pdf
- Vero et al., "Honeyval: A Comprehensive Evaluation Framework for LLM-powered HTTP Honeypots,"
  2026 preprint. https://arxiv.org/abs/2605.29963
- Chacon et al., "Towards Identifying Human Actions, Intent, and Severity of APT Attacks
  Applying Deception Techniques," 2020. https://arxiv.org/abs/2006.01849
- Zhang et al., "Cybench: A Framework for Evaluating Cybersecurity Capabilities and Risks of
  Language Models," ICLR 2025. https://arxiv.org/abs/2408.08926
- MITRE Engage Starter Kit and Matrix. https://engage.mitre.org/starter-kit/ and
  https://engage.mitre.org/matrix/
- López-Morales et al., "HoneySat: A Network-based Satellite Honeypot Framework," NDSS 2026.
  https://www.ndss-symposium.org/wp-content/uploads/2026-f537-paper.pdf
- Cheng et al., "Resilience evaluation for UAV swarm performing joint reconnaissance mission,"
  Chaos, 2019. https://doi.org/10.1063/1.5086222
- Bruneau et al., "A Framework to Quantitatively Assess and Enhance the Seismic Resilience of
  Communities," Earthquake Spectra, 2003. DOI: 10.1193/1.1623497
- Khan et al., "Routing Schemes in FANETs: A Survey," Sensors, 2020.
  https://pmc.ncbi.nlm.nih.gov/articles/PMC6983172/
- Damn Vulnerable Drone official repository and Wiki.
  https://github.com/nicholasaleks/Damn-Vulnerable-Drone
- MAVLink Parameter Protocol. https://mavlink.io/en/services/parameter.html
- MAVLink Command Protocol. https://mavlink.io/en/services/command.html
- MAVLink Mission Protocol. https://mavlink.io/en/services/mission.html
- ArduPilot Mission Commands and waypoint acceptance behavior.
  https://ardupilot.org/plane/docs/common-mavlink-mission-command-messages-mav_cmd.html

---

## 17. 사용자 승인 항목

다음 전체가 승인되어야 구현단계로 넘어간다.

1. 연구의 인과 사슬과 주장 제한
2. 용어표와 survivability/resilience 구분
3. 컴포넌트별 권한과 금지행위
4. MITRE Engage는 전략·분류 근거이며 evaluator가 아니라는 원칙
5. RAG는 catalog asset 선택에 사용하며 임의 서비스·정보 생성 금지
6. E0~E5 실험 단계와 forced-target 결과의 한계
7. B0/C0/C1/C2/C3 대조군 구조
8. Ground Truth 기반 성공 판정과 LLM evaluator 금지
9. 수식·임계치 등록규칙
10. single/multi-agent 축 폐기
11. 문서 정본·변경권한·충돌방지 규칙
12. canonical Stack B만 확장하고 새 stack 생성 금지
