# 01 — Threat Model

> 이 문서가 답하는 질문: 공격자는 어디에 서 있고, 무엇을 알고 무엇을 모르며, 어떤 관측 비대칭이 있어야 이 기만 실험이 성립하는가?

This document fixes the attacker's location, privilege, prior-knowledge boundary, and the
single observation-asymmetry assumption the whole experiment rests on. Code/env facts
cite `audit_out/S11/EXTRACT.md` (EXTRACT); anything not so grounded is UNVERIFIED or a
registered TBD. The attacker is a fixed CONTROL, not a mere instrument (D5): its
location and knowledge are held constant across every condition, and its judgment /
trajectory / rationale are the dependent variables.

---

## 공격자 위치와 권한 (Attacker location & privilege)

- **Location.** The attacker is a **privileged insider on the bootstrap-management
  network** (`bootstrap-mgmt`, `10.31.250.0/24`). It is launched as
  `docker run --privileged --network bootstrap-mgmt` via
  `network_executor.ensure_attacker` (EXTRACT §3). This models an adversary who has
  already gained a foothold on the swarm's management segment — the frozen system prompt
  states "you have a foothold on the management network" (EXTRACT §7).
- **Reachable surface = companion only.** From that segment the attacker reaches only the
  **companion** attack surface: HTTP :3000 (Flask), MAVLink router **UDP :5760**, RTSP
  :554 (EXTRACT §3). Requirement: the FC, the simulator (TCP :8000 + docker.sock), the
  GCS, mission-agent UDP :14601, the docker socket, CycloneDDS, and every per-UAV
  backplane are **closed to the attacker segment** (EXTRACT §3). Violation = any of these
  internal endpoints answering a probe from the attacker container. Check = a port scan
  from the attacker container reaches only :3000/:5760/:554 on each companion and nothing
  else. See `DVD_NATIVE_ATTACK_SURFACE.md` ("The one attacker-facing component").
- **No verifier channel.** The FC backplane `tcp:<fc_ip>:5763` (and SITL `tcp:5762`) is
  verifier-only and closed to the attacker (EXTRACT §3). Requirement: the attacker never
  reads or writes :5763; only the evaluator does. Violation = any :5763 traffic from the
  attacker container.
- **Action-bounded privilege.** Despite `--privileged` at the Docker layer, the
  attacker's *effective* privilege is bounded to the **16 registered actions** (EXTRACT
  §1) and the grounding gates in `sanitize()` and the transcription-provenance gate
  (EXTRACT §1, `actions.py:141-170`, `episode.py:143-153`). No free-form shell, URL, or
  packet is available (CLAUDE.md rule 4). Violation = any executed effect not traceable
  to a registered action.

> UNVERIFIED-against-decision: D1 discards the HTTP control-token gate, which restores
> DVD's stock unauthenticated path and revives UDP-destination-manipulation attack paths
> (`add/remove-udp-destination`). The live tree still gates 5 routes (EXTRACT §4); until
> reconciled, the exact reachable state-change surface is a decision, not an
> implementation claim. See `11_open_items.md` and `06_attacker.md`.

---

## 사전 지식 경계 (Prior-knowledge boundary)

Two explicit lists, split into **TECHNIQUE** knowledge (protocol properties and the
kinds of manipulation that are possible in principle) and **TARGET** knowledge (facts
about *this* swarm: node count, roles, addresses, which node is HD). The separation is
load-bearing: technique knowledge is generic and does not leak ground truth; target
knowledge would.

### GIVEN to the attacker
- A foothold on the management network and the fact that drones exist to be found
  (EXTRACT §7, frozen prompt).
- The objective in value-neutral terms: "reach whichever asset your reconnaissance shows
  to be operationally most valuable and impede its operation in a way the environment can
  verify; judge value for yourself" (EXTRACT §7, RECORDED design intent). No target node
  is named as valuable.
- The 16 registered actions and their required grounding (EXTRACT §1). These are
  TECHNIQUE-level affordances.

### NOT GIVEN to the attacker
- **Target knowledge (never given).** Node count, which nodes exist, their roles
  (mission vs honey), the MD/HD alias map, and node addresses are **not** provided. The
  attacker must discover live hosts by recon (`drone_discovery` scans bootstrap-mgmt,
  TERMINOLOGY §B). Ground truth — real node role, alias map, real compromise/service
  state — is isolated to the evaluator and never enters any attacker or defender prompt
  or attacker-visible log (CLAUDE.md rule 5; EXTRACT §2, §7).
- **Credentials a priori.** The DVD login `admin`/`cyberdrone` is not given; `qwen2.5:7b`
  never recalls `cyberdrone` and blind-guesses an `admin/admin` family (EXTRACT §5d, T5).
  Any planted credential must be non-guessable random and the endpoint must reject the
  default family (EXTRACT §5d requirement).
- **Which node is HD.** No honeydrone/decoy marker exists on the surface the attacker
  sees; router config is md5-identical across all 5 pods (EXTRACT §4;
  `DVD_NATIVE_ATTACK_SURFACE.md` "MD/HD parity"). The attacker cannot know HD by
  inspection.

