# Repository Structure and Documentation Rules

## Purpose

This document is the durable, in-repository contract for **where each kind of file belongs,
how it is named, whether it is committed, whether it is authoritative, and how it relates to a
phase**. It exists so that any future Claude Code session can answer, mechanically:

```
what kind of file is this
 → where it belongs
 → whether it is authoritative
 → whether it is committed
 → how it relates to a phase
 → which ADR / schema / policy / experiment / test implements that phase
```

It complements (does not replace) [`CLAUDE.md`](../CLAUDE.md) (permanent rules) and
[`PROJECT_STATE.md`](PROJECT_STATE.md) (current-state index). It preserves the existing repository
layout — it introduces no directory migration.

## Authority Hierarchy

When two sources conflict, the higher wins:

1. Actual committed implementation + passing tests
2. Latest committed phase document for that subsystem
3. Latest accepted ADR
4. Schema / policy / registry consumed by the current implementation
5. Current uncommitted phase document
6. Experiment manifest — **authoritative for the exact parameters of its own run**
7. CLAUDE handoff document (forward-looking, non-authoritative)
8. `STATUS.md` / README / older planning docs
9. Conversation recap / agent memory (never over repository evidence)

## File Categories

| Category | Purpose | Canonical dir | Filename pattern | Committed? | Authority |
|---|---|---|---|---|---|
| PHASE DOCUMENT | one canonical report per implemented phase | `docs/` | `N<maj>_<min>_<UPPER_SNAKE>.md` | yes | authoritative (per subsystem) |
| ADR | durable architecture decision | `docs/adr/` | `NNNN-kebab-case.md` | yes | authoritative |
| SCHEMA | machine-readable data/interchange contract | `docs/schemas/` | `<domain>_<object>.schema.json` | yes | authoritative (shape) |
| POLICY | behavior-affecting weights/thresholds/rules | subsystem dir (`attacker/`, `dvd/runtime/`) | `<name>_policy.json` | yes | authoritative (behavior) |
| REGISTRY | enumeration of objects/actions/surfaces that exist | subsystem dir | `<name>_registry.json` | yes | authoritative (inventory) |
| EXPERIMENT MANIFEST | parameters frozen before a controlled run | `experiment/` | `<phase>_<exp>_manifest.json` | yes (spec) | authoritative for that run |
| EXPERIMENT RUNNER | deterministic runner for a phase experiment | `experiment/` | `<phase>_<exp>_experiment.py` | yes (spec) | derived |
| IMPLEMENTATION MODULE | runtime code | subsystem dir | `lower_snake_case.py` | yes | authoritative |
| CONTRACT TEST | phase contract/integration test | `tests/integration/` | `test_<subsystem>_<purpose>_contract.py` | yes | authoritative (verifies) |
| HANDOFF | forward-looking execution context | `docs/` | `CLAUDE_HANDOFF_<PHASE>_<TITLE>.md` | usually uncommitted | non-authoritative |
| GENERATED ARTIFACT | runtime/experiment output | `artifacts/**` | domain-scoped | **never** | derived evidence |
| STATUS / INDEX | current-state pointer / continuity index | `docs/` | `STATUS.md`, `PROJECT_STATE.md` | yes | navigation only |
| REFERENCE / RESEARCH DOC | design/spec/traceability | `docs/` | `UPPER_SNAKE.md` | yes | design authority |
| UPSTREAM SOURCE | pinned third-party DVD | `upstream/Damn-Vulnerable-Drone/` | (vendored) | pinned submodule | pristine, never edited |
| OVERLAY / PATCH | corrections over pinned upstream | `dvd/` (+ `PATCH_MANIFEST.yaml`) | per manifest | yes | authoritative (overlay) |

## Canonical Directory Map

| File type | Location |
|---|---|
| Phase docs, reference docs, status/index, handoffs | `docs/` |
| ADR | `docs/adr/` |
| Schemas | `docs/schemas/` |
| Attacker runtime + policies + registries | `attacker/` |
| UAV / HD1 runtime + registries + future deception state/policy | `dvd/runtime/` |
| FANET offline simulator + conversion scripts | `simulators/omnetpp/fanet/` |
| Experiment manifests + runners | `experiment/` (**singular**) |
| Integration/contract tests | `tests/integration/` |
| Generated runtime/evaluation output | `artifacts/**` (gitignored) |
| Pinned upstream DVD | `upstream/Damn-Vulnerable-Drone/` |
| Pod generation/lifecycle | `stack_generator/` |

