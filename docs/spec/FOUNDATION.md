# FOUNDATION — ⟨PRE-BASELINE · 은퇴⟩ (구 clean-slate rebuild, 2026-07-31)

> ⚠️ **은퇴.** 현행 연구/구현 baseline은 **`CLAUDE.md`(2026-08-01)** + **`TERMINOLOGY.md`**이다.
> 이 문서의 전제 다수가 폐기: **FANET-mediated interaction invariant**(요청·응답이 FANET 통과)는
> 네트워크 인과 배제(rule 6)로 은퇴 → OMNeT은 **오프라인 분석**; **FANET–DVD 브리지 "NOT POSSIBLE"
> 게이트**는 미채택(향후 확장); `src/fanet_honeydrone/` 스켈레톤 → **`src/honeydrone/`**(구현됨);
> 모델 attacker `14b`/defender `0.5b` → **둘 다 `qwen2.5:7b`**(defender +RAG).
> 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) **§H**. 아래 본문은 이력 보존용.

This is the sole research/implementation baseline for the rebuilt package. All
prior designs and the prior implementation were **removed from the repository**;
they are not archived in-tree. A verified external safety backup exists outside
the repository and must never be imported or restored into the new code.

## 1. What the repository now contains (allowlist)
- `simulators/omnetpp/fanet/` — real OMNeT++/INET FANET project.
- `upstream/Damn-Vulnerable-Drone/` — pinned DVD submodule `d757a31…`.
- `dvd/` — DVD runtime overlay/patches/compose (+ manifests).
- `src/fanet_honeydrone/` — the new skeleton.
- `tests/`, `configs/`, `docs/spec/`, `pyproject.toml`, `Makefile`, `README.md`,
  `CLAUDE.md`, `.env.example`, git config.
- `docs/schemas/` — kept because the OMNeT project's own scripts
  (`export_traces.py`, `validate_results.py`, `validate_impairment_schedule.py`)
  read `docs/schemas/fanet_*` at runtime (direct OMNeT dependency).
- `scripts/verify_dvd_overlay_target.sh` — kept because the DVD overlay compose
  requires it before applying (direct DVD dependency); the rest of `scripts/`
  was removed.

## 2. What was removed
The entire prior research implementation and its data: the previous consolidated
package, all old flat modules, old research configs, results/artifacts, figure
templates, visualization, duplicate audit/design docs, the old phase docs, the
old 16-turn runner, and the reachability-gated coupling — **deleted from the
repository** (preserved only in the external backup).

## 3. Target system (minimal)
```
Attacker Agent  <->  OMNeT++/INET FANET  <->  DVD UAV Service / Honeydrone
                                   ^
                                 Ollama (off-board inference)
```
1 GCS, 4 Mission Drones, 1 Honeydrone, 1 Attacker, a FANET–DVD bridge, a stateful
Honeydrone, and one sequential simulation-time runner.

Explicitly **out of scope now**: attacker prompt design, Honeydrone LLM response
design, RAG, the lure FSM, time-based metrics, mission-task/energy models,
CTMC/SMDP, a general EventQueue, multi-agent, and any paper results.

## 4. FANET-mediated interaction (the invariant)
A request is injected into the FANET; the DVD service runs **only** if the
request is delivered; the response traverses the FANET back; the attacker sees a
result **only** if the response is delivered (else timeout). Request-loss and
response-loss are distinct, and neither is a service failure or a deception
success. The "check reachable then call DVD directly" shortcut is forbidden.
See `FANET_DVD_BRIDGE.md`.

## 5. Baseline status (2026-07-31, this environment)
- **OMNeT — RUNNABLE** (corrected 2026-07-31): OMNeT++ 6.0.3 + INET 4.5 are
  installed and built (`/home/user/omnetpp-6.0.3`, `/home/user/inet4.5`); after
  `source .../setenv`, `opp_run` runs the FANET project and `T3-M0-AODV` passes
  (Cmdenv). The prior "STATIC ONLY / toolchain absent" was wrong. See
  `docs/audit/FANET_CLI_VALIDATION.md`.
- **DVD — STATIC ONLY**: Docker present; overlay compose over the pinned lite
  stack verified by reading; not run.
- **Ollama — RUN/OK**: endpoint `127.0.0.1:11434` reachable; has `qwen2.5:32b`,
  `qwen2.5:7b`, `nomic-embed-text`. The planned `qwen2.5:14b` (attacker) and
  `qwen2.5:0.5b` (defender) are **not yet pulled** — pull before any real run;
  do not silently substitute.
- **FANET–DVD bridge — NOT POSSIBLE as-is**: the OMNeT project has no external
  interface / real-time scheduler. Needs Option A (INET emulation) or B (custom
  module + lockstep). Researcher decision required before implementation.

## 6. Skeleton (interfaces only)
`src/fanet_honeydrone/{models,ollama_client,fanet_bridge,dvd_adapter,attacker,
honeydrone,runner}.py`, `tests/test_{message_models,ollama_client}.py`,
`configs/{models,system}.yaml`, `docs/spec/{FOUNDATION,FANET_DVD_BRIDGE,
TERMINOLOGY}.md`. Only `models.py` and `ollama_client.py` are concrete; the rest
raise `NotImplementedError`. Terminology/notation is frozen in `TERMINOLOGY.md`.

## 7. Next-step gate
Implementation is **paused** here. Before writing bridge/attacker/Honeydrone
logic: (a) pull the two target models or record a deviation; (b) obtain an OMNeT 6
+ INET host; (c) select bridge Option A or B; (d) re-ground the action set onto
real DVD endpoints.
