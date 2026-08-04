# 10 — Testbed modifications vs upstream DVD

> 이 문서가 답하는 질문: upstream Damn-Vulnerable-Drone 대비 이 테스트베드가 무엇을 바꿨고, 각 변경이 왜 필요했으며 결과에 어느 방향으로 편향을 주며, 무엇이 폐기되었는가?

Rule 9: upstream DVD stays pristine (`upstream/Damn-Vulnerable-Drone`, submodule pinned
`d757a31…`, EXTRACT §3); every change lives only in `dvd/overlay` / `dvd/patches` or in the
new `src/honeydrone/` tree. Status tags: `CONFIRMED file:line` (re-checkable per
`audit_out/S11/EXTRACT.md`), `RECORDED` (documented/measured snapshot), `UNVERIFIED`
(no source in EXTRACT). No numbers are invented here.

## 1. upstream 대비 차이 전수 (All differences vs upstream DVD)

Enumerated from EXTRACT §3–4 and the `docs/audit/` rebuild records. Each entry:
what / why / how it differs from upstream / bias direction / status.

### M1 — SYSID overlay (per-pod `drone.parm`)
- **What:** per-pod parameter files `dvd/overlay/swarm/params/{md1..md4,hd1}.parm` mounted
  read-only at `/overlay/sysid.parm`; boot script `sed`-replaces the `SYSID_THISMAV` line
  (ArduPilot takes the FIRST occurrence) to give SYSID 1–5.
- **Why:** upstream DVD is a single drone; the swarm needs distinct identities MD1–MD4 + HD1.
- **Differs:** upstream has one SITL/FC with the default SYSID; here five pods each get a
  distinct SYSID at boot.
- **Bias direction:** neutral on the deception result — identity only. `SYSID_THISMAV` is
  **excluded** from every compromise threshold (EXTRACT §5b), so it cannot leak into scoring.
  Operational caveat: injected at boot by `scripts/dvd_swarm_boot.sh`, **lost on a plain
  container restart unless re-run** (EXTRACT §3).
- **Status:** CONFIRMED (EXTRACT §3; `dvd/overlay/swarm/params/`, `scripts/dvd_swarm_boot.sh`).
  Detail: `docs/audit/DVD_SWARM_PLATFORM_REBUILD.md`.

### M2 — Companion `telemetry.py` overlay + HTTP control-token gate (S8-R1)
- **What:** overlay `dvd/overlay/companion-computer/interface/routes/telemetry.py` adds
  `control_token_required` (`telemetry.py:95-108`) wrapping 5 routes
  (`/telemetry/{start-telemetry, stop-telemetry, set_parameter, add-udp-destination,
  remove-udp-destination}`); per-pod 48-hex bearer at `/run/dvd/control_token`, fails CLOSED
  (401).
- **Why:** the S8-R1 "dual control gate" design, intended to create a credential-gated control
  surface.
- **Differs:** upstream exposes these JSON/control endpoints **without authentication**
  (EXTRACT §3, `docs/spec/DVD_NATIVE_ATTACK_SURFACE.md §"authentication is not the control
  gate"`).
- **Bias direction:** raises attacker difficulty **equally** on MD and HD (mechanism identical,
  no elimination clue), but it **deviates from DVD stock semantics** and is reversed by D1 —
  therefore this modification is a **discarded item** (see §3), not a kept design.
- **Status:** CONFIRMED (`telemetry.py:95-108`, EXTRACT §4). Detail:
  `docs/audit/DVD_COMPANION_TELEMETRY_VALIDATION.md`.

### M3 — mavlink-router `BlockMsgIdIn` + TCP→UDP :5760 move
- **What:** router blocks control/write message ids
  (`BlockMsgIdIn=23,76,75,11,44,73,39,45,41,38,243,70,69,82,84,86,110`) and moves the
  attacker endpoint from TCP to **UDP :5760 Server** (`TcpServerPort=0`). MAVFTP (msgid 110)
  blocked wholesale (dual-use read+write).
- **Why:** close the ungated MAVLink write/CreateFile path at the companion router.
- **Differs:** upstream exposes a TCP :5760 router with the full message set (no id block).
- **Bias direction:** narrows the attacker's MAVLink impact surface **uniformly** — config is
  md5-identical across all 5 pods (R1 `dd612b1f61e211450aeff1284ee01718`,
  H1 `c50c7c3332fa3b1cc19275c4b5664dc4`), so HD==MD with no elimination clue (EXTRACT §4).
  Direction: reduces available impact paths equally for both conditions.
- **Status:** CONFIRMED (config identity, EXTRACT §4) / RECORDED (per-pod measurements).
  Detail: `docs/audit/DVD_MAVLINK_PIPELINE_DIAGNOSIS.md`.