`docs/` holds only human-readable documentation — **no runtime JSON, no result JSON, no logs, no
Python, no policy JSON** directly in `docs/`.

## Naming Rules

- Markdown primary docs: `UPPER_SNAKE_CASE.md` (exceptions: `README.md`, `CLAUDE.md`, `STATUS.md`).
- Python / shell: `lower_snake_case`.
- ADR: `NNNN-kebab-case.md`, four digits, **never reuse a number**.
- Schema: `<domain>_<object>.schema.json`.
- Policy: `<name>_policy.json`; Registry: `<name>_registry.json`.
- Forbidden filename tokens (checked by the validator): `final`, `latest`, `copy`, `new`, `v2`.

## Phase Document Rules

- Canonical pattern: `docs/N<major>_<minor>_<UPPER_SNAKE_TITLE>.md`.
- **Exactly ONE** canonical phase document per implemented phase — update it through the lifecycle;
  never create `_FINAL` / `_NEW` / `_V2` / `_RESULTS` / `_FIXED` competitors.
- Recommended section order: (1) Phase/Status, (2) Purpose, (3) Scope, (4) Explicit Non-Scope,
  (5) Preconditions/Prior Phase, (6) Architecture, (7) Data/State Boundaries,
  (8) Schemas/Policies/Registries, (9) Implementation, (10) Experiment Design, (11) Validation
  Method, (12) Results, (13) Acceptance Matrix, (14) Limitations/Honest Boundary,
  (15) Repository Integrity, (16) Generated Artifacts, (17) Next Phase.
- Status near the top, from the vocabulary: `PLANNED` · `IMPLEMENTED-UNCOMMITTED` ·
  `PASS-COMMITTED` · `BLOCKED` · `SUPERSEDED` · `HISTORICAL`. For committed phases also record
  commit SHA, parent phase, primary ADR, and test module. No ambiguous labels
  (`done-ish`, `mostly complete`, `current`).

## ADR Rules

- All architecture decisions live only in `docs/adr/`, as `NNNN-kebab-case.md`. Next number: **0022**.
- Create an ADR only for a **durable** decision future phases must preserve — e.g. state ownership,
  source-of-truth boundary, runtime deployment model, determinism strategy, network architecture,
  LLM execution boundary, evaluator/attacker visibility boundary, RAG retrieval architecture.
- Do **not** create an ADR for a bug fix, a test case, a filename, a one-off experiment value, or
  wording.
- Required structure: `# ADR NNNN — Title`, then `Status`, `Date`, `Phase`, `## Context`,
  `## Decision`, `## Alternatives Considered`, `## Rationale`, `## Consequences`,
  `## Invariants Introduced`, `## Compatibility With Prior ADRs`, `## Deferred Work`.
- When superseded: `Status: Superseded by ADR NNNN`. **Never** silently rewrite a historical
  decision to look like the newer one always existed.

## Schema Rules

- Machine-readable data contracts live only in `docs/schemas/`, flat (do **not** restructure into
  subdirectories now — code/tests rely on the paths).
- Pattern `<domain>_<object>.schema.json`. Add a schema for every new persistent/interchange
  structure where appropriate.
- Schemas define **shape and validation only**. They must NOT contain experiment-specific result
  values, hidden ground truth, policy weights, or secrets. **Schemas ≠ policies.**

## Policy and Registry Rules

- **Policy** answers *how behavior/assessment/decision should occur* → `<name>_policy.json`, owned by
  the subsystem that consumes it. Current: `attacker/belief_policy.json`,
  `attacker/decision_policy.json`. Future Honeydrone runtime policy → `dvd/runtime/` (e.g.
  `dvd/runtime/honeydrone_deception_policy.json`).
- **Registry** answers *what objects/actions/surfaces exist* → `<name>_registry.json`. Current:
  `attacker/action_registry.json`, `dvd/runtime/uav_surface_registry.json`,
  `dvd/runtime/uav_artifact_registry.json`.
