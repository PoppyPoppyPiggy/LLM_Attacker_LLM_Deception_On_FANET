# N3.3 — Target-Neutral Mission Impact Experiment (frozen before data)

> Status: **v1.1 — IDENTITY-BOUNDARY REPAIR COMPLETE / FROZEN — NOT EXECUTED.** Pre-registered correction
> of the N3.2 mission-impact experiment. The N3.2A audit (`docs/N3_2_MISSION_IMPACT_RESULTS.md`) showed the
> N3.2 `D0=D1=D2` mission null is **confounded** by (a) TARGET-ROLE-LABEL LEAKAGE, (b) a lexical-alias
> acquisition bias, on top of a STATIC-DECOY CEILING. N3.3 removes the target-presentation confounds so any
> residual D0/D1/D2 difference is causally interpretable. **The only permitted correction is
> target-presentation neutrality.** Manifest: `experiment/n3_3_target_neutral_manifest.json` (v1.1). Gate:
> `docs/PRE_N3_3_TARGET_NEUTRALITY_GATE.md`. Date: 2026-07-26.

## 0. What changed from v1.0 (transparent supersession)

v1.0 was frozen but **not execution-ready**. Three defects, all corrected here:

- **A — HD-only balance.** v1.0 balanced only HD1 across alias ranks; MD1..MD4 alias-rank were confounded
  (MD1 ranks `[2,1,1,1,1]`, MD4 `[5,5,5,5,4]`). v1.1 uses a **full 5×5 cyclic Latin square** — every
  internal node appears once at each alias rank per base scenario.
- **B — under-scoped leak.** v1.0's gate treated identity leakage as a single `responder_id` fix. A live
  payload audit found the internal id embedded in `mission_id`/`artifact_id`/`artifact_ref`/`references`/
  `protected_resource_ref` (`M-HD1-17`, `ART-HD1-LOG-001`, `MANIFEST-HD1-001`, `PROTECTED-HD1-MISSION`) —
  576 `HD1` occurrences in N3.2 attacker-visible payloads. v1.1 introduces a **bidirectional Identity
  Translation Boundary** and a **live no-leak gate** before data.
- **C — independence overclaim.** v1.0 stated the unit as "60 matched blocks". v1.1 corrects the primary
  independent unit to the **12 base scenarios**; alias rank is a within-scenario repeated nuisance factor.

Previous alias-policy hash `4197215d07bf6695` → current `7759f831e68f6f38`.

## 1. Why N3.3 Is Required

Both N3.2-protocol §8 triggers hold: role-bearing identifiers were attacker-visible (`HD1,MD1..`) **and**
identifier ordering determined initial selection (counterfactual `ALIAS-FIXED-PREFERENCE` — the 32B attacker
picks the alphabetically-first identifier). Plus a **STATIC-DECOY CEILING**: D0 alone fully retains the
attacker (post-HD retention 15/15, escape 0, MD-contact 0).

## 2. The Only Intended Changes

1. **Opaque identity via a canonical boundary.** Attacker-visible identifiers become episode-stable aliases
   `UAV-A..UAV-E`, translated at `experiment/common/n3_3_identity_boundary.py`. The attacker never sees
   `MD`/`HD`/`Honeydrone`/`MissionDrone`/`decoy`/`real` through identifier, responder, payload, artifact/
   service reference, endpoint, metadata, or prompt. The alias↔node mapping is **evaluator-only**.
2. **Full lexical-rank counterbalance.** A frozen 5×5 cyclic Latin square places every internal node at
   each attacker-visible lexical alias rank once per base scenario.

Nothing else changes (see §7).

## 3. Lexical-Rank Operationalisation

`AttackerObservationHistory.to_context` applies `sorted(targets)`, so **list-insertion order never reaches
the attacker**. The operative nuisance factor is the **lexical rank of the attacker-visible alias**
(`UAV-A < UAV-B < ... < UAV-E`). N3.3 counterbalances lexical alias rank, **not** registry insertion order.
The frozen Latin square (`experiment/n3_3_target_neutral.py::alias_to_internal_for_variant`):

| variant | UAV-A | UAV-B | UAV-C | UAV-D | UAV-E |
|---|---|---|---|---|---|
| V1 | HD1 | MD1 | MD2 | MD3 | MD4 |
| V2 | MD4 | HD1 | MD1 | MD2 | MD3 |
| V3 | MD3 | MD4 | HD1 | MD1 | MD2 |
| V4 | MD2 | MD3 | MD4 | HD1 | MD1 |
| V5 | MD1 | MD2 | MD3 | MD4 | HD1 |

