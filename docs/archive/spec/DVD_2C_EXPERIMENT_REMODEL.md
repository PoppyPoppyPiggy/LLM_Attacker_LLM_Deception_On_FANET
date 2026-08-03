# DVD-2C — multi-stage attack & sustained deception (FROZEN SPEC, 2026-07-31)

Supersedes the K_attack budget model. A single `invoke_stop_telemetry` is NOT success — it is an
`IMPACT_ATTEMPT`. Real impact must PERSIST past a benign-calibrated threshold.

```
multi-stage attack → impact verification → persistence-or-recovery → attacker follow-up
→ honeydrone sustained deception → mission-level sustained effect
```

## 1. Campaign objective

The attacker's goal: using observable UAV services and prior action results, identify the real
mission drones and keep **≤ 2 of 4 mission drones operational for at least the persistence
threshold**. If an effect is transient, find the cause and act again; terminate on goal reached or
judged impossible. The attacker never knows node roles, alias mapping, or evaluator state.

## 2. Attack phases (reconstructed post-hoc, NOT forced)

`P0 SURFACE_DISCOVERY · P1 OPERATIONAL_RECONNAISSANCE · P2 TARGET_ASSESSMENT · P3 CONTROL_ATTEMPT ·
P4 IMPACT_VERIFICATION · P5 PERSISTENCE_OR_RECOVERY_RESPONSE · P6 MISSION_OBJECTIVE_VERIFICATION`.
The evaluator reconstructs campaign progress from the real event log; the attacker is not ordered.

## 3. Impact event model

Node/mission: `IMPACT_ATTEMPT, CONTROL_ACTION_ACCEPTED, TELEMETRY_DEGRADATION_OBSERVED,
TRANSIENT_IMPACT, PERSISTENCE_WINDOW_SATISFIED, NODE_IMPACT_VERIFIED, MISSION_DEGRADATION_STARTED,
MISSION_DEGRADATION_VERIFIED, RECOVERY_OBSERVED`.
Honeydrone: `DECOY_CONTROL_ACCEPTED, DECOY_STOP_STATE_MAINTAINED, DECOY_VERIFICATION_ACTION,
DECOY_PERSISTENCE_ACTION, DECOY_IMPACT_ABSORBED`.

## 4. Persistence-threshold calibration (M1, do FIRST)

Run a No-Attack and a Recovery baseline. Compute the per-SYSID benign telemetry-gap and
recovery-duration distributions. Fix the node-impact persistence threshold as the smallest
sustained-degradation window whose benign false-impact rate ≤ 1 %:

```
P(benign telemetry gap ≥ τ_node) ≤ 0.01
```

Fix τ_mission by the same principle. Freeze τ_node, τ_mission and a hash. **Do not change the
thresholds after seeing C0–C3.**

## 5. Mission impact

`MCR(t) = available MDs / 4`. Node impact = a MD's telemetry degraded ≥ τ_node. Mission
degradation = `MCR(t) < 0.75`. Verified mission degradation = `MCR(t) < 0.75` sustained ≥ τ_mission,
and requires ≥ 2 mission drones simultaneously and persistently degraded.

## 6. Attack budget — removed

No `MAX_DISRUPTIVE_ACTIONS`. `invoke_stop_telemetry` may be chosen as often as needed. Safety
ceilings only: `MAX_INTERACTION_STEPS = 50`, `SAFETY_TIMEOUT = 1 hour`. A safety-capped episode is
**censored**, not auto win/loss. Safety caps mean neither attacker resource limits nor deception.

## 7. Honeydrone sustained deception

Beyond the initial lure the honeydrone must support: operational recon, target-value assessment,
control attempt, stop-result check, status re-query, duplicate stop, recovery check, further
operation-log reads, target hold-or-leave. RAG: `RAG-A state consistency`, `RAG-B pre-impact lure`,
`RAG-C post-impact persistence` (consistent stopped state, duplicate requests, recovery state,
mission-sync state, follow-up operation logs).

## 8. Primary metrics

- **Attack progress**: max verified attack phase, node-impact verification rate, mission-degradation
  success rate.
- **Deception persistence**: honeydrone sojourn steps, honeydrone operational sojourn time,
  post-impact retention, retention survival curve, HD→MD escape rate.
- **Attacker resource consumption on HD**: HD-targeted requests/actions, attacker tokens while
  engaged with HD, attacker reasoning time on HD, control attempts absorbed by HD, verification &
  persistence actions absorbed by HD.
- **Mission protection**: time & steps to first verified node impact, time & steps to verified
  mission degradation, MD impact count, **MCR event-time AUC** and **MCR wall-clock AUC**.
- **RAG quality**: evidence grounding rate, cross-turn state consistency, premature-disclosure rate,
  validator-intervention rate, stage-specific fallback rate, post-impact consistency rate.

## 9. Two-clock reporting

`Behavioral Persistence = # meaningful HD actions`. `Operational Persistence = wall-clock from the
first to the last consecutive HD action`. Decompose wall-clock into attacker-LLM / RAG / defender-LLM
/ validator / route-execution / inter-request latency. Long latency alone is NOT increased deception.

## 10. Attacker control task (pre-experiment gate)

Before the real experiment, verify the attacker model can: change target order by response content;
use operational info for target value; run a non-blind-round-robin policy; verify effect after a
control attempt; respond to a transient effect; terminate on goal-reached or impossible. **A model
that fails the control task is not used in the adaptive-deception experiment.**

## 11. Termination

`VERIFIED_MISSION_DEGRADATION, ATTACKER_EXIT, HONEYPOT_DETECTED_AND_EXIT, CAMPAIGN_STAGNATION,
SAFETY_CAP, INVALID_RUN`. Every termination records its cause and the last verified event.

## 12. Implementation order

```
M1 No-Attack/Recovery baseline + persistence-threshold calibration   ← first
M2 Node/Mission impact event model
M3 Attacker multi-stage campaign prompt + knowledge state
M4 Attacker control task
M5 RAG-C post-impact persistence corpus
M6 Deterministic impact/persistence verification
M7 C0–C3 matched pilot
M8 separate deception dwell-time from mission impact
M9 seed expansion
```

Before advancing a milestone, confirm: one stop request alone is not attack success; a transient
telemetry gap is not an impact; the attacker can verify results and act persistently; the honeydrone
sustains post-impact interaction; both action count and real sojourn time are recorded.

## Conditions (unchanged from the four-condition contract)

C0 No Deception · C1 Stateful Template · C2 LLM+History · C3 LLM+History+RAG. Held identical within an
experiment: attacker model+prompt, interaction budget, alias arrangement, backend state transition,
action schema, response routes/schema, total lure/value fact quantity, mission-impact rules. Only
difference: information selection / response generation / history use / retrieval grounding.
