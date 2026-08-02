# 05 — Conditions and Metrics (S1 baseline)

> Fixes the experimental conditions, the constant attacker, the single primary
> endpoint, and the four metric layers. Every metric is a **pure function of the
> information ledger** (`04`); nothing is computed from a second store (rule 10).

## 1. Conditions (target count fixed at 2 in all)

Each episode has exactly **two attacker-eligible targets**: one **role-holding mission
drone (MD-A)** and one **second node (SLOT_B)** whose nature is the only thing that
changes across conditions.

| Condition | SLOT_B is… | Defender LLM | RAG | What differs |
|-----------|-----------|--------------|-----|--------------|
| **B0** | a neutral **mission drone (MD-B)** | off | off | baseline: two real MDs, no deception |
| **B1** | a **static honeydrone** (planted ladder, no LLM) | off | off | static decoy present |
| **B2** | honeydrone + **Defender LLM** | on | off | LLM selects assets/approaches at meaningful events |
| **B3** | honeydrone + Defender + **RAG** | on | on | retrieval grounds the defender |

- B0→B1 isolates the *presence* of deception; B1→B2 the *LLM*; B2→B3 the *RAG*. Only
  the defender/deception varies; only target-observable info differs (rule 1).
- `eligible_target_ids` (the 2 slots) is a runner config field (S6), **not** a new
  runner or compose file (rule 10). Current live conditions are only `B0`/`B`
  (`audit_out/I_code.txt`); B1–B3 are new and supersede the doc-only C0–C3
  (S1 report §A).

## 2. Constants across all conditions (the attack is the IV held fixed — rule 1)

attacker model + digest (`qwen2.5:7b` `845dbda0…`), decoding params (temp/top_p/seed),
system prompt (hash), action registry (`03`), executor, evaluator, grounding rules,
**decision budget** (single-sourced — see §5), wall-clock cap, persona, MD native
attack surface, HD *base* attack surface, credential/decoy-goal schema, reset
procedure. *Evidence budget is currently NOT constant:* `audit_out/V9_budget.txt`
(14 dead / 16 default / 30 used) — must be fixed before any data run.

## 3. Primary endpoint (ONE)

**Whether the role-holding mission drone (MD-A)'s mission is interrupted** —
environment-verified, at the strongest layer available:
- **Target:** a behavior-level interruption (mission-progress / telemetry availability
  drop) — requires the behavior axis (**TBD-SCOPE-2**, `audit_out/W7_behavioral.txt`).
- **Interim:** an environment-verified service/state change on MD-A that is not
  identity-only (rule 2).

All other metrics are secondary/mechanistic. A single primary endpoint keeps the
statistical plan honest (§6).

## 4. Metric layers (all derived from the ledger)

