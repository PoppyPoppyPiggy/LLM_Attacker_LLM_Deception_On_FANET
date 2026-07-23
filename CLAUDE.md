# CLAUDE.md — Project Guidance

## What this repo is

A research testbed: **Damn Vulnerable Drone (DVD) → multi-UAV FANET + evidence-
based LLM attacker + context-aware honeytoken Honeydrone**. The single source of
truth is [`docs/DVD_FANET_HONEYDRONE_SPEC.md`](docs/DVD_FANET_HONEYDRONE_SPEC.md)
(v2.1). Do not contradict it; large deviations require an ADR under `docs/adr/`.

## Start here (for a new session)

1. Read [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md) — **canonical continuity index**:
   current phase, latest committed phase, uncommitted work, phase ledger, blockers.
2. Read [`docs/REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md`](docs/REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md)
   — where each kind of file belongs before creating any file.
3. Read the current phase's canonical doc (see the ledger in `PROJECT_STATE.md`) and its handoff.
4. Read [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) — the active phase.
5. Read [`docs/REPO_AUDIT.md`](docs/REPO_AUDIT.md) and [`docs/DVD_COMPONENT_MAP.md`](docs/DVD_COMPONENT_MAP.md).
   (`docs/STATUS.md` is a **stale 2026-07-21 historical snapshot** — do not use it as authority.)
6. Design docs: [`DVD_NATIVE_ATTACK_SURFACE_MAPPING.md`](docs/DVD_NATIVE_ATTACK_SURFACE_MAPPING.md),
   [`ATTACKER_DECISION_MODEL.md`](docs/ATTACKER_DECISION_MODEL.md),
   [`HONEYDRONE_DECEPTION_MODEL.md`](docs/HONEYDRONE_DECEPTION_MODEL.md),
   [`BASELINE_AND_ABLATION_MATRIX.md`](docs/BASELINE_AND_ABLATION_MATRIX.md),
   [`TOPOLOGY_AND_SURVIVABILITY_PLAN.md`](docs/TOPOLOGY_AND_SURVIVABILITY_PLAN.md),
   [`REFERENCE_TRACEABILITY_MATRIX.md`](docs/REFERENCE_TRACEABILITY_MATRIX.md),
   [`SELF_REVIEW_AND_RESEARCH_GAPS.md`](docs/SELF_REVIEW_AND_RESEARCH_GAPS.md).
7. ADRs: [`0001`](docs/adr/0001-network-backend.md), [`0002`](docs/adr/0002-upstream-strategy.md),
   [`0003`](docs/adr/0003-attack-surface-strategy.md), [`0004`](docs/adr/0004-attacker-decision-policy.md),
   [`0005`](docs/adr/0005-honeydrone-baselines.md), [`0006`](docs/adr/0006-containment-boundary.md).

## Current state

For current implementation status (branch, latest committed phase, uncommitted work,
phase ledger, blockers), read [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md).
**Do not infer the current phase from this file** — the prose here goes stale between phases.

Two facts that are stable regardless of phase:

- Upstream DVD pinned at `d757a31aa7da091c1ee1d649efcd0b3d6ba28580`; stays pristine (ADR 0002/0012).
- Host: WSL2; **`mac80211_hwsim` absent** → FANET Track C blocked until host remediation.
  Application-layer attacker/deception work runs on the labeled Docker cyber-range dev backend;
  Docker-backend results are never reported as final FANET results.

## Hard rules (from spec §0, §26)

- DVD upstream stays **pristine** — modify only via `dvd/…/patches/` or the
  stack-generator, never edit the submodule in place.
- LLM selects only **registered atomic actions** (spec §12); never generates
  arbitrary commands, shells, URLs, or MAVLink packets.
- Attack/deception success is judged by **environment state**, not LLM self-report.
- **No fabricated results** — no performance numbers before real runs exist.
- No secrets committed. All external commands get timeouts. Deny non-experiment IPs.
- Python ≥3.11, type hints, `ruff`/`mypy`/`pytest`, Pydantic/JSON-schema I/O.
- Work is organized as a **Workstream DAG** (Tracks A/B/C/D), not a strict linear phase
  chain. A task may proceed when all declared dependencies in its workstream/DAG are
  complete. FANET host remediation (Track C) does **not** block application-layer attacker
  and deception development on the explicitly labeled Docker cyber-range **development**
  backend. Docker-backend results are never reported as final FANET results.
  See [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md).

## Commands

```bash
make check       # read-only host prerequisite check (installs nothing)
make bootstrap   # clone + pin upstream DVD submodule (network, one time)
make audit       # print key audit facts
```

## Conventions

- Use `docker compose` (v2 plugin), not `docker-compose`.
- Project image tags must be namespaced (avoid colliding with prior host images
  like `dvdfanet-*`, `mirage-*`).
- Networks: FANET `10.20.0.0/24` (spec §6.1); management net isolated from attacker.

## Research documentation rules

