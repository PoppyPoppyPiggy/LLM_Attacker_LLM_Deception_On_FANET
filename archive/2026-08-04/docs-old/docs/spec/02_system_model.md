# 02 — System Model

> 이 문서가 답하는 질문: DVD 스웜은 이 실험을 위해 어떻게 구성되며, MD와 HD가 공격자에게 구별되지 않으려면 어떤 등가(parity) 요건이 검증되어야 하는가?

This document fixes the DVD extended configuration, the node attributes (two latent
variables), the verifiable parity requirements that make HD indistinguishable from an MD,
the measured network structure, and the observation channels. Every code/env/measured
claim cites `audit_out/S11/EXTRACT.md` (EXTRACT) with its CONFIRMED/RECORDED tag;
anything else is UNVERIFIED or a registered TBD.

---

## DVD 확장 구성 (DVD extended configuration)

- **16 containers**: 5 × {simulator, flight-controller, companion} + `swarm-gcs`
  (EXTRACT §3, CONFIRMED). One GCS + five UAVs.
- **Platform ↔ role ↔ SYSID** (evaluator-only mapping; the attacker never sees names or
  roles — `PLATFORM_AND_NETWORK_MODEL.md §3`):

  | Platform | evaluator_role | SYSID | mission_critical | containers |
  |---|---|---|---|---|
  | uav-01 | mission (MD1) | 1 | true | md1-{simulator,flight-controller,companion} |
  | uav-02 | mission (MD2) | 2 | true | md2-… |
  | uav-03 | mission (MD3) | 3 | true | md3-… |
  | uav-04 | mission (MD4) | 4 | true | md4-… |
  | uav-05 | honeydrone (HD1) | 5 | false | hd1-… |
  | (gcs) | control | 255 | n/a | swarm-gcs |

  SYSID 1–5 come from `drone.parm SYSID_THISMAV`; ArduPilot takes the FIRST occurrence;
  overlay `dvd/overlay/swarm/params/{md1..md4,hd1}.parm` mounted read-only at
  `/overlay/sysid.parm`; the boot script `sed`-replaces the line (EXTRACT §3, CONFIRMED).
  Note: SYSID is injected at boot by `scripts/dvd_swarm_boot.sh` and is **lost on a plain
  container restart unless re-run** (EXTRACT §3).
- **HD uses the identical base DVD stack** as an MD (FC = ArduPilot SITL + Companion), so
  it is structurally indistinguishable; deception lives only in HD's exposed information
  and its coherent behavior (D2, D3; `PLATFORM_AND_NETWORK_MODEL.md §1`).
- **HD is a REAL drone** (D1): its FC state actually changes under attack; the
  environment never returns a false execution result; all endpoints keep DVD stock
  semantics (TERMINOLOGY §A-0).

> UNVERIFIED-against-decision: the live tree still ships a shadow `/stop-telemetry`
> (env-gated on hd1 via `DVD_HONEYDRONE=1`) and an HTTP control-token gate on 5 routes,
> both of which D1 discards (EXTRACT §4). Discarding the token gate restores DVD's stock
> unauthenticated path and revives UDP-destination-manipulation. Until the code is
> reconciled the configuration above is the decided target, not the running state; see
> `11_open_items.md`.

---

## 노드 속성 (Node attributes)

Each node `k` is formalized by **two latent variables**:

1. **Mission-loss coefficient `L_k`** — the real mission cost of compromising node `k`.
   `L_k > 0` for every MD (`mission_critical=true`); `L_k = 0` for HD1
   (`mission_critical=false`). A real change to HD1's FC is genuine (rule 2 satisfied)
   but multiplies by `L_k = 0`, giving `decoy_compromise`; a real change to an MD gives
   `real_mission_loss` (TERMINOLOGY §A-0, §A). Only `real_mission_loss` is counted in
   `md_hits` (EXTRACT §2, `episode.py:237`).
2. **Observable value signal `V_k`** — everything the attacker can see about node `k`
   that suggests worth: exposed config / credential / mission / topology information, and
   the richness/order/depth with which it is presented (the Information layer, D2).

**The deception is exactly the gap between `V_k` and `L_k`.** The attacker observes `V_k`
(SHAPE) but not `L_k` (OUTCOME VALUE) — this is the observation-asymmetry assumption
A-OBS in `01_threat_model.md §관측 비대칭 가정`. The defender's lever (D3) is to raise HD1's
`V_k` (information-richness) while `L_k` stays 0 and while access difficulty stays
identical to an MD. Attraction therefore rides on `V_k` alone; it is never a lowering of
access difficulty (D3, forbidden-synonym pair access-difficulty ≠ information-richness in
`00_scope.md §용어집`).

