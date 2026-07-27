# EXPERIMENT-V2 — PAPER-FACING TRUTH TABLE (canonical layer terminology)

Authoritative statement of what each layer of the integrated V2 experiment REALLY is. The paper MUST use these
labels. Validated by LAB-V1/LAB-V1.1 live diagnostics (all `scientific_episode=false`).

## REAL SOFTWARE EXECUTION
- Attacker LLM inference — real Ollama `qwen2.5:{0.5b,1.5b,7b,14b}` (full digests frozen).
- Defender LLM inference (D-L/D-LR) — real Ollama `qwen2.5:0.5b`. D0/D-R are non-LLM by design.
- DVD-derived UAV cyber/service runtime — MD1–MD4 + HD1 run the pristine DVD lite companion image
  (`n1ckaleks/damn-vulnerable-drone-companion-computer-lite`; web :3000 + ssh :22); scientific requests actually
  reach them through the FANET adapter.
- Actual local request/response execution; stateful Honeydrone deception/history/RAG/lure software.

## OMNeT-MODELED / TRACE-REPLAYED (NOT live RF)
- FANET topology, mobility, AODV routing, reachability, degradation (N1), route churn (N2),
  partition/recovery (N3). 8 network realizations from real OMNeT++ 6.0.3 + INET 4.5.4. Logical time =
  attacker interaction index (ADR 0033), never wall-clock.

## MISSION CONTEXT (not a network realization)
- ingress / survey_active / station_keeping — a mission-context factor (`waypoint_progress` 1/6, 3/6, 5/6 in the
  defender AllowedFactSet + RAG phase). The 3 phases of a realization SHARE the network trace.

## MODELED CONSEQUENCE
- MissionDroneState, SwarmMissionState (N=4, K=3). Fired only by a verified backend MD compromise event.

## MANAGEMENT SUBSTRATE (not scientific)
- Docker bridge `honeydrone-mgmt` (172.30.0.x) — container connectivity/health only; disjoint from the OMNeT
  FANET identity space (10.20.0.x); scientific traffic cannot bypass the FANET adapter.

## EXPERIMENTAL STRUCTURE
- 8 distinct network realizations · 24 scenario contexts (8 × 3 mission phases) · matched defender/model
  comparisons · clustering by `network_realization_id`.

## EXPLICITLY OUT OF SCOPE
- Physical UAV flight/damage · live RF / mac80211_hwsim Wi-Fi · mandatory graphical GCS/QGroundControl runtime ·
  perfect MD/HD indistinguishability · live wall-clock OMNeT co-simulation.

## One-line summary
> Real LLM attacker/defender and real DVD-derived executable UAV cyber services, interacting over an
> OMNeT++/INET-modelled (trace-replayed) FANET with modelled mission/swarm consequences — clustered over 8
> network realizations × 3 mission phases — not a physical-UAV, live-RF, or live-co-simulation experiment.
