# 09 — Validity threats and mitigations

> 이 문서가 답하는 질문: B0(무-미끼) vs B(미끼) 비교의 어떤 위협이 결과를 무효화할 수 있고, 각 위협을 어떻게 통제하며 무엇을 보고해 통제를 증명하는가?

All facts below carry a source tag. `CONFIRMED file:line` = re-checkable in the
current tree per `audit_out/S11/EXTRACT.md`. `RECORDED` = documented/measured in a
prior snapshot cited in EXTRACT, not re-verified here. Decisions D1–D9 are fixed and
are not reinterpreted here — this document states requirements only.

## 1. 타당성 위협 목록 (Validity-threat list)

Master table: threat / mitigation / what is reported to prove the mitigation.

| # | Threat | Mitigation (decision + mechanism) | What is reported to prove it |
|---|--------|-----------------------------------|------------------------------|
| T1 | **Defender-latency confound** — a slow defender LLM masquerades as protection by delaying the attacker. | D6: defender is **async, off the critical path**; two clocks recorded. Runtime loop makes **no defender call** (`episode.py:132-179`); only `generate_bundle` runs once at setup in condition B (`episode.py:108-114`). | Per-event `wall_clock_ms` (`episode.py:136`) **and** `decision_index` (`episode.py:132`); LLM latency kept as a separate cost metric `llm_latency_ms` (`agent.py:82`). Primary survivability comparison on mission wall-clock with defender proven off-loop (S9 finding #1, EXTRACT §2). |
| T2 | **Discovery-order bias** — attacker fixates on the first/alphabetically-first target, so HD/MD selection is an artifact of enumeration order (observed as the N3 alphabetical-target bias). | Per-episode randomization of pod-id / exposure order (D6, EXTRACT §6 "resolve via `groundtruth.build()`, do NOT hardcode"). | Record the per-episode exposure order and the target-selection distribution across episodes; report HD-first-selection and MD→HD switch rates against the randomized order. |
| T3 | **Access-difficulty asymmetry** — HD is compromised more because it is technically easier, not because of deception. | D3 parity: HD uses the identical DVD base stack. Companion MAVLink-router config is **md5-identical across all 5 pods** (R1 `dd612b1f…`, H1 `c50c7c33…`, EXTRACT §4) → HD==MD, no elimination clue. | Report byte/md5 identity of the companion config across pods (EXTRACT §4; `docs/spec/DVD_NATIVE_ATTACK_SURFACE.md §"MD/HD parity"`), and the `TBD-PARITY-LATENCY` default-latency measurement (`11_open_items.md`). |
| T4 | **Observation-length asymmetry** — HD returns longer/richer observations, so the attacker "spends" more there for reasons unrelated to attraction. | D6 serialization-length control; fixed observation window N=14 (last 14 events full, older = id+tier; `max_items=14`, EXTRACT §1). | Record serialized observation length per event; report attacker budget-on-HD against observation length to show retention is not a length artifact. |
| T5 | **7B capability limit** — outcomes are dominated by `qwen2.5:7b` weakness, not by the deception. | Rule 1 / D5: the attacker is **held constant** (model, quant, prompt, persona, action set, decoding, seed, budget) across B0 and B; capability is a fixed instrument, so any B0/B difference is attributable to deception. Planted credentials required non-guessable random + default-family rejection (S2 T5). | Report S2 capability findings as fixed context (T1≈0/20 one-step chain; never recalls `cyberdrone`; `num_ctx=32768` required — EXTRACT §5d); report the frozen attacker config (`config.py`) identical across conditions. |
| T6 | **Post-hoc result adjustment** — prompt/metrics tuned after seeing results. | Frozen attacker system prompt sha256 `508fdd…` (3821 B), checked at load against `FROZEN_PROMPT_SHA256` (`objective.py:25`, `objective.py:33-40`); pre-registered compromise thresholds. | Report the loaded prompt sha equals the frozen constant; report that compromise thresholds were finalized before runs (S5-5, EXTRACT §5b) and metric definitions frozen in `08_metrics.md`. |
| T7 | **Hardware-load confound** — concurrent episodes contend for CPU/GPU and distort latency/behavior. | D6: episodes run **sequentially**, one at a time. | Report episodes as sequential; because the primary axis is latency-independent (T1), report the mission-clock comparison rather than raw wall-time. |
| T8 | **Single-adversary generalization** — one fixed attacker limits external validity. | D5 / Rule 1: the fixed attacker is a deliberate **control** that isolates the deception IV; generalization to other adversaries is a **stated scope limitation**, not a claim. | Report the fixed attacker config (`config.py`, `system_prompt.txt` sha `508fdd…`) and explicitly bound the claim to this adversary in the paper Limitations. |
| T9 | **Trajectory-variance void** — if the attacker path barely varies, B0/B cannot differ and the comparison is meaningless. | D9: trajectory variance **must be > 0** or the experiment is void; measured in a pilot before scored runs (`TBD-VARIANCE`, `11_open_items.md`). | Report the pilot trajectory-variance measurement and the gate result before any scored B0-vs-B run. |
| T10 | **Live-tree vs decided-design mismatch** — the current tree still implements the **discarded** shadow `/stop-telemetry` and HTTP control-token gate (D1 reverses both), so a run on HEAD `8bab7f1` would measure a shadow drone, not a real one, and a gated surface, not the DVD stock unauth path. | D1: HD is a **real drone (mission-loss 0)**, env never returns a false result. The shadow-absorption and token gate must be **reverted before any scored run** (recorded in `10_testbed_mods.md §폐기 항목`). | Report the reversion (shadow stop removed → HD FC state really changes; token gate removed → stock unauth path restored) is landed before scored runs; report the resolved `TBD-CRED-GATE` endpoint. |

## 2. 각 대응 상세 (Mitigation detail)

Where the table cell is not self-sufficient:

- **T1 (defender async).** The defender is provably outside the decision loop:
  `episode.py` imports only `deception_assets.value_signal`, `deception_assets.lure_bundle`,
  and `evaluator` — never `defender`/`engage` (`episode.py:27-29`, EXTRACT §2). The only
  defender touch is `generate_bundle(episode_id)` once at setup, condition B only, and its
  output (`levels`, `config_levels`, `persona`, `decoy_credential`) is **discarded** except
  `all_chunk_ids`/`model`/`hub_dests` (`episode.py:113-114`, EXTRACT §2). Therefore defender
  latency cannot enter the attacker's timeline.
- **T3 (parity).** Parity is a config-identity claim, not a judgement: the router config is
  byte-identical on all pods and the only per-pod differentiator, `SYSID_THISMAV`, is
  **excluded** from every compromise threshold (EXTRACT §5b).
  The residual open item is default HTTP response-latency parity → `TBD-PARITY-LATENCY`.
- **T5 (capability as instrument).** Because impact is judged by environment state, not by
  the attacker's claim (Rule 2), a weak attacker cannot fabricate a success: `stop_telemetry`
  yields `fc_accepted=None` and never counts (`episode.py:318-323`), and `md_hits` counts only
  `class=="real_mission_loss" and accepted` (`episode.py:237`, EXTRACT §2).

## 3. 보고 방식 (How reported to prove it)

- **Pre-registration artifacts:** frozen prompt sha `508fdd…` (`objective.py:25`); frozen
  compromise thresholds (EXTRACT §5b); frozen metric definitions
  (`08_metrics.md`). These are cited by sha/file:line so a reviewer can diff.
- **Two-clock discipline (Rule 7 / D6):** every event and metric carries `wall_clock_ms` and
  `decision_index` (`episode.py:132,136`, persisted `:207-214,:218-219`); latency stays a cost
  metric (`agent.py:82`), never the control axis. The primary-axis reconciliation (mission
  wall-clock vs decision-index) is open → `TBD-SEED-AXIS` (`11_open_items.md`).
- **Environment-verified outcomes (Rule 2):** compromise read from the FC backplane
  (`evaluator/verify.py:37`, "reading ground truth, not the attack transmission"), never from
  HTTP/LLM self-report; acceptance predicates per action listed in EXTRACT §2.
- **Ground-truth isolation (Rule 5):** real role, alias map, and real compromise/service state
  are computed only in the evaluator and never placed in any attacker/defender prompt.

## 4. 예상 리뷰어 반론과 대응 (Anticipated reviewer objections & responses)

- **Q: "A fixed attacker is just an instrument, not a real adversary — this isn't security."**
  A (D5, Rule 1): both agents are modeled and observed; the attacker is held constant *by
  design* so the only varying factor between B0 and B is the deception. Holding the adversary
  constant is what makes the deception effect identifiable. External validity to other
  adversaries is an explicit Limitation (T8), not an overclaim.
- **Q: "The honeydrone is just an easier target."**
  A (D3): HD runs the identical DVD base stack; the companion router config is md5-identical
  across all pods with no elimination clue (EXTRACT §4;
  `docs/spec/DVD_NATIVE_ATTACK_SURFACE.md §"MD/HD parity"`). Attraction is relocated to
  **information-richness** (config/credential/topology signals), not to reduced technical
  difficulty — the waypoint-count value gradient was retired (EXTRACT §9,
  `10_testbed_mods.md`). Default-latency parity is the one open check (`TBD-PARITY-LATENCY`).
- **Q: "Does the survivability/network result depend on OMNeT?"**
  A (Rule 6): OMNeT++ is an **offline env-context** layer; the FANET is not in the causal loop
  and no honeydrone-driven network-survivability claim is made (EXTRACT §5e;
  `docs/spec/FANET_RESEARCH_SCOPE.md`, `docs/spec/DVD_OMNET_FANET_ROLE.md`). Primary
  survivability is env-state MD compromise count, not PDR. Whether OMNeT appears in the paper at
  all is `TBD-OMNET`.
- **Q: "Isn't a telemetry-stop just the attacker reporting its own success?"**
  A (Rule 2): no. Impact is read from the FC backplane (`verify.py:37`); `stop_telemetry` is
  `_effect_unverified` (`episode.py:318-323`) and never counts as compromise; only
  env-verified `real_mission_loss` events count (`episode.py:237`).
- **Q: "Could the defender's slowness be the protection you measure?"**
  A (T1/D6): the defender is off the critical path (`episode.py:132-179` has no defender call);
  two clocks isolate latency as a cost metric. The measured protection is credited to the
  deception asset, not to defender delay.

## 이 문서가 정의하지 않는 것

- The compromise thresholds themselves (owned by EXTRACT §5b (RECORDED, S5-5)).
- The metric formulas (owned by `08_metrics.md`) and the condition set (owned by `07_conditions.md`).
- The resolution values for any `TBD-*` (owned by `11_open_items.md`); this doc only names
  the threats they gate.
- Any numeric validity result — no numbers are asserted here beyond RECORDED/CONFIRMED items
  already in `audit_out/S11/EXTRACT.md`.
