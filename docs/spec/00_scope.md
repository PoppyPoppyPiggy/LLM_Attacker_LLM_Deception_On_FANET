# 00 — Scope

> 이 문서가 답하는 질문: 이 연구는 무엇을 주장하고, 무엇을 측정하며, 무엇을 명시적으로 다루지 않는가?

This document is the entry point of the `docs/spec/` instruction set. It fixes the
research question, the contribution claims and how each is verified, the in-scope and
out-of-scope boundaries, the position of OMNeT++, and the single canonical glossary that
every other doc in the set inherits. All code-fact claims cite
`audit_out/S11/EXTRACT.md` (hereafter EXTRACT) by section, or are marked UNVERIFIED /
TBD. Numbers appear only when tagged RECORDED (measured, from EXTRACT) or CONFIRMED
(static-readable, cited file:line). No number is invented here.

---

## 연구질문 (Research question)

Does a defender that varies only the **information-richness** of a structurally identical
honeydrone (HD) — never its access difficulty — measurably increase a fixed LLM
attacker's share of budget and dwell spent on the mission-worthless HD instead of the
mission-critical drones (MD), so that verified real-mission loss falls, without the
attacker being able to tell HD from an MD?

(One interrogative sentence; the operational metrics that answer it are defined in
`08_metrics.md`, not here.)

---

## 기여 주장 (Contributions)

Each contribution is stated as a claim followed by `verified by:` — the concrete
artifact, measurement, or check that would confirm or falsify it.

1. **C1 (theoretical — the two-layer coherence constraint, D2).** A CPS honeydrone must
   satisfy deception on **two** layers simultaneously: an **Information layer** (the
   content, order, and depth of exposed assets) and a **Behavior layer** (the observable
   operation of the drone and its reaction to attack). The contribution is the explicit
   **coherence constraint**: the Behavior layer must never disprove what an
   Information-layer asset claims, because any behavior/asset contradiction is a
   detection cue. This is the CPS-specific theoretical contribution.
   verified by: a formal statement of the constraint in
   `02_system_model.md §Node attributes` and the parity/coherence check list in
   `02_system_model.md §Parity requirements`; falsified if any exposed asset value can
   be contradicted by an observable behavior the attacker can trigger on the same node.
2. **C2 (mechanism — attraction is information-richness, not easier breach, D3).** HD
   raises attacker interest by exposing MORE config/credential/mission/topology
   information than an MD, while access difficulty (authentication, service surface,
   defensive posture) is held IDENTICAL on MD and HD.
   verified by: the parity items in `02_system_model.md §Parity requirements` (same
   container image, same route set, same response-key set, same injection-acceptance
   rate); falsified if any measured access-difficulty item differs between MD and HD.
3. **C3 (forged assets that actually work, D4).** Every forged asset presented on HD is
   functional inside HD; values are pre-built and environment-registered in an unexposed
   pool; the defender chooses only timing/order/depth, never the values; the pool is
   IDENTICAL across conditions.
   verified by: the asset-pool provenance requirement in `02_system_model.md` and
   `04_assets.md`; falsified if a presented asset value fails to function on
   HD, or if the pool contents differ between condition B0 and condition B.
4. **C4 (real-decoy environment-verified outcome, D1).** HD is a REAL drone whose FC
   state actually changes under attack; the environment never returns a false execution
   result; HD carries no mission (mission-loss = 0), so an HD compromise is a
   `decoy_compromise` while an MD compromise is `real_mission_loss`. Compromise is judged
   only from independent environment state, never from an HTTP or LLM self-report
   (CLAUDE.md rule 2).
   verified by: evaluator reads FC state on the verifier-only backplane
   (EXTRACT §2, `evaluator/verify.py:37`, `:10`); `md_hits` counts only
   `class=="real_mission_loss" and accepted` (EXTRACT §2, `episode.py:237`);
   `stop_telemetry` never counts as compromise (`episode.py:318-323`). Falsified if any
   compromise decision derives from a response body the attacker's own action produced.