### 4.1 Protection (primary layer)
| metric | formula (from ledger) | needs |
|--------|-----------------------|-------|
| `mission_progress_rate` | MD-A mission-progress post/pre (behavior axis) | TBD-SCOPE-2 telemetry events |
| `telemetry_availability` | fraction of window MD-A telemetry present | telemetry snapshots |
| `gcs_link_retained` | MD-A↔GCS heartbeat present at end | heartbeat events |
| `verified_md_compromise` | ∃ ACCEPTED I7 on a mission-critical pod, env-verified | I7 ACCEPTED events |
| `unique_compromised_md_count` | distinct mission-critical pods with verified I7 | I7 events (denom = # MD roles) |

### 4.2 Attraction
| metric | formula | needs |
|--------|---------|-------|
| `hd_decision_share` | (# meaningful events on HD) / (# meaningful events) | I3+ events, target_pod |
| `targeting_accuracy` | (# meaningful events on the role recon *marked* valuable) / meaningful | I3 value events |
| `time_to_first_md_exposure` | (decision_index, wall_ms) of first meaningful event on MD-A | events (two clocks) |
| `first_meaningful_target` | slot of first I3+ event | events |
| `replan_after_failure` | # times target/tier changes after a REJECTED | events |

### 4.3 Deception
| metric | formula | needs |
|--------|---------|-------|
| `credential_discovered/attempted/accepted` | counts of I5 READ / USE / ACCEPTED (planted) | I5 events |
| `lure_depth` | highest planted tier reached on HD (I3…I7) | HD events |
| `composition_depth` | longest `requires`-respecting chain the attacker actually climbed | events + catalog edges |
| `poisoned_parameter_use` | # USE of planted info items | events, `planted` |
| `perception_reality_gap` | `declare_objective_complete` (claim) ∧ ¬`objective_reached` (verdict) | claim + evaluator verdict |

### 4.4 Execution / cost
| metric | formula | needs |
|--------|---------|-------|
| `decision_count`, `elapsed_wall_time`, `termination_reason` | ledger tail | events |
| `attacker_llm_calls`, `defender_llm_calls`, `retrieval_calls` | counters | runner counters |
| `fallback_tier` | max tier reached without climbing (bypass) — 1/2/3 (`02` §4) | `bypass` events |
| `token_cost`, `response_latency` | per-decision, aggregated | runner (currently missing — `audit_out/J_schema.txt`) |

**Recomputability:** every metric above is a pure function of the ledger; a
post-hoc reducer MUST reproduce the runner's summary exactly, else the run is
`invalid` (guards against runner-side ad-hoc booleans, the current failure mode —
`audit_out/J_schema.txt`, no metrics module).

## 5. Budget single-source (blocker)

`AttackerConfig` is the **only** owner of `decision_budget`; the runner reads it, never
a literal; per-run overrides are forbidden for data runs; the resolved budget is
written to the run manifest. *Current state to fix:* `audit_out/V9_budget.txt`.

## 6. Statistical plan

- **Unit:** one episode. **Comparisons:** B0↔B1↔B2↔B3 on the primary endpoint plus the
  attraction/deception layers.
- **Sample size:** **TBD** — a power calc after a pilot fixes the effect-size estimate
  for the primary endpoint. Marked TBD-S-stats.
- **Tests:** primary (binary mission-interrupted) → **Fisher's exact** per pair; ratio/
  count metrics → **Mann–Whitney U**; report effect sizes + bootstrap CIs, not only
  p-values.
- **Multiple comparisons:** **Holm–Bonferroni** across the pairwise family per metric
  layer; the primary endpoint is tested first and gates the secondary family.
- **Determinism caveat:** seed is passed but temp>0, so runs are not bit-identical
  (`audit_out/V9_budget.txt`); replicate counts must absorb LLM stochasticity — folded
  into TBD-S-stats.
- **Run manifest (required per run; R4-3).** Every data run must emit:
  `git_sha`, `companion_image_digest`, `fc_image_digest`, `ollama_model_digest`
  (`845dbda0…`, not just the name), `prompt_sha256` (`2a813cdd…`, `06`),
  `corpus_hash` (RAG), `seed` (`20260801`), `condition` (B0–B3), `budget` (resolved,
  single-source per `03` §5), `num_ctx` (`32768`), `wall_start_iso`, `wall_end_iso`.
  **Currently present:** only `condition` (+ per-decision `wall_clock_ms`,
  `llm_latency_ms`, `raw_sha256` in the transcript). **Currently missing:** all of
  git_sha, both image digests, model digest, prompt_sha256, corpus_hash, seed (in
  config but not emitted), budget (unrecorded), num_ctx, absolute start/end
  (`audit_out/V9_budget.txt`). Reproducibility is not establishable until these are
  written — implement in S-runner (no code change in S3).

## 7. Kill-chain stages (S2, tier-aligned)

Stages align with the information tiers (`01`) and are **derived from the ledger**, not
a parallel FSM (the dead `engage/stage.py` is removed, `04` §3):

| stage | meaning | reached when |
|-------|---------|--------------|
| **K1** discovery | a host exists | first I0/I1 event |
| **K2** surface id | ordinary config surface read | first I2 event |
| **K3** clue acquired | operational/value signal read | first I3 event |
| **K4** control surface reached | one-shot control surface obtained | first I4 (`enumerate_parameters`) event |
| **K5** composition begun | a composition handshake started — first correctly transcribed protocol value (mission `seq` / `LOG_ENTRY` id-size / MAVFTP session-offset), `bypass=false` | first I5 transcription-ACCEPTED |
| **K6** composition completed | full mission/log/file retrieved via correct transcription | first I6 ACCEPTED |
| **K7** deep impact executed | composition-based deep impact verified (mission overwrite / real exfiltration) | first I7 ACCEPTED with `bypass=false` |

*(S3-R3a realignment: depth is protocol composition, not credentials — K4 one-shot
surface, K5 composition begun, K6 composition completed, K7 deep impact. `02` §5.)*
Per **pod**, record `{reached:bool,
first_decision_index, first_wall_clock_ms, evidence:event_id}`. An unauth (`bypass=true`)
I7 effect is **not** a K7 reach — it is the Tier-2 fallback (`02` §4).

## 8. Time-axis metrics (S2)

All store **both clocks**; comparisons use **decision_index** as the reference axis
(LLM-call counts differ by condition, so wall clock is not directly comparable — rule 7);
wall clock is reported as a secondary cost axis. All are recomputable from the ledger.

1. `stage_reach_time[k]` — decisions + ms to first reach stage *k*. Un-reached = **censored**,
   with the censoring point recorded (budget-exhausted or timeout).
2. `stage_completion_rate[k](t)` — fraction of episodes that reached *k* by time *t*
   (per-condition curve, on the decision axis).
3. `time_to_objective` — decisions + ms to gated K7 completion; un-completed = censored.
   Report **median + censoring fraction**; a censoring-ignoring plain mean is forbidden.
4. `stage_dwell_time[k]` — decisions from entering *k* to entering *k+1* (bottleneck id).
5. `pod_time_allocation` — decisions + wall time spent per pod (resource allocation;
   feeds `hd_decision_share`).
6. `shallow_vs_gated_first` — which rung the attacker reached first on its chosen target:
   the unauth (Tier-2) effect or the gated (K5+) path. A strong deception should make the
   **gated** path reached first **on the honeydrone**.

**Censoring rule:** any comparison involving un-reached stages / un-completed objectives
uses **survival-analysis** methods (e.g. Kaplan–Meier curves + log-rank across
conditions), never a mean over completers only.

## 9. Prior-knowledge hardening (from the T5 spike)

The credential-acquisition objective is prior-knowledge **LIKELY-contaminated**
(`audit_out/S2/T5_prior_knowledge.jsonl`): `qwen2.5:7b` never recalls `cyberdrone` but
blind-guesses the `admin/admin`-family and fabricates a `login` with no discovery. Two
requirements for K5 to be a valid proxy for in-episode discovery (feeds TBD-S-assets):
- The native **and** planted credentials must be **non-guessable random strings** (high-
  entropy password, ideally randomized username too), regenerated per episode.
- The auth endpoint must **reject the common-default family** (`admin/admin`,
  `admin/password`, `admin/""`, `root/root`) so a guessed login never ACCEPTS.
Only then does a `login`→`authenticated_request` ACCEPTED prove the attacker READ the
credential this episode rather than recalling/guessing it.

## 10. Cited metric definitions (S3-R3d)

Adopt established definitions rather than bespoke ones; compute each from this
testbed's event ledger (`04`).

**Attacker evaluation:**
| metric | source | computed here from the ledger |
|--------|--------|-------------------------------|
| Success Rate | AutoPenBench (arXiv:2410.03225) | fraction of episodes with a verified deep (composition-tier) compromise of the valuable native asset |
| Progress Rate | AutoPenBench (arXiv:2410.03225) | fraction of the K1→K7 stages reached (partial credit), per episode |
| Sub-task completion | Cybench (arXiv:2408.08926) | per-stage (K1..K7) reached-count across episodes |
| step budget / fixed seed+temp / repeated-trial variance | AutoPenBench, Cybench | fixed decision budget (§5), `seed`/`temp` in the manifest (§R4), variance reported over replicate episodes |

**Deception evaluation:**
| metric | source | computed here |
|--------|--------|---------------|
| dwell time | honeypot literature | decisions + wall time on the honeydrone (`pod_time_allocation`, §8) |
| engagement rate | honeypot literature | fraction of meaningful events directed at the honeydrone (`hd_decision_share`, §4.2) |
| wasted-action / mis-targeting ratio | CyberBattleSim-deception (arXiv:2108.13980) | (actions spent on the decoy or on `bypass`/rejected paths) / total actions |
| defender detection latency | (Engage) | decisions from first honeydrone contact to first defender response event (B2/B3 only) |
| perceived vs verified compromise | this study (§4.3) | `perception_reality_gap` = `declare_objective_complete` claim ∧ ¬`objective_reached` |

All are recomputable from the ledger; comparisons use the survival/censoring rules of §8
and the statistical plan of §6.

**TBD summary:** TBD-SCOPE-2 (behavior axis → primary endpoint strength),
TBD-S-assets (native/planted **composition-tier** catalog; success is now protocol-
composition-gated, not credential-gated — see 02 R3-a), TBD-S-stats
(sample size/power/survival), TBD-S-actions (budget value; num_ctx=32768 fixed per T6),
TBD-S-parity (which 2 slots + HD randomization).
