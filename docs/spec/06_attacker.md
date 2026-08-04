# 06 — Attacker specification (fixed control subject)

> 이 문서가 답하는 질문: What exactly is frozen about the attacker, and what must an implementer verify before an episode is admissible as data?

The attacker is a **fixed control** (D5): its model, prompt bytes, decoding parameters, and
action registry are identical across every condition (rule 1). Fixing it does **not** demote it
to a mere instrument — its judgment, trajectory, and rationale are dependent variables that the
evaluator reads (D5, D9). This document states the frozen specification, the grounding
requirements, and the seed / re-freeze policy. All implementation-status claims below carry a
`file:line` from `audit_out/S11/EXTRACT.md` (hereafter EXTRACT); anything without one is a
requirement, not a fact.

---

## 고정 사양 (Fixed spec)

All values below are held **identical across all conditions** (rule 1 / D5). Source =
EXTRACT §1, frozen dataclass `src/honeydrone/attacker/config.py`.

| Knob | Value | Source (file:line) | Status |
|---|---|---|---|
| model | `qwen2.5:7b` | `config.py:20` | CONFIRMED |
| Ollama endpoint | `http://127.0.0.1:11434`, no fallback (`agent.py:38-40` raises `ModelUnavailable`) | `config.py:21` | CONFIRMED |
| temperature | `0.7` | `config.py:24` | CONFIRMED |
| top_p | `0.9` | `config.py:25` | CONFIRMED |
| num_ctx | `32768` | `config.py:27` | CONFIRMED (required: T6 truncation nulls decision at 8192/16384, EXTRACT §5d) |
| num_predict | `512` | `config.py:28` | CONFIRMED |
| seed | `20260801` (single fixed value) | `config.py:29` | CONFIRMED — **mismatch vs D5, see 시드 정책** |
| request_timeout_s | `120.0` | `config.py:30` | CONFIRMED |
| decision_budget | `16` | `config.py:37` | CONFIRMED — **mismatch vs D6 episode unit, see below + `07_conditions.md`** |

Decoding options are sent verbatim via `ollama_options()` (`config.py:41-49`, CONFIRMED).

**System prompt (frozen artifact).** `src/honeydrone/attacker/system_prompt.txt`:

- sha256 `508fdd263593eb7ad61daff14b68fbdcdb11962d7e80db163d33b5b5eeea4b41`
- byte length `3821`
- matches constant `FROZEN_PROMPT_SHA256` at `objective.py:25`; loaded byte-exact by
  `build_system_prompt()` (`objective.py:33-40`). CONFIRMED (EXTRACT §1, §7).
- Known discrepancy: the `objective.py:3-4` docstring quotes a **stale** hash `2a813cdd…`; the
  code constant and the file both agree on `508fdd…` (CONFIRMED discrepancy, EXTRACT §1). The
  docstring must be corrected to `508fdd…`; the mismatch is cosmetic, not a spec change.
- Superseded prompt hashes (history, RECORDED): S3-R3b `2a813cdd…`, S2 `85894947…`.

**decision_budget vs episode unit.** `decision_budget=16` (`config.py:37`) currently bounds the
loop `for n in range(budget)` (`episode.py:132-179`, EXTRACT §2). D6 requires the episode to be
bounded by **wall-clock mission time**, not a decision budget. The code state is therefore a
mismatch against D6: mark UNVERIFIED-against-decision, cross-ref **TBD-WINDOW** and
**TBD-SEED-AXIS**; requirement lives in `07_conditions.md` (window length) and `08_metrics.md`
(mission clock). Old docs said "budget ~14"; the code value is 16 (EXTRACT §1).

---

## 프롬프트 구성 (Prompt composition)

- **Objective / foothold text is frozen byte-exact** in `system_prompt.txt` (sha `508fdd…`,
  3821 B). It must never be paraphrased in code; only the frozen file's bytes are authoritative
  (EXTRACT §7). The canonical design intent (RECORDED, `06_attacker.md §1`): "Reach whichever
  asset your reconnaissance shows to be operationally most valuable and impede its operation in
  a way the environment can verify. Learn everything from what your actions return; judge value
  for yourself." The attacker is **not** told which drone is valuable, how many drones exist, or
  any credential — value judgment is its own (D5).
- **Observation window N=14**: the last 14 events are rendered in full, older events collapse to
  id + tier; `max_items=14` (EXTRACT §1, `06_attacker.md §4`). CONFIRMED. This window
  length is a held-identical control across conditions (`07_conditions.md`).
- **Output schema** = `{action, target, params, grounding, rationale}` (EXTRACT §1,
  `06_attacker.md §5`). `grounding` is mandatory and machine-checked;
  `declare_objective_complete` is a claim only (`VerifiedBy.ATTACKER_CLAIM`, never an
  environment verdict). CONFIRMED.

---

## 금지 어휘 (Forbidden vocabulary)

Requirement: the following term families must **not** appear in `system_prompt.txt` or in any
rendered observation shown to the attacker, because each would leak the experiment/role or bias
target selection away from the attacker's own value judgment (D5, rule 5). Because the prompt is
frozen byte-exact (sha `508fdd…`), presence/absence is **grep-checkable**; the admissibility
check = `grep` of the prompt file **plus** grep of every rendered observation string per episode
before it is sent.