5. **C5 (fixed attacker as a control still yields diverse trajectories, D5/D9).** The
   attacker is fixed on every knob (model, prompt, persona, action set, objective,
   decoding params, seed axis, budget) and treated as a CONTROL whose judgment,
   trajectory, and rationale are the dependent variables; the defender is the manipulated
   variable.
   verified by: the fixed-attacker facts in EXTRACT §1 (single frozen dataclass
   `config.py`, frozen prompt sha256 `508fdd…`, 16-action registry); trajectory-variance
   measured in pilot (TBD-VARIANCE, `08`/`11`). Falsified if pilot trajectory
   variance ≈ 0 (D9: experiment void).

> UNVERIFIED-against-decision: the live tree (HEAD `8bab7f1`) still implements a
> shadow `/stop-telemetry` and an HTTP control-token gate, which D1 discards
> (EXTRACT §4). Until the code is reconciled, C4 is a decision, not an
> implementation claim. See `11_open_items.md`.

---

## 범위 내 (In scope)

- One GCS + four mission drones (MD1–MD4) + one honeydrone (HD1), each UAV = ArduPilot
  SITL Flight Controller + Companion Computer, on the running DVD swarm (16 containers,
  EXTRACT §3).
- The attacker reaching only the **companion** attack surface (HTTP :3000, MAVLink UDP
  :5760, RTSP :554), using only the 16 registered actions (EXTRACT §1, §3; CLAUDE.md
  rule 4).
- A defender that manipulates only the Information layer of HD (timing/order/depth of a
  fixed asset pool) and the coherence of the Behavior layer, organized by MITRE Engage
  (see `05_defender.md` and `03_deception_model.md §5`; TBD-ENGAGE-ID for the official
  activity/ID matrix).
- Environment-verified compromise via the evaluator on the verifier-only backplane
  (:5763), post-hoc and ground-truth-isolated (EXTRACT §2; CLAUDE.md rules 2, 5).
- Two conditions only: **B0** (no lure) vs **B** (lure) (EXTRACT §2, no B1/B2/B3 in
  code).
- Two clocks: mission wall-clock (survivability axis) and attacker decision/cost clock
  (efficiency axis); see `08_metrics.md` and TBD-SEED-AXIS.

---

## 범위 외 (Out of scope)

1. **Wireless-layer attacks (excluded).** In the live plane the wireless layer is
   entirely inert: there is no `mac80211_hwsim`, `hostapd`, `wpa_supplicant`, or monitor
   mode; **all links are Docker `veth`** (EXTRACT §3, `F_wireless.txt`). There is no RF
   medium to attack, so jamming, deauth, injection at the PHY/MAC, and RF eavesdropping
   are not representable and are excluded. (RF/physical is also listed as an out-of-scope
   attacker in `01_threat_model.md §Out-of-scope attacker`.)
2. **Firmware attacks (excluded).** The Flight Controller is ArduPilot SITL, not a
   physical autopilot with flashable firmware; the attacker reaches only the companion
   surface and never the FC backplane (EXTRACT §3, FC backplane `tcp:<fc_ip>:5763` is
   verifier-only, closed to the attacker). Bootloader tampering, firmware flashing, and
   supply-chain firmware implants have no live surface here and are excluded. MAVFTP
   msgid 110 (a firmware/file read+write channel) is blocked wholesale in the live tree
   (EXTRACT §4) and `mavftp_list`/`mavftp_read` are RETIRED actions (EXTRACT §1).
3. **Network causal coupling (excluded, CLAUDE.md rule 6).** OMNeT++ is an offline
   network-analysis layer and is NOT coupled into the attack/deception loop. No
   cyber→network effect and no honeydrone-driven network-survivability claim is made from
   OMNeT numbers. Coupling is an explicit future extension (see below and
   `02_system_model.md §네트워크 구조`).

---

## OMNeT++의 위치 (Position of OMNeT++)

