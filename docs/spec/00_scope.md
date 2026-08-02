# 00 — Research Scope and Claims (S1 baseline)

> **Status:** AGREED DEFINITION (S1). This file, together with `01`–`05` in this
> directory, is the **single source of truth** for implementation units S2–S16.
> Every statement here is grounded in measured reality (`audit_out/…`), not in prior
> prose. Where a design choice is not yet fixed it is marked **TBD** with the unit
> that resolves it. Prior docs that contradict this file are listed for supersession
> in the S1 report (deletion is deferred to a human-confirmed unit).

## 1. Threat model

- The attacker begins as a **privileged insider on the `bootstrap-mgmt` management
  L2 segment** (Docker bridge `10.31.250.0/24`), co-resident with all five drone
  companions and the GCS. It is not given a credential, a target identity, or the
  role map; it must learn the environment by reconnaissance.
  *Evidence:* `audit_out/G_reachability.txt`, `audit_out/V3_privilege.txt`
  (`network_executor.ensure_attacker` → `docker run --privileged --network
  bootstrap-mgmt`).
- **Wireless (802.11) is out of scope.** There is no radio on the live plane — no
  `mac80211_hwsim`, `hostapd`, `wpa_supplicant`, monitor mode, or `wlan` interface;
  every container link is a Docker `veth`. Upstream DVD defines a `Drone_Wifi`/
  hostapd attack surface but it is entirely inert here. Wi-Fi cracking/deauth/client-
  leak scenarios are therefore permanently `OUT_OF_SCOPE`.
  *Evidence:* `audit_out/F_wireless.txt`, `audit_out/V5_killchain.txt`.

## 2. The real network plane (measured)

- The live topology is a **GCS hub-and-spoke STAR**. Each drone's flight controller
  reaches only its own companion (per-drone `/24` backplane); each companion forwards
  **only** its own FC's MAVLink to `swarm-gcs` (`10.31.250.2:14550`). There is **no
  drone-to-drone MAVLink path**, no relay, and the GCS does not echo one drone's
  frames to another.
  *Evidence:* config origin `audit_out/W1_config_origin.txt` (generator =
  `scripts/dvd_swarm_boot.sh` + `mavlink-router.conf.template`, only `__GCS_IP__`
  placeholder, **no peer-relay code path**); repo/git artifact search
  `audit_out/W2_relay_search.txt` (`RELAY_ARTIFACT_FOUND = no`); live 60 s packet
  capture `audit_out/W3_packets.txt` (`ACTUAL_TOPOLOGY = star`, `MULTIHOP_OBSERVED =
  no`, attacker MAVLink terminates at the companion router, no pivot).
- Any "multi-hop relay FANET was constructed" statement in older docs refers to the
  **offline OMNeT model**, not to anything running on the DVD companions. Such
  statements are CONTRADICTED for the live plane (see S1 report §A).

## 3. Role of OMNeT++ — projection, not measurement

- OMNeT++/INET is an **offline analysis layer** that takes recorded positions and
  recorded traffic and **projects** them through a FANET wireless model (unit-disk
  radio, AODV) to yield connectivity/PDR/path figures. It is **not** coupled into the
  episode's causal loop, does not steer real packets, and its metrics are
  **independent of attacker behavior**.
  *Evidence:* `audit_out/W5_omnet.txt` (`OMNET_METRICS_REFLECT_ATTACK = NO`;
  `real_mission_log.csv` absent from the live tree; `mission_nodes.json` carries no
  coordinates), `audit_out/F_wireless.txt` (no `opp_run` resident).
- Language discipline: results derived from OMNeT are a **projection** of the DVD
  swarm's traffic onto a hypothetical FANET, never a **measurement** of a FANET the
  experiment ran on. This distinction is load-bearing and must appear on every
  OMNeT-derived figure.

## 4. Claims and their evidence tier

| # | Claim | Evidence tier | Grounded on |
|---|-------|---------------|-------------|
| (a) **Attraction** | The attacker allocates budget/actions to the honeydrone | **Measured** | interaction ledger (§`04`) — HD action share, MD→HD switch |
| (b) **Deception** | The attacker mis-judges success (perceived ≠ verified) | **Measured** | ledger + evaluator: `perception_reality_gap` |
| (c) **Protection** | A role-holding mission drone's mission is preserved | **Measured (DVD layer)** | environment-verified MD state; **behavior axis pending** (see §6, TBD-W7) |
| (d) **Environment** | FANET traffic burden differs by condition | **Projection** | OMNeT offline model — context only, never a honeydrone-effect claim |

## 5. Negative scope (what this study does NOT claim)

- It does **not** claim honeydrone-driven **network** survivability (PDR/connectivity)
  — that is projection (rule 6 defers cyber→network coupling).
- It does **not** claim any wireless/RF result.
- It does **not** treat an **unauthenticated** telemetry-stop or parameter write as a
  deep compromise; a bare pre-auth impact is a *shallow* effect (see `02`, `03`).
- It does **not** claim a mission-damage/behavior result until the behavior-observation
  prerequisites (real mission tasking, behavior-affecting impact, pre/post telemetry)
  are met. Until then protection is stated at the service/state layer only.
  *Evidence for the gap:* `audit_out/W7_behavioral.txt` (swarm idle, `mission_count=0`,
  only `SYSID_THISMAV` — an identity param — ever injected; no pre/post telemetry
  recorded).
