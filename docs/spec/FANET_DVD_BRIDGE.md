# FANET–DVD BRIDGE — ⟨PRE-BASELINE · 전제 은퇴⟩ (구 2026-07-31)

> ⚠️ **전제 은퇴.** 이 문서의 목표("요청·응답이 실제로 FANET을 통과", 브리지 Option A/B, RT 스케줄러,
> reachability-gate 논쟁)는 **네트워크 인과 배제(CLAUDE.md rule 6)로 전부 은퇴**했다. 현행: 공격자는
> DVD companion과 **직접** 상호작용하고, **OMNeT++는 오프라인 FANET 분석**(환경 컨텍스트/§4)일 뿐
> 공격·기만 루프에 결합하지 않는다. 정본: [`TERMINOLOGY.md`](TERMINOLOGY.md) **§H**.
> **여전히 참고 유효:** §1(보존된 OMNeT/INET 프로젝트의 정적 사실 — `FanetT3Network`, AODV, 위치/사거리).
> §3 브리지 아키텍처·§5 블로커·§6 결정 게이트는 **미채택(향후 확장)**이다. 아래 본문은 이력 보존용.

> Goal: **Actual FANET-mediated service interaction** — a request and its
> response actually traverse the OMNeT++/INET FANET; the DVD service runs only
> if the request is delivered, and the attacker sees a result only if the
> response is delivered. The reachability-gated shortcut ("Python checks
> reachable, then calls DVD directly") is **forbidden** (agreement §4.9).
>
> This document reports the **static** feasibility finding and the concrete
> components needed. No bridge code is implemented in this phase.

## 1. What the preserved OMNeT project actually is (STATIC, verified)

`simulators/omnetpp/fanet/` — a real INET project:

- Network `FanetT3Network` (`ned/FanetT3Network.ned`): 7 `AodvRouter` nodes
  (GCS, MD1–4, HD1, ATT), `Ipv4NetworkConfigurator` assigning `10.20.0.x`,
  `UnitDiskRadioMedium`. Positions + `communicationRange` (250 m) define the T3
  adjacency.
- Routing AODV (on-demand); mobility M0 static + M1 BonnMotion replay of a real
  ArduPilot trajectory (`generated/md3_mobility.bonnmotion`).
- Traffic today = **synthetic UDP flows** (`UdpBasicApp`/`UdpSink`, F1–F4) with
  fixed send intervals. These are validation generators, **not** request/response
  service interactions. `sim-time-limit 45s` (80s for M1).
- Result path = **offline recording** (scalars/vectors/eventlog).

## 2. Feasibility finding — current state = NOT bridged

**There is no external interface in the project.** A grep across all `.ini`/`.ned`
finds **no** real-time scheduler (`cSocketRTScheduler`/`scheduler-class`), **no**
INET emulation modules (`Ext*Interface`, `ExternalApp`, packet sockets), **no**
socket/`emulation` configuration. The simulation is a closed, offline
discrete-event run.

Consequently, **an external Python process cannot today inject a request into the
running FANET, nor receive a FANET-delivered response.** The only historical
coupling was the (now-discarded) trace reader that consumed offline output — i.e.
category **C, reachability-gated**, which is exactly what we are moving away from.

CORRECTION (2026-07-31): OMNeT++ 6.0.3 and INET 4.5 **are installed and built**
here (`/home/user/omnetpp-6.0.3`, `/home/user/inet4.5/src/libINET.so`); after
`source /home/user/omnetpp-6.0.3/setenv`, `opp_run` runs the FANET project and
`T3-M0-AODV` passes in Cmdenv (see `docs/audit/FANET_CLI_VALIDATION.md`). The
earlier "STATIC ONLY / toolchain absent" note was wrong (setenv was not sourced).
What remains unbuilt is only the **DVD↔OMNeT external-transport bridge** (INET
emulation), not the toolchain.

## 3. Two viable bridge architectures (choose one — needs researcher decision)

### Option A — INET emulation (real packets, hardware-in-the-loop)
Run OMNeT/INET in **real-time emulation** so simulated nodes exchange **real**
IP packets with host-side network namespaces where the DVD services (and the
attacker) actually listen.
- OMNeT/INET: real-time scheduler (`cSocketRTScheduler`), `ExtInterface` /
  `ExtUpperEthernetInterface` on GCS/MD/HD/ATT nodes bound to host TAP/veth.
- Host: veth/netns per node on `10.20.0.0/24`; DVD containers bound to their
  FANET IPs; attacker as a real host process.
- Time: wall-clock synced (real-time). Loss/delay/partition come from INET.
- Pros: requests/responses genuinely traverse the FANET; least custom code.
- Cons: heavy host networking; real-time only (no faster-than-real replay);
  couples DVD container networking to INET.

### Option B — custom external-app module + lockstep scheduler
Add INET C++ apps + a scheduler that exchanges messages with the Python bridge.
- NED/C++: a `ServiceEndpointApp` on each node; an injection app on ATT; a
  scheduler bridging a UNIX socket/FIFO to Python; request-ID preserved end to end.
- Python: `FanetTransport` (skeleton in `fanet_bridge.py`) sends a `ServiceRequest`;
  on the arrival callback the `DvdEndpointAdapter` runs the real DVD call; the
  `ServiceExecutionResult` is re-injected as a response message.
- Time: simulation-time lockstep — OMNeT advances by `Delta t_n` per interaction;
  LLM wall latency stays out of sim time.
- Pros: keeps DVD as ordinary HTTP; supports non-real-time; matches the models in
  `models.py` directly.
- Cons: custom C++ modules + a correct sim-time/Python sync contract.

## 4. Minimum records each interaction must emit (both options)
`source, destination, destination service/port, request_send_time,
request_arrival_time, request_path, request_delivery_status, service_start/end,
response_send_time, response_arrival_time, response_path, response_delivery_status,
timeout_reason` — mapped onto `NetworkDeliveryResult` + `ServiceResponse`.

## 5. Blockers (must clear before implementation)
1. **No external interface / RT scheduler in the OMNeT project** — must be added
   (Option A or B). *Design decision required.*
2. ~~OMNeT toolchain absent~~ **CORRECTED**: OMNeT++ 6.0.3 + INET 4.5 are installed
   and built here and run the FANET project (Cmdenv). No toolchain blocker; only the
   emulation bridge (Option A/B) remains to be added.
3. **DVD service surface**: the real DVD exposes SITL/MAVLink + web/companion
   HTTP, not the archived synthetic `status/read_artifact/access_protected_resource`
   endpoints. The action set must be re-grounded onto real DVD endpoints (or a
   thin, explicitly-labelled DVD service module added) before `dvd_adapter.py`.
4. **Time-sync contract** (Option B) — exact `Delta t_n` accounting and the
   attacker/OMNeT handshake are unspecified.

## 6. Decision gate
Do **not** implement a bridge, and do **not** fall back to a reachability gate,
until the researcher selects Option A or B and an OMNeT 6 + INET host is
available. Until then `fanet_bridge.py` and `dvd_adapter.py` stay as skeletons
that raise `NotImplementedError`.
