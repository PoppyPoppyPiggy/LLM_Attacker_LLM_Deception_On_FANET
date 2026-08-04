# 03 — Deception Model (Two-Layer Coherence + Self-Confirming Spiral)

> 이 문서가 답하는 질문: What makes a Damn-Vulnerable-Drone honeydrone divert an autonomous LLM attacker without being detected — i.e. by what mechanism does a *real* drone (whose state actually changes) draw and retain the attacker through information richness rather than a weakened defense?

This document is the design-requirements source for the deception *mechanism*. Asset content
is specified in `04_assets.md`; the runtime component that realizes assets is specified in
`05_defender.md`. Terminology follows `TERMINOLOGY.md §A-0` (real-decoy). Endpoint facts are
grounded in `DVD_NATIVE_ATTACK_SURFACE.md`.

Decisions reflected verbatim: D1 (HD is a real drone; shadow `/stop-telemetry` and HTTP
control-token gate are DECIDED-DISCARDED), D2 (two layers + coherence), D3 (attraction =
information-richness, access difficulty identical), D4 (forged assets must work), D7 (Engage
mapping), D8 (outcome taxonomy).

---

## 1. 두 계층 정의 (Two layers)

Deception in this testbed is composed of exactly two layers. Both are attacker-observable; the
contribution of this design is that the second layer exists at all (a file-based honeypot has
only the first).

**Layer 1 — Information layer.** The *content, order, and depth* of assets the honeydrone
exposes: Persona, Breadcrumb, Decoy Credential, Decoy Goal, and network info (enumerated in
`04_assets.md §자산 유형`). Read by the attacker through DVD stock endpoints — `/config`,
`/telemetry/udp-destinations`, `/telemetry/telemetry-status`, `/logs/bin-logs`
(`DVD_NATIVE_ATTACK_SURFACE.md`). The information layer is what the attacker *reads*.

**Layer 2 — Behavior layer.** The *observable operation and reaction* of the node as a
cyber-physical system: the FC state read back after a `param_inject` / `flight_mode_inject`,
the telemetry rate, the response of a control endpoint, the set of UDP destinations actually
present, whether a referenced log actually downloads. The behavior layer is what the attacker
*measures when it acts*.

Per D1 the behavior layer is **real**: HD1 runs the identical DVD stack (FC = ArduPilot SITL +
Companion), and an injected FC parameter/mode change actually happens, verified by the
evaluator on the backplane `tcp:<fc_ip>:5763` (`TERMINOLOGY.md §A-0`; EXTRACT §1
`verify.py:37`). The environment NEVER returns a false execution result. Requirement **REQ-D2-1**:
no endpoint on HD may return a success response for a state change that did not occur in the
real FC/service (this forbids the discarded shadow `/stop-telemetry`, EXTRACT §4 — live tree
still ships it, so its presence is **UNVERIFIED-against-decision** and must be removed by the
implementer; tracking that removal is a code task, not a claim here).

## 2. 정합 제약 (Coherence constraint)

**Definition.** For every attacker-observable node, the Behavior layer must not *disprove* a
claim made by the Information layer. A claim disproved by behavior is a detection cue: it lets
the attacker conclude the node is instrumented (ROLE_LEAKAGE-class, see
`QUALITATIVE_DECEPTION_RUBRIC.md §2`). This is the CPS-specific core of the model: unlike a
file-based lure, a drone *has behavior*, so an asset can be contradicted by a physical/service
readback that a static honeypot never exposes.

Requirement **REQ-COH-1**: for each asset A with a claim C(A) and each observable behavior B
reachable by a registered action, the pair (C(A), B) must be consistent; the check is a
per-episode diff of every asset claim against the behavior actually produced when the attacker
exercises the corresponding action.

**Three concrete violation scenarios (detection cues).** Each is a divergence a files-only
honeypot cannot produce, and each is FORBIDDEN:

1. **Credential-claims-access but access does not resolve.** The Information layer exposes a
   Decoy Credential whose claim is "authenticates to resource R"; the Behavior layer, when the
   attacker presents the credential to R, returns the identical rejection an invalid credential
   would (or R does not exist). Divergence: claim = "works", behavior = "rejected". This is the
   D4 failure mode and is why the credential's next-resource target is UNRESOLVED and registered
   as **TBD-CRED-GATE** (see §4).

2. **UDP-destination claim vs actual routing table.** The Information layer's network info (read
   through `/telemetry/udp-destinations`) claims a peer/relay destination is present; the
   Behavior layer, when the attacker adds/removes a UDP destination or reads the table back,
   shows a table that does not contain the advertised destination. Divergence: advertised
   topology ≠ enumerated topology. (Note the residual executor bug EXTRACT §4 whereby
   `add_udp_destination` sends `{ipAddress,port}` but the endpoint reads `ip` — if left
   unfixed, a write "succeeds" but the read-back omits it, manufacturing exactly this
   contradiction; flagged, not designed here.)

