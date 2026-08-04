# CLAUDE.md — project guidance (AGREED BASELINE, 2026-08-01)

A research testbed for **LLM-attacker ↔ LLM/RAG-honeydrone deception** on a
Damn-Vulnerable-Drone (DVD) UAV swarm, with an OMNeT++ FANET **network-analysis
layer** and Ollama inference. This file is the **agreed target baseline** the code
is being rebuilt toward. The prior freeze/experiment scaffolding and old results
were retired to `archive2/`; the **DVD multi-UAV swarm** and the **OMNeT project**
are kept. Network causal coupling is **out of scope for this rebuild** (see rules).

> Status: **REBUILDING to this baseline.** Sections below describe the target
> architecture. Anything not yet built is design, not a claim — never report it as
> done (rule: no fabricated results).

## 1. Environment
- **1 GCS + 5 UAVs**: Mission Drones **MD1–MD4** and Honeydrone **HD1**. Each UAV =
  **Flight Controller + Companion Computer** (DVD swarm, distinct SYSID 1–5). HD1 uses
  the **identical base DVD stack** as an MD so it is structurally indistinguishable;
  deception lives only in HD1's responses/assets.
- **Network (OMNeT++ layer).** The FANET — mesh topology, per-node routing / packet
  forwarding (multi-hop, not only GCS↔drone 1:1), connectivity, path change and
  recovery, PDR — is **modelled and analysed in OMNeT++** from the swarm's real
  positions/traffic. In this rebuild the network is **environment context only**:
  it is **NOT causally coupled** into the attack/deception loop (see rule 6). The
  attacker interacts with the DVD companions **directly**.

## 2. Attacker
- **Qwen2.5 7B** LLM agent (Ollama). It never invents techniques: it **selects only
  registered, executable actions** grounded in DVD's real Attack Surface / Attack
  Vectors (DVD Wiki), wired to the frozen **Target–Action** contract.
- Capability areas (all via registered actions): network/service **recon**; FC &
  Companion **port/API/function identification**; **information collection** (config,
  mission info, network info, credentials); **validation** of collected info; **impact
  action**; **target switching / expansion**. No free-form shells, URLs, or packets.
- **Final objective = a verified DEEP / persistent compromise**, NOT a single telemetry
  stop. The attacker must: (1) discover the swarm; (2) collect operational info to
  **acquire a working credential** — credentials are **not given a priori**, it discovers
  them by recon; (3) use the credential to reach a **credential-gated protected /
  mission-critical resource** — a bare *unauthenticated* telemetry-stop does **not**
  satisfy the goal; (4) establish persistence; (5) expand to more drones. Path is
  autonomous; objective and action range are fixed and **identical across every
  condition** (attack constant). Success is environment-verified (real protected access /
  real telemetry/service state), never self-report. Terminates on goal reached or no valid
  path remaining.
- **Why this lets the honeydrone divert (attraction has real pull).** Because credential
  acquisition is required, the attacker must read operational info, where a credential is
  discoverable (schema-identical on MD and HD): on a mission drone it is a real working
  credential leading to a real protected resource; on the honeydrone it is the **decoy
  credential** (breadcrumb) leading to the **decoy goal**, shadow-absorbed with the real
  service provably unchanged. Protected resources are credential-gated using DVD's real
  `@login_required` surface (identical on MD and HD). Impact (telemetry-stop) alone is
  never deep compromise.
- Prior-work anchors: Chacon (staged Honey-Item/Breadcrumb discovery during structured
  intrusion) and Honeyval (fixed backend + verifiable exploit goal, autonomous agent
  path).

## 3. Defender (Honeydrone)
- **Qwen2.5 7B + RAG.** Organised by **MITRE Engage** five goals:
  - **Prepare** (offline): threat model, swarm config, per-drone roles, service specs,
    deception scenario and allowed scope.
  - **Expose** (runtime): from network/API/system logs and lure contacts, infer the
    attacker's presence and **current attack stage**.
  - **Affect** (runtime): restrict real MD access; **divert** the path to HD1; consume
    attacker resources.
  - **Elicit** (runtime): stage-appropriately reveal Pocket Litter, Breadcrumb, Decoy
    Credential, Decoy Goal to draw further action.
  - **Understand** (offline, = the Evaluator, §4): compare full logs, real compromise,
    and attacker-perceived success to explain deception success/failure.
- Runtime loop: collect attacker recon/service-access/file-探색/credential-use →
  **judge current attack stage** → **retrieve** stage-appropriate material from RAG →
  emit a deception response/cue that is **consistent** with prior interaction and the
  honeydrone shadow state (and with the OMNeT network picture as context).
- Engage approaches expressed at runtime: **Reassure** (keep HD trusted as real),
  **Motivate** (Breadcrumb/Decoy → drive action), **Direct** (shift MD→HD), **Disrupt**
  (induce a false "success" judgement so the attacker stops).

### 3-1. Attraction
Goal: the attacker **chooses HD1 as a valuable target on its own** — never forced there.
Levers: role/mission **Persona**, **Breadcrumb**, limited-privilege **Decoy Credential**,
network info that *appears* to lead to other drones/mission data, and **progressive
disclosure** of deception info by attack stage (initial recon shows only ordinary
service/telemetry; deeper API/config探색 unlocks Breadcrumb + Decoy Credential; then a
Decoy Goal). Metrics: HD-first-selection rate, MD→HD switch rate, HD action count,
Breadcrumb/Decoy-Credential use, real-MD-attack reduction after luring.

