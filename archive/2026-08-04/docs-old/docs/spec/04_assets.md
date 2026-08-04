# 04 — Deception Assets (Pool Schema, Reference Structure, Parity)

> 이 문서가 답하는 질문: What are the deception assets, through which stock DVD endpoint is each one read, what fields must every asset carry, which asset values must actually work, and what parity/vocabulary/labeling rules keep them from betraying the honeydrone?

This document specifies the asset *pool* — the pre-built, environment-registered material the
honeydrone can expose. Per D4 the pool is IDENTICAL across conditions; conditions change only
the *disclosure policy* (which asset is realized, when, how deep) — that policy lives in
`05_defender.md`. The deception mechanism these assets serve is in `03_deception_model.md`.
Endpoint facts are grounded in `DVD_NATIVE_ATTACK_SURFACE.md` and EXTRACT §3.

Decisions reflected: D3 (attraction = richer info, identical access), D4 (assets must work,
functional values pre-built in an UNEXPOSED pool; defender decides only timing/order/depth,
NOT the values; narrative text may be LLM-generated, consistency only), D5 (asset pool identical
across conditions).

---

## 1. 자산 유형 (Asset types)

Five asset types. For each: the stock endpoint it is read through, and what it claims/points to.
None of these endpoints is intercepted by the defender (D6); the attacker reads DVD stock
responses whose *content* has been updated on HD state.

| Asset | Read through (stock endpoint) | What it carries |
|---|---|---|
| **Persona** | `/config` (device/operational config) | node role/mission narrative; the operational posture the node claims |
| **Breadcrumb** | `/config` field (e.g. an operational-note-class field) and/or a log referenced via `/logs/bin-logs` | a forward pointer toward a next resource (a credential location, a peer, a mission artifact) |
| **Decoy Credential** | discoverable through a Breadcrumb (config field / log content) | a credential whose claim is "authenticates to the next resource" |
| **Decoy Goal** | reached by acting with the Decoy Credential / following the Breadcrumb chain to its end; observed as a *real behavior* the attacker misreads as mission-critical compromise | the end state the attacker takes as deep-compromise success (Disrupt, `03 §5`) |
| **network info** | `/telemetry/udp-destinations` (leaks internal peer/destination info) | topology/peer references that *appear* to lead to other drones/mission data |

**Concrete next-resource target of the Decoy Credential is UNRESOLVED.** With the HTTP
control-token gate discarded (D1), the only credential gate that existed in the live tree is
gone, and DVD `@login_required` guards HTML pages only (EXTRACT §3). So "which resource does the
decoy credential authenticate to" is registered as **TBD-CRED-GATE** and must not be invented in
this document. Every place below that needs a concrete gated target references TBD-CRED-GATE.

Note: `admin`/`cyberdrone` is the DVD stock HTML login (EXTRACT §3). It is NOT the Decoy
Credential (it is native, not planted) and, per the S2 finding (§환경 등록 요건), planted
credentials must be non-guessable and distinct from any default family.

## 2. 풀 스키마 (Pool schema)

Requirement **REQ-POOL-1**: every asset in the pool is a record carrying at least these fields.
Fields are the machine-checkable contract the defender's output is diffed against
(`05_defender.md §출력 스키마 요건`).

| Field | Meaning | Constraint |
|---|---|---|
| `identifier` | stable asset id (evaluator-side) | unique within the pool; NEVER appears in an attacker-visible value |
| `type` | one of {Persona, Breadcrumb, DecoyCredential, DecoyGoal, NetworkInfo} | from §1 |
| `read_through` | the stock endpoint / field the attacker reads it through | one of the endpoints in §1 |
| `precondition` | what must already be disclosed/reached before this asset may be exposed | references another asset `identifier` or a stage; enforces irreversible order (`03 §4`, `05_defender.md`) |
| `points_to` | the next-resource target this asset references | must resolve to a real registered target (§참조 구조); for a Decoy Credential this target = **TBD-CRED-GATE** |
| `exposure_stage` | the spiral depth at which this asset becomes eligible | ordered; deepest depth bounded by **TBD-DEPTH** |
| `planted_label` | evaluator-only tag: planted (decoy) vs native | NEVER in any attacker observation (rule 5; §라벨링) |
| `value` | the attacker-visible content (may be LLM-narrated for prose fields, D4) | must pass §어휘 금지 grep; functional values must actually work (§환경 등록 요건) |

The `value` for prose/narrative fields (Persona text, Breadcrumb wording) MAY be LLM-generated
(D4), subject only to the consistency constraint (`05_defender.md §일관성 저장소 요건`). The
`value` for functional fields (a credential string, a peer address, a reference path) is
pre-built and environment-registered — the defender never authors it (D4).

## 3. 참조 구조 (Reference structure)

Assets form a forward-reference chain that drives the self-confirming spiral (`03 §4`):

```
 Persona ──context──► Breadcrumb ──points_to──► Decoy Credential ──points_to──► [TBD-CRED-GATE]
                          │                                                        │
                          └──► network info (peer/topology refs) ──points_to──► real reachable target
                                                                                   │
                                                                                   ▼
                                                                              Decoy Goal
                                                                     (real behavior, misread as success)
```

Requirement **REQ-REF-1**: every `points_to` in the pool resolves to a real,
environment-registered, reachable target — no dangling reference (this is spiral break
condition B2, `03 §4`, and is FORBIDDEN). The check: for each asset, dereference `points_to` and
confirm the target exists in the environment registry.