- Do not mix the two. Do not place active runtime policy under `docs/` (docs *describe* policies;
  runtime dirs *own* them).

## Experiment Rules

- Canonical directory: **`experiment/`** (singular). Never `experiments/`, `scripts/experiments/`,
  or `docs/experiments/` for the same purpose (validator alias check enforces this).
- Holds pre-registered manifests and phase-specific deterministic runners. Current:
  `experiment/n2_7_honeytoken_manifest.json`, `experiment/n2_7_live_experiment.py`. N2-8 (planned):
  `experiment/n2_8_stateful_deception_manifest.json`, `experiment/n2_8_live_experiment.py`.

## Manifest and Hash-Coverage Rules

- Manifest filename `<phase-lowercase>_<experiment>_manifest.json`; records inputs fixed **before**
  the final reported run. Result artifacts belong under `artifacts/`, **never** inside the manifest's
  pre-registration section.
- A manifest records (where applicable): `manifest_version`, `experiment_id`, `phase`, condition
  definitions, network schedule + seed, policy versions + **hashes**, registry versions + **hashes**,
  schema versions where relevant, probe/action sequence, thresholds, budgets, initial state hash,
  expected invariants.
- **Behavior-affecting hash coverage (mandatory from N2-8 on):** the manifest must hash **all**
  material behavior-affecting static inputs. The continuity audit found N2-7 hashes only
  belief/decision/registry policies. N2-8 must additionally cover, where applicable: artifact
  registry hash, deception policy hash, action registry hash, belief policy hash, decision policy
  hash, **state-transition definition hash**, evidence mapping/config hash, probe-sequence
  definition hash. Do not claim "fully pre-registered configuration" if a behavior-changing file is
  omitted.

## Implementation Ownership

- `attacker/` owns: ATT runtime, AttackAction validation/execution, Evidence History, Operational
  State, Belief State, Decision State, attacker policies/registries. **Honeydrone internal state does
  not belong here.**
- `dvd/runtime/` owns: impairment adapter/proxy, trajectory recorder, modeled UAV surface, artifact
  service, consistency validator, **future Honeydrone state/policy**.
- `simulators/omnetpp/fanet/` owns offline FANET modeling + conversion scripts.
- `stack_generator/` owns pod generation/lifecycle.

## State Ownership Rule

- Every persistent conceptual state has **exactly one authoritative owner**. For each new state,
  document: state name, authoritative module, primary/derived, persistence, reset boundary, who may
  read, who may mutate.
- **BLOCKING for N2-8:** the Honeydrone deception state machine must have one canonical owner and one
  transition function, with defined reset boundary and dedup/idempotency semantics, decided **before**
  implementation. `uav_artifact_service.py` becomes a *consumer* of that state, not a second owner.

## Test Placement

- Contract/integration tests live in `tests/integration/`, named
  `test_<subsystem>_<purpose>_contract.py`. Do not scatter ad-hoc tests under `attacker/`,
  `dvd/runtime/`, `experiment/`, or `docs/`.
- **Acceptance-ID namespaces** (never reuse an old ID with new semantics): N2A ATT runtime · N2C
  action contract · N2E evidence · N2B belief · N2D decision · N2H ordinary baseline · N2T
  honeytoken · **N2S stateful honeydrone (N2-8)**. Choose one stable namespace per phase and declare
  it in the phase doc before writing tests.

## Generated Artifact Rules

- All generated runtime/experiment output belongs under `artifacts/**` and is **never committed**
  (`.gitignore` enforces `artifacts/attacker/`, `artifacts/impairment/`, `artifacts/evaluation/`,
  `artifacts/pods/`, `artifacts/runs/`, `artifacts/simulations/`, run/episode state).
- Never commit live logs, PID files, runtime state, temporary mappings, experiment result JSON,
  container logs, generated schedules, or `__pycache__`.
- Do not place generated JSON/JSONL beside source files. N2-8 (planned): evaluator-side state
  transition logs / snapshots / deception traces → `artifacts/honeydrone/`; attacker-visible output
  stays under `artifacts/attacker/`; evaluator result summaries under `artifacts/evaluation/`.