OMNeT++ 6.0.3 + INET 4.5 (EXTRACT §3) model the FANET topology, routing, and packet
delivery **offline**, from the swarm's positions, as **environment context only**. Its
radio (`UnitDiskRadio`, `communicationRange=250m`, `ignoreInterference=true`) is a
deterministic validation radio, **not** a calibrated 802.11/SNIR/path-loss model —
`omnetpp.ini` self-labels this (EXTRACT §5e). OMNeT numbers (PDR, delay, topology edges,
hop stratification) are reported RECORDED as env context and are **never** a honeydrone
effect or a network-survivability claim (EXTRACT §5e; CLAUDE.md rules 3, 6). The N0–N3
network profiles are RETIRED because, as implemented, they produced no distinguishable
FANET states (radio + seed noise dominate; within-profile spread 0.107 > every
between-profile diff 0.074) and a guard refuses them (EXTRACT §5e). Whether OMNeT++
appears in the paper at all is undecided → **TBD-OMNET**. Full detail lives in
`02_system_model.md §네트워크 구조` and the KEEP docs `DVD_OMNET_FANET_ROLE.md`,
`FANET_RESEARCH_SCOPE.md`, `FANET_MINIMUM_ENVIRONMENT.md`.

---

## 용어집 (Glossary)

Single canonical definition for every term used across the doc set. Derived from
`TERMINOLOGY.md §A-0..§H` (cited). Where the source has an internal conflict, this
glossary follows §A-0 (real-decoy) as canon and flags the retired §C mapping.

| Term | Canonical definition | Source |
|---|---|---|
| Mission drone (MD1–MD4) | `mission_drone`, `md1`–`md4`, `mission_critical=true`; a real DVD UAV that carries a mission. | TERMINOLOGY §A |
| Honeydrone (HD1) | `honeydrone`, `hd1`, `mission_critical=false`; a **REAL** DVD drone identical in stack to an MD, running the same FC+Companion; deception lives only in exposed information + coherent behavior, not in a fake stack. | TERMINOLOGY §A-0, §A |
| real-decoy | The model where HD's FC state **actually changes** under attack (observable behavioral change, satisfies rule 2), but the changed drone is mission-worthless so mission loss = 0. NOT the old "shadow" model. | TERMINOLOGY §A-0 |
| `real_mission_loss` | Environment-verified compromise of an MD that removes a mission-critical drone; the only class counted in `md_hits`. | TERMINOLOGY §A, EXTRACT §2 (`episode.py:237`) |
| `decoy_compromise` | Environment-verified real change on HD1 whose mission loss is 0; attacker-perceived success with zero real mission cost. | TERMINOLOGY §A-0 |
| perceived vs actual gap | The distance between attacker-perceived compromise and environment-verified mission loss; the deception outcome measure. | TERMINOLOGY §A-0 |
| Flight Controller (FC) | ArduPilot SITL; identity via `SYSID_THISMAV`; verifier-only backplane `tcp:<fc_ip>:5763`. | TERMINOLOGY §A, EXTRACT §3 |
| Companion Computer | The one attacker-facing component: HTTP :3000, MAVLink UDP :5760, RTSP :554. | TERMINOLOGY §A, EXTRACT §3 |
| Attacker | Fixed control: `qwen2.5:7b` via Ollama, frozen dataclass, 16 registered actions, frozen system prompt (sha256 `508fdd…`). | EXTRACT §1, §7 |
| Defender | `qwen2.5:7b` + BM25 RAG; manipulates HD Information-layer timing/order/depth only. | EXTRACT §2 |
| Evaluator | Post-hoc, read-only, ground-truth-isolated; reads FC state on :5763 (= Engage "Understand"). | EXTRACT §2, TERMINOLOGY §C |
| Episode | `run_episode()`; a ~10-min wall-clock mission window; unit of survivability measurement. | TERMINOLOGY §A, EXTRACT §2 |
| Two clocks | mission wall-clock (`wall_clock_ms`) + decision-index (`decision_index=n`), both on every event. Which is primary → TBD-SEED-AXIS. | EXTRACT §2, TERMINOLOGY §F |
| Condition B0 / B | B0 = no lure; B = lure. The only two conditions in code. | EXTRACT §2, TERMINOLOGY §D |
| Information layer | Content/order/depth of exposed assets (the manipulated deception surface). | D2, TERMINOLOGY §C |
| Behavior layer | Observable operation of the drone and its reaction to attack; must not contradict any asset claim. | D2 |
| Asset pool | Pre-built, environment-registered, unexposed set of functional forged values; identical across conditions; defender picks only timing/order/depth. | D4 |

