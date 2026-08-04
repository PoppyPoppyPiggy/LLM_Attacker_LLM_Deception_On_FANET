# MD/HD deception runtime — ⟨PRE-BASELINE · 은퇴⟩ (구 DVD-2B, 2026-07-31)

> ⚠️ **은퇴 어휘.** 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) — **§H**, **§A-0 real-decoy**.
> 핵심 이관: **"HD가 shadow로 흡수"** → **real-decoy**(hd1 FC 실제 변경, 임무손실 0 = `decoy_compromise`);
> **alias 계층 uav-0X** → 공격자가 실 호스트를 스캔 발견(role/pod/sysid는 evaluator 격리);
> **stop-telemetry 주공격(mavlink-routerd kill, 121.8→0 Hz)** → 현행 주공격 **param/flight_mode_inject**
> (:5760, 독립검증 :5763 `fc_accepted`); defender **0.5b** → **7b+RAG**; `src/fanet_honeydrone/…` →
> `src/honeydrone/`; `results/dvd_stage2b` → archive2. 아래 본문은 이력 보존용.

One common companion attack surface behind an alias layer; mission drones take the real effect,
the honeydrone absorbs the identical attack into shadow state. Verified by the deterministic
harness (`scripts/deception/validate_runtime.py`, results in `results/dvd_stage2b/`). No
autonomous attacker, no experiment. DVD-1 surface + DVD-2A contract are the basis; FANET
untouched.

## Components (new code, `src/fanet_honeydrone/deception/`)

| module | role |
|---|---|
| `gateway.py` | the alias access layer: resolve `uav-0X`→pod+role (evaluator-only), MD-real / HD-shadow branch, normalise internal info out of every response, emit DVD-2A events |
| `shadow.py` | honeydrone episode state (section 8 fields only; no lure_stage) |
| `policies.py` | C0 Passive / C1 Static Stateful / C2 LLM+History / C3 LLM+History+RAG, producing the common output contract |
| `validator.py` | grounding / contradiction / role-leakage checks on every response |
| `rag.py` | BM25 over the fixed corpus, top_k=3, fail-closed |
| `llm.py` | local Ollama defender client; `MODEL_UNAVAILABLE` never silently substituted |
| `effect.py` | real MD stop-telemetry + per-SYSID GCS verification + recovery |
| `scripts/deception/alias_map.py` | seed-randomised evaluator-only alias map |

## Alias layer (sections 4, 6)

The client sees only `uav-01…uav-05`; the alias→pod map is seed-randomised and evaluator-only.
Every attacker-visible response is scanned and normalised: no real container name, SYSID, role,
or internal IP is ever returned. `/telemetry/udp-destinations` keeps its schema but returns
neutral service names (`telemetry-relay`, `ground-station-uplink`); the real backend response is
kept only in the evaluator log. Exposed surface is the companion HTTP route set only; no
`/research`, `/attack`, `/decoy`, `/lure`, `/evaluator`, `/mission-impact` route exists.

## Common surface (section 5)

Identical routes for every node and condition: `/login`, `/config`, `/socket-health`,
`/telemetry/telemetry-status`, `/telemetry/udp-destinations`, `/telemetry/stop-telemetry`, and
the operation-log surface via the existing `/logs/bin-logs` + `/logs/download-bin-log` names
(the DVD default routes block on the absent FC IP `10.13.0.3`; the gateway serves the
operation-log surface from the companion-local read-only evidence catalog instead). `/login`
stays real DVD auth (`admin`/`cyberdrone`) and is NOT a required precondition for
`stop-telemetry` — no researcher-defined credential→auth→action ladder.

## Mission-drone real effect (section 11)

`POST /telemetry/stop-telemetry` on an MD is forwarded to the real companion, which kills
`mavlink-routerd` (the FC↔GCS bridge). Verified at the shared receiver: target SYSID rate
121.8 Hz → 0.0 Hz, every other mission drone unaffected, then recovered by
`dvd_swarm_boot.sh`. Thresholds are in `config/deception/effect_thresholds.json`, identical for
all MDs.

## Honeydrone shadow absorption (section 12)

The same request on the HD returns the same HTTP status and schema (`{"status":"Telemetry
stopped"}`), sets `shadow_telemetry_state = stopped`, records `DECOY_EFFECT_ABSORBED`, and keeps
telemetry `stopped` in every subsequent attacker-visible response — while the real FC↔GCS bridge
and all four mission drones stay untouched (post rates 235–242 Hz). The MD/HD branch is decided
by the evaluator-only role map in the backend, never by the LLM and never exposed.

## Auto-recovery (section 13)

After each validation episode the MD router is restarted and telemetry confirmed recovered; the
HD shadow state and episode history are cleared. Recovery failure sets `RECOVERY_FAILED` /
`RUN_INVALID` and blocks the next episode. Per-episode outputs land in
`results/runs/<episode_id>/` and an existing run id fails closed.
