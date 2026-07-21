# IMPLEMENTATION_PLAN.md — Workstream DAG Plan

- Document status: Active
- Implementation status: PLANNED (no code exists yet)
- Last verified: 2026-07-21
- Canonical source: This document (Workstream DAG); research baseline = [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md)

현재 상태: docs-only, upstream 미clone, WSL2 호스트에 `mac80211_hwsim` 부재
(→ **Track C(FANET)** 는 **C1 호스트 remediation** 이 blocker이며, **Track A/B는 이와 병렬로**
라벨된 **Docker cyber-range dev backend** 위에서 진행). 배경:
[`REPO_AUDIT.md`](REPO_AUDIT.md), [`adr/0001-network-backend.md`](adr/0001-network-backend.md).

각 Task 필드: **목표 · 관련 문서 · 수정 파일 · 신규 파일 · 선행조건(의존성) · 실행 명령 ·
자동 테스트 · 수동 검증 · 완료조건 · 실패 시 Rollback · 연구 결과 영향**. 각 Task는
**명시적 Dependency 라인**(`의존성:`)을 갖는다. 디렉토리는 **해당 Task에서만** 생성한다
(선행 Skeleton 금지, `CLAUDE.md` Repository creation rules).

## Workstream DAG (Phase 4/5 순서 충돌 제거)

- **Track A — UAV Stack:** A1 Single DVD → A2 Hardened Surface → A3 Multi-UAV Pod.
- **Track B — Attacker/Deception:** B1 Rule Attacker → B2 LLM Attacker → B3 Static/Token Baselines(S1/S2) → B4 Context-aware Baselines(S3/S4).
- **Track C — FANET:** C1 Host Remediation(`mac80211_hwsim`) → C2 Mininet-WiFi/wmediumd/OLSR → C3 Topology Profiles(T-A/T-B/T-C).
- **Track V — Visualization & Replay:** V1 Requirements → V2 Telemetry Aggregator → V3 Static 2D Topology → V4 Live Attack/Deception View → V5 Replay → V6 Overhead Validation. (관리망 Read-only 2D; Track A/B/C와 병렬; 최종 통합은 Track D.)
- **Track D — Integration:** D1 FANET+Attack → D2 Containment/Survivability → D3 Pilot → D4 Full.

> **DAG 규칙:**
> - **Track 내 gate는 순차**(A1→A2→A3, B1→B2→B3→B4, C1→C2→C3, D1→D2→D3→D4).
> - **Track A와 Track B는 병렬**로 진행하되, 둘 다 **C1(host remediation)을 blocker**로 갖는 FANET 결과와만 결합된다(Track D).
> - **Docker cyber-range backend 결과는 최종 FANET 결과가 아니다.** Track A/B가 Docker dev backend에서 산출한 값은 dev/integration용이며, 최종 FANET 주장은 Track C(C1 이후 C2/C3)에서만 성립한다.
> - Baseline 조건은 **S0–S4 / H0–H4**(S0 none, S1 static/no-token, S2 static+static-token, S3 rule-based context-aware[필수], S4 LLM context-aware), microbenchmark는 **T0–T4**.

---

## Foundation (구 Phase 0) — Repository and Reference Audit  ✅ (완료)

- **의존성:** 없음(모든 Track의 선행 기반).
- **목표:** 저장소·DVD·Host 감사, Native Surface/Reference 추적, 설계문서·ADR 확정.
- **관련 문서:** REPO_AUDIT, DVD_COMPONENT_MAP, DVD_NATIVE_ATTACK_SURFACE_MAPPING,
  ATTACKER_DECISION_MODEL, HONEYDRONE_DECEPTION_MODEL, BASELINE_AND_ABLATION_MATRIX,
  TOPOLOGY_AND_SURVIVABILITY_PLAN, REFERENCE_TRACEABILITY_MATRIX,
  SELF_REVIEW_AND_RESEARCH_GAPS, ADR 0001–0006.
- **수정 파일:** CLAUDE.md, DVD_FANET_HONEYDRONE_SPEC.md, STATUS.md, Makefile, .gitignore.
- **신규 파일:** 위 설계문서/ADR, scripts/validate_repository.sh, .env.example.
- **선행조건:** 없음.
- **실행 명령:** `make check`, `make docs-check`.
- **자동 테스트:** `bash -n scripts/*.sh`; `scripts/validate_repository.sh`(report-only).
- **수동 검증:** 문서 링크·용어·IP/Port·Baseline ID 일치.
- **완료조건:** 감사·설계·ADR 존재, 다음 세션이 Track A(A1) 착수 가능.
- **Rollback:** `git checkout -- docs/ CLAUDE.md scripts/ Makefile`.
- **연구 영향:** 주장·근거·조건의 단일 기준 확립. 과장 표현 제거.