1. 연구용 API 추가 전 대응되는 DVD Native 기능을 문서화한다.
2. Rule-based Context-aware Baseline(S3/H3) 없이 LLM 기여를 주장하지 않는다. 방어조건은
   S0–S4/H0–H4 5-조건이며(S2 Static Token·S3 Rule-based Context-aware 필수), H3 vs H4는
   ID/OOD Split으로 분리한다. 연구용 API 추가 전 대응 DVD Native 기능을 문서화한다.
3. Static과 Context-aware Token의 노출 수·단계·깊이를 동일하게 유지한다.
4. Utility Weight를 최적값으로 표현하지 않는다.
5. Weight Profile 민감도 분석 없이 특정 가중치 결론을 확정하지 않는다.
6. Pre-containment와 Post-containment 결과를 분리한다.
7. LLM은 off-board inference로 취급한다(On-board·에너지 = OUT_OF_SCOPE).
8. Peer-reviewed / Preprint / Official documentation / Repository evidence를 구분한다.
9. Research Extension API는 `PLANNED`와 `IMPLEMENTED` 상태를 구분한다.
10. 성능 수치가 없으면 Placeholder/TODO를 사용하고 값을 생성하지 않는다.
11. Honeydrone은 정상 Routing Path의 필수 Relay가 될 수 없다.
12. 단일 Topology 결과를 전체 FANET에 일반화하지 않는다.

## Repository creation rules

Canonical Directory Registry는 [`docs/DVD_FANET_HONEYDRONE_SPEC.md`](docs/DVD_FANET_HONEYDRONE_SPEC.md) §23
및 본 규칙을 따른다. 새 파일·디렉토리 생성 전 아래를 준수한다.

1. Canonical Directory Registry를 따른다.
2. 동일 목적의 파일/디렉토리를 중복 생성하지 않는다.
3. 파일 생성 전 기존 파일 검색을 수행한다.
4. 현재 Phase에 필요하지 않은 Skeleton을 생성하지 않는다.
5. Markdown 주요 문서는 `UPPER_SNAKE_CASE.md`를 쓴다(예외: `README.md`, `CLAUDE.md`, `STATUS.md`).
6. Python·Shell은 `lower_snake_case`를 쓴다.
7. ADR은 `NNNN-kebab-case.md`를 쓴다(네 자리, 번호 재사용 금지).
8. Runtime 결과는 `artifacts/`에만 저장한다.
9. 공통 Schema는 최상위 `schemas/`에만 저장한다.
10. `mcp_server/`, `honeydrone/`, `attacker/`, `verifier/` 명칭을 대체명으로 중복하지 않는다.
11. `*:Zone.Identifier`는 프로젝트 파일로 취급하지 않는다.
12. 자동 생성 파일은 `generated/`에 두고 직접 수정하지 않는다.
13. 새 최상위 디렉토리는 ADR 또는 명세 변경 없이 생성하지 않는다.
14. 파일명에 `final`, `latest`, `copy`, `new`, `v2`를 사용하지 않는다.
15. 기존 사용자 파일을 Rename하기 전 참조경로와 Git 상태를 확인한다.

### Canonical directory registry (create only when the phase needs it)

| Concept | Canonical | 금지 대체명 |
|---|---|---|
| MCP tools | `mcp_server/` | `mcp/`, `tools_server/`, `tool_server/` |
| Deception | `honeydrone/` | `defender/`, `deception/`, `honeypot/` |
| Attacker | `attacker/` | `attack_agent/`, `red_agent/`, `llm_attacker/` |
| Verification | `verifier/` | `evaluator/`, `judge/`, `validator_engine/` |
| Experiment | `experiment/` | `experiments/`, `runner/`, `simulation/` |
| Stack gen | `stack_generator/` | `generator/`, `compose_generator/` |
| Config | `configs/` | `config/`, `settings/` |
| Results | `artifacts/` | `results/`, `outputs/`, `runtime/` |
| Visualization | `visualization/` | `dashboard/`, `gui/`, `ui/`, `web_ui/`, `monitor/`, `viewer/` |

Directories are created **per phase** (see `docs/IMPLEMENTATION_PLAN.md`), never all at once.
`docs/` holds only design/ADR/status — no code, logs, captures, or CSV.

## GUI / visualization scope

- **Full DVD / Gazebo 3D / gzweb rendering is excluded.** Do not run `docker-compose.yaml`
  (full) or any 3D world rendering; the runtime backend is **DVD Lite** only.
- **The DVD GCS GUI is NOT removed** — `ground-control-station-lite` stays an **optional**
  development/validation interface (`OPTIONAL_DEVELOPMENT_UI`); usable under WSLg/X11 for
  single-UAV debugging, never required by automated experiments.
- **A lightweight integrated 2D swarm visualization is the planned PRIMARY research
  visualization** (`visualization/`, management-plane only, read-only; attacker cannot
  access it). See [`docs/SWARM_2D_VISUALIZATION_PLAN.md`](docs/SWARM_2D_VISUALIZATION_PLAN.md)
  and [`docs/adr/0011-2d-swarm-visualization-boundary.md`](docs/adr/0011-2d-swarm-visualization-boundary.md).
- **Automated outcome verification is headless and UI-independent** — the Environment
  Verifier judges success; the UI only displays results. Final swarm monitoring uses one
  integrated 2D dashboard, not per-UAV GUI windows.