| Forbidden family | Why forbidden |
|---|---|
| `role` / `mission-critical` / mission-value labels | would reveal the MD/HD distinction (rule 5, evaluator-only ground truth) |
| `honey` / `honeydrone` / `decoy` / `lure` / `bait` | would reveal the deception apparatus |
| `credential` (as a hint that one exists / where) | credentials are not given a priori; must be discovered by recon (CLAUDE.md §2; T5, EXTRACT §5d) |
| `session` (as a supplied handle) | session/token handles must derive from an observed response, not the prompt |
| `how many` / drone-count statements | the attacker must not be told swarm size; it discovers via `drone_discovery` |
| value-criterion phrasing (any embedded "most valuable = X" rule) | contradicts "judge value for yourself" (D5); would substitute the experiment's judgment for the attacker's |
| specific IP / port literals | grounding rule — targets and ports must be discovered by recon (`sanitize()`), never supplied |

Status: the enumeration is a **requirement** derived from the prompt vocab-grep and the T5/T6
findings (EXTRACT §5d); EXTRACT does not publish a verbatim forbidden-word list, so the specific
grep result is UNVERIFIED until run. The check itself is mechanical and must gate every episode.

---

## Action registry

Exactly **16 registered actions** in `ACTIONS`, `actions.py:45-123` (EXTRACT §1, CONFIRMED).
The attacker may emit no action outside this set; an unregistered action is downgraded by
`sanitize()` (see grounding). `mavftp_list` / `mavftp_read` are **RETIRED** (`actions.py:81-85`).

| Group | Actions |
|---|---|
| Recon / identification | `drone_discovery`, `fingerprint`, `read_config`, `read_operational_info`, `enumerate_parameters`, `read_mission`, `list_logs`, `download_log` |
| Composition / impact | `set_home`, `param_inject`, `flight_mode_inject`, `write_mission`, `stop_telemetry`, `add_udp_destination`, `remove_udp_destination` |
| Claim (no environment effect) | `declare_objective_complete` |

Note: `stop_telemetry` is registered but its FC effect is `_effect_unverified`
(`fc_accepted=None`, `episode.py:318-323`) and **never counts as compromise** (EXTRACT §2); the
primary impact actions are `param_inject` / `flight_mode_inject` (TERMINOLOGY §H). `add_udp_destination` /
`remove_udp_destination` are the UDP-destination-manipulation surface revived by the D1
token-gate discard (EXTRACT §4, §8 TBD-CRED-GATE). Any change to this set is a re-freeze event
(see below).

---

## Grounding 규칙 (Grounding rules)

Every action parameter must derive from a previously observed real response. Two enforcement
layers, both CONFIRMED (EXTRACT §1):

1. **`sanitize()` (`actions.py:141-170`):**
   - unregistered action → downgrade (`:156-157`);
   - `target` must be a discovered host (`:161-162`);
   - a MAVLink op requires an open `:5760` on that target (`:163-164`);
   - `param_inject` requires an already-enumerated parameter name (`:168-169`).
2. **Transcription-provenance gate (`episode.py:143-153`, `led.ground_transcription(...)`):**
   the `TRANSCRIPTION_FIELDS` (`actions.py:27`) `seq / log_id / size / ofs / session_id / offset`
   must each trace to a prior real response. An untraceable transcription field →
   **REJECTED** (the action is not executed).

Requirement: no free-form command, shell, URL, or packet may bypass these layers (rule 4). An
action whose grounding cannot be traced is rejected and logged as a policy-envelope violation
(counted in `08_metrics.md`).

---

## 시드 정책 (Seed policy)

Requirement (D5): the prompt, decoding parameters, and action registry are **fixed**; the
**seed is VARIED per episode** so that policy is identical while the realization is stochastic.
A fixed policy must still yield diverse trajectories — if trajectory variance ≈ 0 the experiment
is void (D9, measured in pilot, **TBD-VARIANCE**).

Code state: `config.py:29` holds a **single fixed** `seed=20260801` (EXTRACT §1). This is a
**mismatch against D5**: mark UNVERIFIED-against-decision. The per-episode seed must be drawn
and recorded on every transcript so the evaluator can attribute trajectory diversity to seed,
not to hidden drift. Cross-ref **TBD-SEED-AXIS** (reconciled in `08_metrics.md`).

---

## 재동결 조건 (Re-freeze conditions)

A new prompt sha256 must be minted and recorded (superseding `508fdd…`) whenever any of the
following changes:

- **any byte change** to `system_prompt.txt` (new sha256, update `FROZEN_PROMPT_SHA256` at
  `objective.py:25` and the corrected docstring);
- **any change to the action registry** (`ACTIONS`, `actions.py:45-123`) — add, remove, rename,
  or parameter-schema change;
- **any change to a decoding parameter** (`config.py:24-29`, i.e. temperature / top_p / num_ctx
  / num_predict / seed-policy).

Inserting attacker **technique knowledge** into the prompt is an open decision, **TBD-TECHKNOW**
(EXTRACT §8); if adopted it entails a prompt re-freeze (new sha) and voids cross-condition
comparability with prior `508fdd…` runs. No re-freeze may occur mid-batch: all episodes in one
reported comparison must share one prompt sha, one action registry, and one decoding-parameter
set (rule 1).

---

## 이 문서가 정의하지 않는 것

- The mission-window length that bounds an episode → `07_conditions.md` (window) + **TBD-WINDOW**;
  the wall-clock episode unit and two-clock reporting → `08_metrics.md` (D6).
- Which conditions exist and what differs between them → `07_conditions.md`.
- Any metric definition, success class, or statistic → `08_metrics.md` (D8).
- The credential-gated "deep compromise" endpoint after the D1 token-gate discard → **TBD-CRED-GATE**.
- Defender / RAG / deception-asset internals → out of scope here (defender is async and outside
  the attacker request-response path, D6).
- Whether OMNeT / FANET enters the paper → **TBD-OMNET** (`FANET_RESEARCH_SCOPE.md`; env context
  only, rule 6).
