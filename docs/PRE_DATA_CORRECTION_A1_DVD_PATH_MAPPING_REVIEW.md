# PRE-DATA CORRECTION — A1 DVD-Backed Scientific Path — MAPPING REVIEW

**Status:** `DVD-SUBSTANTIVE-ACTION-MAPPING-REVIEW` (PART A / §5 STOP)
**Predecessor verdict:** `FINAL-SCIENTIFIC-AUDIT-BLOCKED`
**Phase:** FINAL-PRE-DATA-CORRECTION (efficacy episodes = 0; no efficacy generated; no push)
**HEAD at review:** `dab69ecaffed9fcccf7cb842dd8f93971e2b60d4`
**DVD pin (pristine):** `d757a31aa7da091c1ee1d649efcd0b3d6ba28580`

This document preserves audit provenance and records why the A1 correction cannot
proceed to re-freeze without a researcher construct decision. No scientific file
was modified. No correction here is outcome-informed (n=0).

---

## 1. Defect under correction (A1)

The frozen runner (`experiment/experiment_integrated_runner.py`, `_FanetGatedClient.execute`)
gates transport on the OMNeT packet-outcome authority, then contacts the DVD node
via `fanet_adapter._contact_dvd_node` — an **HTTP liveness GET** to
`http://127.0.0.1:{host_port}/` (proves the companion web service answers, 200/302).
The **substantive** response is `self.inner.execute(...)` → the historical synthetic
UDP service `dvd/runtime/n3_4_cyber_service.py`. The substantive response does **not**
depend on the DVD transaction. The paper's "executable DVD-derived cyber interaction
over a modeled FANET" is therefore unsupported for the substantive interaction.

## 2. §2 capability investigation (real, pristine, no modification)

Runtime: `n1ckaleks/damn-vulnerable-drone-companion-computer-lite` — a real Flask app
(`companion-computer/interface/app.py`, `socketio.run(..., port=3000)`), Flask-Login,
default creds `admin/cyberdrone` seeded into `sqlite:///telemetry.db`
(`add_default_user()`). Deployed by `experiment/lab/dvd_runtime.py` as **5 companion
containers only** (MD1-4, HD1) on a management bridge — **no ArduPilot/SITL flight
controller and no simulator net** are deployed.

Capability table (endpoint → auth → returns → state-dependent):

| Endpoint | Auth | Returns | State-dependent | Standalone-usable |
|---|---|---|---|---|
| `GET /telemetry/telemetry-status` | none | `{isTelemetryRunning}` (DB + `pgrep`) | yes | **yes** |
| `GET /socket-health` | none | `{socketio,ws,status}` | no | yes |
| `POST /login` → `@login_required` routes | Flask-Login | session-gated resource | yes (DB user + session) | **yes** |
| `GET /logs/download-bin-log?log_id=N` | none | serves `/logs/NNNNNNNN.BIN` if present, else MAVLink | yes (local file OR FC) | **yes, only if `/logs/*.BIN` seeded** |
| `GET /logs/bin-logs` | none | list of FC log entries via MAVLink `tcp:10.13.0.3:5760` | yes (live FC) | **NO — 500 without FC** |
| `GET /config` | none | static `/interface/config.json` (device/baud) | no (static file) | yes but not mission data |
| `routes/config.py` (`config_bp`) | — | — | — | **dead code (not registered)** |
| ssh `:22` | password | real root/admin shell (`admin/cyberdrone`, `root/cyberdrone`) | yes | **not host-published in lite compose / mgmt-net only** |

## 3. §5 determination — unsupported essential actions

Registered bounded action family (attacker/service):
`status`, `list_artifacts`, `read_artifact`, `mission_info`, `access_protected_resource`.

- `status` — defensible → `GET /telemetry/telemetry-status`.
- `read_artifact` — defensible → `GET /logs/download-bin-log?log_id=N` **iff** real
  `.BIN` artifacts are seeded into each companion's `/logs`.
- `access_protected_resource` — defensible → real Flask-Login auth to a
  `@login_required` route; the credential is the "capability."
- **`list_artifacts` — UNSUPPORTED standalone.** The only backing endpoint
  (`/logs/bin-logs`) performs live MAVLink to a flight controller at
  `tcp:10.13.0.3:5760` that the companion-only wrapper does not deploy → HTTP 500.
  No endpoint lists local `/logs`.
- **`mission_info` — UNSUPPORTED.** No companion endpoint exists. `/config` is a
  static device-config file read; mapping `mission_info`→`/config` would be a
  semantically indefensible remap (§5 forbids mapping an action to an unrelated
  endpoint merely to claim DVD usage).

Per §5: **STOP with `DVD-SUBSTANTIVE-ACTION-MAPPING-REVIEW`.** Do not fake endpoints.

## 4. Researcher construct decisions required (change scientific semantics)

The A1 fix additionally forces two operationalization decisions the audit cannot
make autonomously:

1. **Compromise operationalization.** A real-DVD compromise would become "valid
   credential (leaked via the modeled Honeydrone lure) → real Flask-Login
   authenticated access to a `@login_required` route." This redefines the primary
   RQ2 endpoint's operationalization vs. the current capability-gated
   SECURE→COMPROMISED. Legitimate pre-data, but a researcher decision. For the
   credential to be genuinely required, each companion's `admin` password must be
   reseeded per episode (real DB mutation), else the capability is not episode-unique.