---

# Track A — UAV Stack

> A1 → A2 → A3 순차. **Track B와 병렬**로 진행. 라벨된 **Docker cyber-range dev backend** 위에서 동작하며, 이 backend 결과는 **최종 FANET 결과가 아니다**(최종 FANET은 Track C/D).

## A1 — Single DVD Mission Baseline

- **상태(2026-07-21):** A1-L0 **PASS** (static: `compose config` ok, layout test 6/6, upstream clean);
  A1-L1/L2/L3 **BLOCKED** (`-lite` images absent → heavy build/pull; GCS-lite X11 on headless WSL2).
  상세: [`SINGLE_DVD_REPRODUCTION.md`](SINGLE_DVD_REPRODUCTION.md). 산출: `scripts/{run,stop,reset,inspect}_single_drone.sh`,
  `tests/integration/test_single_dvd_layout.py`.
- **의존성:** Foundation(구 Phase 0).
- **목표:** DVD Lite 단일 Drone(FC–Companion–GCS) 재현 + Scripted Mission 변경 + 검증기 뼈대.
- **관련 문서:** DVD_COMPONENT_MAP, DVD_NATIVE_ATTACK_SURFACE_MAPPING(T0), REPO_AUDIT.
- **수정 파일:** 없음(upstream pristine).
- **신규 파일:** `scripts/run_single_drone.sh`, `scripts/reset_single_drone.sh`,
  `tests/integration/test_single_drone.py`; DVD_COMPONENT_MAP의 _(verify)_ 경로 확정.
- **선행조건:** `make bootstrap`으로 upstream `@d757a31…` clone(네트워크 1회).
- **실행 명령:** `make bootstrap && ./scripts/run_single_drone.sh`.
- **자동 테스트:** `pytest tests/integration/test_single_drone.py`(FC HEARTBEAT, Companion `/` 200, mission state).
- **수동 검증:** spec §5 고정 의존성 문자열을 clone된 트리에서 grep 확인.
- **완료조건:** FC heartbeat, Companion health, GCS 연결, Mission state, Log 수집(T0 성립).
- **Rollback:** `./scripts/reset_single_drone.sh`(name-scoped compose down; submodule 무변경).
- **연구 영향:** DVD Native 공격 가능성(T0) 확립 — "가짜 API" 반박의 출발점.

## A2 — Hardened Native Surface

- **의존성:** A1.
- **목표:** 직접 FC 접근 차단 + Research Gateway Wrapper + 통제된 Credential Path + Native↔Wrapper 매핑 검증.
- **관련 문서:** DVD_NATIVE_ATTACK_SURFACE_MAPPING(B/C/D), spec §8.3, ADR-0003.
- **신규 파일:** `dvd/companion/gateway/`(TLS `8443`, `/research/v1/*`); `dvd/patches/`;
  `tests/integration/test_native_to_wrapper.py`.
- **실행 명령:** Companion 재빌드(gateway 포함) + `./scripts/run_single_drone.sh`.
- **자동 테스트:** dev backend에서 `5760/9003` 미도달; `/research/v1/*` TLS 제공; 직접 param/UDP-dest 변경 차단.
- **수동 검증:** 각 Wrapper가 대응 DVD Native 기능을 갖는지 매핑표로 확인.
- **완료조건:** T1(Hardened) 잔여 공격경로 존재, 매핑 추적 가능.
- **Rollback:** gateway 비활성 → V0 노출 복귀.
- **연구 영향:** Native/Hardened/Instrumented 구분 확립(심사 Q2 대응).

## A3 — Multi-UAV Pod

- **의존성:** A2.
- **목표:** MD1–MD4 + HD1 독립 Pod, SYSID·UART·ROS Namespace 분리, GCS Multi-vehicle.
- **관련 문서:** spec §5, §6; DVD_COMPONENT_MAP.
- **신규 파일:** `stack_generator/generate_stack.py`, `node_schema.py`, `templates/`;
  `configs/nodes.yaml`; `tests/unit/test_generate_stack.py`.