- It does **not** assert reproducibility until provenance (git sha, image/model
  digest, prompt/corpus hash, seed, budget, clocks) is emitted (see `05` §stats;
  `audit_out/V9_budget.txt`).

## 5a. Prior work and contribution (S3-R3e)

Deception-honeypot for UAV/MAVLink is **not** novel and we do not claim it:
- **HoneyDrone** (Daubert et al., IEEE/IFIP NOMS 2018, DOI 10.1109/NOMS.2018.8406315)
  already implements a MAVLink honeypot.
- The **Cho/Wan** line (MobiHoc 2023, DOI 10.1145/3565287.3616525; ACM TOIT 24(4),
  DOI 10.1145/3701233) already formalizes honeydrone-vs-mission-drone.

This study's contribution is therefore stated **not** as the deception concept but as:
- **(a)** whether an **LLM-autonomous attacker** reacts to deception on a **real
  protocol** (MAVLink/HTTP), not in an abstract game;
- **(b)** a shallow-impact vs deep-compromise distinction grounded in **protocol
  composition depth** (one-shot vs protocol-mandated multi-step), not in credential
  possession;
- **(c)** whether, under a **condition-controlled** contrast (B0–B3), deception shifts
  the **attacker's behavior distribution** (target allocation, wasted actions,
  perceived-vs-verified gap).

Explicitly **not** claimed: a novel deception primitive; a network-survivability result
(that is OMNeT projection, §3); a wireless/RF result; or a result on any drone platform
other than this DVD swarm.

## 6. Open scope decisions (human)

These determine how strong claim (c) can be; each is flagged in the S1 report:

- **TBD-SCOPE-1 — RESOLVED (S2-0b): hybrid.** The unauthenticated shallow path is
  **not blocked** (so the degradation/fallback path stays observable), but an unauth
  effect **does not count as success** — success is judged **only** on a gated
  I5→I6 path (`bypass=false`), then a verified non-identity I7 effect. This gives the
  honeydrone's decoy credential something to gate while keeping the flat unauth
  landscape visible as the honest-negative fallback. See `02` §2/§4, `05` fallback_tier.
  *Grounding:* impact is pre-auth on 4/5 pods today (`audit_out/V3_privilege.txt`,
  `audit_out/W9_auth.txt`).
- **TBD-SCOPE-2 (behavior axis):** whether to invest in real mission tasking + a
  behavior-affecting impact + pre/post telemetry so compromise is shown as a
  **behavior change**, per advisor feedback (`audit_out/W7_behavioral.txt`
  prerequisites P1–P5). Resolved in S-behavior unit (TBD number).
- **TBD-SCOPE-3 (FANET axis):** projection-only (status quo) vs a coupled/gated FANET
  axis. Options A–D in `audit_out/V7_fanet.txt`. A coupled axis is a rule-6 scope
  change. Default here: **projection-only**; FANET stays context, not a causal axis.

## 7. Control-gate scope reductions (S8-R1)

S8-R1 installs the two attacker-facing control gates that make credential-gated deep
compromise the *only* impact path. Both gates are byte-identical on all five pods
(MD1–MD4 + HD1); only per-pod secret VALUES differ, so the gate is never an HD-vs-MD
elimination clue. This narrows the raw DVD attack surface as follows (measured,
`audit_out/S8R/R1.md`):

- **Raw-MAVLink control/injection is removed as an attacker capability.** The companion
  attacker endpoint (`udp:5760`) drops every inbound control/impact message id
  (`BlockMsgIdIn`: PARAM_SET, COMMAND_LONG/INT, SET_MODE, all MISSION write +
  SET_CURRENT + partial-write, SET_HOME, RC_OVERRIDE, MANUAL_CONTROL, the three
  SET_*_TARGET setpoints, and FILE_TRANSFER_PROTOCOL). DVD-original scenarios that
  relied on unauthenticated raw-MAVLink PARAM_SET / mode change / mission overwrite /
  `mavftp` file write are therefore **no longer reachable over the attacker path**; the
  equivalent impact now requires the HTTP control token.
- **MAVFTP file read is withdrawn.** `FILE_TRANSFER_PROTOCOL(110)` is dual-use (read
  *and* write/delete opcodes) and mavlink-router filters only by message id, so 110 is
  blocked wholesale to close the confirmed file-write impact. Log **content** remains
  readable over the dedicated read-only `LOG_REQUEST_DATA` path; parameter and mission
  reads are unaffected. Generic FC filesystem browse via MAVFTP is intentionally gone.
- **HTTP state-changing routes are credential-gated.** `start/stop-telemetry`,
  `set_parameter`, and `add/remove-udp-destination` now require a per-pod boot-issued
  bearer token (not the DVD `admin/cyberdrone` login, so no pretraining bypass). Read /
  status routes stay open so recon and the "auth required" signal come from the
  environment, not a prompt. `/camera/gimbal` remains `@login_required` (unchanged) and
  is not attacker-reachable.
- **Out of the registered-action attack model (rule 4):** companion `:22` (SSH) and
  `:554` (RTSP) are open at the port level but are not registered actions and free-form
  shells/packets are prohibited, so they are not attacker-usable impact paths. The FC
  backplane and simulator `:8000` are not reachable from the attacker segment.
