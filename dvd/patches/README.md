# dvd/patches/

Human-reviewable `.patch` representations of overlay differences.

- These `.patch` files are **documentation of the diffs**, not the primary runtime
  application mechanism. The runtime mechanism is overlay files + a compose override
  that read-only bind-mounts them (ADR-0012).
- They are generated/maintained **alongside** an actual overlay implementation in the
  corresponding OVL phase, and are always tied to the pinned upstream SHA/hash recorded in
  [`../PATCH_MANIFEST.yaml`](../PATCH_MANIFEST.yaml) and [`../UPSTREAM_SHA256SUMS`](../UPSTREAM_SHA256SUMS).

**Status:** review diffs are documentation of `dvd/overlay/` vs pinned upstream; the runtime
mechanism remains the compose-mounted overlay files.
- OVL-2: `DVD-P0-001-stage-result-correctness.patch` (simulator `stages.py`),
  `DVD-P0-002-frontend-result-handling.patch` (`flight_controls.html`).
- OVL-3: `DVD-P0-003-arm-takeoff-timeouts.patch`, `DVD-P0-004-mission-timeouts.patch`,
  `DVD-P0-005-rtl-timeouts.patch` (GCS stage scripts).
- OVL-4: `DVD-P0-006-mavlink-endpoint-isolation.patch` (GCS `init` MAVProxy fan-out),
  `DVD-P0-007-router-lifecycle.patch` (companion `telemetry.py` non-blocking router
  launch + duplicate guard). The OVL-3 stage patches (003–005) also carry the OVL-4
  Stage-Control endpoint default (`udpin:127.0.0.1:14551`).
