# Project Status

> ⚠️ **STALE — HISTORICAL SNAPSHOT (2026-07-21).** This file predates the OVL / A3 / N0 / N1 / N2
> implementation work and is **not authoritative**. For the current phase, latest committed phase,
> uncommitted work, and blockers, read **[`PROJECT_STATE.md`](PROJECT_STATE.md)** (canonical
> continuity index). The content below is retained only as a Track-A1-era historical record.

## Current phase
Track A1 — Single DVD Lite Reproduction (A1-L0 PASS; A1-L1/L2/L3 BLOCKED)

## Track A1 status (2026-07-21)
- Upstream cloned + pinned at `d757a31…` (submodule, ADR-0002); clean before/after.
- **A1-L0 Static Reproduction: PASS** — `docker compose -f docker-compose-lite.yaml config` exit 0; services/ports/volumes/network(10.13.0.0/24)/fixed-IPs documented; static layout test 6/6. Upstream unmodified.
- **A1-L1 Container Reproduction: BLOCKED** — `-lite` images absent locally; `up` needs heavy build (ArduPilot/ROS from ubuntu base) or multi-GB pull; not triggered. GCS-lite needs X11 (headless WSL2 blocker).
- **A1-L2 / A1-L3: BLOCKED** — depend on L1.
- Added wrappers: `run/stop/reset/inspect_single_drone.sh` (scoped to project `honeydrone-dvd-single`; never call upstream sudo/hwsim scripts) + `tests/integration/test_single_dvd_layout.py` + `docs/SINGLE_DVD_REPRODUCTION.md`.
- Note: `validate_repository.sh` exits 1 on a false positive (upstream `webify_models_v2.py` `_v2` token); needs `upstream/` exclusion (deferred).

## GUI / visualization scope correction (2026-07-21)
- Clarified: **Full DVD/Gazebo 3D/gzweb is excluded**, but the GUI is **not** removed. `ground-control-station-lite` = `OPTIONAL_DEVELOPMENT_UI`; the **primary** research visualization is a planned lightweight **2D swarm dashboard** on the management plane (read-only, attacker-inaccessible). Outcome verification stays headless/UI-independent.
- Source-confirmed: the existing `simulator-lite` `:8000` UI is a **single-UAV Leaflet/OSM 2D map** (Socket.IO from one companion) — not a swarm dashboard; reference only.
- New: `docs/SWARM_2D_VISUALIZATION_PLAN.md`, `docs/adr/0011-2d-swarm-visualization-boundary.md`; added **Track V — Visualization & Replay** (V1–V6) to the DAG. `visualization/` registered as canonical top-level dir. No viz code created.

## Completed
- Phase-0 audit; upstream DVD pinned `d757a31…`; host WSL2 (Docker/Python OK, `mac80211_hwsim` absent).
- ADRs 0001–0010 in place (added 0007 baseline factorization, 0008 attacker objective/budget, 0009 identity blinding, 0010 telemetry/application logging).
- **Baseline refactored to S0–S4 / H0–H4** (5 conditions, one effect per adjacent contrast: presence → honeytoken → context → LLM). Static Token (S2) and Rule-based Context-aware (S3) are mandatory. Old S0–S3/H0–H3 removed across all docs.
- **H3(rule) vs H4(LLM)** separated by In-distribution vs OOD splits (ID/OOD_COMPOSITION/OOD_ORDER/OOD_REQUEST/MISSION_SHIFT); rule/prompt/RAG frozen before test.
- **Topology corrected:** T-A (no MD3–MD4), T-B (keeps MD4, all GCS paths via MD3), T-C (added cross links); all profiles equal node count / survivability denominator N_M=4 / target count.
- **Node identity blinding:** visible IP/SYSID/MAC/hostname/TLS seed-permuted; HD1=10.20.0.99/SYSID99 is internal canonical only (ADR-0009).
- Removed `backup_relay` (contradicted no-forwarding) → routing-free roles; role evidence identical across S1–S4.
- Attack-surface doc: pre-clone Authentication/Vulnerability=NEEDS_VERIFICATION, Attackability=NOT_ASSESSED; credential = "controlled diagnostic support bundle with scoped test credential"; CWE-200/312/522 candidates; sub-classification column.
- `discover_nodes` mechanism defined (OLSR table → 10.20.0.0/24 bounded 8443 probe → MAVLink fingerprint; no ground-truth).
- Credential scope schema shared (real vs honeytoken); utility determinism (code vs LLM V/I/H); ECA validator-based; metric renames PDivR/TokAR/TgtAR/MissionPDR; TtC survival analysis; SITL state-sync; fallback + model pinning; TLS log split; MissionHealthy defined.
- **Phase→Workstream DAG** (Tracks A/B/C/D) replaces the Phase 4/5 conflict.
- References verified (WANG-UAV-HP, HONEYQUEST-RAID, BAI-RESIL, LIU-RESIL DOIs; SWARM-RESIL year→2024); preprints marked valid-ID-but-not-peer-reviewed; Honeyquest-for-LLMs tension added to self-review.
- Seed policy: full_seeds pilot-based (not fixed 32); 5 separated seeds.

## Blocked
- **FANET (Track C):** WSL2 lacks `mac80211_hwsim` → C1 host remediation required before C2/C3.
- **Upstream clone:** not performed (no internet this round); `make bootstrap` next.

## Design Go / No-Go (before Main Experiment implementation)
- **Phase 1 Single DVD reproduction — GO.**
- **Main Experiment (S0–S4) implementation — GO** (design corrections applied: factorized baselines, ID/OOD, corrected topology, identity blinding, objective/budget). Prior NO-GO conditions resolved in docs; remaining precondition is code + Verifier reliability, not design.
- **FANET final experiment — NO-GO until host remediation (C1).**
- Docker cyber-range results must never be reported as final FANET results.

## Next
- `make bootstrap` (network) → clone upstream `@d757a31…`.
- Track A1 (Single DVD) + Track B1 (Rule Attacker) may proceed in parallel on the Docker dev backend; Track C1 (host remediation) in parallel.
- Resolve remaining reference checks; implement Environment Verifier early (it is the reference point for all outcomes).

## Known risks
- FANET infeasible on stock WSL2 (`mac80211_hwsim`).
- Verifier not yet implemented — all outcomes depend on it.
- Preprint identifiers valid but non-peer-reviewed — cite as design motivation only.
- Utility weights / link matrix / seeds are Research-design settings — sensitivity analysis required.
- Single-topology generalization risk mitigated by T-A main + T-B/T-C robustness, but not eliminated.

## Last verified commands
- `find . -name '*:Zone.Identifier'` → 0
- `make check` → exit 0; `bash -n scripts/*.sh` → OK
- `modinfo mac80211_hwsim` → not found (FANET blocker)
