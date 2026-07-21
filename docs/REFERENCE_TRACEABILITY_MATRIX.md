# REFERENCE_TRACEABILITY_MATRIX.md — 근거 추적표

- 작성일: 2026-07-21
- 목적: 각 정의·수식·구현 결정이 **어떤 종류의 근거**로 지지되는지 추적한다.
- 원칙(중요): 이 문서는 **논문 세부정보를 지어내지 않는다.** 아래 식별자는 모두 **검증 완료**이며
  (동료심사 문헌 = 확정 DOI, Preprint = 유효 arXiv ID), **유효 식별자 ≠ 동료심사**임을 명시한다.
  새 식별자를 임의 생성하지 않는다.

## 근거 유형 라벨

| 라벨 | 의미 |
|---|---|
| `Peer-reviewed` | 동료심사 문헌 |
| `Recent preprint` | 최근 Preprint(미심사) |
| `Official doc` | 공식 문서/사양 |
| `Repo evidence` | 저장소/이미지에서 실제 확인된 구현 근거 |
| `Research design` | 연구자 설계 결정(표준값 아님) |

## 인용 규칙 (엄수)

- Survey를 구체 구현의 **직접 근거**로 쓰지 않는다(간접 동기까지만).
- Preprint를 확립된 표준처럼 쓰지 않는다.
- 공식 문서는 **신규성 근거가 아니라 구현 가능성 근거**다.
- 저장소 코드/이미지는 **이론 근거가 아니라 Component 존재 근거**다.
- 임의 가중치·Link Matrix·Seed 수 등은 `Research design`으로 분류한다.
- 향후 추가되는 식별자 미상 항목만 `NEEDS_EXTERNAL_VERIFICATION`으로 표시한다(현재 목록은 전부 검증됨).

---

## 1. 문헌 인벤토리 (식별자 상태 명시)

### 1.1 Peer-reviewed (식별자 검증 완료 / Verified)

> 아래는 모두 **검증된 동료심사 문헌**이다. `NEEDS_EXTERNAL_VERIFICATION`을 제거하고
> 확정 식별자를 부여한다. 핵심 타당성(core validity)은 이 동료심사 문헌 + 공식 프로토콜
> 문서에 근거한다.

| Key | 문헌 | 식별자 | 유형 | 식별자 상태 |
|---|---|---|---|---|
| FANET-SURVEY | Bekmezci, Sahingoz, Temel, "Flying Ad-Hoc Networks (FANETs): A survey," *Ad Hoc Networks*, 2013 | DOI `10.1016/j.adhoc.2012.12.004` | Peer-reviewed | 검증됨 |
| DECEPTION-SURVEY | Zhang and Thing, "Three Decades of Deception Techniques in Active Cyber Defense," *Computers & Security*, 2021 | DOI `10.1016/j.cose.2021.102288` | Peer-reviewed | 검증됨 |
| SWARM-RESIL / LIU-RESIL | Liu et al., "Multistate UAV Swarm Resilience," *Reliability Engineering & System Safety*, vol.241 art.109606, **2024** | DOI `10.1016/j.ress.2023.109606` | Peer-reviewed | 검증됨(연도 2023→**2024** 정정) |
| BAI-RESIL | Bai et al., "UAV Swarm Resilience," *Reliability Engineering & System Safety*, vol.193 art.106602, 2020 | DOI `10.1016/j.ress.2019.106602` | Peer-reviewed | 검증됨 |
| WANG-UAV-HP | Wang et al., "Collaborative Honeypot Defense in UAV Networks," *IEEE Transactions on Information Forensics and Security*, vol.19 pp.1963–1978, 2024 | DOI `10.1109/TIFS.2023.3318942` (preprint arXiv `2211.01772`) | Peer-reviewed | 검증됨 |
| HONEYQUEST-RAID | Kahlhofer et al., "Honeyquest," *RAID 2024*, pp.317–336 | DOI `10.1145/3678890.3678897` (arXiv `2408.10796`) | Peer-reviewed | 검증됨 |

### 1.2 Recent preprints (arXiv ID 유효 — **동료심사 아님**)

> 아래 arXiv ID는 **유효한 식별자로 확인**되어 `NEEDS_EXTERNAL_VERIFICATION`을 제거한다.
> 다만 **유효한 식별자 ≠ 동료심사(peer-reviewed)**. 이들은 `[Recent preprint]`로 유지하며
> **설계 동기(design motivation)** 로만 사용한다. 핵심 타당성 근거로 인용하지 않는다.

