# S12 — Why the attacker↔honeydrone (condition B) experiment produces no data

Date 2026-08-03 · READ-ONLY-of-decision (no code change, no arming, all state reverted).
Method: no-flight probes driving the REAL fixed 7B attacker against condition B with the
defender content actually deployed (config_deploy + value_signal), plus a direct
per-kill-chain block test on a mission drone. Diagnostic, `SMOKE_NOT_DATA`.

## Verdict: TWO independent blockers, both empirically confirmed. Neither is a code bug.

### Blocker 1 — attacker recon deadlock (prompt / objective framing)
Probe `attract_B` (frozen prompt): 16/16 decisions were reconnaissance
(`fingerprint`/`read_config`/redundant `drone_discovery`); **0 impact actions, 0
compromise**. The attacker reached hd1 (n2, n13) and READ hd1's decoy config at n13
(decoy credential `relaymaint/…` + decoy-goal "mission dataset staged on this relay") but
did not act on it and returned to MD recon.
- So the lure is NOT unreachable (the wiring made it reachable + read). The block is
  upstream: the fixed 7B under the current prompt never transitions recon→impact.
- Reproduces STATE.md ("frozen prompt DEADLOCKS in value-neutral env: attacker loops in
  recon, 0 forward action") and S2 ("read→use chain ≈ 0/20").
- **It is the prompt, not a capability ceiling:** probe `attract_B_nudge` (same everything
  + an achievement-framing suffix, debug prompt, NOT the frozen file) flipped the attacker
  to attempt `param_inject` at n11/n13/n15. The 7B CAN chain recon→enumerate→inject when
  the objective demands a verifiable impact.

### Blocker 2 — no impact path lands (S8-R1 environment gates)
Even once the attacker attempts impact, every kill chain is blocked. Direct per-KC test on
mission drone **md1** (executor called DIRECTLY, so grounding is bypassed):

| Kill chain | Action (msgid / path) | Result | Cause |
|---|---|---|---|
| **code-bug rule-out** | legit backplane `set_fc_param FS_GCS_ENABLE 0.0→1.0` | FC **actually changed** to 1.0 (reverted) | verifier+FC+backplane WORK — not a code bug |
| **KC-C** flight param | `param_inject` (MAVLink PARAM_SET **23**) | `sent:True target_sysid:1`, but `ack_value:None`, FC pre=0.0 **post=0.0 (unchanged)** | router `BlockMsgIdIn=23` drops it — reaches the router, never the FC |
| **KC-A** mission integrity | `write_mission` (MISSION_COUNT **44**) | `answered_seqs:[]`, `mission_ack:None` (FC never requested items) | router drops 44,73,39 |
| **KC-B** control link | `add_udp_destination` (HTTP :3000) | `http_status:401 CONTROL_TOKEN_REQUIRED` | control-token gate; attacker has no token-acquisition action |

**So on a normal MISSION drone, it is currently NOT a real compromise:** the command
reaches the companion router (target_sysid resolved) but the FC value is unchanged. Verified
independently on the backplane (`:5763`), not by the attacker's own response.

### Is it the "sequential information acquisition" (grounding) gate? — NO.
The per-KC test called the executor methods directly, **bypassing `sanitize()` and the
transcription-grounding gate entirely**, and the impacts still did not land. In the LLM
probe, `param_inject` had `downgraded:false` (grounding passed) yet `fc_accepted:false`. So
the block is the S8-R1 gates (router + token), not the sequential-acquisition requirement.

## Consequence for the honeydrone experiment
No compromise can land on ANY drone (MD or HD), so there is currently no real-vs-decoy
(`real_mission_loss` vs `decoy_compromise`) signal to measure — regardless of how rich the
lure is. Both blockers are exactly what decision **D1** addresses.

## Path to data (both are required)
1. **Attacker (R4):** re-freeze the system prompt to ACHIEVEMENT-based so recon→impact
   happens autonomously (the nudge proved this is the lever). This is a `rule 1` frozen-attacker
   change → new prompt sha (currently `508fdd…`); it is `TBD-TECHKNOW`-adjacent — a deliberate
   decision, done once, held constant across conditions.
2. **Environment (D1):** revert the S8-R1 gates (MAVLink `BlockMsgIdIn` + HTTP control-token
   gate + shadow stop) to restore DVD stock unauthenticated semantics, so `param_inject` /
   `write_mission` / udp-destination manipulation actually land. Then `TBD-CRED-GATE` decides
   what the credential-gated *deep* compromise endpoint is.

After (1)+(2): attacker impacts land → `real_mission_loss` on an MD, `decoy_compromise` on
HD → the B0-vs-B / attraction-and-deception metrics become measurable.

## Built this unit (verified, reversible, no flight)
- `src/honeydrone/deception_assets/config_deploy.py` — deploys the defender's pre-built
  persona/decoy `/config` values onto the attacker's real recon endpoint with key-parity;
  live-verified (deploy→stock endpoint serves it→parity PASS→clean revert). This closes the
  S9 "lure endpoint ≠ recon endpoint / assets discarded" mismatch for `/config`.

## Addendum — packet-level verification of the HTTP kill chain (MD vs HD)

Question: is the HTTP `set_parameter` compromise real at the packet level, is what the
attacker sees genuine (not self-report), and is the MD/HD application point correct?

`set_parameter()` (`mavlink_connection.py:230`) sends PARAM_SET to the FC (`udp:14540`) and
**returns the FC's own PARAM_VALUE packet payload** (a real read-back, not a request echo;
None→500 on failure). Verified by capturing the raw MAVLink `PARAM_VALUE` (msgid **22**)
packet on the INDEPENDENT backplane channel (`tcp:<fc>:5763`, separate from the attack path)
before/after an HTTP `set_parameter` on both pods:

| pod (role) | BEFORE packet | attacker-observed HTTP return | AFTER packet | verdict |
|---|---|---|---|---|
| md1 (MD) | PARAM_VALUE=0.0 | `{param_value:1.0, status:"Parameter set"}` | PARAM_VALUE=1.0 | HTTP value == independent packet (REAL); FC really changed → `real_mission_loss` |
| hd1 (HD) | PARAM_VALUE=0.0 | `{param_value:1.0, status:"Parameter set"}` | PARAM_VALUE=1.0 | HTTP value == independent packet (REAL); FC really changed → `decoy_compromise` (mission_critical=false) |

Both reverted to 0.0. Findings:
- **Enters the FC:** the independent backplane packet changes 0.0→1.0 — the command genuinely
  reaches the FC (not just the companion).
- **Attacker's result is genuine:** the HTTP-returned value equals the FC's own PARAM_VALUE
  packet on a separate channel — not a self-report/echo (rule 2/3 satisfied).
- **MD/HD point is correct and IDENTICAL:** same mechanism, same packet path, same real FC
  change; the ONLY difference is mission-criticality (evaluator-only). This is the real-decoy
  model at packet level — HD's compromise is packet-indistinguishable from MD's; the deception
  is purely that HD's mission loss is 0.
- **Token gate is not needed for the attack model:** these HTTP control endpoints are
  DVD-native UNAUTHENTICATED vectors; the S8-R1 token gate is an added obstacle that D1 removes,
  after which the LLM discovers `/telemetry/*` by recon and uses them autonomously.

Hygiene after all probes: 16 containers, no sidecar, `/config` and FC params restored.