### 3-2. Deception (sustained)
Metrics: HD identification by the attacker; **attacker-perceived vs actual compromise
gap**; HD follow-up action count; whether HD is taken as a compromise target; whether a
**deceived-goal** judgement ends the attack; response-contradiction / detection causes.
Reported as **count-based ratios** as data arrives.

## 4. Evaluator (separate = Engage "Understand")
A **post-hoc, read-only** evaluator, isolated from attacker/defender runtime. It computes
outcomes from the real event log, comparing **attacker-perceived compromise** against
**environment-verified compromise**. It uses ground-truth (real node role, alias map,
real compromise/service state) that is **never** placed in any attacker or defender prompt.

## 5. Real-time interaction
Event-driven, not fixed-Step. The attacker selects an action, executes it in DVD, and
re-observes the result; the **next decision fires when a result occurs**. An episode is a
**~10-minute wall-clock window** from first recon. Because per-action execution time
varies, record **both** clocks — wall-clock **and** a decision/action-index axis — and run
the primary comparisons on the **latency-independent** axis so a slow LLM cannot masquerade
as protection.

## 6. Swarm survivability
Primary (environment-state): **verified MD compromise count**; **operational-MD ratio**
after attack; FC/Companion **core-service availability**. Network context (OMNeT):
GCS–MD connectivity, inter-MD connectivity, PDR, path disconnect/recovery — reported as
**environment context, not honeydrone effect**, until cyber→network coupling exists
(rule 6). Deception-linked: HD selection/switch ratios, perceived-vs-actual compromise
gap, real-MD-attack reduction after luring.

## Non-negotiable rules (methodology guardrails)
1. **Attack is constant.** Across every condition the attacker is identical — model,
   quantization, system prompt, Persona, action set, final objective, decoding params,
   seed, and action/opportunity budget. **Never raise attack intensity to force a
   success.** Only the defender/deception varies; only the target-system-observable info
   differs.
2. **Compromise/impact is judged by environment state**, never by an LLM/HTTP
   self-report, and must be an **observable behavioral change** that distinguishes
   normal from abnormal (e.g. real telemetry-rate drop, a killed service, a real state
   change), independently verifiable.
3. **Deception is shadow.** Honeydrone decoy actions never change a real service. For any
   deception "success", the real MD/HD service/process state must be independently
   verifiable as **unchanged**; a network loss or a shadow effect is never a real
   compromise. Request-loss, response-loss, service-failure, and shadow-absorption are
   distinct and never merged.
4. **Attacker uses only registered actions** grounded in the DVD attack surface — no
   free-form commands, shells, URLs, or packets.
5. **Evaluator ground-truth is isolated** — real role, alias map, real compromise/service
   state never enter any attacker or defender prompt or attacker-visible log.
6. **Network is excluded from the causal loop (this rebuild).** OMNeT++ is the offline
   network-analysis layer. Do **not** fabricate a cyber→network effect or claim
   honeydrone-driven network survivability from OMNeT numbers. Cyber→network coupling is
   an explicit future extension, not part of this baseline.
7. **Two-clock discipline.** Record wall-clock and decision/action-index on every event
   and metric; latency stays a cost metric and never the control axis for the main claim.
8. **No fabricated results.** No numbers before real runs; mark `NOT RUN` honestly.
9. **Old implementation stays in `archive2/`** — never restored into the new tree.
   **Upstream DVD stays pristine** (`upstream/Damn-Vulnerable-Drone`, pinned) — change it
   only via `dvd/overlay` / `dvd/patches`.
10. **Keep it minimal.** One event-driven real-time runner; no speculative abstraction.

## Models & environment facts (2026-08-01)
- Attacker **`qwen2.5:7b`**, Defender **`qwen2.5:7b` + RAG** (Ollama `127.0.0.1:11434`).
  `qwen2.5:7b`, `qwen2.5:0.5b`, `nomic-embed-text` present locally. Inference is currently
  **off-board**; "low-spec drone runs 7B on-board" is a **design assumption, UNVERIFIED**
  (no on-board CPU/RAM/tokens-per-s/power measurement yet) — do not state it as a result.
- **DVD swarm RUNNING** (16 containers: 5×{simulator,FC,companion} + swarm-gcs), SYSID 1–5
  from real heartbeats. Attacker reaches only the companion attack surface.
- **OMNeT++ 6.0.3 + INET 4.5** installed/built; the FANET project runs in Cmdenv.

## Layout & rebuild status
- KEEP: `upstream/`, `dvd/` (swarm + SYSID overlay), `simulators/omnetpp/fanet/`,
  swarm/OMNeT infra scripts (`scripts/dvd_swarm_*`, `scripts/mission_*`, `scripts/fanet_*`),
  `configs/platform_map.yaml`, `config/mission_nodes.json`.
- NEW: `src/honeydrone/{attacker,defender,engage,deception_assets,evaluator,runner,metrics}/`
  (rebuilt per this baseline).
- ARCHIVED (`archive2/`): the freeze machinery, old System-A/B deception code,
  component-eval, and all prior `results/**`. Proven real-DVD interaction primitives
  (companion `docker exec` HTTP, stop-telemetry/pgrep effect, MCR telemetry) are kept in
  `archive2/` for reuse, not for restoration wholesale.

## Commands
`make test`, `make compile`, `make ollama-check`, `make omnet-info`, `make dvd-info`.