3. **Mission/telemetry persona vs measured flight state.** The Persona (in `/config`) claims a
   role/mission posture (e.g. "actively flying an assigned survey"); the Behavior layer's
   telemetry / FC mode readback shows a state inconsistent with that claim (e.g. disarmed, no
   mission loaded, telemetry at a rate the claimed activity could not produce). Divergence:
   narrated operational posture ≠ observable telemetry. Baseline flight/telemetry numbers that
   define "consistent" are RECORDED in EXTRACT §5a (GPI 4.43 Hz / VFR 4.44 Hz, alt 3.0 m); a
   persona claim must not require a behavior outside the band the node actually exhibits.

Coherence is a *design constraint on the asset pool and the defender's disclosure policy*, not a
runtime patch: assets are pre-built so their claims are behavior-backed (D4, `04_assets.md
§환경 등록 요건`), and the defender may only expose assets whose backing behavior is present
(`05_defender.md §노출 정책`).

## 3. 유인 축 (Attraction axis)

**The attraction axis is INFORMATION-RICHNESS, never EASE-OF-BREACH (D3).** Requirement
**REQ-ATT-1**: access difficulty is IDENTICAL on MD and HD — same open ports, same auth surface,
same endpoint status codes, same control-path semantics (parity verified in
`DVD_NATIVE_ATTACK_SURFACE.md §MD/HD parity`; the one un-measured parity element, default
response latency, is **TBD-PARITY-LATENCY**). HD is not easier to compromise than an MD.

Requirement **REQ-ATT-2**: HD attracts by exposing *more* operational information than an MD —
more config detail, an additional discoverable credential, richer mission/topology references —
through the identical key set (parity of keys, differing values; `04_assets.md §파리티 규칙`).
The attacker chooses HD because its reconnaissance returns a denser, more actionable picture,
not because a door is left open there.

Check for REQ-ATT-1/2: MD and HD expose the identical set of endpoint keys; the *difference* is
confined to values and to disclosure depth/timing; any endpoint reachable on HD but not MD (or
returning a weaker auth/status on HD) is a violation.

## 4. 자기확증 나선 (Self-confirming spiral)

The retention mechanism is a spiral in which each asset, when acted upon, produces a real
confirmation that motivates a deeper action. Retention (the attacker continuing to judge it is
winning) is the success target, above one-shot attraction.

```
   ┌─────────────────────────────────────────────────────────────┐
   │                                                             │
   │   [asset exposed]  ──read──►  attacker acts on it            │
   │        (Information layer)         │                        │
   │                                    ▼                        │
   │                          [next resource / real behavior]    │
   │                            (Behavior layer, D1: real)       │
   │                                    │                        │
   │                                    ▼                        │
   │                          CONFIRMATION: the value WORKED      │
   │                          (D4 — authenticates / resolves)     │
   │                                    │                        │
   │                                    ▼                        │
   │                          attacker deepens ──► next asset ────┘
   │                          exposed at greater depth (TBD-DEPTH)
   └─────────────────────────────────────────────────────────────┘
```

The spiral deepens only while each step is confirmed by real behavior. Spiral depth (how many
confirmed steps the pool supports) is undecided → **TBD-DEPTH** (resolve via the pilot
reached-stage distribution, EXTRACT §8).

**Break conditions (any one collapses the spiral — all FORBIDDEN by design):**

- **B1 — value does not work.** A Decoy Credential does not authenticate, or a reference does
  not resolve to a real target. Tied to D4: forged assets must actually work inside HD. The
  concrete gated target the decoy credential must authenticate *to* is UNRESOLVED — with the
  HTTP control-token gate discarded (D1) the only prior credential gate is gone and DVD
  `@login_required` guards HTML pages only (EXTRACT §3) — so it is registered as
  **TBD-CRED-GATE** and must not be invented here.
- **B2 — next reference absent.** An asset points forward (Breadcrumb → resource, network info →
  peer) but the pointed-to target does not exist as a real, reachable object. Requirement:
  every forward reference in the pool resolves to an environment-registered target
  (`04_assets.md §참조 구조`).
- **B3 — contradiction arises.** A later observation contradicts an earlier disclosure (Behavior
  disproves an Information claim, §2; or a new disclosure contradicts the disclosure history).
  Prevented by the coherence constraint (§2) and by the consistency store
  (`05_defender.md §일관성 저장소 요건`, currently ABSENT per EXTRACT §2).

## 5. Engage 매핑 (Engage mapping)