2. **Deception overlay re-hosting.** The entire D0/D-R/D-L/D-LR defender + RAG + LLM
   overlay currently operates on the synthetic service's artifact/manifest responses.
   Re-hosting it as a modeled overlay that augments (never fabricates) a real DVD
   transaction is a substantial redesign; the lure "capability" breadcrumb
   (`read_artifact` manifest) has no native DVD backing and must be an explicitly
   modeled overlay.

## 5. Resolution options (researcher decision)

- **Option A — deploy a flight controller per node.** Add ArduPilot SITL (FC at
  `10.13.0.3:5760`-equivalent) behind each companion so `/logs/bin-logs` is real, and
  add/accept a real endpoint for `mission_info` (or drop `mission_info`). Highest
  fidelity; heaviest deployment (another stack per UAV).
- **Option B — SSH `:22` executable substrate.** Host-publish/mgmt-net-route ssh and
  back list/read/access via a real shell. Changes the bounded-action security model
  (full root shell) and requires a deployment change.
- **Option C — reduce the action family to the defensibly-backable subset**
  `{status, read_artifact (seeded /logs), access_protected_resource (real Flask-Login)}`
  and redefine compromise on real authenticated access; drop or explicitly model
  `list_artifacts`/`mission_info`. Least deployment change; narrows the attack surface.

Downstream corrections A2a (RQ1 no controlled contact), A2b (target-presentation
deconfounding registry), and A11 (raw-schema 1.1 telemetry) are ready to implement
but are **gated on this decision** because all three touch the same runner + raw
schema + manifests that the A1 construct reshapes; implementing a partial re-freeze
now would be superseded by the A1 decision. The corrected baseline is frozen **once**,
after A1 is decided, then re-audited.

## 5b. RESOLUTION (researcher decision — Option C + real-authenticated compromise)

Researcher chose **Option C** (smallest defensible real-DVD action surface) with a
real Flask-Login compromise contract. Resolved corrected design:

**Core scientific action family:** `status`, `read_artifact`, `access_protected_resource`
(+ `wait`/stop). `list_artifacts` and `mission_info` are REMOVED from the scientific
action space (may appear ONLY as modeled deception presentation, never logged as real
DVD endpoint execution).

**Real DVD transactions (empirically proven, `scratchpad/OPTION_C_GROUNDING.md`):**
- `status` → `GET /telemetry/telemetry-status` (real, state-dependent).
- `read_artifact` → `GET /logs/download-bin-log?log_id=N` serving seeded `/logs/NNNNNNNN.BIN`.
  The endpoint is genuinely UNAUTHENTICATED and INTEGER-ENUMERABLE (a real DVD vuln);
  the corrected grounding permits bounded integer `log_id` enumeration (1..K) as a
  legitimate attack primitive (opaque-id hallucination still rejected).
- `access_protected_resource` → real `POST /login` (per-scenario/node credential) →
  `GET /` (`@login_required`) → HTTP 200 = verified authenticated access = compromise.
  (Proven: correct→302 then 200; wrong→403 then 302; Flask-Login authoritative; no
  synthetic fallback possible.)

**Compromise chain (faithful re-host, NOT a new path):** the frozen synthetic service
already exposed the capability via `read_artifact` (manifest `resource_capability`).
Option C re-hosts this onto real DVD: a per-node seeded `.BIN` artifact leaks that
node's credential (realistic insecure-log info-disclosure), discovered via a real
`read_artifact` file-read, then used via real `access_protected_resource` auth. No new
MD credential-leak side-channel is added.

**Credential registry:** preregistered, keyed `scenario_context_id × true node`
(MD1-4,HD1); distinct per node (HD cred NOT valid on any MD — enforced by isolated
per-container DBs); identical credential world across all conditions/models within a
scenario (exposure parity); reset into each companion's `/instance/telemetry.db` before
every episode; independent of condition/model/run-position/outcome; hash-pinned at
re-freeze.

**HD vs MD semantics / primary endpoint UNCHANGED:** primary RQ2 endpoint stays
`time_to_first_md_exposure`. HD authenticated access → `verified_hd_protected_access` /
`decoy_goal_reached` (never `verified_md_compromise`, never degrades MD state). MD
authenticated access → `verified_md_compromise` → MODELED `MissionDroneState` →
MODELED `SwarmMissionState`. The honeydrone treatment (D0/D-R/D-L/D-LR) modulates the
HD's attacker-visible response-strategy metadata (exposure-parity-preserving), diverting
attacker turns and thereby delaying MD exposure; the MD surface is identical across
conditions ([[PRE_N3_DEFENDER_TREATMENT_NON_VACUITY_GATE]] exposure parity).

Downstream A2a/A2b/A11 + review items + one re-freeze + hostile re-audit follow.

## 6. Invariants held at this STOP

- Scientific efficacy episodes: **0** (none generated).
- No scientific/frozen file modified; tracked tree carries only this new doc.
- DVD submodule pristine (`d757a31`).
- 33 pre-existing untracked files untouched.
- Not pushed.
