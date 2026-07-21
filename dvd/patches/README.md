# dvd/patches/

Human-reviewable `.patch` representations of overlay differences.

- These `.patch` files are **documentation of the diffs**, not the primary runtime
  application mechanism. The runtime mechanism is overlay files + a compose override
  that read-only bind-mounts them (ADR-0012).
- They are generated/maintained **alongside** an actual overlay implementation in the
  corresponding OVL phase, and are always tied to the pinned upstream SHA/hash recorded in
  [`../PATCH_MANIFEST.yaml`](../PATCH_MANIFEST.yaml) and [`../UPSTREAM_SHA256SUMS`](../UPSTREAM_SHA256SUMS).

**OVL-1 status:** zero `.patch` files is correct — no behavioral change exists yet.