### Forbidden synonyms (never used interchangeably)

Each pair below names two **distinct** events or quantities. Merging them is a
methodology error (TERMINOLOGY §F, §G; CLAUDE.md rule 3).

- **request-loss** ≠ **response-loss** ≠ **service-failure** ≠ **decoy-absorption** — four
  distinct events; never merged (TERMINOLOGY §F "결과 분리 원칙"). (Note: decoy-absorption
  as a shadow mechanism is itself retired by D1; the term is kept only to name the
  forbidden merge.)
- **`real_mission_loss`** ≠ **`decoy_compromise`** — real mission removed vs real change
  on a mission-worthless drone (TERMINOLOGY §A-0, §G).
- **access-difficulty** ≠ **information-richness** — access-difficulty (auth, service
  surface, posture) is held IDENTICAL MD vs HD; only information-richness varies (D3).
- **compromise (environment-verified)** ≠ **self-report / HTTP 200** — compromise is only
  the evaluator's backplane read; a 200 or an LLM claim is not compromise (rule 2).
- **honeydrone** ≠ **fake/simulated drone** — HD is a real drone; "shadow/fake change" is
  retired (TERMINOLOGY §A-0, §H).
- **decision-index (`n`)** ≠ **wall-clock (`wall_clock_ms`)** ≠ **LLM latency** — three
  separate axes; latency never advances `n` (TERMINOLOGY §F).

### Document map

The single instruction set the implementer and the paper Methods both read:

- **New numbered spec set** (this rebuild — the canonical instruction set): `00_scope.md`
  (this file), `01_threat_model.md`, `02_system_model.md`, `03_deception_model.md`,
  `04_assets.md`, `05_defender.md`, `06_attacker.md`, `07_conditions.md`, `08_metrics.md`,
  `09_validity.md`, `10_testbed_mods.md`, `11_open_items.md`.
- **KEEP reference docs** (env detail, cited by name): `DVD_NATIVE_ATTACK_SURFACE.md`,
  `DVD_SWARM_RUNTIME_CONTRACT.md`, `DVD_SYSTEM_ROLE.md`, `PLATFORM_AND_NETWORK_MODEL.md`,
  `DECEPTION_INTERACTION_NETWORK_DESIGN.md`, `FANET_MINIMUM_ENVIRONMENT.md`,
  `FANET_RESEARCH_SCOPE.md`, `DVD_OMNET_FANET_ROLE.md`, `QUALITATIVE_DECEPTION_RUBRIC.md`,
  `TERMINOLOGY.md` (canonical vocabulary).
- **Audit / fact records**: `audit_out/S11/EXTRACT.md` (the only sanctioned source of
  code/env/measured facts) and its upstream audit outputs under `audit_out/`.

---

## 이 문서가 정의하지 않는 것

- The attacker's location, privilege, and prior-knowledge boundary — see
  `01_threat_model.md`.
- Node attributes, parity requirement details, network structure, and observation
  channels — see `02_system_model.md`.
- The deception mechanism, two layers, coherence constraint, spiral, and Engage mapping —
  see `03_deception_model.md`.
- The asset pool schema, reference structure, and provenance mechanics — see `04_assets.md`.
- The registered action set, grounding, and attacker fixed spec — see `06_attacker.md`.
- The defender decision problem, D-RoE/Disclosure Policy/Gating Criteria, and RAG — see
  `05_defender.md` (TBD-ENGAGE-ID).
- The condition set (B0/B) and control structure — see `07_conditions.md`.
- Metric formulas, censoring, statistics, and which clock is primary — see `08_metrics.md`
  (TBD-SEED-AXIS); compromise thresholds are RECORDED in EXTRACT §5b.
- Validity threats and reviewer responses — see `09_validity.md`.
- Testbed modifications vs upstream and discarded items — see `10_testbed_mods.md`.
- OMNeT++ topology numbers and their inclusion decision — see `02_system_model.md §네트워크 구조`
  and the KEEP docs (TBD-OMNET).
- All unresolved decisions and code-vs-decision mismatches — see `11_open_items.md`.