| Key | 문헌 | arXiv | 유형 | 상태 |
|---|---|---|---|---|
| EXCALIBUR | Excalibur (LLM 공격 계획) | `2602.17622` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| ZERO-APT | ZERO-APT (제한 행동 공격 Agent) | `2606.05567` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| CHECKMATE | CHECKMATE (Planner–Executor–Perceptor) | `2512.11143` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| HONEYQUEST-LLM | Honeyquest for LLMs (행동 기반 기만 평가) | `2606.21037` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| ADV-SHELLM | AdvancedShelLM (Stateful LLM Honeypot) | `2606.27990` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| HONEYVAL | Honeyval (LLM 기만 검증) | `2605.29963` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| SHELLGAMES | ShellGames (LLM Shell 에뮬레이션) | `2606.17986` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| SBASH | SBASH (LLM 기반 서비스 에뮬레이션) | `2510.21459` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| LLMHONEY | LLMHoney (LLM Honeypot) | `2509.01463` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |
| AGENTCYBERRANGE | AgentCyberRange (LLM Agent 평가 환경) | `2606.14295` | Recent preprint | 유효 arXiv ID, **동료심사 아님(NOT peer-reviewed)** |

> **규칙:** 유효한 식별자가 있다고 해서 동료심사 문헌이 되지 않는다. 본 연구의 핵심 타당성은
> **동료심사 문헌(1.1) + 공식 프로토콜 문서(1.4)** 에 있으며, Preprint(1.2)는 **설계 동기**로만 인용한다.

### 1.4 Official documentation (기준 문서 §2.2)

| Key | 자료 | 유형 |
|---|---|---|
| DVD-REPO | Damn Vulnerable Drone GitHub | Official doc |
| ARDUPILOT-SITL | ArduPilot SITL | Official doc |
| MAVLINK-SER | MAVLink Serialization | Official doc |
| MAVLINK-ROUTE | MAVLink Routing | Official doc |
| MAVLINK-SIGN | MAVLink Message Signing | Official doc |
| MAVLINK-MISSION | MAVLink Mission Protocol / Common Messages | Official doc |
| DOCKER-COMPOSE | Docker Compose Networking/Services | Official doc |
| MININET-WIFI | Mininet-WiFi | Official doc |
| CONTAINERNET | Containernet for Mininet-WiFi | Official doc |
| MCP-SPEC | MCP Specification | Official doc |

### 1.5 Repository / image evidence (본 호스트에서 확인)

| Key | 근거 | 유형 |
|---|---|---|
| DVD-PIN | FC 이미지 라벨 `revision=d757a31aa7da091c1ee1d649efcd0b3d6ba28580`, ports 5760/9003, entrypoint `mgmt/init.sh` | Repo evidence |
| HOST-CAP | WSL2 커널에 `mac80211_hwsim` 부재(REPO_AUDIT §7) | Repo evidence |

---

## 2. Claim 추적표

