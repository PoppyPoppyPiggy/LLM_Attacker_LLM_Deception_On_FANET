# LAB-V1 — INTEGRATED FANET HONEYDRONE RESEARCH LAB: ARCHITECTURE & REALITY ARCHAEOLOGY

**Status:** increment A (architecture + code-grounded reality archaeology + smallest-defensible-surface design).
No efficacy episodes. No scientific data. Base: branch `feat/a3-multi-uav`, HEAD `6eecb7a`.
Historical executable freeze `PRE_EXP_A_1_1_HEAD = 3e4d743` is preserved and NOT confused with CURRENT_HEAD.

This document records what is **verified real/available today** (with evidence), the DVD multi-instance
limitation, the **smallest defensible DVD-derived swarm surface**, the exact host capability still required,
and the build plan (§43 A–G). It uses the mandated terminology (§6/§45): REAL SOFTWARE vs OMNeT-MODELED/REPLAYED
vs MODELED CONSEQUENCE.

---

## 1. External substrate — VERIFIED (live commands, this host)

| Dependency | Required | Observed | Status |
|---|---|---|---|
| OMNeT++ | 6.0.3, `opp_run` | `/home/user/omnetpp-6.0.3/bin/opp_run` → "Version: 6.0.3, build 240223-17fcae5ef3" | **VERIFIED** |
| INET | v4.5.4 @ `0a1d4097…` + built lib | `git describe`=v4.5.4, HEAD=`0a1d4097331b6731639fd07dd742bd560470c720`, `out/clang-release/src/libINET.so` (56 MB) | **VERIFIED** |
| Docker | usable | 29.5.1, Compose v5.1.3, privileged run `PRIVILEGED_OK`, `docker ps` works (no sudo) | **VERIFIED** |
| Ollama | 7B+0.5B | 0.21.0; `qwen2.5:7b` digest `845dbda0ea48`, `qwen2.5:0.5b` digest `a8b0c5157701` (both match frozen manifest; 7B live inference 5.9 s, non-mocked) | **VERIFIED** |
| DVD upstream | pristine `d757a31…` | submodule clean at pin | **VERIFIED PRISTINE** |
| OMNeT FANET model | 7-node NED/INI | `simulators/omnetpp/fanet/{omnetpp.ini, ned/FanetT3Network.ned}` — GCS/MD1-4/HD1/ATT at 10.20.0.x, AODV, UnitDiskRadio (N1-1) | **EXISTS (reuse per §10)** |

**DVD-derived cyber surface runs here.** `docker compose -f docker-compose-lite.yaml up -d flight-controller-lite
companion-computer-lite` (no sudo) started both; companion served **HTTP 302 on :3000** (web), `sshd` on :22, a
python service on :554; flight-controller exposed MAVLink SITL on :5760. Torn down cleanly afterward (`down -v`).

## 2. Reality archaeology — current efficacy path (code-grounded)

| Layer | Expected role | Concrete implementation | Authority | Class |
|---|---|---|---|---|
| ATT | autonomous attacker | `attacker/restored_general_attacker.py` → Ollama `qwen2.5:7b` | real inference | **REAL** |
| Defender D-L/D-LR | 0.5B presentation | `dvd/runtime/r1b_honeydrone_defender.py` → Ollama `qwen2.5:0.5b` | real inference | **REAL** |
| Defender D0/D-R | non-LLM | rule/index + canonical retrieval | deterministic | REAL (by design) |
| MD1–4 / HD1 service | DVD-derived UAV runtime | `dvd/runtime/n3_4_cyber_service.py` — **synthetic** local UDP subprocess | modeled | **MODELED (not DVD)** |
| GCS | DVD GCS | absent from efficacy path (alias only) | — | **MISSING in path** |
| FANET | OMNeT-authoritative | static `scenario["fanet"]["reachable_mission_drones"]` read by the runner | scenario JSON | **MODELED (not OMNeT)** |
| OMNeT/INET | network authority | built + N1-1 model exists, but **not** in the exp-a-1.1 path | — | **NOT WIRED** |
| DVD upstream | cyber runtime | pristine; **runs** but not referenced by exp-a-1.1 | — | **NOT WIRED** |
| Lure controller | stateful deception | `dvd/runtime/n3_narrative_state.py` executed-action-gated (82 tests) | real | **REAL mechanism** |
| MD/swarm consequence | modeled | `MissionDroneState.apply_effect` on verified `CyberCompromiseEvent`; `swarm_mission_state.py` | modeled | **MODELED (correct)** |
| Event logger | correlated | exp-a-1.1 record: episode_id/request_id/attestation; **no** OMNeT/DVD provenance | partial | **PARTIAL** |

