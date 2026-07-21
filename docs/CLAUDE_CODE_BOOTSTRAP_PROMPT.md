# Claude Code 최초 실행 프롬프트

아래 지시를 현재 저장소에서 수행하라.

## 목표

이 저장소를 `Damn Vulnerable Drone 기반 다중 UAV FANET + 지능형 LLM 공격자 + 상황 인식형 Honeytoken Honeydrone` 연구 테스트베드로 발전시킨다.

작업의 기준 문서는 다음 두 파일이다.

- `CLAUDE.md`
- `docs/DVD_FANET_HONEYDRONE_SPEC.md`

두 파일을 먼저 전부 읽고, 현재 저장소 구조와 충돌하는 부분을 식별하라.

## 이번 실행의 범위

이번 실행에서는 **코어 기능을 한꺼번에 구현하지 않는다.**

오직 다음 작업만 수행한다.

### Task 1. 저장소 조사

현재 저장소 전체를 조사하고 다음을 확인하라.

1. Damn Vulnerable Drone 원본이 이미 포함돼 있는가?
2. 포함돼 있다면 upstream commit 또는 version을 확인할 수 있는가?
3. 현재 Docker Compose 파일, Dockerfile, 시작 Script, MAVLink 설정, Port, Volume, Network를 목록화하라.
4. 다음 고정 의존성을 찾으라.
   - `container_name`
   - 고정 IPv4
   - `10.13.0.x`
   - `flight-controller`
   - `companion-computer`
   - `ground-control-station`
   - `serial-uart-socket`
   - `/sockets/socket.sock`
   - `/dev/ttyUSB0`
   - MAVLink 14540/14550/14560/5760/9003
   - `ROS_DOMAIN_ID`
   - MAVLink SYSID
   - Simulator가 Docker Container 이름을 직접 조회하는 부분
5. Lite 모드와 Full/Gazebo 모드의 차이를 확인하라.
6. 현재 환경에서 Docker, Compose, Python, privileged container, Mininet-WiFi/Containernet 실행 가능성을 확인하라.
7. 원본 DVD를 보존하면서 수정할 전략을 제안하라.
   - submodule
   - subtree
   - pinned clone
   - patch directory
   중 가장 적절한 방식을 근거와 함께 선택하라.

### Task 2. 문서 산출물

다음 파일을 생성하라.

#### `docs/REPO_AUDIT.md`

포함 내용:

- 현재 저장소 Tree 요약
- DVD 포함 여부
- 실행 Entry Point
- Container·Image·Port·Volume·Network 표
- 고정 의존성 목록
- Host 요구사항
- 현재 실행 가능 여부
- 위험요소
- 수정 우선순위

#### `docs/DVD_COMPONENT_MAP.md`

포함 내용:

- Flight Controller
- Companion Computer
- GCS
- Simulator
- MAVLink Router
- MAVROS/ROS 2
- Web/API
- RTSP
- Logs
- Telemetry
- 기존 공격 시나리오

각 구성에 대해:

- 원본 파일 경로
- 역할
- 입력
- 출력
- Port
- Network
- 본 연구에서 재사용/수정/제외 여부

#### `docs/adr/0001-network-backend.md`

Containernet + Mininet-WiFi + wmediumd + OLSR를 기본안으로 선택하거나, 현재 환경에서 불가능하다면 대안을 비교하라.

반드시 비교할 대안:

- Docker bridge only
- Containernet/Mininet-WiFi
- ns-3
- OMNeT++/INET

평가 기준:

- Docker DVD 통합성
- 다중 홉 실제성
- 링크별 손실·지연
- 라우팅
- 재현성
- 구현 난이도
- 패킷 수집
- 현재 Host 지원성

#### `docs/adr/0002-upstream-strategy.md`

DVD 원본을 보존하고 연구 패치를 관리할 방식을 결정하라.

#### `docs/IMPLEMENTATION_PLAN.md`

명세의 Phase 0~17을 현재 저장소 상태에 맞게 구체화하라.

각 Phase에 대해:

- 목표
- 수정 파일
- 신규 파일
- 선행조건
- 실행 명령
- 자동 테스트
- 수동 검증
- 완료조건
- 실패 시 Rollback

#### `docs/STATUS.md`

현재 상태를 다음 형식으로 기록하라.

```markdown
# Project Status

## Current phase
Phase 0 — Repository discovery

## Completed
- ...

## Blocked
- ...

## Next
- ...

## Last verified commands
- ...

## Known risks
- ...
```

## Task 3. 최소 Bootstrap

저장소 조사 결과 안전하게 가능할 때만 다음 최소 파일을 추가하라.

- `scripts/check_prerequisites.sh`
- `scripts/bootstrap_upstream.sh`
- `.env.example`
- `Makefile` 또는 `justfile`

요구사항:

1. `check_prerequisites.sh`는 설치를 임의 수행하지 말고 존재 여부와 version만 검사한다.
2. 부족한 패키지는 명확히 출력한다.
3. `bootstrap_upstream.sh`는 이미 존재하는 사용자 변경사항을 덮어쓰지 않는다.
4. Upstream commit을 고정하고 기록한다.
5. Secret은 생성하거나 Commit하지 않는다.
6. 모든 Script는 `set -euo pipefail`을 사용한다.
7. destructive command 전에 명시적 검사와 안내를 둔다.

## 금지사항

이번 실행에서 다음은 하지 마라.

- Multi-drone Container 구현
- Mininet-WiFi 설치 또는 시스템 설정 변경
- privileged container 실행
- LLM 공격자 구현
- MCP Server 구현
- Honeydrone 구현
- 공격 Script 실행
- 실제 Network Scan
- 인터넷 대상 요청
- 실험 결과 생성
- 대규모 Refactor
- DVD 원본 파일 직접 대량 수정

## 작업 방식

1. 먼저 조사 결과와 작업 계획을 간단히 출력하라.
2. 파일을 수정하기 전에 관련 파일을 읽어라.
3. 기존 사용자 변경사항을 보존하라.
4. 각 파일 생성 후 Markdown 구조와 내부 링크를 검증하라.
5. 가능한 경우 `shellcheck`, Markdown lint 또는 최소한의 Syntax 검사를 수행하라.
6. 실행하지 못한 검증은 이유를 기록하라.
7. 마지막에 다음 형식으로 보고하라.

```markdown
## Completed
- ...

## Files created
- ...

## Files modified
- ...

## Commands run
- ...

## Test results
- ...

## Architectural findings
- ...

## Blockers
- ...

## Next recommended task
- ...
```

## 완료조건

이번 실행은 다음을 만족하면 완료다.

- 저장소와 DVD 구성의 정확한 Audit가 존재한다.
- FANET Backend와 Upstream 관리 방식이 ADR로 결정돼 있다.
- 전체 구현 단계가 현재 저장소 기준으로 재작성돼 있다.
- 다음 Claude Code 세션이 Phase 1을 바로 수행할 수 있다.
- 실제 공격·다중 UAV·Honeydrone 코드는 아직 구현하지 않았다.

---

## 부록 A. 후속 보완 작업 (v2 추가지침)

최초 실행 이후, 연구 타당성·심사 대응을 위해 다음 작업을 추가로 수행한다. 단, **최초 실행에서
실제 LLM 공격자·Honeydrone을 구현하지 않는 원칙은 유지한다.** 아래는 문서·계획 보완이다.

1. **DVD Native Attack Surface Mapping** — Native/Hardened/Instrumented 구분과 Native↔Wrapper
   대응을 [`DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](DVD_NATIVE_ATTACK_SURFACE_MAPPING.md)에 작성한다.
2. **Reference Traceability Matrix** — 주장별 근거유형(Peer-reviewed/Preprint/Official/Repo/
   Research design)을 [`REFERENCE_TRACEABILITY_MATRIX.md`](REFERENCE_TRACEABILITY_MATRIX.md)에 추적하고,
   미확인 문헌은 `NEEDS_EXTERNAL_VERIFICATION`으로 표시한다(식별자 생성 금지).
3. **Rule-based Context-aware Baseline** — 기만 조건에 H2/S2를 반드시 포함(계획은
   [`BASELINE_AND_ABLATION_MATRIX.md`](BASELINE_AND_ABLATION_MATRIX.md)).
4. **LLM Off-board Inference 명시** — LLM은 격리 실험서버의 off-board/edge-assisted 추론이며
   On-board·에너지는 `OUT_OF_SCOPE`(spec §19.4).
5. **Topology Profile 설계** — T-A(주)/T-B/T-C를
   [`TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](TOPOLOGY_AND_SURVIVABILITY_PLAN.md)에 정의.
6. **Pre/Post-containment 결과 분리** — 기만 효과와 격리정책 효과를 분리 보고(ADR-0006).
7. **Utility Weight Sensitivity 계획** — Utility는 heuristic·고정 가중치이며 ≥3 profile
   민감도 분석을 수행([`ATTACKER_DECISION_MODEL.md`](ATTACKER_DECISION_MODEL.md)).
8. **Research API 대응 Native 기능 조사** — 연구용 API 추가 전 대응 DVD Native 기능을 문서화.

## 부록 B. 저장소 구조·명명 규칙

Canonical Directory Registry와 파일 명명 규칙은 [`../CLAUDE.md`](../CLAUDE.md)의
"Repository creation rules"를 따른다. 현재 Phase에 필요하지 않은 코드 디렉토리는 생성하지 않으며,
`*:Zone.Identifier` 부산물은 프로젝트 파일로 취급하지 않는다. 구조 점검은
`scripts/validate_repository.sh`(report-only) 또는 `make docs-check`로 수행한다.
