# ADR 0011 — 2D Swarm Visualization Boundary (Browser-based Read-only Management-plane Dashboard)

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: Project team
- Related: [`../SWARM_2D_VISUALIZATION_PLAN.md`](../SWARM_2D_VISUALIZATION_PLAN.md),
  [`../TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](../TOPOLOGY_AND_SURVIVABILITY_PLAN.md),
  [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md) §4·§7·§19–§22,
  [`0009-node-identity-blinding.md`](0009-node-identity-blinding.md)

> 언어: 한국어 primary + EN terms. 근거 유형 라벨: [Peer-reviewed] · [Recent preprint] · [Official doc] · [Repo evidence] · [Research design]
>
> 상태 주의: 본 저장소는 문서 전용이며 코드가 없다. 본 ADR의 결정은 **PLANNED** 설계이며 아무것도 IMPLEMENTED 아니다. [Repo evidence]

---

## Context

본 연구는 다중 UAV FANET · evidence-based LLM 공격자 · context-aware honeytoken Honeydrone을
평가한다. 이 실험을 관측하려면 UAV 위치, FANET 인접·OLSR 경로, 공격자 target/action,
Honeytoken 생애주기, Mission 침해·생존성을 사람이 이해할 수 있는 형태로 표시하는 시각화가 필요하다.

동시에 다음 제약이 있다. [Research design]

- Full DVD / Gazebo 3D / gzweb 렌더링은 **제외(EXCLUDED)** 대상이다(spec §3.2 Gazebo 1차 제외).
- 공격·기만 성공 판정은 **Environment Verifier**가 환경 상태로 수행하며(spec §0.4, §9, §20),
  이 판정은 **HEADLESS이고 UI와 독립(UI-independent)** 이어야 한다.
- 식별자 blinding(ADR-0009) 때문에 시각화는 Researcher View(ground truth)와
  Attacker View(attacker-observable only)를 분리해야 한다.
- 호스트는 WSL2이며 `mac80211_hwsim` 부재로 FANET Track이 BLOCKED 상태다(ADR-0001, CLAUDE.md).
- 기존 DVD simulator-lite UI(`simulator/mgmt/app.py:68`, Flask `:8000`)는 **단일 UAV** Leaflet/
  OpenStreetMap 지도(`simulator/mgmt/templates/pages/simulator.html`)를 하나의 companion Socket.IO
  feed(`simulator/mgmt/routes/bridge.py`)로 렌더링하며 외부 tile(unpkg/openstreetmap)에 의존한다.
  이는 swarm / FANET / attack / deception dashboard가 **아니다** → reference only. [Repo evidence]

## Decision

**연구용 primary visualization으로 Management plane 위에 상주하는 browser-based read-only 2D
dashboard(Option 5)를 채택한다.** 공격자는 이 dashboard에 접근할 수 없으며, dashboard는 어떤 실험
상태도 수정하지 않는다(read-only). 상세 설계는 [`../SWARM_2D_VISUALIZATION_PLAN.md`](../SWARM_2D_VISUALIZATION_PLAN.md). [Research design]

### 고려한 5개 옵션 (Options considered)

1. **Full Gazebo 3D** — DVD 원본의 3D 물리 시뮬 렌더링.
2. **DVD GCS GUI only** — 기존 GCS/Companion GUI만 사용.
3. **RViz** — ROS 시각화 툴을 최종 UI로 사용.
4. **NetAnim-style replay** — 오프라인 네트워크 애니메이션 replay 툴.
5. **Separate browser-based 2D dashboard** — 관리망 상의 독립 2D 웹 dashboard. **[RECOMMENDED]**

### 평가표 (Evaluation)

평가 기준: `++` 우수 / `+` 보통 / `-` 미흡 / `--` 부적합.

| 옵션 | multi-UAV 통합 | 자원 사용 | headless 실험 호환 | live update | episode replay | FANET link 표현 | attack/deception event 표현 | ground-truth vs attacker-view 분리 | paper-figure/demo | WSL2 접근성 |
|---|---|---|---|---|---|---|---|---|---|---|
| (1) Full Gazebo 3D | + | -- | -- | + | - | - | -- | -- | - | -- |
| (2) DVD GCS GUI only | -- | + | + | + | - | - | -- | -- | - | + |
| (3) RViz | + | - | - | + | - | + | - | -- | - | - |
| (4) NetAnim-style replay | + | + | ++ | -- | ++ | ++ | - | - | + | + |
| (5) Browser-based 2D dashboard | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ | ++ |

### Rationale

- **기존 UI는 부적합.** DVD simulator-lite UI는 single-UAV Leaflet 지도이며 swarm이 아니다
  (Option 2). 이를 확장하는 것보다 목적에 맞는 2D swarm dashboard를 별도로 두는 편이 명확하다. [Repo evidence]
- **Gazebo/3D 제외.** Full Gazebo 3D(Option 1)와 WebGL/RViz 계열은 자원 사용이 크고 WSL2 접근성이
  낮으며, 3D 물리 realism은 본 연구의 primary contribution(기만·평가)이 아니다. [Research design]
- **headless 판정 독립.** Environment Verifier가 HEADLESS·UI-independent로 성공을 판정하므로
  시각화는 판정에서 분리된 순수 관측 계층이면 충분하다. 2D dashboard는 Verifier 결과를 **표시만** 한다.
- **live + replay 동시 요구.** NetAnim-style replay(Option 4)는 replay에 강하나 live update가 약하다.
  browser-based dashboard는 WebSocket으로 live를, JSONL로 replay를 모두 지원한다.
- **view 분리.** ADR-0009의 identity blinding을 지키려면 Researcher/Attacker view 분리가 필수인데,
  이는 직접 구현하는 web dashboard에서 가장 통제하기 쉽다.

## Consequences

**긍정 (Positive)**

- Canonical top-level 디렉토리 `visualization/`를 향후 phase에 도입한다(금지 대체명:
  `dashboard/`, `gui/`, `ui/`, `web_ui/`, `monitor/`, `viewer/`). 본 ADR이 이 신규 최상위
  디렉토리를 승인한다(CLAUDE.md §13). [Research design]
- 시각화 작업을 **Track V**로 분리하여 FANET(Track C) BLOCKER와 독립적으로 진행할 수 있다.
  Replay mode는 실제 FANET 없이 episode JSONL만으로도 개발·시연 가능하다.
- Live / Replay 모드 및 측정 정책(measurement runs = viz disabled + recording; demonstration =
  viz enabled; analysis = replay)으로 §19.3 비용 지표 측정 교란을 통제한다. [Research design]
- read-only 경계로 공격자 격리·판정 무결성이 유지된다.

**부정 / 비용 (Negative / Cost)**

- 별도 frontend/backend 유지보수 부담이 생긴다(기존 simulator-lite UI와 별개).
- Telemetry & Event Aggregator와 공통 event schema(`schemas/event.py`, 미생성)에 의존한다.
- Researcher/Attacker view 분리를 잘못 구현하면 ground-truth 누출 위험이 있어 검증이 필요하다.

**중립 (Neutral)**

- 최종 rendering 기술(SVG vs Canvas 등)과 seed·매핑 처리 세부는 코드 확정 전까지
  **NEEDS_VERIFICATION**이며 성능 수치는 생성하지 않는다. [Research design]

## Links

- [`../SWARM_2D_VISUALIZATION_PLAN.md`](../SWARM_2D_VISUALIZATION_PLAN.md)
- [`../TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](../TOPOLOGY_AND_SURVIVABILITY_PLAN.md)
- [`../DVD_FANET_HONEYDRONE_SPEC.md`](../DVD_FANET_HONEYDRONE_SPEC.md)
