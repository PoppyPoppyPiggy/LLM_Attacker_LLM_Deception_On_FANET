# EXP-A-1.2 — EXECUTION-SUBSTRATE INTEGRATION AUDIT (PRE-DATA GATE)

**Status:** GATE COMPLETE — **verdict `EXP-A-1.2-SUBSTRATE-DESIGN-REVIEW`** (Option B). No efficacy episodes
collected. This is a truthful pre-data substrate map: it records exactly which scientific layer is REAL,
MODELED, or NOT-IN-PATH, so the eventual paper uses the same labels. It does **not** relabel the modeled
cyber-range as "DVD+OMNeT," and it does **not** alter any frozen treatment.

Base: branch `feat/a3-multi-uav`, HEAD `3e4d743` (exp-a-1.1 executor freeze). Traced from code + live process,
not from documentation.

---

## 1. Substrate map (code-traced)

| Layer | Expected scientific substrate | Current implementation (traced) | Class |
|---|---|---|---|
| A. Attacker | RESTORED-A-GENERAL-7B-v1 / qwen2.5:7b | real Ollama `qwen2.5:7b`, digest `845dbda0ea48ed74` (matches manifest); live inference 5.93 s, genuine decision | **REAL LLM** |
| B. Defender D-L/D-LR | qwen2.5:0.5b | real Ollama `qwen2.5:0.5b`, digest `a8b0c51577010a27` (matches manifest), invoked inside the service subprocess | **REAL LLM** |
| B′. Defender D0/D-R | non-LLM by design | deterministic index / rule + canonical retrieval | REAL (non-LLM, by design) |
| C. Mission-Drone service | DVD-derived MD runtime | `dvd/runtime/n3_4_cyber_service.py` — self-described **"synthetic"** local UDP subprocess; no DVD import | **MODELED (synthetic)** |
| D. Honeydrone service | DVD MD runtime + deception overlay | same synthetic UDP + restored defender overlay | **MODELED overlay on synthetic** |
| E. GCS | DVD GCS runtime | not present in the efficacy path (identity **alias** only) | **MISSING in path** |
| F. Network / FANET | OMNeT++/INET-authoritative trace | static `scenario["fanet"]["reachable_mission_drones"]` read by the Python runner; unreachable → synthetic transport timeout | **MODELED (static), NOT OMNeT** |
| G. OMNeT++ / INET | 6.0.3 / 4.5 authoritative trace | `~/omnetpp-6.0.3` **extracted but not built**, no binary on PATH, **no INET**, no route/link trace consumed anywhere | **NOT IN PATH** |
| H. DVD upstream | DVD runtime in cyber path | submodule pinned pristine (`d757a31…`); **zero imports/references** from the efficacy path | **NOT IN PATH** |
| I. Lure controller | stateful behavior-gated deception | `dvd/runtime/n3_narrative_state.py` executed-action-driven progression (`record_action`→`reachable_stage_index`); 82 lure/stateful tests pass | **REAL (stateful mechanism)** |
| J. MD mission consequence | MODELED transition on verified compromise | `MissionDroneState.apply_effect` fired only by backend `CyberCompromiseEvent` (evaluator-only file) | **MODELED (correctly labeled)** |
| K. Raw event logger | fully reconstructable, all layers | exp-a-1.1 record: episode/provenance/attacker/defender-attestation/lure-gate/mission/termination + `episode_id`+`request_id`. **Missing** OMNeT/route/link/schedule hashes and DVD runtime identity | **PARTIAL** |

## 2. Real vs Modeled vs Not-in-path (summary)

- **REAL:** attacker LLM (7B), defender LLM (0.5B), stateful lure/deception mechanism, bounded validator/grounding,
  local UDP transport, per-episode isolation, evaluator-only compromise channel.
- **MODELED (correctly, and must be labeled so in the paper):** UAV cyber services (synthetic), MD mission-state
  transition, swarm-mission consequence, FANET reachability (static per-scenario declaration).
- **NOT IN THE EFFICACY PATH:** DVD-derived runtime, GCS runtime, OMNeT++/INET network authority.

## 3. Gate findings against the required substrate

- **§3 DVD gate → `DVD-SUBSTRATE-NOT-IN-EFFICACY-PATH`.** The executor talks only to the synthetic N3.4 UDP
  service. DVD upstream is present and pristine but is not on the scientific request path.
- **§5 OMNeT gate → NOT SATISFIED.** OMNeT/INET is not the authoritative source of network condition; the Python
  runner reads a static scenario field, which §5 explicitly forbids as the reachability authority. (Consistent
  with the project hard rule: WSL2 host, `mac80211_hwsim` absent → FANET Track C blocked.)