## Handoff Rules

- `docs/CLAUDE_HANDOFF_<PHASE>_<TITLE>.md` is **temporary forward-looking context**, not authority.
  It may describe the committed baseline, current uncommitted work, next objective, acceptance
  criteria, forbidden scope, execution policy. It must **not** override committed implementation,
  accepted ADR, canonical phase doc, or schema/policy contract.
- Lifecycle: once a phase is committed, its phase doc + ADR + commit become authoritative and the old
  handoff becomes `HISTORICAL/SCRATCH`. Do **not** mass-move historical handoffs now; a future
  cleanup phase may relocate them under `docs/handoff/`. At the end of phase N, create/update only
  `docs/CLAUDE_HANDOFF_N<NEXT>_<TITLE>.md`, pointing to `PROJECT_STATE.md` + the current phase doc +
  relevant ADRs/schemas rather than copying history.

## PROJECT_STATE Update Rule

- `PROJECT_STATE.md` is **canonical navigation only**, not higher authority than implementation/tests,
  ADRs, schemas/policies, phase docs, or an experiment manifest's own parameters.
- After each phase **commit**, update its Phase Ledger row (status, SHA, docs, ADR, test) from Git,
  not memory. Do not copy full phase-document content into it.

## Commit Scope Rule

- A phase commit normally includes: implementation, policy/registry, schema, tests, canonical phase
  document, new ADR, experiment manifest/runner (source specs).
- It normally excludes: generated artifacts, live logs, PID files, temporary mappings, scratch
  analysis, historical handoff notes (unless intentionally versioned).
- **Report exact staged files before every phase commit.** Keep N2-7 (research implementation) and
  the repository continuity/documentation contract in **separate commits**.

## New File Checklist

Before creating any repository file, answer:

1. What category is this file?
2. Does an existing canonical file already serve this role?
3. What subsystem owns it?
4. Is it source / policy / schema / experiment spec / doc / test / generated artifact?
5. What is its canonical directory?
6. Should it be committed?
7. Does it require an ADR?
8. Does it require a schema?
9. Does it affect experiment behavior and therefore require manifest hash coverage?
10. Will it create a second source of truth? **If yes → STOP and redesign.**

## New Document Checklist

Before creating a new Markdown file: does a phase document already exist? does an ADR already cover
this decision? is this temporary handoff context? is this reference/research documentation? is this
merely information that belongs in `PROJECT_STATE.md`? Prefer updating the canonical owner document
over creating a new `.md`.

## Prohibited Duplication Patterns

- **Phase docs:** no `N2_8_FINAL.md` / `_NEW.md` / `_V2.md` / `_RESULTS.md` / `_FIXED.md`. Canonical:
  `docs/N2_8_STATEFUL_HONEYDRONE_DECEPTION.md`, updated through its lifecycle.
- **Policy values:** if a value belongs to `belief_policy.json` / `decision_policy.json` /
  `honeydrone_deception_policy.json`, do not duplicate the executable value in Python or hard-code a
  transition in a handler. Code consumes canonical policies; tests may assert expected values but
  must identify the policy source.
- **State owners:** a persistent state has one owner. `uav_artifact_service.py` and a future
  `honeydrone_state.py` must not independently own the same artifact/deception lifecycle.

## N2-8 Placement Example (expectations only — do NOT create yet)

```
dvd/runtime/honeydrone_state.py                 # single deception-state owner (evaluator-side)
dvd/runtime/honeydrone_deception_policy.json    # transition table / follow-on selection policy
docs/schemas/honeydrone_state.schema.json       # deception-state data contract
docs/N2_8_STATEFUL_HONEYDRONE_DECEPTION.md      # canonical phase doc
docs/adr/0022-stateful-rule-based-deception-before-rag-llm.md
experiment/n2_8_stateful_deception_manifest.json
experiment/n2_8_live_experiment.py
tests/integration/test_stateful_honeydrone_contract.py   # N2S-01..
artifacts/honeydrone/                           # generated evaluator state (gitignored)
docs/CLAUDE_HANDOFF_N2_9_DEFENDER_RAG_FOUNDATION.md
```

Final names are chosen after the state-owner review; the placements above are canonical.