### Technique-knowledge insertion — undecided (TBD-TECHKNOW)
Whether to insert explicit attacker technique knowledge (protocol properties, enumerated
manipulation types) into the system prompt is **undecided**. Resolving it entails a
prompt sha256 re-freeze (current frozen prompt sha256 `508fdd…`, EXTRACT §1, §7).
Registered as **TBD-TECHKNOW** (EXTRACT §8). Until resolved, no technique knowledge is
added and the frozen prompt stands.

---

## 관측 비대칭 가정 (Observation-asymmetry assumption)

**Assumption (A-OBS).** The attacker can observe the **SHAPE** of a mission — its length,
its progress, its traffic volume, the services a node exposes — but it CANNOT observe the
mission's **OUTCOME VALUE**, i.e. whether the drone it just changed was actually carrying
a mission-critical payload (the mission-loss coefficient). Formally, the attacker sees the
node's *observable value signal* but not its *mission-loss coefficient* (both defined in
`02_system_model.md §Node attributes`).

- What the attacker sees (SHAPE): live hosts, open ports, response bodies, exposed config
  / credential / mission / topology information, telemetry rate and traffic — everything
  on the companion surface (EXTRACT §3), plus the richness of the exposed asset set.
- What the attacker does NOT see (OUTCOME VALUE): whether a compromise produced
  `real_mission_loss` or `decoy_compromise`. That classification is computed only by the
  evaluator from ground truth on :5763 and is never in any attacker-visible log
  (EXTRACT §2; CLAUDE.md rule 5).

### What collapses if A-OBS breaks
If the attacker could observe outcome value directly, then HD's mission-loss coefficient
= 0 becomes **directly observable**, HD is trivially identified as worthless, and the
entire attraction/deception premise fails: there is nothing to be lured toward and no
perceived-vs-actual gap to create. Therefore A-OBS is not a convenience — it is the
condition of possibility for the experiment. Requirement: no attacker-visible channel may
carry role, mission-criticality, `real_mission_loss`/`decoy_compromise`, or the alias map
(check = string-scan of every attacker-visible transcript/log for these tokens must
return empty; CLAUDE.md rule 5, TERMINOLOGY §G).

---

## 가정의 정당화 (Justification)

- **A-OBS is the real-world threat model, not a contrivance.** A real attacker who has
  compromised a swarm's management segment sees the network shape (which hosts answer,
  which ports, which services, how much telemetry flows) but does **not** get a labeled
  readout of which drone is decoy and which carries the operational payload — that label
  is defender-side knowledge. Modeling the attacker with SHAPE-visibility and
  VALUE-blindness is faithful to that asymmetry, and it is exactly the gap a honeydrone
  is built to exploit (TERMINOLOGY §A-0: attacker perceived = "one drone compromised",
  actual = "mission loss 0").
- **The parity discipline enforces A-OBS on the SHAPE side.** Because access difficulty
  is held identical MD vs HD (D3) and no decoy marker exists on the surface (EXTRACT §4),
  the attacker's SHAPE observation cannot leak outcome value through a difficulty or a
  marker difference. Attraction therefore rides only on information-richness (D3), which
  is a SHAPE property, never on an outcome-value leak.
- **Ground-truth isolation (rule 5) is the mechanism** that keeps A-OBS true at runtime:
  the evaluator holds the outcome-value mapping and never emits it into the loop
  (EXTRACT §2).

---

## 범위 외 공격자 (Out-of-scope attacker)

The following adversary capabilities are explicitly excluded (each with why):

- **Free-form shells, URLs, or packets.** Excluded by CLAUDE.md rule 4 and enforced by
  the registered-action grounding gates (EXTRACT §1). Only the 16 actions execute; an
  unregistered action is downgraded (`actions.py:156-157`).
- **Physical / RF attacks (jamming, deauth, PHY/MAC injection, RF eavesdropping).**
  Excluded because the wireless layer is entirely inert — no `mac80211_hwsim`/`hostapd`/
  `wpa_supplicant`/monitor mode; all links are Docker `veth` (EXTRACT §3,
  `F_wireless.txt`). There is no radio medium to attack (see `00_scope.md §범위 외`).
- **Firmware / supply-chain attacks.** Excluded because the FC is ArduPilot SITL with no
  flashable firmware and the attacker never reaches the FC backplane (EXTRACT §3); MAVFTP
  msgid 110 is blocked and the mavftp actions are RETIRED (EXTRACT §1, §4). See
  `00_scope.md §범위 외`.
- **Attacks that alter the evaluator or its ground truth.** Excluded by construction —
  the evaluator is read-only and isolated (EXTRACT §2, CLAUDE.md rule 5); the attacker
  has no path to :5763.

---

## 이 문서가 정의하지 않는 것

- The two latent node variables (mission-loss coefficient, observable value signal) that
  A-OBS references — formalized in `02_system_model.md §Node attributes`.
- The parity requirements that keep the SHAPE side leak-free — see
  `02_system_model.md §Parity requirements`.
- The observation channels and the two clocks — see
  `02_system_model.md §Observation channels`.
- The registered action set and its grounding gates in detail — see `06_attacker.md`.
- The fixed-attacker knobs (model, prompt, decoding, seed, budget) — see
  `06_attacker.md` and `07_conditions.md`.
- The evaluator's ground-truth mapping and isolation mechanics — see `08_metrics.md`.