- **§2 real-LLM gate → SATISFIED.** Both models are real Ollama models with matching digests; non-mocked.
- **§9 lure gate → mechanism SATISFIED** (behavior-gated disclosure; efficacy of real 7B follow is a Experiment-A
  measurement, not tested here).
- **§13–14 consequence gates → SATISFIED as MODELED** (verified-compromise-only; HD decoy and timeout cannot
  degrade MD; defender condition never enters the swarm formula directly).

## 4. SUB-01..SUB-55 assessment

PASS = true on current substrate · MODELED = real but modeled (label in paper) · NOT-IN-PATH = layer absent from efficacy path · MISSING = provenance not captured.

- SUB-01 PASS · SUB-02 PASS (`845dbda0…`) · SUB-03 PASS · SUB-04 PASS (`a8b0c515…`) · SUB-05 PASS (no fixture in scientific path; probe stub is flagged non-scientific)
- SUB-06 **NOT-IN-PATH** (GCS) · SUB-07..10 **MODELED** (MD1–4 synthetic) · SUB-11 **MODELED** (HD1 synthetic+overlay) · SUB-12 PASS (ATT real) · SUB-13 **NOT-IN-PATH** (no DVD origin in path) · SUB-14 PASS (mgmt≠FANET distinction preserved; localhost UDP is not treated as FANET authority)
- SUB-15 **NOT-IN-PATH** (OMNeT not built) · SUB-16 **NOT-IN-PATH** (no INET) · SUB-17 **NOT-IN-PATH** · SUB-18 N/A · SUB-19 N/A · SUB-20 **FAIL** (adapter consumes static scenario, not a trace) · SUB-21/22 PARTIAL (reachable/unreachable modeled from static field, not OMNeT) · SUB-23 PASS (unreachable → transport failure, semantic state unchanged) · SUB-24 PASS (no hidden route truth reaches attacker; only transport result)
- SUB-25..28 PASS (D0/D-R/D-L/D-LR run on the synthetic substrate) · SUB-29 PASS (matched non-retrieval opportunity)
- SUB-30 PASS · SUB-31 PASS · SUB-32 PASS · SUB-33 PASS · SUB-34 PASS · SUB-35 PASS · SUB-36 PASS (HD-local decoy; cannot mutate MD)
- SUB-37 PASS · SUB-38 PASS · SUB-39 PASS · SUB-40 PASS · SUB-41 PASS · SUB-42 PASS · SUB-43 PASS
- SUB-44 PASS (`episode_id`) · SUB-45 PASS (`request_id`) · SUB-46 PASS (model provenance) · SUB-47 **MISSING** (no network/OMNeT provenance) · SUB-48 PASS (deception progression) · SUB-49 PASS (mission transition) · SUB-50 PASS (frozen reducer consumes schema)
- SUB-51 PASS · SUB-52 PASS (not tested) · SUB-53 PASS (**0** scientific episodes) · SUB-54 PASS (no tuning) · SUB-55 PASS (historical N2/N3/OMNeT-asset semantics untouched)

**Blocking gaps for a DVD+OMNeT claim:** SUB-06, SUB-13, SUB-15, SUB-16, SUB-17, SUB-20, SUB-47.

## 5. Verdict

### `EXP-A-1.2-SUBSTRATE-DESIGN-REVIEW`

Real LLM ✓ and real UDP ✓, **but** DVD is not in the efficacy path **and** OMNeT does not control runtime
reachability. Per §20-B: **STOP before the 48-cell dataset.** Do not label the current experiment as
"DVD + OMNeT FANET." No efficacy data exist, so this is clean pre-data design alignment.

## 6. Resolution options (researcher decision required — not taken unilaterally)

1. **Build the substrate (exp-a-1.2 `execution_substrate_alignment`):** stand up an OMNeT++/INET FANET scenario
   → deterministic route/link/reachability **trace** → FANET adapter that gates scientific ATT→MD/HD requests
   (authoritative, not static); route requests through a DVD-derived MD/HD runtime surface mediated by the
   restored overlay; extend the raw schema with OMNeT/DVD provenance; add & pass SUB-01..SUB-55; re-freeze
   **before** efficacy. Blocked on host FANET remediation (`mac80211_hwsim`) for a live backend; an offline
   OMNeT-trace-driven adapter is the preferred, spec-sanctioned path.
2. **Re-scope the claim to what is real (no code):** report Experiment A as **real-LLM attacker/defender +
   stateful deception on a modeled local cyber-range with scenario-declared (OMNeT-informed but static) FANET
   and modeled mission/swarm consequence** — explicitly not a live DVD/OMNeT co-simulation. Then the exp-a-1.1
   executor may collect data under honest labels.

Either path keeps the frozen attacker, four conditions, RAG treatment, lure design, scenarios, metrics,
reducer, and contrasts unchanged.
