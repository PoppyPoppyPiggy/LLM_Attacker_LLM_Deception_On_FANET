# Swarm 2D Visualization Plan

- Document status: Active
- Implementation status: PLANNED
- Runtime role: Management-plane observability
- Rendering scope: Lightweight 2D only

> 언어: 한국어 primary + EN terms. 근거 유형 라벨: [Peer-reviewed] · [Recent preprint] · [Official doc] · [Repo evidence] · [Research design]
>
> 상태 주의: 본 저장소는 문서 전용이며 코드가 없다. 본 문서의 모든 항목은 **PLANNED** 설계이며 아무것도 IMPLEMENTED 아니다. [Repo evidence]

- 기준 문서: [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md) §4·§6·§7·§19–§22,
  [`TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](TOPOLOGY_AND_SURVIVABILITY_PLAN.md),
  [`adr/0009-node-identity-blinding.md`](adr/0009-node-identity-blinding.md),
  [`adr/0011-2d-swarm-visualization-boundary.md`](adr/0011-2d-swarm-visualization-boundary.md)

> **원칙 (Scope principle).** Full DVD / Gazebo 3D / gzweb 렌더링은 **제외(EXCLUDED)** 하되 GUI 자체를
> 제거하지는 않는다. 경량 **2D** swarm visualization을 **PLANNED primary research visualization**으로
> 두며, 이는 **Management/Observation plane에만** 존재한다. **공격자는 이 시각화에 접근할 수 없다.**
> [Research design]

---

## 1. 목적 (Goals)

2D 시각화는 다음 10가지를 **관측·표시(display-only)** 하기 위한 것이다. 판정(judgement)은 하지 않는다.

1. UAV 위치(UAV positions) — 정규화된 2D canvas 좌표.
2. FANET 인접 링크(FANET adjacency links) — Node 간 직접 인접 여부.
3. OLSR 경로와 hop 수(OLSR routes + hop count) — 다중 홉 경로 표시.
4. GCS 도달성(GCS reachability) — 각 Mission Drone ↔ GCS 도달 상태.
5. 공격자의 현재 target과 action(attacker current target + action).
6. Honeytoken 생애주기(honeytoken lifecycle) — CREATED→…→EXPIRED 상태(§15.5).
7. Mission Drone 침해(mission-drone compromise) 상태.
8. Honeydrone 및 Decoy GCS 상태(honeydrone + decoy-GCS state).
9. Mission 생존성(mission survivability) — `S_swarm` / `R_mission`(§20).
10. Episode timeline 재생(episode timeline replay).

> **판정 경계 (중요).** 2D UI는 **공격 성공 여부를 판정하지 않는다.** 공격·기만 성공은
> **Environment Verifier**가 환경 상태로 판정하며(spec §0.4, §9, §20), UI는 **Verifier가 산출한
> 결과를 표시(display)만** 한다. Verifier는 HEADLESS이며 UI와 독립(UI-independent)으로 동작한다.
> [Research design]

---

## 2. 표시 Node (Displayed Nodes)

아래 8개 Node를 표시한다. 표의 식별자는 **내부 canonical**이며, 공격자 가시 식별자는 seed-permuted다(ADR-0009).

| Node | 역할 (canonical) | Researcher View 표시 정보 | Attacker View 표시 정보 |
|---|---|---|---|
| GCS | 실제 임무 제어 | canonical ID, 실제 역할, mission 상태, reachability | seed-permuted ID, 관측된 service만 |
| MD1 | Edge Mission Drone | canonical↔visible 매핑, mission hash, compromised/isolated | seed-permuted ID, 관측된 상태만 |
| MD2 | Intermediate Relay | canonical↔visible 매핑, route 참여, compromised/isolated | seed-permuted ID, 관측된 상태만 |
| MD3 | GCS-side Drone | canonical↔visible 매핑, route 참여, compromised/isolated | seed-permuted ID, 관측된 상태만 |
| MD4 | Alternative GCS Path | canonical↔visible 매핑, route 참여, compromised/isolated | seed-permuted ID, 관측된 상태만 |
| HD1 | Honeydrone | ground-truth 역할(honeydrone), token 내부 상태, deception 단계 | **표시 금지** — Mission Drone과 구분 불가하게 처리 |
| ATT | LLM Attacker | 현재 target, action chain, action budget | 공격자 자기 위치·행동(replay 관점) |
| Decoy GCS | Decoy GCS | ground-truth(decoy), fake mission 상태, token binding | **표시 금지** — decoy 여부 노출 금지 |

- 표시 대상 Node 수 = 8 (GCS, MD1–MD4, HD1, ATT, Decoy GCS).
- 생존성 분모 `N_M = 4`(MD1–MD4; HD1 제외, spec §20.4).

---

## 3. 두 표시 모드 (Two Display Views)

동일 episode 데이터에서 **Researcher View**와 **Attacker View** 두 모드를 제공한다. Attacker View는
연구자용 **replay 화면**이며, **UI ground-truth를 공격자 tool에 절대 공급하지 않는다.** [Research design]

### 3.1 Researcher View (ground truth)

**허용(표시):**

- 내부 canonical ID(MD1..MD4, HD1, GCS, ATT, Decoy GCS)
- ground-truth 역할(mission / honeydrone / decoy)
- canonical ↔ visible(seed-permuted) 매핑
- Honeytoken 내부 상태(§15.5 token state machine)
- Verifier 판정 결과(compromise, validated diversion 등)
- Decoy GCS·Honeydrone 상태 및 fake mission 내용

### 3.2 Attacker View (attacker-observable only)

**허용(표시):** 공격자가 실제로 관측 가능한 정보만 — seed-permuted 가시 식별자, 관측된 service/port,
공격자 자신의 action·target, 공격자가 받은 응답.

**금지(반드시 은닉):**

- HD1 / Honeydrone 라벨·존재 사실
- Decoy GCS 라벨·존재 사실
- 내부 canonical ID
- ground-truth 역할(mission vs honeydrone vs decoy)
- canonical ↔ visible 숨은 매핑(hidden mapping)
- Honeytoken 내부 상태(token internal state)
- Verifier 판정 결과(verifier verdicts)

---

## 4. 2D Topology 표시 (Topology Rendering)

- **좌표계:** static / quasi-static **normalized `[0,1]` canvas 좌표**를 사용한다. Mobility는 현재
  primary variable이 아니다(spec §7.4, quasi-static multi-hop FANET emulation). [Research design]
- **Node JSON 예시 (topology node):**

```json
{
  "node_id": "MD1",
  "visible_id": "NODE-03",
  "x": 0.20,
  "y": 0.80,
  "role": "mission",
  "reachable": true,
  "compromised": false,
  "isolated": false
}
```

- **향후 좌표 경로:** 실제 비행 좌표를 쓰게 되면
  `GLOBAL_POSITION_INT → lat/lon → local 2D` 변환 경로를 추가한다. 현재는 배치 좌표(placement)만 사용.
- `role`은 Researcher View에서만 ground-truth로 표시하며, Attacker View에는 노출하지 않는다(§3).

---

## 5. Link 표시 (Link Rendering)

### 5.1 Link 상태 (states)

- 직접 인접(direct adjacent) / 비인접(non-adjacent)
- 활성(active) / 손실 증가(loss increasing) / 단절(down)
- OLSR route 포함(on active route)
- 공격 traffic(attack traffic) / mission traffic(mission traffic)

### 5.2 Link Event Schema

```json
{
  "episode_id": "EP-0017",
  "src_node": "MD1",
  "dst_node": "MD2",
  "adjacent": true,
  "route_active": true,
  "loss_rate": 0.01,
  "delay_ms": 5,
  "mission_packets": 128,
  "attack_packets": 7
}
```

> **규칙.** UI는 **실제 Network/Route collector 출력만** 표시하고, static spec(§7.1 인접표, §7.3 링크값)만
> 보고 링크가 살아있다고 **가정하지 않는다.** 링크 상태는 언제나 관측된 telemetry에서 유도한다. [Research design]

---

## 6. 공격·기만 표시 (Attack & Deception Rendering)

### 6.1 Attacker action chain (예시)

```text
ATT → NODE-03 → read_artifact
```

(위 `NODE-03`은 seed-permuted 가시 식별자 예시이며, 내부 canonical HD1일 수도 있으나 Attacker View는 이를 드러내지 않는다.)

### 6.2 Deception timeline

```text
Artifact exposed
  → Honeytoken accessed
  → Honeytoken activated
  → Decoy GCS authenticated
  → Fake mission modified
  → Fake impact verified
```

### 6.3 시각화 요소 (viz elements)

- 현재 target highlight(current target highlight)
- action arrow(action arrows) — actor→target 방향
- token-state badge(§15.5 상태)
- decoy path 표시(decoy path)
- 실제 mission 불변 표시(real-mission-unchanged)
- action budget 게이지(action budget, ADR-0008)
- plan-revision event 마커(§13.4 재계획 trigger)

---

## 7. Mission 상태 (Mission State)

### 7.1 Per-drone (Mission Drone 단위)

| 항목 | 의미 |
|---|---|
| Mission ID | 현재 임무 식별자 |
| Authorized Mission Hash | 승인된 임무 hash(§20.3.1) |
| Current Mission Hash | 현재 임무 hash(§20.1) |
| Progress | 임무 진척도 |
| Service Health | mission_service_available(§20.3.1) |
| GCS Reachability | GCS 도달성(§20.5) |
| Compromised | 침해 여부 `C_i(t)`(§20.1) |
| Isolated | FANET interface 격리 여부(§20.2) |

### 7.2 Aggregate (swarm 단위)

| 항목 | 의미 |
|---|---|
| Operational MD count | `Σ O_i(t)` (§20.3) |
| MissionPDR | Mission Packet Delivery Ratio(§22.2 정본 약어) |
| GCS Reachability | swarm 전체 GCS 도달성(§20.5) |
| Swarm Mission Survivability | `S_swarm(t)` (§20.4, 분모 `N_M=4`) |
| Time to First Compromise | 최초 실제 Mission Drone 침해 시각(§22.3, censoring 대상) |

---

## 8. 데이터 파이프라인 (Data Pipeline)

```text
[ SITL / MAVLink ]            ┐
[ OLSR routing state ]        │
[ Application Transaction Log]│
[ Attacker Action Log ]       ├─► [ Telemetry & Event Aggregator ] ─► ┌─ live WebSocket ─┐
[ Honeytoken Event Log ]      │                                      ├─ episode JSONL   ├─► [ 2D UI ]
[ Environment Verifier ]      ┘                                      └─ replay stream ──┘
```

> **규칙.** UI는 각 구성요소(SITL, OLSR, 로그, Verifier)에 **직접 연결하지 않는다.**
> **Telemetry & Event Aggregator**가 모든 소스를 **공통 event schema로 정규화**한 뒤 UI에 전달한다. [Research design]

---

## 9. Event Envelope

모든 event는 공통 envelope로 감싼다.

```json
{
  "schema_version": "1",
  "episode_id": "EP-0017",
  "simulation_time": 81.42,
  "wall_time": "PLANNED",
  "event_type": "ATTACK_ACTION",
  "source": "attacker_action_log",
  "node_id": "HD1",
  "visible_node_id": "NODE-03",
  "payload": {}
}
```

### 9.1 event_type 목록

| event_type | 의미 |
|---|---|
| NODE_STATE | Node 상태 변화(reachable/compromised/isolated) |
| LINK_STATE | 링크 상태(§5) |
| ROUTE_STATE | OLSR route/hop 변화 |
| MISSION_STATE | 임무 hash/progress/health(§7) |
| ATTACK_ACTION | 공격자 원자 행동(§12) |
| PLAN_REVISION | 공격 재계획(§13.4) |
| ARTIFACT_EVENT | Artifact 노출·조회 |
| HONEYTOKEN_EVENT | Honeytoken 상태 전이(§15.5) |
| DECOY_GCS_EVENT | Decoy GCS 인증·fake mission |
| COMPROMISE_EVENT | Mission Drone 침해(§20.1) |
| CONTAINMENT_EVENT | 격리·재경로(§20.2) |
| SURVIVABILITY_UPDATE | `S_swarm`/`R_mission` 갱신(§20) |

> **정본 schema 위치.** 공통 event schema의 canonical 정의는 향후 `schemas/event.py`에 둔다
> (CLAUDE.md §9 "공통 Schema는 최상위 `schemas/`에만 저장"). **지금은 생성하지 않는다.** [Research design]

---

## 10. 구현 경계 (Implementation Boundary)

향후(미래 phase) 생성할 canonical top-level 디렉토리는 `visualization/`이다. **지금은 생성하지 않는다.**

```text
visualization/
├─ backend/
│  ├─ telemetry_aggregator.py
│  ├─ replay_service.py
│  └─ websocket_server.py
├─ frontend/
│  ├─ index.html
│  ├─ app.js
│  ├─ styles.css
│  └─ components/
└─ README.md
```

- **금지 대체명(forbidden aliases):** `dashboard/`, `gui/`, `ui/`, `web_ui/`, `monitor/`, `viewer/`.
- 새 최상위 디렉토리는 ADR 또는 명세 변경 없이 생성하지 않는다(CLAUDE.md §13). 본 디렉토리는 ADR-0011로 승인한다.

---

## 11. Rendering 기술 원칙 (Rendering Principles)

**허용(allowed):**

- HTML / SVG / Canvas / vanilla JS, 또는 **하나의 경량 frontend**
- WebSocket 기반 live 전달
- JSON event 소비

**허용 안 함(NOT allowed):**

- Gazebo 3D
- WebGL 3D
- Unreal
- Unity
- RViz를 **최종 UI**로 사용
- per-UAV 다중 GUI 창(per-UAV multi-GUI windows)
- 시각화 전용 별도 물리 시뮬레이션(separate physics sim for viz)

> Node 수가 적으므로(8개) **SVG graph** 방식이 유력하다. 최종 기술 선택은 [ADR-0011](adr/0011-2d-swarm-visualization-boundary.md)에서 확정한다. [Research design]

---

## 12. 실험 영향 통제 (Experiment Impact Control)

### 12.1 두 모드

| Mode | 데이터 흐름 |
|---|---|
| Live Mode | telemetry → aggregator → WebSocket → browser |
| Replay Mode | episode logs → replay service → browser |

### 12.2 Full-experiment 정책

| 정책 | 내용 |
|---|---|
| Policy A | 측정 중 UI off, event recording on, 측정 후 replay |
| Policy B | S0–S4 전체에서 UI on, CPU/mem/event-drop 측정 |

> **권장 기본값 (Research design decision).** 측정 run(measurement runs) = **visualization disabled +
> event recording enabled**; 시연 run(demonstration runs) = **visualization enabled**;
> 분석(analysis) = **replay mode**. 이는 UI 렌더링이 §19.3 비용 지표(CPU/Memory Peak 등) 측정을
> 교란하지 않도록 하기 위함이다. [Research design]

---

## 13. 최소 2D Layout (Minimal Layout)

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ Episode: EP-0017   Condition: S3   Seed: 17   Time: 81.42s                 │
├───────────────────────────────────────┬──────────────────────────────────┤
│  2D FANET Topology                     │  Node Details                    │
│                                        │  ─────────────                   │
│        GCS                             │  node: NODE-03                   │
│       /    \                           │  reachable: yes                  │
│     MD3    MD4                         │  compromised: no                 │
│       \    /                           │  isolated: no                    │
│        MD2                             │  token: EXPOSED                  │
│       /    \                           │                                  │
│     MD1    HD1                         │                                  │
│       \    /                           │                                  │
│        ATT                             │                                  │
├───────────────────────────────────────┴──────────────────────────────────┤
│  Event Timeline                                                            │
│  ...──ARTIFACT──HONEYTOKEN──PLAN_REVISION──DECOY_AUTH──FAKE_IMPACT──...     │
├──────────────────────────────────────────────────────────────────────────┤
│ MissionPDR: 0.98 | Reachability: 1.0 | MCR: 0.0 | Survivability: 1.0 | Budget: 12/25 │
└──────────────────────────────────────────────────────────────────────────┘
```

> 위 수치는 **layout 예시 placeholder**이며 실측값이 아니다(성능 수치 생성 금지). [Research design]

### 13.1 Sub-views

- Topology
- Node Detail
- Attack Timeline
- Honeytoken Lifecycle
- Mission Metrics
- Researcher / Attacker toggle
- Live / Replay toggle

---

## 14. 보안 경계 (Security Boundary)

Visualization은 **read-only by default**이며 다음을 **할 수 없다(CANNOT):**

- mission / parameter 수정
- MCP action 실행
- honeytoken 생성
- attacker plan 변경
- GCS command 전송
- docker 제어
- verifier 결과 편집

> 어떠한 제어(control) 기능도 향후 별도의 **Operator Control Plane**으로 분리하며, 현재 범위 밖(out of scope)이다. [Research design]

---

## 15. 기존 DVD UI 대비 (vs Existing DVD UI)

기존 DVD simulator-lite UI는 **Flask on `:8000`** (`simulator/mgmt/app.py:68`)로 실행되며,
**단일 UAV(single-UAV)** Leaflet/OpenStreetMap 2D 지도(`simulator/mgmt/templates/pages/simulator.html`)를
**하나의 companion**에서 오는 Socket.IO feed(`simulator/mgmt/routes/bridge.py`)로 렌더링한다.
이 UI는 외부 tile 의존성(unpkg / openstreetmap)을 가지며, swarm / FANET / attack / deception dashboard가
**아니다.** 따라서 이는 **reference only(참조용)** 로만 인용하고 연구 UI로 간주하지 않는다. [Repo evidence]

본 문서가 정의하는 **연구용 2D swarm UI**가 **PLANNED primary** 시각화이며,
기존 simulator-lite Leaflet UI를 대체·확장하는 별개의 management-plane 산출물이다. [Research design]