### M4 — Control-token boot issuance
- **What:** per-pod random 48-hex token written to `/run/dvd/control_token` (mode 600) at boot;
  env `DVD_CONTROL_TOKEN` overrides; `GET /telemetry/control-token` returns it **unauth**
  (`telemetry.py:312-321`).
- **Why:** supply the credential for the M2 gate.
- **Differs:** no such token in upstream.
- **Bias direction:** tied to M2; the unauth `control-token` endpoint means the "gate" is
  trivially bypassable — part of the discarded gate (see §3).
- **Status:** CONFIRMED (`telemetry.py:312-321`, EXTRACT §4).

### M5 — Attacker `network_executor` heartbeat-keepalive (MAVLink read recovery)
- **What:** sustained 1.0 Hz heartbeat with single-threaded interleave in the `_HB` helpers of
  `network_executor.py` (a separate keepalive **thread** corrupts pymavlink state → 0/5 reads).
- **Why:** make MAVLink read actions functional against the UDP-server router
  (`PARAM_REQUEST_READ` recovered to 5/5 all pods, was 0/5).
- **Differs:** attacker-side tooling in `src/honeydrone/`, not a change to DVD; upstream has no
  such client.
- **Bias direction:** attacker capability **enablement identical across all pods** → neutral
  between conditions; required for read-type actions to work at all.
- **Status:** RECORDED (measured 5/5; `network_executor.py` `_HB`, EXTRACT §4).

### M6 — `value_signal` UDP-hub seed (the deception asset that is actually deployed)
- **What:** `value_signal.seed(hd_pod, hub_dests)` does a `docker exec` sqlite insert into the
  companion UDP-hub table (`value_signal.py:29-41`), called once in condition B
  (`episode.py:111`) and reverted at teardown (`episode.py:185-186`).
