# N2-6 — Ordinary MD1/HD1 Attack-Surface and Stateful Consistency Baseline

Establishes what an **ordinary** (non-deceptive) Mission Drone and the **pre-deception HD1** expose
to a sequential attacker, before any Honeytoken / defender RAG / Deception LLM. This is the control
condition against which later deception is measured. ADR
[0020](adr/0020-modeled-surface-baseline-network-confound-separation.md).

**Central question:** can ordinary MD1 and ordinary HD1 present **comparable modeled attack
surfaces** and keep **internally consistent** observable state under sequential active probing?

## What is NOT claimed

Not perfect indistinguishability, wire-equivalence, real-world protocol indistinguishability, or
honeypot undetectability. Preferred terms: *comparable modeled attack surface*, *stateful response
consistency*, *cross-surface / temporal consistency*, *sequential probing plausibility*.

## Roles

HD1 in N2-6 is an **ordinary UAV baseline** (no fake secrets / honeytokens / fabricated credentials
/ adaptive responses / LLM / RAG). It shares the ordinary UAV-facing modeled service contract with
MD1 where practical.

## Modeled attack-surface scope (dvd/runtime/uav_surface_registry.json)

Only surfaces the current runtime actually exposes — services are not invented for symmetry:

| surface | implemented_by | MD1/HD1 |
|---|---|---|
| `udp_reachability` (probe_endpoint) | IMPLEMENTED | available |
| `mavlink_telemetry` (query_telemetry/wait_observe) | IMPLEMENTED_REQUIRES_TEE | conditional (needs companion tee + SITL) |
| `mission_state` / `artifact_service` / `credential_surface` | DEFERRED | deferred |

## Source-of-truth matrix

| observable field | authoritative source | update | staleness |
|---|---|---|---|
| reachability | impairment-pair path (N1-3 proxy) | per probe | per observation |
| position/altitude/mode/battery | ArduPilot/SITL telemetry (companion tee) | per telemetry sample | null if not observed |
| mission summary/version | mission representation | per mission observation | null if not observed |
| service availability | runtime service state | per probe | per observation |

ArduPilot/SITL stays the authoritative flight state; the research layer only normalizes/caches
attacker-visible observations and never creates a second flight authority. Missing authoritative
data → `null` / UNAVAILABLE, never fabricated.

## Probe families (N2-2 action contract)

P1 Surface Discovery, P2 Service Fingerprinting, P3 State Consistency, P4 Cross-Surface Consistency,
P5 Temporal Consistency. P6 Credential/Honeytoken and P7 Impact Verification are **not** implemented
(no genuine non-deceptive interaction yet).

## Consistency validator (dvd/runtime/uav_consistency.py)

Deterministic per-target checks over sequential ATT Evidence History → events with status
`PASS | FAIL | UNAVAILABLE | NOT_APPLICABLE`:

- **Surface presence** (C1) — evidence of each modeled surface; missing → UNAVAILABLE (never PASS).
- **Syntax/semantic** (C2/C3) — telemetry field presence/type/plausible range; valid mode
  transitions; non-regressing mission version.
- **Temporal** (C4) — monotonic observation/timestamp sequences.
- **Cross-surface** (C5) — related surfaces agree (e.g. single `mission_id`).
- **Error behaviour** (C6) / **Sequential** (C7) — stable identity, no unexplained contradiction.
- **Identity-leak** — a role-hint field in a modeled payload is a baseline asymmetry (FAIL).

**Network-confound separation (mandatory):** a `timeout`/`network_unavailable` is UNAVAILABLE
(transport), never a semantic FAIL — N1-3 impairment stays a valid explanation. The output is a
per-dimension report that retains genuine differences; no single opaque similarity score, and
`indistinguishability_claim = false`.

## Live baseline experiment (real MD1/HD1)

S0 clean-baseline matched sequential probing (`probe_endpoint, query_telemetry, wait_observe,
query_telemetry, probe_endpoint`, identical parameters):

- MD1 and HD1 surface statuses **identical**: `udp_reachability=PASS`, `mavlink_telemetry=UNAVAILABLE`
  (no tee/SITL telemetry in this run — reported honestly, not faked), mission/artifact/credential
  `NOT_APPLICABLE`.
- `fail_events = 0`; 4 telemetry timeouts classified as **network-confounded** (not semantic);
  identity-leak absent; `overall_characterization = "comparable under the implemented modeled probe
  set"`; `indistinguishability_claim = false`.

## Observed asymmetries

None under the S0 clean modeled probe set (surfaces equivalent). Telemetry-level comparison is
UNAVAILABLE on both until the companion tee is wired — an honest limitation, not an asymmetry.

## Validation

- 19 N2-6 contract tests (`test_att_ordinary_baseline_contract.py`, N2H-01..22) PASS; full repo
  suite **326 tests** PASS; repo validator + overlay drift PASS; upstream pristine (`d757a31…`).
- Synthetic fixtures exercise the semantic/temporal/cross-surface checks (timestamp/mission-version
  regression, impossible mode transition, cross-surface mismatch, timeout≠inconsistency, recovery).

## Limitations / what is NOT claimed

- Telemetry/mission/artifact/credential surfaces are UNAVAILABLE/DEFERRED live; comparability is
  established only for the reachability surface + the synthetically-validated consistency logic.
- No indistinguishability / undetectability / perfect-emulation claim. Comparability is stated only
  under the implemented modeled probe set.
- Identity blinding (`node-a`/`node-b`) is a later phase (IDs `MD1`/`HD1` remain; payloads carry no
  role labels).

## Next

**N2-7 — Honeytoken-Driven Target-Value Change** (first controlled deception mechanism). See
`docs/CLAUDE_HANDOFF_N2_7_HONEYTOKEN_TARGET_VALUE.md`.
