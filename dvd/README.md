# DVD Runtime Overlay (`dvd/`)

Research-specific runtime corrections for **DVD Lite**, layered **on top of** the pinned,
immutable upstream DVD — never replacing or editing it. Design:
[`../docs/DVD_RUNTIME_OVERLAY_DESIGN.md`](../docs/DVD_RUNTIME_OVERLAY_DESIGN.md);
decision: [`../docs/adr/0012-dvd-runtime-overlay.md`](../docs/adr/0012-dvd-runtime-overlay.md).

## Purpose

Make DVD Lite's normal flight-execution path a trustworthy simulation base for the Honeydrone
research (reliable success/failure judgment, no hangs, endpoint isolation, environment-state
verification) — **without** turning DVD into a finished product and **without** touching upstream.

## Upstream immutability

- The upstream DVD **submodule is the source baseline**:
  `upstream/Damn-Vulnerable-Drone` @ **`d757a31aa7da091c1ee1d649efcd0b3d6ba28580`**.
- **Files under `dvd/` do not replace or modify the pinned upstream source.**
- **Research-specific runtime changes are layered explicitly and must declare the upstream file
  and source hash they target** (`PATCH_MANIFEST.yaml` + `UPSTREAM_SHA256SUMS`).

## Overlay mechanism

Primary: overlay files (under `dvd/overlay/`) read-only bind-mounted over the container paths
via a compose override (`dvd/compose/docker-compose.runtime-overlay.yaml`), layered on the
upstream lite compose. Secondary (batch/CI): a derived image. `.patch` files are documentation
only. Each overlay entry pins the upstream file + `sha256` it shadows (drift-detectable).

## Layout

```text
dvd/
├── README.md                 # this file
├── PATCH_MANIFEST.yaml        # target commit + overlay entries (empty in OVL-1)
├── UPSTREAM_SHA256SUMS        # sha256 baseline of target upstream files (drift ref)
├── overlay/                   # corrected files (EMPTY in OVL-1 — see below)
│   ├── simulator/
│   ├── ground-control-station/
│   └── companion-computer/
├── compose/
│   └── docker-compose.runtime-overlay.yaml   # behavior-neutral skeleton in OVL-1
└── patches/
    └── README.md
```

## Drift detection

`dvd/UPSTREAM_SHA256SUMS` records the exact SHA256 of every upstream file the overlay may
target, at the pinned commit. Before any overlay is mounted (OVL-2+), the drift verifier
re-checks these hashes; a mismatch (upstream bumped or edited) **fails** rather than silently
mis-patching:

```bash
bash scripts/verify_dvd_overlay_target.sh     # read-only; exits non-zero on drift
```

## Enable / disable the overlay

- **Enable (OVL-2+ only):** add `-f dvd/compose/docker-compose.runtime-overlay.yaml` after the
  upstream lite compose in the `docker compose` invocation.
- **Disable:** simply omit that `-f` — the pinned upstream behavior returns unchanged. In OVL-1
  the override is empty, so enabling it changes nothing.

## Why upstream files are NOT pre-copied into `dvd/overlay/`

`dvd/overlay/` is intentionally empty in OVL-1. **Overlay files are introduced only when a
behavioral change is implemented in a corresponding OVL phase.** Keeping only genuinely-changed
files here means `dvd/overlay/` always shows exactly *what we changed about DVD* — clearer for
review and for eventual research-code release.

## OVL-1 status

**OVL-1 introduces no behavioral modification.** It establishes the versioned overlay skeleton,
the upstream SHA256 baseline, the manifest, and a behavior-neutral compose override. DVD Stage
1–6 behavior is identical before and after OVL-1.

## Phases

`OVL-1` skeleton (this) → `OVL-2` stage result correctness → `OVL-3` timeout hardening →
`OVL-4` MAVLink endpoint isolation → `OVL-5` environment verification + Stage 5 →
`OVL-6` logging + Stage 6 → `OVL-7` regression validation.