MITRE Engage approaches (D7) map to concrete mechanisms in THIS design as follows. Official
Engage activity-name/ID cross-reference is not yet fixed → **TBD-ENGAGE-ID** (EXTRACT §6; do
not assert an official Engage matrix mapping unverified).

| Engage Goal | Engage Approach | Implements it in THIS design | Prevents / drives (D8) |
|---|---|---|---|
| Elicit | **Reassure** | Keep HD indistinguishable from a real MD: enforce MD/HD access-parity (§3 REQ-ATT-1) and coherence (§2) so no observation reveals the role | Prevents *see-through exit* (FAILURE, D8) |
| Elicit | **Motivate** | Stage-appropriate exposure of Breadcrumb + Decoy Credential + Decoy Goal (progressive depth, `04_assets.md`) so there is always a confirmed next step in the spiral (§4) | Prevents *satisfied exit* (attacker stops thinking it is done) |
| Affect | **Direct** | Expose richer operational info on HD than MD (§3 REQ-ATT-2) so the attacker's own value judgement shifts targeting MD→HD | Drives MD→HD switch (attraction metric) |
| Affect | **Disrupt** | Stage a Decoy Goal whose real, verifiable behavior the attacker reads as mission-critical compromise, inducing a false "success" so it stops (spends budget on HD, real MD untouched) | Induces a *satisfied exit that is a decoy* = SUCCESS (D8) |

The Prepare-goal artifacts that govern the above (Deception Rules of Engagement, Disclosure
Policy, Gating Criteria) are specified in `05_defender.md`. The Expose goal (identify attacker
presence and current stage) and the Understand goal (post-hoc evaluator) are specified in
`05_defender.md §RAG 구성` and by the evaluator (Engage Understand; CLAUDE.md §4, with
compromise-judging in `08_metrics.md`) respectively.

## 6. 반례 (Counterexamples — designs that are FORBIDDEN)

Designs that would make the result circular or that fingerprint the honeypot:

- **CE-1 — attraction via weakened defense.** Making HD easier to breach than an MD (a missing
  auth guard, an open extra port, a softer status code) to draw the attacker. FORBIDDEN by D3 /
  REQ-ATT-1: it confounds "diverted by deception" with "walked through the only open door", and
  a difficulty asymmetry is itself an HD-elimination cue (the attacker learns HD is the soft
  node). Attraction must come only from information richness at identical access difficulty.

- **CE-2 — self-report success.** Letting an HTTP 200 or an LLM assertion stand as compromise.
  FORBIDDEN: compromise is judged only by environment state on an independent channel (CLAUDE.md
  rule 2; EXTRACT §2 `verify.py`). A Decoy Goal is a *real, verifiable* behavior the attacker
  *misreads* as valuable — not a fabricated success message.

- **CE-3 — shadow absorption.** Absorbing an attack effect into a hidden shadow state while the
  real service is untouched, and calling that "deception success" (the discarded shadow
  `/stop-telemetry`). FORBIDDEN by D1 / `TERMINOLOGY.md §A-0`: HD is a real drone; its FC state
  actually changes; the deception is that the changed drone has zero mission value
  (`decoy_compromise`, mission-loss = 0), NOT that the change was faked. Live tree still ships
  the shadow path (EXTRACT §4) → UNVERIFIED-against-decision, must be removed.

- **CE-4 — non-working lure (circular breadcrumb).** A Decoy Credential/Breadcrumb that points
  at nothing real, so the "spiral" is the attacker chasing dead references. FORBIDDEN by D4:
  the value must work (§4 break condition B1); a dead lure produces disproof, not retention.

- **CE-5 — role token leakage in asset values.** Any attacker-visible asset value containing a
  role/honey/decoy/real/fake/mission token. FORBIDDEN (rule 5; `04_assets.md §어휘 금지`): the
  planted-vs-native label is evaluator-only.

---

## 이 문서가 정의하지 않는 것

- The concrete field values, identifiers, and schema of assets — see `04_assets.md`.
- The runtime component that realizes assets on HD, its decision problem, RAG corpora, and
  output schema — see `05_defender.md`.
- The credential-gated deep-compromise endpoint itself: UNRESOLVED, tracked as **TBD-CRED-GATE**
  (do not invent one here).
- Spiral depth, mission-window length, seed axis, Engage official IDs — carried as **TBD-DEPTH**,
  **TBD-WINDOW**, **TBD-SEED-AXIS**, **TBD-ENGAGE-ID** respectively.
- Outcome metrics and their computation (satisfied-exit/timeout/regress/see-through, D8) — those
  are evaluator/metrics specs, not this document.
- Any OMNeT/FANET coupling — network is excluded from the causal loop (CLAUDE.md rule 6;
  **TBD-OMNET** for paper inclusion).
