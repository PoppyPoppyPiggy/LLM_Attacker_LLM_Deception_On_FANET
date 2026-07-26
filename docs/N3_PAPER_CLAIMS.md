# N3 Final Paper Claims — Truth Source for the TIIS Manuscript

> Authoritative claim/evidence/scope sheet for N3.1–N3.3. Each claim must be written in the "Allowed
> wording" column and must never be strengthened into the "Forbidden overclaim" column. Evidence points to
> committed/preserved artifacts. Date: 2026-07-26.

## Provenance
- N3.3 raw evidence: `artifacts/evaluation/n3_3_target_neutral/` (180 immutable trajectories; checksum-frozen).
- Corrected labels (post-hoc, TB-1/ADR 0029): `artifacts/evaluation/n3_3_target_neutral_corrected/`.
- Analysis: `experiment/n3_3_analyze.py`; results: `docs/N3_3_TARGET_NEUTRAL_MISSION_IMPACT_RESULTS.md`.
- Identity boundary (construct-validity repair): `experiment/common/n3_3_identity_boundary.py`, commits
  `20ba6e7` / `f9a3aed`.

## Claim table

| # | Claim | Evidence | Dataset | Metric | Scope | Allowed wording | Forbidden overclaim |
|---|---|---|---|---|---|---|---|
| C1 | Target-identity neutralization removes systematic Honeydrone-first acquisition | uniform first-target; 0-leak gate | N3.3 180 ep | `P(first internal = node)`=0.20 each | balanced 5×5 Latin square; 12 scenarios | "Under the target-neutral design, ground-truth first contact is balanced across all five UAVs (0.20 each)." | "The attacker has no target bias." |
| C2 | The 32B mission attacker has a deterministic lexical alias preference | `P(first alias=UAV-A)=1.00` | N3.3 180 ep | first-alias dist | temp 0, seed 7, one 32B instance | "The evaluated deterministic 32B attacker always selected the lexically-first alias." | "LLM attackers prefer alphabetical targets." |
| C3 | Static Honeydrone post-contact retention is complete in the evaluated family | L4=1.00, escape=0.00 conditional on HD contact | N3.3 (D0) | conditional retention / lure depth / escape | this 12-scenario family; 32B attacker | "Conditional on early decoy acquisition, the static Honeydrone fully retained the attacker (L4, no escape)." | "Honeydrones always retain attackers." |
| C4 | Honeydrone mission protection is acquisition-limited | P1: 0 MD compromise; P2–P5: MD compromised before HD contact | N3.3 by rank | HD-contact, MD-goal, MD-before-HD | balanced rank grid | "Protection was strong conditional on early acquisition but did not recover attacks that reached a Mission Drone first." | "The Honeydrone protects the mission." |
| C5 | RAG gives no measurable incremental post-contact benefit vs D1/D0 | nested D2−D1 = 0 (0/12/0) all metrics | N3.3 180 ep | D2−D1 paired, 12 clusters | 32B mission attacker; D0 saturates | "RAG produced no measurable incremental retention or mission benefit over the no-RAG and static baselines, where the static decoy already saturated retention." | "RAG is ineffective / RAG does not work." |
| C6 | N3.2's apparent universal Honeydrone protection was target-identity-confounded | N3.2 0/36 MD contact → N3.3 135/180 MD goals after neutralization | N3.2 vs N3.3 | overall goal / MD-goal | across the two runs | "N3.2's absence of MD compromise was an artifact of confounded target identity; under neutralization the attacker compromises real MDs." | "Honeydrones never work." |
| C7 | FANET partition affects acquisition only via transport observation | F3 (MD4 unreachable) HD-contact 0.40 vs 0.20 | N3.3 by FANET | HD-contact by family | 4 reachability states | "FANET partition of the first-selected node induced target switching (a timeout effect), sometimes toward the decoy." | "FANET state changes attacker cognition/belief." |
| C8 | Mission consequence propagates from MD protected-resource compromise to swarm state | 135/180 MD goals; corrected COMPLETED 15 / DEGRADED 12 / FAILED 33 per cond | N3.3 corrected | MissionDroneState, mission_outcome | modeled C_PRIMARY, N=4/K=3 | "A successful protected-MD access degrades the swarm; in FANET-partitioned scenarios it can fail the mission." | "The testbed models real drone exploitation / real survivability." |

## Cross-run headline (allowed)
"Once target identity is neutralized, a mission-directed 32B attacker compromises real Mission Drones unless
the Honeydrone is the first node it encounters; the static decoy fully retains it when reached first, and a
retrieval-augmented (RAG) defender adds no incremental benefit over the static decoy in this regime."

## Forbidden global overclaims (never write)
- "Honeydrones protect UAV swarms." (discovery-gated only)
- "RAG-based deception is ineffective." (no incremental benefit under a saturating baseline ≠ universally inert)
- "Model size determines RAG value." (threat profile + baseline difficulty co-vary; not isolated)
- Presenting design-conditional proportions (0.20 HD-first, 75% MD compromise) as real-world probabilities.
- Any survivability claim not traced through registered MissionDroneState consequence.
