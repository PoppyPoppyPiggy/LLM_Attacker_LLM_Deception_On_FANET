# 11 — Open items (TBD registry)

> 이 문서가 답하는 질문: 아직 미해결인 설계·측정 항목은 무엇이고, 각 항목은 어떤 조건에서 해소되며, 해소되기 전에는 어떤 작업이 금지되는가?

This is the single registry for every open item carried from `audit_out/S11/EXTRACT.md §8`.
Content and resolution conditions are quoted from EXTRACT; the "forbidden-until-resolved"
column states concrete gates so no scored run proceeds on an unresolved assumption. IDs are
canonical — use them verbatim in code, specs, and the paper.

## 1. TBD 목록 (TBD list)

| ID | 내용 (content) | 해소 조건 (resolution condition) | 해소 전 금지 작업 (forbidden until resolved) |
|----|----------------|----------------------------------|-----------------------------------------------|
| **TBD-DEPTH** | Asset-pool spiral depth (how many progressive-disclosure stages the lure pool spans). | Pilot **reached-stage distribution** (how deep the attacker actually gets). | Do **not** freeze the asset-pool depth constant or run the scored B0/B matrix until the pilot reached-stage distribution is measured. |
| **TBD-WINDOW** | Mission-window length (the wall-clock episode duration, D6). | Pilot **first-compromise-time distribution**. | Do **not** freeze the mission-window constant or run the scored matrix until TBD-WINDOW resolves. |
| **TBD-RULEBASE** | Whether to add a rule-based (non-LLM) comparison condition. | **User decision.** | Do **not** add any condition beyond the current B0/B set (`episode.py:50,108`; EXTRACT §2) until the user decides. |
| **TBD-TECHKNOW** | Whether to insert attacker technique knowledge into the system prompt. | **User decision** (entails a prompt sha **re-freeze**). | Do **not** modify `system_prompt.txt` or re-freeze the prompt sha (currently `508fdd…`, `objective.py:25`) until TBD-TECHKNOW is decided; a change here invalidates the frozen-prompt validity claim (`09_validity.md` T6). |
| **TBD-OMNET** | Whether OMNeT++ appears in the paper at all. | **User decision.** | Do **not** write OMNeT/FANET numbers into paper Methods/Results, and never as a honeydrone/network-survivability effect (Rule 6); hold paper inclusion pending the decision. |
| **TBD-ENGAGE-ID** | Official MITRE Engage activity name/ID cross-reference (in-repo Engage terms are name-lists only). | **Check the official Engage matrix.** | Do **not** assert any official Engage activity name/ID mapping in spec or paper until cross-referenced against the official matrix. |
| **TBD-VARIANCE** | D9 trajectory-variance floor — the experiment is void if attacker-path variance ≈ 0. | **Pilot measurement** of trajectory variance. | Do **not** run the B0-vs-B **scored** comparison until TBD-VARIANCE shows trajectory variance **> 0**. |
| **TBD-PARITY-LATENCY** | Companion default HTTP response-latency parity, MD vs HD (config identity is confirmed; latency is not). | **Measurement before any HD overlay ships.** | Do **not** ship the HD overlay or run scored runs until MD vs HD default response latency is measured and shown equal (closes `09_validity.md` T3's residual gap). |
| **TBD-CRED-GATE** | With the HTTP control-token gate discarded (D1), which resource is the credential-gated "deep compromise" endpoint (CLAUDE.md §2)? The only credential gate in the live tree was the token; DVD `@login_required` guards **HTML pages only** (EXTRACT §3). | **User/design decision.** | Do **not** run deep-compromise success scoring, and do **not** revert the token gate blind, until the credential-gated endpoint is defined; the objective's "verified deep compromise" is unscoreable until then. |
| **TBD-SEED-AXIS** | D6 makes mission wall-clock the survivability axis (defender async), while the older framing (`TERMINOLOGY.md §F`, CLAUDE.md Rule 7; and the now-archived `docs/archive/spec/05_conditions_and_metrics.md`) makes decision-index primary; separately, code runs a **single** seed (`seed=20260801`, `config.py:29`) vs D5's seed-varied intent. | **Reconcile in the metrics/attacker design.** | Do **not** finalize the primary comparison axis, and do **not** run the scored matrix on a single seed, until TBD-SEED-AXIS reconciles the axis choice and the seed policy. |

## 2. 각 해소 조건 (Resolution conditions, grouped)

- **Pilot-measured (empirical gate):** TBD-DEPTH, TBD-WINDOW, TBD-VARIANCE,
  TBD-PARITY-LATENCY. Each resolves only from a real pilot run/measurement — not from a
  design choice. No fabricated numbers (Rule 8); mark `NOT RUN` until measured.
- **User/design decision:** TBD-RULEBASE, TBD-TECHKNOW, TBD-OMNET, TBD-CRED-GATE. These are
  owner decisions; the spec records them as open, not as defaults.
- **External cross-reference:** TBD-ENGAGE-ID resolves by checking the official MITRE Engage
  matrix.
- **Cross-doc reconciliation:** TBD-SEED-AXIS resolves inside the metrics/attacker design and
  must be reflected consistently in `08_metrics.md` and the attacker config.

## 3. 해소 전 금지되는 작업 (Work forbidden until resolved) — consolidated gate

The scored B0-vs-B matrix must **not** run until **all** of the following hold
simultaneously:

1. **TBD-VARIANCE** measured with trajectory variance **> 0** (else the experiment is void, D9).
2. **TBD-WINDOW** resolved and the mission-window constant frozen from the pilot
   first-compromise-time distribution.
3. **TBD-DEPTH** resolved and the asset-pool depth frozen from the pilot reached-stage
   distribution.
4. **TBD-PARITY-LATENCY** measured equal (MD vs HD default latency) before the HD overlay ships.
5. **TBD-CRED-GATE** endpoint defined, so "verified deep compromise" is scoreable, **and** the
   discarded-but-implemented token gate + shadow stop are reverted per `10_testbed_mods.md §3a`
   / `09_validity.md` T10.
6. **TBD-SEED-AXIS** reconciled — primary axis fixed and seed policy set (single vs varied).

Standalone gates:

- Do **not** modify `system_prompt.txt` or re-freeze the prompt sha until **TBD-TECHKNOW** is
  decided.
- Do **not** add any comparison condition beyond B0/B until **TBD-RULEBASE** is decided.
- Do **not** place OMNeT numbers in the paper (and never as a honeydrone effect) until
  **TBD-OMNET** is decided.
- Do **not** assert official Engage activity IDs until **TBD-ENGAGE-ID** is cross-referenced.

## 이 문서가 정의하지 않는 것

- The resolved **values** themselves (mission-window length, asset-pool depth, the credential-
  gated endpoint, the primary axis, the seed set) — this registry gates them but does not pick
  them; resolution belongs to the owning doc (`07_conditions.md`,
  `08_metrics.md`, the attacker config) once measured or decided.
- The reversion mechanics for the discarded-but-implemented gate/shadow (owned by
  `10_testbed_mods.md §3a`).
- Any threat-analysis argument (owned by `09_validity.md`); this doc only lists the gates those
  threats depend on.