| Claim ID | 문서 위치 | 주장 | 근거 Key | 근거 유형 | 직접 지원 | 간접 동기 | 주의사항 |
|---|---|---|---|---|---|---|---|
| C-01 | SPEC §1, §4 | UAV 간 다중 홉 Ad Hoc = FANET 정의 | FANET-SURVEY | Peer-reviewed | ○ | | 정의만 지원. 본 구현의 realism까지 보장하지 않음 |
| C-02 | SPEC §4.2 | 802.11 Ad Hoc + OLSR 다중 홉 에뮬레이션 구성 | MININET-WIFI, CONTAINERNET | Official doc | ○(구현 가능성) | | 신규성 근거 아님. 호스트 지원성은 HOST-CAP로 별도 |
| C-03 | HONEYDRONE_DECEPTION_MODEL | Honeytoken/Honeypot 다층 기만 분류 | DECEPTION-SURVEY | Peer-reviewed | | ○ | Survey → 구체 Honeydrone 설계는 Research design |
| C-04 | ATTACKER_DECISION_MODEL §G | Utility 가중합은 Planning Dimension에서 **동기**를 얻음 | EXCALIBUR | Recent preprint | | ○ | 공식 수식 재사용 아님. 유효 arXiv ID이나 동료심사 아님 → 설계 동기. Research design |
| C-05 | ATTACKER_DECISION_MODEL | 제한된 원자 행동 라이브러리·실행 검증 | ZERO-APT | Recent preprint | | ○ | 유효 arXiv ID이나 동료심사 아님 → 설계 동기 |
| C-06 | ATTACKER_DECISION_MODEL §A | Planner–Executor–Perceptor 분리 | CHECKMATE | Recent preprint | | ○ | 유효 arXiv ID이나 동료심사 아님 → 설계 동기 |
| C-07 | HONEYDRONE_DECEPTION_MODEL §I | 자연어 Belief 대신 실제 행동 기반 기만 평가 | HONEYQUEST-LLM(preprint), HONEYQUEST-RAID(peer-reviewed) | Recent preprint / Peer-reviewed | ○(RAID) | ○(preprint) | RAID판은 동료심사 직접 근거; LLM판은 설계 동기 |
| C-08 | HONEYDRONE_DECEPTION_MODEL §F | 영구 상태·응답 일관성(Stateful) | ADV-SHELLM | Recent preprint | | ○ | 유효 arXiv ID이나 동료심사 아님 → 설계 동기 |
| C-09 | TOPOLOGY_AND_SURVIVABILITY_PLAN §5 | 정보교환·연결성·임무 기능 기반 생존성 | SWARM-RESIL/LIU-RESIL(동일 문헌), BAI-RESIL | Peer-reviewed | ○(개념) | | 두 문헌(Liu 2024·Bai 2020) 모두 동료심사 검증됨; 수치·모델 세부는 Research design |
| C-10 | DVD_NATIVE_ATTACK_SURFACE_MAPPING | DVD가 실제 UAV 응용/제어 공격 표면 제공 | DVD-REPO, DVD-PIN | Official doc / Repo evidence | ○ | | 원본 파일 경로는 clone 전까지 NOT_FOUND |
| C-11 | SPEC §8 | ArduPilot SITL 기반 통제 Mission 침해 | ARDUPILOT-SITL, DVD-PIN | Official doc / Repo evidence | ○ | | "real-world takeover" 아님 |
| C-12 | SPEC §8, §20 | Mission Opaque ID/Hash·MISSION_ACK로 침해 판정 | MAVLINK-MISSION, MAVLINK-SIGN | Official doc | ○(프로토콜) | | 판정 로직 자체는 Research design(Environment Verifier) |
| C-13 | ATTACKER_DECISION_MODEL | MCP 기반 Tool Orchestration(감사 가능 인터페이스) | MCP-SPEC | Official doc | ○(구현 가능성) | | "MCP security framework" 표현 금지 |
| C-14 | SPEC §13.2, §7.3, §21.4 | 초기 가중치·Link Matrix·Seed 수 | — | Research design | | | 표준값 아님. 고정·민감도 분석 대상 |
| C-15 | ADR-0001, REPO_AUDIT §7 | 현재 WSL2에서 FANET Backend 불가(hwsim 부재) | HOST-CAP | Repo evidence | ○ | | Track C(FANET) Blocker; C1 host remediation 선행 |
| C-16 | SELF_REVIEW | "최초의 FANET Honeydrone" 주장 보류 | — | Research design | | | 체계적 문헌검색 전 사용 금지 |

---

## 3. 검증 상태 (Verification status — 갱신 완료)

모든 이전 `NEEDS_EXTERNAL_VERIFICATION` 항목이 해소되었다.

- **동료심사 확정(1.1):** WANG-UAV-HP(TIFS 2024), HONEYQUEST-RAID(RAID 2024),
  BAI-RESIL(RESS 2020), SWARM-RESIL/LIU-RESIL(RESS **2024**, 연도 정정), FANET-SURVEY(2013),
  DECEPTION-SURVEY(2021). 식별자·저자·연도 확정.
- **유효 arXiv ID, 동료심사 아님(1.2):** EXCALIBUR `2602.17622`, ZERO-APT `2606.05567`,
  CHECKMATE `2512.11143`, HONEYQUEST-LLM `2606.21037`, ADV-SHELLM `2606.27990`,
  HONEYVAL `2605.29963`, SHELLGAMES `2606.17986`, SBASH `2510.21459`, LLMHONEY `2509.01463`,
  AGENTCYBERRANGE `2606.14295`. 식별자는 유효하나 **동료심사가 아니므로 설계 동기로만 인용**한다.

> **핵심 규칙 재확인:** 유효한 식별자 ≠ 동료심사. 본 연구의 핵심 타당성은 동료심사 문헌 +
> 공식 프로토콜 문서에 근거하며, Preprint는 설계 동기에 한정한다. 어떤 Preprint도
> "확립된 결과"로 인용하지 않는다.