- **선행조건:** spec §5 문자열 카탈로그.
- **실행 명령:** `python -m stack_generator.generate_stack && docker compose -f <build> up -d`.
- **자동 테스트:** 노드별 고유 name/IP/port/volume/SYSID/INSTANCE/ROS_DOMAIN_ID; up smoke.
- **수동 검증:** 5 Pod, 충돌 없음; GCS가 5 시스템 인식.
- **완료조건:** 각 UAV Pod 독립 실행, 식별자 충돌 없음.
- **Rollback:** `docker compose down -v`; 생성물 삭제.
- **연구 영향:** Multi-UAV cyber-range 성립(**아직 FANET 아님** — Docker dev backend).

---

# Track B — Attacker / Deception

> B1 → B2 → B3 → B4 순차. **Track A와 병렬**. **Docker cyber-range dev backend** 위에서 개발·검증하며 그 값은 dev/integration용이다(**최종 FANET 결과 아님**). Baseline: S1 static/no-token, S2 static+static-token, S3 rule-based context-aware[필수], S4 LLM context-aware.

## B1 — Rule Attacker

- **의존성:** A2(공격 표면). Docker dev backend(A3 권장)에서 실행; C(FANET)와 무관하게 병렬 진행.
- **목표:** Attack Graph 완주(결정론적), Action Mask, Environment Verification.
- **관련 문서:** ATTACKER_DECISION_MODEL, ADR-0004, spec §11, §12.
- **신규 파일:** `attacker/{decision_engine,attack_graph,action_mask}.py`;
  `mcp_server/{server,action_registry,preconditions}.py`, `mcp_server/tools/`;
  `verifier/mission_verifier.py`; `schemas/{action,observation,evidence,event}.py`.
- **실행 명령:** `python -m attacker.run --mode rule`.
- **자동 테스트:** action schema 검증·precondition gating·subnet/port allowlist·repeat-limit;
  `IMPACT_VERIFIED` 도달; Mission Opaque ID/Hash 변화(mission_verifier).
- **수동 검증:** 상태 전이 로그.
- **완료조건:** T2 결정론적 공격이 Mission 변경(환경 상태로 판정).
- **Rollback:** additive; server 비활성.
- **연구 영향:** 결정론적 Baseline + Verifier 신뢰성 확립.

## B2 — LLM Attacker

- **의존성:** B1; Ollama(관리망, off-board) — spec §21.4 모델.
- **목표:** Evidence Store·World Model·Candidate Evaluation·Utility Profile·Sensitivity Test.
- **관련 문서:** ATTACKER_DECISION_MODEL(전체), ADR-0004, spec §9, §10, §13.
- **신규 파일:** `attacker/{planner,world_model,evidence_store}.py`, `attacker/prompts/`.
- **실행 명령:** `python -m attacker.run --mode llm`.
- **자동 테스트:** Evidence 저장; 고가치 노드로 target switch; schema validity;
  weight profile 3종(§ATTACKER H) 재현.
- **수동 검증:** plan revision 추적.
- **완료조건:** T3 성립 — LLM이 등록된 valid action만 선택, Evidence로 적응.
- **Rollback:** rule 모드 복귀.
- **연구 영향:** 강한 적응형 공격자 확립; Utility가 heuristic·고정·민감도 검증됨(Q4).

## B3 — Static / Token Baselines (S1 / S2)

- **의존성:** B2, A3(HD1 Pod).
- **목표:** Surface Parity + Static Artifact + Decoy GCS. **S1 = static/no-token**(토큰 없는 정적 표면), **S2 = static + static-token**(정적 토큰 포함). 기만 최소 형태.
- **관련 문서:** HONEYDRONE_DECEPTION_MODEL(L0), BASELINE_AND_ABLATION_MATRIX, ADR-0005, ADR-0007(신규: baseline 조건 S0–S4 정의).
- **신규 파일:** `honeydrone/{deception_manager,state_store}.py`, `honeydrone/decoy_gcs.py`;
  `verifier/token_verifier.py`; `schemas/honeytoken.py`.
- **실행 명령:** HD1 Pod(parity config) 배포 + episode(S1, S2).
- **자동 테스트:** open port/API path/MAVLink set/hop/TLS/error template MD==HD(§C parity 표); S1(no-token) vs S2(static-token) 노출 차이 확인.
- **수동 검증:** L0에서 MD vs HD fingerprint 구분 불가; S1/S2 토큰 상태 구분.
- **완료조건:** Surface Parity 성립, Decoy GCS 격리(실제 GCS와 완전 분리), S1·S2 조건 분리 성립.
- **Rollback:** additive.
- **연구 영향:** 공정비교의 하한(Static/Token) 확립.