This confirms the EXP-A-1.2 audit: **LLM real, deception real, but DVD not in path and OMNeT not authoritative.**

## 3. DVD multi-instance limitation (§8)

DVD is a **single-drone** architecture: one `flight-controller` (ArduPilot SITL) + one `companion-computer`
(ROS 2 Humble + MAVProxy + web :3000 + ssh :22) + one `ground-control-station` (QGroundControl GUI) + one
`simulator` (Gazebo). The lite compose hardcodes single-instance identities: fixed container names, fixed IPs
`10.13.0.2–5`, a **shared** `serial-uart-socket` volume, and a single `ROS_DOMAIN_ID=42`. There is no native
MD1–4/HD1 multi-instance support. Producing a 5-node DVD-derived swarm therefore requires a **generated wrapper**
(outside pristine upstream): per-node container names, per-node bridge IPs, per-node UART sockets/MAVLink ports,
per-node ROS domain IDs. This is permitted by §7 (wrapper/overlay/replicated runtime definitions) and is the
smallest-defensible-surface work item for increment C.

**Host-capability gaps (evidence-based):**
- `ground-control-station-lite` requires `/dev/dri` (GPU) + X11 `DISPLAY` (`HEADLESS=0`). This host has **no
  `/dev/dri`** → the DVD GCS GUI cannot run headless. (Consistent with CLAUDE.md: GCS GUI is
  `OPTIONAL_DEVELOPMENT_UI`, never required by automated experiments.)
- `mac80211_hwsim` **absent** → the companion's virtual-Wi-Fi AP (hostapd/dnsmasq) features are unavailable
  (the standing Track-C block). Not needed when FANET condition is OMNeT-trace-authoritative rather than live RF.
- No non-interactive `sudo` → the upstream `start.sh` (root-required) is unavailable to automation; plain
  `docker compose` works and is the supported path.

## 4. Smallest defensible DVD-derived surface (proposed)

- **MD1, MD2, MD3, MD4, HD1** → each a DVD-derived node = `flight-controller-lite` (SITL/MAVLink backend) +
  `companion-computer-lite` (the cyber surface: web :3000, ssh :22), replicated via a generated wrapper compose.
  HD1 additionally mediated by the restored Honeydrone deception overlay (defender/history/lure/0.5B±RAG).
- **GCS** → represented as an OMNeT FANET vertex (`10.20.0.1`) + a management identity; the QGroundControl GUI is
  **not** stood up (host has no GPU/X11; GUI is optional per spec). Documented as MODELED/absent-GUI.
- **ATT** → the real 7B attacker process (management-side; reaches nodes only through the FANET adapter).
- **Gazebo/full simulator** → excluded (CLAUDE.md: full DVD excluded; lite only).

All cyber interaction traverses: `ATT action → FANET trace adapter (OMNeT-authoritative) → DVD-derived companion
service`. The Honeydrone overlay augments/mediates the DVD service; it does not replace the drone runtime.

## 5. Logical time ≠ wall-clock (§11/§31 — ADR required before implementation)

FANET trace state MUST advance on the **attacker autonomous interaction index**, NOT wall-clock, so 7B vs 0.5B
inference latency cannot confound the defender treatment. Proposed contract (to be fixed in an ADR before
increment D): `logical_time = autonomous_action_index`; one interaction step maps to a fixed OMNeT sim-time
increment recovered from the existing N1-1 `sim-time-limit`/schedule (not an invented constant). Wall-clock is
recorded separately as a cost metric only. Deterministic, treatment-independent, logged, reconstructable.

