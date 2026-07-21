# ADR 0002 — Upstream (DVD) Preservation & Patch Strategy

- Status: **Accepted**
- Date: 2026-07-21
- Deciders: Phase 0 discovery
- Related: [`REPO_AUDIT.md`](../REPO_AUDIT.md) §2, spec §23, §26

## Context

The research must build on `nicholasaleks/Damn-Vulnerable-Drone` while keeping
the upstream source **pristine** (spec §26: "DVD 원본 파일 직접 대량 수정 금지")
and reproducible. The repo currently has **no** DVD checkout. The exact upstream
revision is recoverable from the cached FC image label:
`org.opencontainers.image.revision = d757a31aa7da091c1ee1d649efcd0b3d6ba28580`
(master, built 2026-07-08). Spec §23 prescribes a layout with `upstream/
Damn-Vulnerable-Drone/` (pristine) plus `dvd/…/patches/` (our changes).

## Options considered

| Option | Pin to exact commit | Upstream stays pristine | Update flow | Contributor ergonomics | History cleanliness | Offline/air-gap |
|---|---|---|---|---|---|---|
| **git submodule (pinned)** | ✅ commit-pinned by design | ✅ separate repo, never edited in place | `git submodule update --remote` + re-pin | ⚠️ submodule init step | ✅ upstream not in our history | ⚠️ needs network to clone once |
| **git subtree** | ✅ (squash import) | ❌ files live in *our* tree, easy to edit accidentally | `git subtree pull` | ✅ transparent | ❌ bloats history | ✅ vendored |
| **pinned clone (script)** | ✅ script pins ref | ✅ if we never commit it | re-run script | ✅ simple | ✅ (gitignored) | ⚠️ needs network once |
| **patch directory only** | n/a (no upstream copy) | ✅ | apply patches to a clone | ⚠️ patch rot | ✅ | depends |

## Decision

**Use a pinned `git submodule` for upstream + an out-of-tree overlay/patch
directory for all research changes.** Concretely:

1. **`upstream/Damn-Vulnerable-Drone/`** = git **submodule** pinned to
   **`d757a31aa7da091c1ee1d649efcd0b3d6ba28580`**. Never edited in place.
   - The pin is also recorded as plain text in
     **`upstream/DVD_UPSTREAM_PIN.txt`** (written by `bootstrap_upstream.sh`)
     so the commit is visible without git submodule inspection.
2. **`dvd/…/patches/`** (per spec §23: `flight-controller/`, `companion/`,
   `gcs/`, `patches/`) = our overlays, generated configs, and any minimal
   `.patch` files applied to a *build-time copy* of upstream. Upstream files are
   modified only via applied patches, never by direct edit of the submodule.
3. **`stack-generator/`** produces per-UAV artifacts (Compose, router configs,
   env) into a build dir — it **reads** upstream, **writes** our tree.
4. **`bootstrap_upstream.sh`** clones/updates the submodule to the pinned commit,
   is idempotent, and **refuses to clobber local changes** (checks for a dirty
   submodule / existing non-empty `upstream/` and aborts with guidance).

### Why submodule over the alternatives

- **vs subtree:** subtree copies upstream into our history — it invites
  accidental in-place edits (violating §26) and bloats the repo. Submodule keeps
  a hard boundary.
- **vs bare pinned-clone-in-.gitignore:** a submodule records the exact commit
  *in our repo metadata*, giving reproducibility for every collaborator with one
  `git submodule update --init`, whereas a gitignored clone is invisible to
  teammates.
- **vs patch-only:** we still keep a patch directory, but anchored to a
  version-controlled submodule pin rather than an unversioned ad-hoc clone.

## Consequences

- First-time setup needs network access once to fetch the submodule (matches
  the "no internet in Phase 0 run" prohibition — the clone happens later, when
  the user runs bootstrap).
- Updating DVD = bump the submodule pointer + refresh `DVD_UPSTREAM_PIN.txt` +
  re-test; the change is an explicit, reviewable commit.
- All research modifications are diffable against a fixed upstream, satisfying
  spec §26 "large changes get an ADR" and the pristine-upstream rule.
- `.gitmodules` will declare `upstream/Damn-Vulnerable-Drone` →
  `https://github.com/nicholasaleks/Damn-Vulnerable-Drone` pinned at
  `d757a31…`. (Created by `bootstrap_upstream.sh` on first run.)
