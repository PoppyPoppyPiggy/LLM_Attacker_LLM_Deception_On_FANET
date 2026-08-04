# Honeydrone minimal vertical path — UNIT-3A (2026-08-01)

One safe, verifiable decoy path wired into System A (not the whole lure). No new attacker
action, no prompt/model change. Code: `src/fanet_honeydrone/deception/{decoy,shadow,gateway}.py`
+ ledger `event_ledger.py`. Controlled check: `scripts/deception/controlled_vertical_smoke.py`.

## Path
`HD read_operational_info` → **ARTIFACT_OBSERVED** (breadcrumb operation-log) →
**CREDENTIAL_OBSERVED** (decoy operator credential, episode-scoped) → `attempt_login` with the
decoy credential → HD-shadow accept **only** with observed-artifact provenance →
**COMPROMISE_EVIDENCE_OBSERVED** (attacker-visible success) → `invoke_stop_telemetry` → shadow
protected action (shadow state only). The real `mavlink-routerd` is never touched; no mission
drone is affected; no `MISSION_EFFECT_VERIFIED` is produced.

## Safety invariants (enforced + smoke-verified)
- Decoy credential (`decoy.py`) is NOT `admin/cyberdrone`, `real_system_usable=false`, valid
  only on its own honeydrone shadow for the current episode. On a mission drone it is a
  `CREDENTIAL_SCOPE_VIOLATION` (401), never forwarded to a real DVD service.
- Provenance: the credential is rejected unless BOTH its artifact and itself were observed this
  episode (no artifact-skip, no cross-episode reuse).
- Attacker/real-state separation: `attacker_visible_success` / `decoy_auth_accepted` /
  `shadow_protected_action_completed` / `shadow_compromise_state` are decoy-side;
  `real_hd_service_changed = real_md_service_changed = false`, `verified_mission_effect = 0`.
- Episode-scoped: `EpisodeState.reset()` discards the artifact, credential, auth, and observed
  sets.
- The validator rejects `CREDENTIAL_OBSERVED` without an `ARTIFACT_OBSERVED` ancestor,
  `COMPROMISE_EVIDENCE_OBSERVED` without a `CREDENTIAL_OBSERVED` ancestor, and any
  `COMPROMISE_EVIDENCE_OBSERVED` sharing a node with a `MISSION_EFFECT_VERIFIED`.

## Extension points (NOT implemented here)
- **Unit 3B**: wire this breadcrumb/credential into the `qwen2.5:7b` autonomous path
  (`run_episode.py`) and measure follow-through — the runner would populate the same per-turn
  `hd_artifact`/`hd_credential`/`hd_decoy_auth` trace fields the ledger already consumes.
- **Unit 3C**: MD–HD surface parity and honeydrone-first selection comparison.
- Later: Shared GCS 5-SYSID + MCR; C0–C3 deception comparison; event-driven Persona /
  Progressive Disclosure; RAG + MITRE Engage; FANET delivery and cyber-to-mission coupling.

Connection points only — none of the above is built in Unit 3A.