## 6. Network profiles (candidate, not frozen) & OMNeT trace pipeline

Profiles N0 nominal / N1 intermittent / N2 route-churn / N3 partition-recovery — parameter values to be recovered
from prior validated N1-3 impairment work (`docs/N1_3_FANET_IMPAIRMENT_REPLAY.md`), not invented. Pipeline:
`NED + omnetpp.ini + mobility + seed → opp_run (real) → raw result → canonical extractor → normalized trace →
SHA256`, preserving OMNeT version, INET tag+commit, NED/INI/mobility hashes, seed, raw-result hash, trace hash.
Same seed → equivalent normalized trace (canonicalize non-semantic metadata before hashing).

## 7. FANET adapter, provenance, labctl (design)

- **Adapter:** one authoritative module; consumes (scenario, logical_time, src, dst, normalized trace); returns
  reachable/timeout/delay/drop; the service/backend never invents FANET state. Management-network health may
  bypass FANET; scientific ATT→UAV traffic may not (§16). Unreachable ⇒ transport failure only, never lure/MD
  mutation (§17).
- **Provenance:** one versioned raw-event schema (§30) with correlation IDs `lab_session_id / scenario_id /
  episode_id / turn_id / action_id / request_id / omnet_trace_id`; evaluator-only truth segregated.
- **labctl:** `experiment/labctl.py` — `doctor`, `network {doctor,list,generate,inspect,verify}` (real opp_run),
  `dvd {up,status,down}`, `diagnostic {run,manual}` (real models allowed; `scientific_episode=false` always),
  `inspect {episode,network,lure,attacker}`, `plan {rq1,rq2,rq3}` (no execution), `experiment verify`;
  `experiment run` **fail-closed** until a future frozen integrated manifest authorizes it.

## 8. Candidate registries & RQ plans (planning only — never executed here)

Candidate 24 = 4 profiles × 3 phases (ingress/survey_active/station_keeping) × 2 registered OMNeT seeds
(`candidate=true, scientific_frozen=false`). RQ1 candidate 24×4 attacker scales (0.5b/1.5b/7b/14b — all present
locally; no pulls). RQ2/RQ3 candidate 24×4 defender conditions; primary D-LR vs D-L, secondary D-LR vs D-R, D0
reference; no expected ordering. Fixed reference conditions to come from canonical RQ design, not improvised.

## 9. Scientific terminology truth table (§45)

- **REAL SOFTWARE:** Ollama 7B attacker, Ollama 0.5B defender, DVD-derived companion/FC executable services,
  local request/response execution, stateful lure/deception software.
- **OMNeT-MODELED / TRACE-REPLAYED:** FANET mobility, routing, reachability, delay/loss, partition/recovery.
- **MODELED CONSEQUENCE:** `MissionDroneState`, `SwarmMissionState`.
- **NOT:** a physical-UAV experiment; not live RF; not a live OMNeT wall-clock co-simulation; Docker bridge ≠ FANET.

## 10. Build sequence (§43) and status

- **A. docs: integrated fanet lab architecture — THIS DOCUMENT (done).**
- B. feat: OMNeT FANET trace pipeline (reuse N1-1 model; add extractor + normalization + provenance) — TODO.
- C. feat: DVD multi-UAV runtime wrapper (generated per-instance compose; smallest defensible surface) — TODO.
- D. feat: FANET trace runtime adapter (+ logical-time ADR) — TODO.
- E. feat: unified lab event provenance schema — TODO.
- F. feat: researcher `labctl` CLI — TODO.
- G. test: LAB-01..LAB-70 gate + D1–D13 diagnostics + end-to-end reconstruction — TODO.

**PASS (§46) requires demonstrated end-to-end** OMNeT→trace→adapter→DVD service→real LLM→defender/RAG/lure→
request/response→modeled MD/swarm→correlated evidence, `scientific_episode=false`. Increments B–G remain.
