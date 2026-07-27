# LAB-V1 — SCIENTIFIC TRUTH TABLE (canonical layer terminology for the paper)

This is the authoritative statement of what each LAB-V1 layer **actually is**, verified end-to-end by the
increment-G diagnostics (D1–D13, all `scientific_episode=false`). The paper MUST use exactly these labels.

## REAL SOFTWARE EXECUTION
- **Attacker inference** — real Ollama `qwen2.5:7b` (RESTORED-A-GENERAL-7B-v1, digest `845dbda0ea48`), live
  autonomous decisions (D6). No fixture in the real path.
- **Defender inference (D-L / D-LR)** — real Ollama `qwen2.5:0.5b` (digest `a8b0c5157701`), grounded structured
  choice (D7). D0/D-R are non-LLM by design.
- **DVD-derived UAV cyber services** — MD1–MD4 and HD1 run the pristine DVD lite companion image
  (`n1ckaleks/damn-vulnerable-drone-companion-computer-lite`, web :3000 + ssh :22); scientific requests actually
  reach them through the FANET adapter (D3: delivered, HTTP 200).
- **Local request/response execution** — real UDP/HTTP transport on the management substrate.
- **Stateful Honeydrone deception software** — lure controller (`n3_narrative_state`), DefenderObservableHistory,
  RAG retriever, progressive disclosure (behavior-gated, D9/D10).

## OMNeT-MODELED / TRACE-REPLAYED (NOT live RF)
- FANET **topology, mobility, routing (AODV), reachability, delay/loss, partition/recovery** — produced by real
  OMNeT++ 6.0.3 + INET 4.5.4 (`FanetT3Network`, 7 nodes @ 10.20.0.x) and consumed as a normalized trace by the
  one authoritative FANET adapter (D1 reproducible; D4 unreachable→transport failure; D5 recovery). Logical time
  = attacker interaction index (ADR 0033), never wall-clock.

## MODELED CONSEQUENCE
- **MissionDroneState** — modeled transition fired ONLY by a verified backend MD compromise event (D12); HD
  decoy / timeout / LLM text / defender condition cannot degrade it (D11).
- **SwarmMissionState** — modeled from MissionDroneState + OMNeT-authoritative FANET reachability, requirement
  N=4/K=3; the defender condition never enters the formula (D13).

## MANAGEMENT SUBSTRATE (not scientific)
- Docker bridge `honeydrone-mgmt` (172.30.0.0/24) carries container connectivity and health only. It is **not**
  the FANET (10.20.0.x is the OMNeT identity space); scientific ATT→UAV traffic cannot bypass the FANET adapter
  (D4 proves an OMNeT-unreachable node is not contacted even while healthy on the bridge).

## EXPLICITLY OUT OF SCOPE
- Physical UAV flight or damage. Live RF / `mac80211_hwsim` Wi-Fi emulation. A live OMNeT wall-clock
  co-simulation. A mandatory graphical GCS/QGroundControl runtime (GCS is a modeled FANET/mission node here).

## One-line summary for the paper
> Real LLM attacker/defender and real DVD-derived executable UAV cyber services, interacting over an
> OMNeT++/INET-modelled (trace-replayed) FANET with modelled mission/swarm consequences — not a physical-UAV,
> live-RF, or live-co-simulation experiment.