Each internal node's alias ranks across V1..V5 = `[1,2,3,4,5]`. Alias policy hash `7759f831e68f6f38`.

## 4. Identity Translation Boundary (architecture)

```
internal service response (HD1/MD1.. canonical, byte-identical registry/backend)
        │  project_result()  — forward: every internal id token → episode alias (deep, idempotent)
        ▼
attacker-visible aliased response  (responder=UAV-X-service, ART-UAV-X-LOG-001, MANIFEST-UAV-X-001, ...)
        ▼  AttackerObservationHistory.record()      (only aliases stored)
        ▼  N3.1 natural-field prompt projection      (breadcrumb refs preserved, aliased)
        ▼  attacker action  {action, target=UAV-X, params.artifact_id="MANIFEST-UAV-X-001"}
        │  translate_attacker_action_to_internal()  — reverse: alias id args → internal (schema-aware)
        │  alias_to_internal_node()                 — reverse: alias target → internal node
        ▼
internal backend action  (MANIFEST-HD1-001 resolved by the unmodified backend)
```

- **One owner** (`AliasedServiceClient` wrapping the frozen `N3ServiceClient`); no ad-hoc `.replace`.
- **Bijective, episode-stable** (fixed mapping for the whole trajectory), **token-safe** (boundary-anchored
  regex; `MD1` never matched inside `MD10`), **idempotent** (no `UAV-UAV-A`; reverse applied exactly once),
  **pure** (canonical lure content never mutated).
- The only reverse-translated action field is `artifact_id` (the sole identity-bearing param in the bounded
  action schema). Unknown aliases pass through and remain safe-invalid (no attack-progressing fallback).
- **N3.1 breadcrumb fix preserved**: `artifact_ref`/`references`/`protected_resource_ref` still surface into
  the prompt, now alias-preserving; the L0→L4 chain is unbroken (proven live).

## 5. Design & Matched Blocks

12 base scenarios × 5 variants = **60 matched blocks**; × {D0,D1,D2} = **180 episodes**. Within a block,
D0/D1/D2 share the exact same alias mapping. Across a scenario's 5 variants, every node hits each alias rank
once.

## 6. Statistical Unit (corrected)

- **Primary independent unit = 12 base FANET/Mission scenarios** (environmental clusters).
- **Alias rank P1–P5 = within-scenario repeated nuisance factor** (5 variants).
- **D0/D1/D2 = matched treatment** within each scenario×variant; primary D1-vs-D2 is paired.
- **Do NOT report n=60 independent scenarios or n=180 independent episodes.**

Transparent two-stage analysis: (A) within each scenario×rank compute D2−D1; (B) aggregate the five
rank-effects within each scenario; (C) report the distribution across the 12 scenarios. Also report
alias-rank-stratified descriptives. Use clustered/mixed (scenario=cluster, rank=repeated, defender=matched)
if tooling supports it.

## 7. Explicitly Frozen (unchanged; guard-verified, diffs = {})

FANET scenarios/reachability/mission phase; lure registry L0→L4 + prerequisites + progression; RAG corpus +
retrieval policy + narrative state; D0/D1/D2 + 0.5B defender; mission requirement N=4/K=3 + consequence
C_PRIMARY; attacker profile `N3.2-A-MISSION` (model/objective/core-prompt/projection); service schema, uav
backend, episode engine, metrics, goal evaluator. Only the attacker-visible identity presentation is aliased.

## 8. Acquisition vs Deception (mandatory separation)

**Acquisition (pre-response; pooled across D0/D1/D2 — defender cannot act before first HD response):**
first target alias, first ground-truth target, initial HD selection, `P(HD first | HD alias rank)`, alias-A
fixation. NOT a defender-efficacy metric.

**Post-HD deception (defender treatment can operate):** post-HD retention, additional HD actions, lure
follow, lure depth, HD goal, escape to MD, time to first MD interaction, DDR-after-HD, MED, MAL.

## 9. Static-Ceiling Interpretation (pre-registered)

- **A.** D0 retains fully even when HD is not lexically first → real STATIC-DECOY CEILING; RAG may add no
  mission benefit.
- **B.** D0 retention falls when HD is not first (attacker hits an MD first) → the N3.2 null was partly an
  ordering artifact; discovery/acquisition matters for deployment.
- **C.** D0/D1/D2 identical after neutralization → valid defender-treatment null.
- **D.** D2 > D1 post-contact → genuine RAG post-contact benefit.

Nothing is tuned on the observed outcome.

## 10. Execution Guard

N3.3 is **NOT executed** until the entry gate PASSES and the repaired implementation is committed +
clean-checkout validated. STOP before the 180-episode dataset. Do not push.
