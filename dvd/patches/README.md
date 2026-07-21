# dvd/patches/

Human-reviewable `.patch` representations of overlay differences.

- These `.patch` files are **documentation of the diffs**, not the primary runtime
  application mechanism. The runtime mechanism is overlay files + a compose override
  that read-only bind-mounts them (ADR-0012).
- They are generated/maintained **alongside** an actual overlay implementation in the
  corresponding OVL phase, and are always tied to the pinned upstream SHA/hash recorded in
  [`../PATCH_MANIFEST.yaml`](../PATCH_MANIFEST.yaml) and [`../UPSTREAM_SHA256SUMS`](../UPSTREAM_SHA256SUMS).

**Status:** OVL-2 adds two review diffs — `DVD-P0-001-stage-result-correctness.patch`
(simulator `stages.py`) and `DVD-P0-002-frontend-result-handling.patch`
(`flight_controls.html`). They are documentation of `dvd/overlay/` vs pinned upstream; the
runtime mechanism remains the compose-mounted overlay files.
