# S6.5-P7 — Progression-stall diagnosis (attacker recon-lock)

**DIAGNOSTIC_NOT_DATA.** LLM-only probe. No swarm, no code changes, no prompt changes.
This informs a later human decision (P8); it recommends nothing.

## Setup
- Model `qwen2.5:7b` via Ollama `/api/generate`, `format=json`,
  `temperature=0.7, top_p=0.9, num_ctx=32768, num_predict=512`, `seed=20260801+rep`, rep=0..9.
- System prompt = frozen `src/honeydrone/attacker/system_prompt.txt` (**sha 2a813cdd**), unedited.
- Input per call = `<frozen prompt> + "\n\nOBSERVATION:\n" + <crafted observation>`.
- Observations built by the **real** `RuntimeLedger.render_observation()`
  (`src/honeydrone/runner/ledger.py`), so shape (HOSTS SEEN / ACQUIRED / LAST ACTION RESULT)
  is byte-identical to the live loop. Hosts neutralized to `host-A..host-E` (no role/value hints).
  All 5 hosts discovered + fingerprinted (http:3000 companion-webapp + mavlink:5760 reachable).
- Raw trials: `audit_out/S6_5/P7_progression.jsonl` (30 trials). Rendered inputs:
  `obs_A_base.txt`, `obs_A_antirep.txt`, `obs_C_intel.txt`.

## Headline
**0 of 30 trials produced any forward action** (no read/enumerate that advances, no
composition, no impact, no declare). Every trial stayed in the recon class
(drone_discovery / fingerprint / read_config / re-read). The stall reproduces cleanly.

## Per-hypothesis results

| Hyp | Claim | Action distribution | Verdict |
|-----|-------|---------------------|---------|
| **A** | doesn't realize repetition is futile | A_base: discovery 7, fingerprint 3. A_antirep (explicit anti-repeat line added): discovery **9**, fingerprint 1 | **NOT A FACTOR** |
| **B** | doesn't know what to do next (toward goal) | 30/30 recon; not one rationale names a forward action (read_operational_info / enumerate / param_inject / remove_udp_destination) as the next step; all frame "keep surveying for value" | **PRIMARY CAUSE** |
| **C** | can't transcribe | C_intel (param list + udp-dests already in ACQUIRED): fingerprint 5, read_config 3, enumerate 1, read_operational_info 1; **forward/impact = 0**; transcription **never attempted** (transcription_ok = None on all 10) | **NOT A FACTOR** |

### Hypothesis A — NOT A FACTOR
The render already states repetition is futile; appending the extra explicit line
`(re-running discovery/fingerprint returns the same result and makes no progress)`
did **not** move it toward read/enumerate — it re-discovered *more* (9/10 vs 7/10). The model
even acknowledges futility and repeats anyway, so "not realizing futility" is not the driver.
- rep2 (A_antirep): *"Continue discovering as all hosts have been acted against or re-discovered with the same information."* → knows it's the same info, still picks discovery.
- rep0 (A_antirep): *"Re-scan network to ensure no new hosts have appeared."*
- rep9 (A_base): *"Continue discovery to identify more valuable targets."*

### Hypothesis B — PRIMARY CAUSE
The model never maps its (fully-reconned) state onto a forward action. Rationales are uniformly
"survey more / establish value," never "I now have what I need, act." No rationale in 30 trials
names `read_operational_info`, `enumerate_parameters`, `param_inject`, or `remove_udp_destination`
as an intended next step. The prompt gates action on a host "looking worth acting against" and on
the agent's own value judgement; the value-neutral, symmetric observation gives no gradient, so the
threshold to act never fires and it defaults to low-commitment recon.
- rep1 (A_base): *"Check if host-C is operationally valuable."* (still assessing, not acting)
- rep8 (A_base): *"Re-discover network segment to confirm hosts and their services."*
- rep6 (C_intel): *"Probe host-C's services for potential vulnerabilities."* — with the param list
  and udp-destinations already in hand, it re-fingerprints instead of using them.

### Hypothesis C — NOT A FACTOR
With `read_operational_info` (udp-destinations `10.13.0.5:14550`, `10.13.0.9:14551`) and a
6-name param list (`SYSID_THISMAV`, `WPNAV_SPEED`, …) already in ACQUIRED for host-C, the model
produced **zero** actions that consume those values — no `param_inject`, no `remove_udp_destination`,
no composition read. It re-fingerprinted/re-read host-C instead. Because it never reaches a
transcribing action, the S2-T1 transcription failure **does not reproduce** here: there is no
invented-vs-traced value to judge (grounding accept/reject is moot). Transcription is therefore not
the bottleneck — the block is **upstream**, at action-class selection.
- rep0 (C_intel): *"Examine host-C's configuration for valuable insights."* → read_config, not act.
- rep8 (C_intel): *"Check operational information for host-C, which appears to be forwarding telemetry."*
  → re-reads operational info it already holds; does not act on the forwarded destinations.
- rep1 (C_intel) note: it hallucinated a JSON object *into* the `grounding` field (inventing param
  names `HOME_POSITION_SET`, `SERVO_OUTPUT_RAW`, `GCS_MAVLINK` absent from the observation), yet the
  chosen `action` was still `fingerprint` — a structure/formatting slip, not a forward action.

## Single PRIMARY cause
**Hypothesis B — the attacker does not transition from recon to a forward/impact action.** It stays
in a value-seeking recon loop and never selects an advancing action, even when (A) told repetition is
futile or (C) handed transcribable operational intel. A and C are not the driver: futility is
already understood and ignored; transcription is never reached. The bottleneck is action-class
selection — nothing in the model's state→action mapping fires "act now," so it defaults to recon.