## B4 — Context-aware Baselines (S3 / S4)

- **의존성:** B3.
- **목표:** **S3 = Rule-based Context-aware(LLM 없이, 필수 baseline)** — State-conditioned Artifact, Progressive Disclosure, State Sync; **S4 = LLM Context-aware(주 실험)** — RAG Grounding + Validator + Latency·Token Logging.
- **관련 문서:** HONEYDRONE_DECEPTION_MODEL(L1–L4, §I), ADR-0005, ADR-0007(신규), spec §14, §15, §19.3(비용), §19.4(off-board).
- **신규 파일:** `honeydrone/{phase_estimator,token_generator,validators}.py`(S3);
  `honeydrone/rag/`, `honeydrone/prompts/`, `configs/model_runtime.yaml`(S4).
- **실행 명령:** HD1 episode(S3 rule context-aware) → HD1 episode(S4 LLM context-aware; off-board inference).
- **자동 테스트:** §15.2 조건 충족 시에만 token 노출; token state machine; Decoy state sync(S3);
  validator pass rate; semantic/temporal consistency; token/latency/CPU 로깅(S4, §19.3); ID/OOD 분할 로깅.
- **수동 검증:** S3는 LLM 제거 상태에서 context token 동작; S4는 novel-request(OOD) 적응·mission-context 변화 대응.
- **완료조건:** S3가 규칙만으로 상황 인식 Token 제공(반드시 유지되는 Baseline); S4 성립, 실제 Mission 불변 하 Validated Diversion.
- **Rollback:** S4 → S3로 복귀.
- **연구 영향:** **S3(rule) vs S4(LLM) — LLM 한계기여 분리의 기준선**(심사 Q1 핵심); Primary Contribution 실증; 비용지표·off-board 가정 명시(Q7).

---

# Track C — FANET

> C1 → C2 → C3 순차. **C1(Host Remediation)은 Track C·D의 blocker.** Track A/B는 C1과 무관하게 병렬 진행하지만, **최종 FANET 결과는 오직 이 Track에서만 성립**한다. Docker dev backend 결과를 FANET 결과로 보고하지 않는다.

## C1 — Host Remediation (`mac80211_hwsim`)

- **의존성:** Foundation. **Track C/D 전체의 blocker**(사용자 실행 task).
- **목표:** WSL2 호스트에 `mac80211_hwsim` 활성화 — Mininet-WiFi/Containernet 802.11 에뮬레이션 전제 확보.
- **관련 문서:** ADR-0001(B-1/B-2/B-3), REPO_AUDIT §7, §10.
- **신규 파일:** `scripts/host_remediation_check.sh`(report-only), 문서화 노트.
- **실행 명령:** ADR-0001 B-1(커스텀 WSL2 커널 `CONFIG_MAC80211_HWSIM=m`) 또는 B-2(native Linux/VM Host).
  Acceptance: `sudo modprobe mac80211_hwsim` 성공 및 `mn --wifi` bring-up.
- **자동 테스트:** `scripts/host_remediation_check.sh`(modprobe 성공/실패 report).
- **수동 검증:** `modinfo mac80211_hwsim`, `mn --wifi` 최소 실행.
- **완료조건:** `mac80211_hwsim` 로드 성공(SELF_REVIEW G0 PASS).
- **Rollback:** 커널/호스트 원복(문서화된 절차).
- **연구 영향:** FANET 계층의 최상위 Blocker 해소. 실패 시 B-3 fallback(cyber-range로 명시적 강등, FANET 주장 철회).

## C2 — Mininet-WiFi / wmediumd / OLSR

- **의존성:** C1.
- **목표:** Containernet + wmediumd + OLSR로 quasi-static multi-hop FANET(T-A Topology) bring-up.
- **관련 문서:** TOPOLOGY_AND_SURVIVABILITY_PLAN, ADR-0001, ADR-0009(신규: Docker dev backend와 최종 FANET 결과의 구분), spec §4, §7.
- **신규 파일:** `fanet/topology.py`, `fanet/link_controller.py`, `fanet/routing/`,
  `fanet/wmediumd/`; `configs/topology.yaml`, `configs/link_matrix.yaml`.
