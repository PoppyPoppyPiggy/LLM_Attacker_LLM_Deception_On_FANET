#!/usr/bin/env bash
# verify_dvd_overlay_target.sh — READ-ONLY drift verifier for the DVD runtime overlay.
#
# Confirms the overlay would apply to the exact upstream baseline it targets:
#   1. upstream submodule commit == manifest commit == expected pin
#   2. upstream working tree clean
#   3. dvd/UPSTREAM_SHA256SUMS still matches the upstream files (sha256sum -c)
#   4. dvd/PATCH_MANIFEST.yaml target commit matches the pin
# Modifies NOTHING and never auto-repairs. Exits non-zero on any mismatch.
set -euo pipefail

EXPECTED_PIN="d757a31aa7da091c1ee1d649efcd0b3d6ba28580"
SUB="upstream/Damn-Vulnerable-Drone"
SUMS="dvd/UPSTREAM_SHA256SUMS"
MANIFEST="dvd/PATCH_MANIFEST.yaml"

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$ROOT" ] || { echo "ERROR: not inside a git repository." >&2; exit 1; }
cd "$ROOT"

fail=0
pass() { printf '[PASS] %s\n' "$*"; }
bad()  { printf '[FAIL] %s\n' "$*"; fail=1; }

# 0. required files exist
[ -e "$SUB/.git" ] || { echo "[FAIL] submodule not initialized: $SUB"; exit 2; }
[ -f "$SUMS" ]     || { echo "[FAIL] missing $SUMS"; exit 2; }
[ -f "$MANIFEST" ] || { echo "[FAIL] missing $MANIFEST"; exit 2; }

# 1. upstream commit == expected pin
HEAD_SHA="$(git -C "$SUB" rev-parse HEAD 2>/dev/null || echo '?')"
if [ "$HEAD_SHA" = "$EXPECTED_PIN" ]; then pass "DVD upstream commit ($HEAD_SHA)"
else bad "DVD upstream commit: expected $EXPECTED_PIN, actual $HEAD_SHA"; fi

# 2. upstream working tree clean
if [ -z "$(git -C "$SUB" status --porcelain 2>/dev/null || true)" ]; then
  pass "DVD upstream working tree clean"
else
  bad "DVD upstream working tree has local changes:"; git -C "$SUB" status --short | sed 's/^/       /'
fi

# 3. SHA256 inventory matches upstream files (read-only check)
if ( cd "$SUB" && sha256sum -c "$ROOT/$SUMS" ) >/tmp/dvd_sha_check.$$ 2>&1; then
  pass "DVD source SHA256 inventory"
else
  bad "upstream source drift detected:"
  grep -vE ': OK$' /tmp/dvd_sha_check.$$ | sed 's/^/       /'
fi
rm -f /tmp/dvd_sha_check.$$

# 4. manifest target commit matches the pin
MAN_COMMIT="$(grep -E '^[[:space:]]*commit:' "$MANIFEST" | head -n1 | awk '{print $2}')"
if [ "$MAN_COMMIT" = "$EXPECTED_PIN" ]; then pass "Overlay manifest target ($MAN_COMMIT)"
else bad "manifest commit: expected $EXPECTED_PIN, actual ${MAN_COMMIT:-<none>}"; fi

echo
if [ "$fail" -eq 0 ]; then echo "OVERLAY TARGET OK — safe to apply overlay against this baseline."; exit 0
else echo "OVERLAY TARGET MISMATCH — do NOT apply overlay until resolved."; exit 1; fi