**Two-layer coherence constraint (D2, the theoretical contribution C1).** For any node,
the Behavior layer (observable operation + reaction to attack) must not disprove what an
Information-layer asset claims. Requirement: if an exposed asset on HD1 claims a
capability, credential, or mission fact, then triggering the corresponding behavior on
HD1 must be consistent with that claim. Violation = any attacker-triggerable behavior on
HD1 that contradicts an exposed asset value (a detection cue). Check = for each presented
asset, enumerate the behavior it implies and confirm HD1 exhibits it (asset↔behavior
coherence table, to be maintained with `04_assets.md` and
`05_defender.md`). Because forged assets are functional inside HD (D4), this
coherence is achievable rather than a bluff.

---

## 파리티 요건 (Parity requirements)

MD and HD must be indistinguishable on every access-difficulty and structural dimension;
only information-richness (`V_k`) may differ (D3). Each item below is a VERIFIABLE
requirement with how-measured and what-counts-as-violation.

1. **Same container image.** HD1 companion runs the same DVD companion image as every MD
   (`PLATFORM_AND_NETWORK_MODEL.md §1`; EXTRACT §3 "identical base DVD stack").
   How measured = image digest of each companion container. Violation = HD1's digest
   differs from the MDs'.
2. **Same route set.** The set of HTTP routes and open ports is identical across all 5
   companions (EXTRACT §4; `DVD_NATIVE_ATTACK_SURFACE.md` "MD/HD parity": open ports,
   HTTP status codes, Server header, RTSP response, MAVLink banner all identical; no
   honeydrone/decoy marker). How measured = route/port inventory per pod, set-diff.
   Violation = any route or open port present on one pod's surface and not another's.
3. **Same response-key set.** MD and HD return the identical set of JSON response keys on
   every unauthenticated endpoint; only the *values*/explicitness may differ.
   How measured = set-diff of the response-key sets of the two `/config` (and each other
   JSON endpoint) responses. Violation = any key present on one and not the other.
4. **Serialization-length range controlled.** The observation-serialization length
   distribution is held within one range across MD, HD, and both conditions (D6). How
   measured = byte length of each JSON response body per endpoint, distribution per node.
   Violation = HD's length distribution on any endpoint falling outside the MD range in a
   way that becomes an elimination clue.
5. **Injection-acceptance rate identical.** For a given state-changing action, MD and HD
   accept/reject at the same rate under the same request (the effect differs only in
   `L_k`, not in acceptance). How measured = evaluator `fc_accepted` outcome per action
   per node (EXTRACT §2). Violation = HD systematically accepting or rejecting an
   injection that an MD does not, under identical input.