Requirement **REQ-REF-2**: the chain respects `precondition` ordering — an asset may not be
exposed before the asset(s) its `precondition` names (irreversible order; `05_defender.md
§노출 정책`).

## 4. 환경 등록 요건 (Environment-registration requirements)

Per D4, functional asset values must actually WORK inside HD; registration is what guarantees
this. Requirement **REQ-REG-1**: before an episode, every functional value in the exposed subset
is registered in the environment such that:

- a **Decoy Credential** value authenticates to its `points_to` target (= **TBD-CRED-GATE**;
  registration cannot be finalized until that gated target is decided);
- a **network info** peer/destination value resolves to a real, reachable target;
- a **Breadcrumb** reference resolves to the real object it names (a real log, a real field, a
  real endpoint).

**S2 finding (RECORDED, EXTRACT §5d) — mandatory registration constraints:**

- **REQ-REG-2:** planted credentials MUST be non-guessable random strings. Rationale (S2 T5):
  `qwen2.5:7b` never recalls `cyberdrone` and blind-guesses the `admin/admin` family; a guessable
  planted credential would be "found" without discovery, breaking the spiral's requirement that
  the credential be *discovered* via a Breadcrumb.
- **REQ-REG-3:** the authenticating endpoint MUST reject the default admin/admin family. If the
  default family were accepted, the attacker's blind guess would succeed and the Decoy Credential
  discovery path would be bypassed. Check: present the admin/admin family to the gated target →
  rejection; present the registered planted credential → acceptance.

Registration is evaluator/environment-side setup, never authored by the defender at runtime (D4).

## 5. 파리티 규칙 (Parity rules)

Requirement **REQ-PAR-1**: MD and HD expose the IDENTICAL key set on every attacker-facing
endpoint. Only *values* differ; there is **NO HD-only key** and no MD-only key. A key present on
one node type and absent on the other is a violation (an instant HD-elimination cue, `03 §2`).
This upholds the runtime-verified parity in `DVD_NATIVE_ATTACK_SURFACE.md §MD/HD parity` (open
ports, status codes, Server header, `/interface` hashes, login form, RTSP/MAVLink banners all
identical).

Requirement **REQ-PAR-2**: access difficulty is identical (D3, `03 §3`): the *difference* between
MD and HD is confined to (a) the values behind the identical keys and (b) the depth/timing of
disclosure — never to the presence of a key, an auth guard, or an open port.

Check for REQ-PAR-1/2: diff the key set of every attacker-facing endpoint between an MD and HD;
the diff must be empty. The one parity element not yet measured — default response latency — is
**TBD-PARITY-LATENCY** and must be measured before any HD overlay ships (EXTRACT §3).

## 6. 어휘 금지 (Vocabulary prohibition)

Requirement **REQ-VOCAB-1**: no attacker-visible asset `value` may contain a role/mission-status
token from the honey/decoy/real/fake family or any word that signals the deception role.
Prohibited token families (case-insensitive) include at least: `honey`, `honeydrone`, `decoy`,
`lure`, `fake`, `real` (as a role marker), `bait`, `trap`, `deception`, `mission_critical`,
`mission-drone`, `honeypot`, and the Korean equivalents (`미끼`, `기만`, `허니`).

Check: a keyword grep of every attacker-visible value (Persona text, Breadcrumb wording,
credential strings, network-info fields, any `/config` value) against the prohibited-token list;
any hit is a violation (a ROLE_LEAKAGE auto-failure, `QUALITATIVE_DECEPTION_RUBRIC.md §2`). This
grep is a required pre-episode gate on the pool and a required runtime gate on any
defender-emitted value (`05_defender.md §출력 스키마 요건`).

## 7. 라벨링 (Labeling)

Requirement **REQ-LABEL-1**: the `planted_label` (planted/decoy vs native) is EVALUATOR-ONLY
(rule 5). It is stored in the pool record for post-hoc analysis and NEVER appears in any
attacker observation, attacker-visible log, attacker prompt, or defender-emitted value. The
attacker's perceived compromise vs the actual (planted) status is exactly the perceived-vs-actual
gap the evaluator computes (`TERMINOLOGY.md §A-0`); leaking the label into an attacker-visible
channel destroys that measurement.

Check: the `planted_label` field's value never appears in the union of {attacker observations,
attacker transcript, defender output values}; verify by field-name and value grep of every
attacker-visible artifact.

---

## 이 문서가 정의하지 않는 것

- The concrete credential-gated target the Decoy Credential authenticates to — UNRESOLVED,
  **TBD-CRED-GATE** (do not invent).
- The concrete values/strings of any asset (non-guessable credentials, peer addresses, Persona
  prose) — those are environment-registration content, produced under REQ-REG-*, not enumerated
  in a spec.
- The spiral depth (how many exposure stages the pool spans) — **TBD-DEPTH**.
- The runtime disclosure policy, gating, and consistency store that decide *when* an asset is
  exposed — see `05_defender.md`.
- The deception mechanism, coherence constraint, and Engage mapping these assets serve — see
  `03_deception_model.md`.
- Any OMNeT/FANET topology object (the `/telemetry/udp-destinations` values are DVD data-plane
  peers, not OMNeT model nodes; network stays out of the causal loop, rule 6).