- **실행 명령:** `sudo python -m fanet.topology`(privileged; 문서화).
- **자동 테스트:** §7.1 인접만 통신; §7.3 delay/loss 근사; MD1→GCS traceroute ≥2 hop; HD1 비필수 relay.
- **수동 검증:** `iw dev`/OLSR topology table; 비인접 직접통신 차단.
- **완료조건:** 실제 다중 홉 경로 존재, HD1 제거해도 정상경로 연결성 유지(SELF_REVIEW G6 PASS).
- **Rollback:** `sudo mn -c`; teardown.
- **연구 영향:** "Docker Bridge인데 FANET인가"(Q3) 반박 근거 — **최종 FANET 결과의 유일한 소스**.

## C3 — Topology Profiles (T-A / T-B / T-C)

- **의존성:** C2.
- **목표:** T-A(main), T-B(Bottleneck), T-C(Distributed) profile 정의 및 주 결과 강건성 확인 준비.
- **관련 문서:** TOPOLOGY_AND_SURVIVABILITY_PLAN, ADR-0008(신규: Topology profile 정의).
- **신규 파일:** `configs/topology.yaml`에 T-A/T-B/T-C profile.
- **실행 명령:** profile별 bring-up.
- **자동 테스트:** 각 profile 인접·경로 성립; 주 지표 부호·순위 유지(로버스트니스는 Track D에서 산출).
- **수동 검증:** profile 간 topology 비교.
- **완료조건:** 3개 Topology profile 성립, 단일 Topology 일반화 위험 완화 준비(Q8).
- **Rollback:** additive.
- **연구 영향:** 일반화 가능성 범위 명시.

---

# Track V — Visualization & Replay

> 관리망 전용 **Read-only 경량 2D** 관측 계층. Track A/B/C와 **병렬** 개발 가능; 최종 통합은
> Track D. 상세·경계: [`SWARM_2D_VISUALIZATION_PLAN.md`](SWARM_2D_VISUALIZATION_PLAN.md),
> [`adr/0011-2d-swarm-visualization-boundary.md`](adr/0011-2d-swarm-visualization-boundary.md).
> 성공 판정은 Headless Environment Verifier가 하며 UI에 의존하지 않는다. 실제 `visualization/`
> 디렉토리·코드는 각 V-Task에서 처음 생성한다(지금은 생성하지 않음).

## V1 — Visualization Requirements
- **목표:** Node·Link·Mission·Attack·Token Event 정의; Researcher/Attacker View 분리; Read-only 경계; ADR-0011 확정.
- **의존성:** 없음(설계). **완료조건:** 이벤트 스키마 초안 + View 규칙 문서화.

## V2 — Telemetry & Event Aggregator
- **목표:** 공통 Event 수집·정규화, `episode_id` 결합, live WebSocket + JSONL 기록.
- **신규:** `visualization/backend/telemetry_aggregator.py`, `schemas/event.py`(공통).
- **의존성:** V1. **완료조건:** Aggregator가 표준 Event Envelope로 정규화.

## V3 — Static 2D Topology
- **목표:** T-A/T-B/T-C 표시, Node·Link 상태, Researcher(Ground Truth) View.
- **신규:** `visualization/frontend/` (SVG/Canvas). **의존성:** V2. **완료조건:** 정적 topology 렌더링.

## V4 — Live Attack & Deception View
- **목표:** 공격 Action·Target, Honeytoken Lifecycle, Decoy GCS 표시; Attacker View는 관측가능 정보만.
- **의존성:** V3 + Track B. **완료조건:** 실시간 이벤트 표시(내부 Ground Truth 미노출).

## V5 — Replay
- **목표:** Episode Timeline, Pause/Step/Speed, Episode 선택.
- **신규:** `visualization/backend/replay_service.py`. **의존성:** V2. **완료조건:** JSONL 재생.

## V6 — Overhead Validation
- **목표:** CPU/Memory/Event Latency/Dropped Event 측정, 실험 결과 영향 확인.
- **의존성:** V4/V5. **완료조건:** measurement runs = viz off + event recording on; demo = viz on;
  analysis = replay(정책은 Pilot에서 확정, Research design).

---

# Track D — Integration

> D1 → D2 → D3 → D4 순차. **의존성: Track A(A3) + Track B(B4) + Track C(C2/C3).** 즉 UAV Stack·Attacker/Deception이 **실제 FANET backend(Track C)** 위에서 결합될 때 비로소 최종 FANET 결과가 산출된다. Docker dev backend 산출값은 여기서 대체되지 않고 dev용으로만 남는다.

## D1 — FANET + Attack