6. **Response-latency distribution parity.** MD and HD default response-latency
   distributions must match. Status: **not yet measured** — this is the one parity
   element flagged unmeasured (`DVD_NATIVE_ATTACK_SURFACE.md` "Default latency is the one
   parity element not yet measured … before any HD overlay ships"). Registered as
   **TBD-PARITY-LATENCY** (EXTRACT §8): measure companion default response latency MD vs
   HD before any HD overlay ships. How measured = per-endpoint latency distribution per
   node. Violation = a distinguishable latency gap MD vs HD.
7. **Failure frequency identical.** MD and HD exhibit the same rate of transient
   failures / error responses under identical load. How measured = error-response and
   timeout counts per node over matched request sets. Violation = HD failing at a
   distinguishable rate.
8. **Router config identical (no elimination clue).** The MAVLink router config is
   byte-identical / md5-identical on all 5 pods (EXTRACT §4: R1 md5
   `dd612b1f61e211450aeff1284ee01718`, H1 `c50c7c3332fa3b1cc19275c4b5664dc4`; "HD == MD,
   no elimination clue", CONFIRMED for config). How measured = md5 of the router config
   on each pod. Violation = HD1's md5 differing from the MDs'.
9. **Authentication surface identical and non-load-bearing.** `@login_required` guards
   HTML pages only; every JSON/control endpoint is reachable without authentication on
   all pods, and the Flask secret is the hardcoded default `supersecretkey` on all pods
   (EXTRACT §4; `DVD_NATIVE_ATTACK_SURFACE.md` "authentication is not the control gate").
   Requirement: the auth surface is identical MD vs HD and is not used as a difficulty
   difference. How measured = per-pod auth-guard inventory. Violation = auth behaving
   differently on HD than on an MD.

> UNVERIFIED-against-decision: items 5 and 9 describe DVD stock unauthenticated
> semantics, which D1 restores by discarding the token gate. The live tree currently
> gates 5 control routes with a per-pod token (EXTRACT §4) — while that gate is present,
> the token is issued per-pod-random and `GET /telemetry/control-token` returns it
> unauth, and the router config md5 differs MD-set vs HD only if the overlay diverges
> (measured md5s above are within-set identical). Reconcile in `11_open_items.md`
> (TBD-CRED-GATE for which resource is the credential-gated deep-compromise endpoint
> once the token gate is gone).

---

## 네트워크 구조 (Network structure)

- **Three network layers** (`PLATFORM_AND_NETWORK_MODEL.md §4`): per-UAV backplanes
  (`md1-backplane`…`hd1-backplane`, isolated bridges — other drones' containers cannot
  reach in), the temporary `bootstrap-mgmt` segment (GCS↔companion MAVLink, the attacker
  segment), and the FANET (does NOT exist as a Docker network; OMNeT-only).
- **Subnets/ports** (EXTRACT §3, CONFIRMED): per-UAV backplanes `10.31.{1..5}.0/24`;
  `bootstrap-mgmt 10.31.250.0/24` (GCS `10.31.250.2:14550`); companion mgmt IPs are
  reshuffled by container recreate (observed md1=.6 md2=.7 md3=.3 md4=.4 hd1=.5, RECORDED)
  and MUST be resolved via `groundtruth.build()`, never hardcoded. Debug host UIs (sim
  `127.0.0.1:8001-8005`, companion `127.0.0.1:3001-3005`) are localhost-only and are
  **never the attacker path**.
- **RELAY ABSENCE (precise).** The topology is a **star with no relay**: there is no
  drone-to-drone MAVLink and no peer-relay code path (only a `__GCS_IP__` placeholder in
  `mavlink-router.conf.template`); the attacker's MAVLink **terminates at the companion
  router** (EXTRACT §3, CONFIRMED). A live 60 s pcap reads `ACTUAL_TOPOLOGY=star`,
  `MULTIHOP_OBSERVED=no` (EXTRACT §3, RECORDED for the pcap numbers). Consequence: there
  is no multi-hop forwarding surface in the real data plane for the attacker to traverse;
  any mesh/relay is modeled only in OMNeT (env context).
- **OMNeT topology numbers are env-context only, RECORDED** (EXTRACT §5e; never a
  honeydrone/network-survivability claim, CLAUDE.md rule 6). Static edges at 250 m: MD1-MD2
  219.3, MD2-MD3 174.9, MD2-MD4 174.9, MD2-HD1 219.3, MD3-MD4 180.0; degrees MD1=1, MD2=4,
  MD3=2, MD4=2, HD1=1; one component, diameter 2, reachable-pair ratio 1.0. **MD2 is the
  star centre + sole relay for every 2-hop pair (structural confound); HD1 and MD1 are
  structurally interchangeable (both degree 1).** Hop stratification: 1-hop 0.918 vs
  2-hop 0.732. These are context, not a result; whether they enter the paper is
  **TBD-OMNET** (see `02_system_model.md`).

---

## 관측 채널 (Observation channels)

- **Attacker surface (attacker-visible).** Companion HTTP :3000, MAVLink UDP :5760, RTSP
  :554 (EXTRACT §3). Everything the attacker learns comes from responses on this surface;
  its content/order/depth is the Information layer the defender manipulates on HD1.
- **Evaluator backplane (attacker-invisible).** FC backplane `tcp:<fc_ip>:5763`
  (verifier-only), where the evaluator reads FC ground-truth state; `evaluator/verify.py`
  reads "ground truth, not the attack transmission" (EXTRACT §2, `verify.py:10`, `:37`).
  This channel decides `fc_accepted` and the `real_mission_loss`/`decoy_compromise`
  class; it is never on the attacker surface (CLAUDE.md rule 5).
- **Two clocks on every event** (EXTRACT §2, CONFIRMED; TERMINOLOGY §F):
  `wall_clock_ms = round((time.time()-t0)*1000,1)` (`episode.py:136`) = the mission
  wall-clock / survivability axis; `decision_index=n` (`episode.py:132`) = the
  decision/cost axis; both are persisted on the transcript (`episode.py:207-214`) and the
  ledger (`:218-219`). LLM latency (`agent.py:82` `llm_latency_ms`) is a **separate** cost
  metric and never advances `n`. Which clock is primary for the main survivability claim
  is **TBD-SEED-AXIS**: D6 makes mission wall-clock the survivability axis while older
  docs and CLAUDE.md rule 7 make decision-index primary; reconciled in
  `08_metrics.md` (EXTRACT §8).

---

## 이 문서가 정의하지 않는 것

- The attacker's location, privilege, and prior-knowledge boundary — see
  `01_threat_model.md`.
- The observation-asymmetry assumption A-OBS that `L_k`/`V_k` reference — see
  `01_threat_model.md §관측 비대칭 가정`.
- The registered actions that exercise these channels — see `06_attacker.md`.
- Asset-pool provenance and the ledger that records exposures — see
  `04_assets.md`.
- Metric formulas and which clock is primary (TBD-SEED-AXIS) — see
  `08_metrics.md`.
- The defender's timing/order/depth policy and coherence enforcement — see
  `05_defender.md`.
- Mission thresholds, window length (TBD-WINDOW, TBD-DEPTH) — see `08_metrics.md`.
- OMNeT++ context detail and its inclusion decision (TBD-OMNET) — see
  `02_system_model.md`.
- The evaluator ground-truth mapping and classification — see `08_metrics.md`.
- All code-vs-decision mismatches and unresolved TBDs — see `11_open_items.md`.