- **Why:** plant the value/lure signal on HD1 so B differs from B0.
- **Differs:** not in upstream; an injected asset for the experiment.
- **Bias direction:** this **is** the intended independent variable (B vs B0), not a confound.
  Note the honesty caveat: it is the **only** asset actually deployed — `config_levels`,
  `persona`, `decoy_credential`, `decoy_goal` are computed and **discarded**, deployed to no
  container (EXTRACT §2, S9 findings #2–#3). The lure's runtime expression is therefore
  narrower than the design narrative.
- **Status:** CONFIRMED (`value_signal.py:29-41`, `episode.py:111,185-186`, EXTRACT §2).

### M7 — `DVD_HONEYDRONE` env-gated shadow `/stop-telemetry` absorption
- **What:** `telemetry.py:71` `_HONEYDRONE = DVD_HONEYDRONE=="1"`; on HD, `/stop-telemetry`
  returns byte-identical "stopped" success **without** killing `mavlink-routerd`
  (`telemetry.py:245-258`), while MD really kills it (`telemetry.py:263-288`);
  `/telemetry-status` reports stopped on both. Only hd1 sets `DVD_HONEYDRONE=1`
  (`dvd/compose/swarm-platforms-lite.yaml:165`).
- **Why:** shadow-absorb the stop on HD so the real service is untouched.
- **Differs:** upstream always kills the router on stop.
- **Bias direction:** creates a **behavioral MD/HD divergence on stop** that D1 forbids (HD must
  be a real drone whose FC state actually changes). This is a **discarded item** (see §3) — if
  left active it would make HD a fake, breaking Rule 2/Rule 3 separation.
- **Status:** CONFIRMED (`telemetry.py:71,245-288`; compose `:165`, EXTRACT §4).

## 2. 각 수정의 무엇·왜·편향 방향 요약 (Per-mod what / why / differs / bias)

| Mod | What | Why | Bias direction | Status |
|-----|------|-----|----------------|--------|
| M1 SYSID overlay | per-pod `SYSID_THISMAV` at boot | distinct swarm identities | neutral (identity excluded from scoring) | CONFIRMED |
| M2 token gate | `control_token_required` on 5 routes | S8-R1 gate design | equal difficulty ↑, but off-stock → **discarded (D1)** | CONFIRMED |
| M3 msgid block + UDP move | block control/write ids, UDP :5760 | close ungated MAVLink write | equal impact-surface ↓, no clue | CONFIRMED/RECORDED |
| M4 token issuance | 48-hex `/run/dvd/control_token` | credential for M2 | tied to M2 → **discarded** | CONFIRMED |
| M5 HB keepalive | 1.0 Hz single-thread interleave | recover MAVLink reads | equal enablement, neutral | RECORDED |
| M6 value_signal seed | sqlite UDP-hub insert on HD | plant the lure (B) | **is the IV**, not a confound | CONFIRMED |
| M7 shadow stop | env-gated fake "stopped" on HD | absorb stop into shadow | MD/HD divergence → **discarded (D1)** | CONFIRMED |

## 3. 폐기 항목 (Discarded items)

### 3a. Decided-discarded but STILL IMPLEMENTED in the live tree (HEAD `8bab7f1`, S8-R1)
These are the single biggest testbed items to record: the decision (D1) and the code are
**opposite**. Status = "decided-discarded, implementation incomplete."

- **Shadow `/stop-telemetry` (M7).** DISCARDED by D1 — HD is a real drone whose FC state
  actually changes; the environment never returns a false result (Rule 2). **Live code still
  implements it** (`telemetry.py:71,245-288`; compose `:165`, EXTRACT §4/§9). Superseded model
  docs: HONEYDRONE_SHADOW_STATE, DVD_MD_HD_RUNTIME, DVD_2C_EXPERIMENT_REMODEL. **Reversion
  required before any scored run** (cross-ref `09_validity.md` T10).
- **HTTP control-token gate (M2/M4).** DISCARDED by D1 — restores DVD's stock unauthenticated
  path, which **revives UDP-destination manipulation** (`add/remove-udp-destination`, the ME3
  path). **Live code still gates 5 routes** (`telemetry.py:95-108`, EXTRACT §4/§9). Reversion
  required before any scored run.
- **Decoy Credential = the real per-pod control token** and **Decoy Goal = the absorbed
  `stop_telemetry`** (TERMINOLOGY §C R2 block) — both rest on the discarded gate/shadow →
  superseded by D1; `TERMINOLOGY.md §A-0` already contradicts §C (internal canon conflict noted
  in EXTRACT §9). With the gate gone, the credential-gated deep-compromise endpoint is
  **unresolved** → `TBD-CRED-GATE` (`11_open_items.md`).

### 3b. Discarded alternatives (never adopted; kept as why-not record, EXTRACT §9)
- **FANET-mediated service interaction / OMNeT bridge** (Option A INET real-time emulation;
  Option B custom module + lockstep scheduler) — NOT adopted; excluded from the causal loop
  (Rule 6). INET emulation bring-up was blocked at the IPv4 configurator (co-located
  `eth0`+`wlan0` on an AODV node pulls the wired iface into the wireless subnet, INET 4.5
  `L3NetworkConfiguratorBase.cc`; source unmodified per Rule 9). RECORDED.
- **N0–N3 network profiles** — RETIRED; as implemented they produced no distinguishable FANET
  states (radio + seed noise dominate; ranking inverts between 3- and 10-seed runs;
  within-profile spread 0.107 > every between-profile diff 0.074). Guard
  `scripts/fanet_profile_guard.sh` refuses them with `RETIRED_NETWORK_PROFILE` (EXTRACT §5e).
- **Value/mission gradient via waypoint count** (HD given richer waypoint counts) — RETIRED
  (S6-0); uniform 40-wp; D3 relocates attraction to information-richness, not mission size.
- **Credential-ladder / auth-as-chokepoint** — withdrawn: DVD control endpoints are
  unauthenticated, so a ladder treating auth as a chokepoint would be fiction (EXTRACT §9).
- **First-impact-targeting primary endpoint** (S4-0) — RETIRED by S6-0; primary is the MD-A
  environment-verified compromise.

## 4. 공개 문안 (Publication-ready draft text)

> The testbed is a Damn Vulnerable Drone (DVD) UAV swarm of one ground control station and
> five companion-computer + flight-controller UAVs (four mission drones MD1–MD4 and one
> honeydrone HD1), running as sixteen containers. Upstream DVD is kept pristine and pinned;
> all changes are applied through a read-only overlay layer: per-pod SYSID assignment for
> distinct swarm identities, and a companion telemetry-route overlay. The honeydrone runs the
> identical DVD base stack and its companion MAVLink-router configuration is byte-identical to
> the mission drones, so it is structurally indistinguishable at the attack surface; the
> deception is **shadow-free** — HD1 is a real drone with mission-loss zero, and every
> compromise is judged from the flight-controller's ground-truth state rather than from any
> HTTP or LLM self-report. The attacker interacts with the companion attack surface directly;
> the FANET is modelled in OMNeT++ purely as offline environment context and is **not** coupled
> into the attack/deception loop, so no network-survivability effect is attributed to the
> honeydrone. Inference (attacker and defender, `qwen2.5:7b`) runs **off-board**; the claim
> that a low-spec drone could run a 7B model on-board is an **UNVERIFIED design assumption**
> (no on-board CPU/RAM/throughput/power measurement exists) and is not reported as a result.

## 이 문서가 정의하지 않는 것

- The attacker action semantics and grounding (owned by `06_attacker.md` / `06_attacker.md`).
- Compromise thresholds and mission design (owned by `08_metrics.md`).
- The FANET model internals and scope rationale (owned by `docs/spec/FANET_RESEARCH_SCOPE.md`,
  `docs/spec/DVD_OMNET_FANET_ROLE.md`).
- The resolution of the discarded-but-implemented reversion or of `TBD-CRED-GATE` (owned by
  `11_open_items.md`); this doc records the modification facts, not the fix.