- **의존성:** A3, B4, C2.
- **목표:** Track B의 공격자/기만(S0–S4) 조건을 **실제 FANET backend(Track C)** 위에 결합, 최종 조건 실행 준비.
- **관련 문서:** ATTACKER_DECISION_MODEL, HONEYDRONE_DECEPTION_MODEL, ADR-0009(신규), spec §7, §14, §15.
- **신규 파일:** `experiment/conditions.py`(S0–S4 조건 바인딩), `fanet/attach_stack.py`.
- **실행 명령:** FANET topology 위에서 조건별 공격 episode(dev가 아닌 FANET backend).
- **자동 테스트:** 공격 경로가 multi-hop FANET을 통해 성립; S0–S4 조건 정상 로드; episode_id 결합.
- **수동 검증:** Docker dev 결과와 FANET 결과가 **분리 라벨**로 기록되는지 확인.
- **완료조건:** FANET 위 공격+기만 통합 episode 성립.
- **Rollback:** dev backend로 회귀(단, 결과는 FANET으로 보고 금지).
- **연구 영향:** 통합 인과 경로가 **실제 FANET** 위에서 성립함을 확립.

## D2 — Containment / Survivability

- **의존성:** D1.
- **목표:** Pre-containment Outcome, Node Isolation, OLSR Reconvergence, Post-containment Outcome.
- **관련 문서:** TOPOLOGY_AND_SURVIVABILITY_PLAN, ADR-0006, spec §20.
- **신규 파일:** `verifier/{network_verifier,survivability}.py`;
  `experiment/{episode_runner,reset_manager}.py`.
- **실행 명령:** MD 침해 → 재경로 관측 episode.
- **자동 테스트:** route recomputation; survivability(§20.4); 분모0/censoring 처리.
- **수동 검증:** Pre/Post-containment 분리 보고.
- **완료조건:** 격리 시 재경로 발생; 기만 효과와 격리 효과 분리 보고 가능.
- **Rollback:** additive.
- **연구 영향:** "생존성 향상이 격리 때문 아닌가"(Q6) 분리 대응(Pre-containment 주 지표).

## D3 — Pilot

- **의존성:** D2, C3(T-A/T-B/T-C profile).
- **목표:** 조건(S0–S4)별 Pilot(10 seed), 지표 파이프라인 검증.
- **관련 문서:** BASELINE_AND_ABLATION_MATRIX, ADR-0010(신규: 실험/Pilot 프로토콜), spec §21.4, §22.
- **신규 파일:** `experiment/batch_runner.py`; `artifacts/`(runs/logs/packets/metrics/figures).
- **실행 명령:** `python -m experiment.batch_runner --pilot`.
- **자동 테스트:** 로그 `episode_id` 결합; CSV/JSON schema 고정; 지표 파이프라인(MCR, ΔT_M, ΔS, TokAR, ECA…).
- **수동 검증:** spec §25 DoD 일부; 임의 수치 생성 없음.
- **완료조건:** Pilot 데이터셋 산출, 파이프라인 무결.
- **Rollback:** `experiment/reset_manager.py`.
- **연구 영향:** 지표 파이프라인·조건 정의 검증(Full 전 게이트).

## D4 — Full

- **의존성:** D3.
- **목표:** 조건(S0–S4)별 Full(≥32 seed) + T-A/T-B/T-C robustness, 최종 지표 산출.
- **관련 문서:** BASELINE_AND_ABLATION_MATRIX, ADR-0010(신규), spec §21.4, §22.
- **신규 파일:** 없음(D3 러너 재사용); `artifacts/` 확장.
- **실행 명령:** `python -m experiment.batch_runner --full`.
- **자동 테스트:** CSV/JSON schema 고정; 주 지표 부호·순위 profile 간 유지(robustness).
- **수동 검증:** spec §25 DoD 1–16; 임의 수치 생성 없음; Docker dev 값이 FANET 결과로 혼입되지 않았는지 확인.
- **완료조건:** Full 데이터셋; 주 대비(**S0 vs S3 vs S4**) 결과, T-A/T-B/T-C robustness 확인.
- **Rollback:** `experiment/reset_manager.py`.
- **연구 영향:** 최종 인과관계 검증(주 실험); 단일 Topology 일반화 위험 완화(Q8).

---

## Cross-cutting (spec §26)

Python ≥3.11, type hints, `ruff`/`mypy`/`pytest`, Pydantic/JSON-schema I/O; secret 미commit;
외부 명령 timeout; 실험망 외 IP 차단; Phase별 run+reset; 고정 결과 schema; 임의 수치 금지;
변경 전/후 테스트; 큰 변경은 ADR.
