# ADR 0012 — DVD Runtime Overlay (research-reliability corrections)

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: Track A1 → runtime-overlay design
- Related: [`0002-upstream-strategy.md`](0002-upstream-strategy.md),
  [`../DVD_RUNTIME_OVERLAY_DESIGN.md`](../DVD_RUNTIME_OVERLAY_DESIGN.md),
  [`../DVD_STAGE_VALIDATION.md`](../DVD_STAGE_VALIDATION.md)

## Context

The all-stage audit ([`DVD_STAGE_VALIDATION.md`](../DVD_STAGE_VALIDATION.md)) verified that DVD
Lite flies (Stage 1–4 PASS by environment state) but that its **stage state machine is not a
trustworthy simulation-execution base**: routes ignore `exit_code`, advance the DB stage before
the script runs, and let HTTP/UI success diverge from real vehicle state; the GCS mavproxy and
stage scripts share `udp:0.0.0.0:14550`; several MAVLink waits have no timeout (hang risk);
Stage 5 is a 0-byte no-op and Stage 6 is an orphan. For the Honeydrone research we need
reliable success/failure judgment, no hangs, endpoint isolation, and environment-state
verification — but **not** a finished DVD product.

Upstream is a pinned git submodule kept pristine (ADR-0002). We must not edit it in place.

## Decision

1. **Pinned DVD upstream stays immutable** at `d757a31aa7da091c1ee1d649efcd0b3d6ba28580`.
   No edits to `upstream/Damn-Vulnerable-Drone/**`, no submodule commits, no image retags.
2. **Research-specific runtime corrections are applied through an explicit, versioned overlay**
   under `dvd/`, targeting a declared upstream SHA. The overlay is authored in *this* repo.
3. **Primary mechanism: overlay files + a compose override that read-only bind-mounts them**
   over the container paths (natural fit — the lite compose already bind-mounts
   `./simulator/mgmt`). A **derived-image** build is the secondary, "frozen" packaging option
   for fully reproducible batch runs. Unified `.patch` files are kept only as human-readable
   diffs in the manifest, not as the apply mechanism.
4. **Every overlay file declares, in `dvd/PATCH_MANIFEST.yaml`, the exact upstream file it
   shadows and that file's `sha256`** so upstream drift is detected, never silent.
5. **Environment state — not HTTP/UI state — determines stage success.** A read-only
   Environment Verifier (evolved from `scripts/probe_dvd_mavlink_state.py`) is the arbiter; it
   never sends commands.
6. **Scope is P0 only** (route correctness, endpoint isolation, timeout/hang prevention,
   environment verification). No Honeydrone/Attacker/LLM/FANET work. Stage 5/6 code is not
   written in P0/OVL-0 (see decision 7 for their role).
7. **The research runtime retains a six-stage episode lifecycle.** Stages 5 and 6 are
   **repurposed as evaluation and recovery infrastructure** — Stage 5 = Post-Flight Environment
   Verification (OVL-5, read-only Verifier), Stage 6 = Episode Finalization / Recovery (OVL-6) —
   **rather than treated as unimplemented upstream features**. They are lifecycle/evaluation
   infrastructure, not standalone research contributions, and they conserve (Stage 6) or
   determine-by-environment-state (Stage 5) the episode outcome; they never let an LLM/Observer
   or HTTP/UI decide success. Overlay behavior stays reproducible and reversible.

## Consequences

- Upstream remains diff-clean and reproducible; overlays are reviewable and resettable
  (unmount → pristine behavior returns).
- Manifest `sha256` pins make an upstream bump a deliberate, detected event (the overlay must
  be re-reviewed against the new source).
- The overlay corrections are additive to the research pipeline: their event log (design in the
  overlay doc) is schema-compatible with the future attacker/honeydrone/verifier logs.
- This ADR governs design only. Actual overlay files, patches, compose activation, and image
  builds are later phases (OVL-1+), each gated by the regression matrix.

## Alternatives considered

- **Edit upstream directly** — rejected (violates ADR-0002; destroys reproducibility/diffability).
- **Fork DVD** — rejected (drift, heavier maintenance, loses the pinned-submodule guarantee).
- **Unified-diff-patch as the apply mechanism** — rejected as primary (patch rot, needs a
  build-time copy to apply, awkward to mount at runtime); retained only as manifest documentation.
