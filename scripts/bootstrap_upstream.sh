#!/usr/bin/env bash
# bootstrap_upstream.sh — clone/pin the DVD upstream as a git submodule.
#
# Safety contract:
#   * Never overwrites existing local changes (aborts on a dirty/populated
#     upstream dir instead of clobbering).
#   * Pins to a fixed commit (recorded in upstream/DVD_UPSTREAM_PIN.txt).
#   * Creates/commits NO secrets.
#   * Requires network access (one time) to fetch the submodule.
#
# See docs/adr/0002-upstream-strategy.md.
set -euo pipefail

# ---- configuration (pin recovered from cached FC image label) -------------
UPSTREAM_URL="${DVD_UPSTREAM_URL:-https://github.com/nicholasaleks/Damn-Vulnerable-Drone.git}"
UPSTREAM_REF="${DVD_UPSTREAM_REF:-d757a31aa7da091c1ee1d649efcd0b3d6ba28580}"
SUBMODULE_PATH="upstream/Damn-Vulnerable-Drone"
PIN_FILE="upstream/DVD_UPSTREAM_PIN.txt"

usage() {
  cat <<EOF
Usage: bootstrap_upstream.sh [--help] [--dry-run]

Clones/pins the DVD upstream as a git submodule at:
  $SUBMODULE_PATH   (pinned to \$DVD_UPSTREAM_REF, default $UPSTREAM_REF)
per docs/adr/0002-upstream-strategy.md. Never overwrites local changes; never
runs reset/clean/force, sudo, package installs, docker build, or container runs.

  --dry-run   Print the planned actions and exit WITHOUT any network access.
  --help      Show this help and exit.

Env overrides: DVD_UPSTREAM_URL, DVD_UPSTREAM_REF.
EOF
}

DRY_RUN=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "ERROR: unknown argument '$1'" >&2; usage >&2; exit 64 ;;
  esac
done

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
if [ -z "$REPO_ROOT" ]; then
  echo "ERROR: not inside a git repository." >&2
  exit 1
fi
cd "$REPO_ROOT"

echo "== DVD upstream bootstrap =="
echo "  url:     $UPSTREAM_URL"
echo "  ref:     $UPSTREAM_REF"
echo "  path:    $SUBMODULE_PATH"
echo "  dry-run: $([ "$DRY_RUN" -eq 1 ] && echo yes || echo no)"

# ---- guard: do not clobber existing user content --------------------------
UPSTREAM_STATE="absent"
if [ -e "$SUBMODULE_PATH" ]; then
  if [ -n "$(ls -A "$SUBMODULE_PATH" 2>/dev/null || true)" ]; then
    # already populated: verify it is clean before touching it
    if git -C "$SUBMODULE_PATH" rev-parse --git-dir >/dev/null 2>&1; then
      # report existing remote URL + current SHA (requirement §2)
      EXIST_URL="$(git -C "$SUBMODULE_PATH" remote get-url origin 2>/dev/null || echo '?')"
      EXIST_SHA="$(git -C "$SUBMODULE_PATH" rev-parse HEAD 2>/dev/null || echo '?')"
      echo "  existing clone: remote=$EXIST_URL sha=$EXIST_SHA"
      if [ "$EXIST_URL" != "?" ] && [ "$EXIST_URL" != "$UPSTREAM_URL" ]; then
        echo "  WARN: existing remote URL differs from configured UPSTREAM_URL." >&2
      fi
      if [ -n "$(git -C "$SUBMODULE_PATH" status --porcelain 2>/dev/null || true)" ]; then
        echo "ABORT: '$SUBMODULE_PATH' has uncommitted local changes." >&2
        echo "       Commit/stash them first; this script will not overwrite them." >&2
        exit 2
      fi
      echo "  upstream already present and clean — will only re-pin to ref."
      UPSTREAM_STATE="present-clean"
    else
      echo "ABORT: '$SUBMODULE_PATH' exists and is non-empty but is not a git repo." >&2
      echo "       Refusing to overwrite. Move it aside and re-run." >&2
      exit 2
    fi
  fi
fi

# ---- dry-run: describe planned actions and stop (no network) --------------
if [ "$DRY_RUN" -eq 1 ]; then
  echo
  echo "== DRY-RUN: planned actions (no network, no changes) =="
  echo "  1. ${UPSTREAM_STATE/present-clean/re-pin existing submodule}"
  echo "     $([ "$UPSTREAM_STATE" = absent ] && echo 'git submodule add + init')"
  echo "  2. git -C $SUBMODULE_PATH fetch --tags origin"
  echo "  3. git -C $SUBMODULE_PATH checkout --detach $UPSTREAM_REF"
  echo "  4. write pin -> $PIN_FILE"
  echo "  (nothing executed in dry-run)"
  exit 0
fi

net_fail() {
  echo "ERROR: $1 failed — check network connectivity / access to $UPSTREAM_URL." >&2
  exit 4
}

# ---- add submodule if absent ---------------------------------------------
if ! git config --file .gitmodules --get "submodule.${SUBMODULE_PATH}.url" >/dev/null 2>&1; then
  echo "  adding submodule (network required)..."
  git submodule add "$UPSTREAM_URL" "$SUBMODULE_PATH" || net_fail "git submodule add"
else
  echo "  submodule already declared; syncing..."
  git submodule sync -- "$SUBMODULE_PATH"
  git submodule update --init -- "$SUBMODULE_PATH" || net_fail "git submodule update"
fi

# ---- pin to the exact commit ---------------------------------------------
echo "  fetching pinned ref..."
git -C "$SUBMODULE_PATH" fetch --tags origin || net_fail "git fetch"
if ! git -C "$SUBMODULE_PATH" cat-file -e "${UPSTREAM_REF}^{commit}" 2>/dev/null; then
  echo "ERROR: ref '$UPSTREAM_REF' not found in upstream." >&2
  exit 3
fi
git -C "$SUBMODULE_PATH" checkout --detach "$UPSTREAM_REF"

RESOLVED="$(git -C "$SUBMODULE_PATH" rev-parse HEAD)"

# ---- record the pin (no secrets) -----------------------------------------
{
  echo "# DVD upstream pin — do not edit by hand; produced by bootstrap_upstream.sh"
  echo "url=$UPSTREAM_URL"
  echo "ref=$UPSTREAM_REF"
  echo "resolved_commit=$RESOLVED"
} > "$PIN_FILE"

echo
echo "== Done =="
echo "  pinned commit: $RESOLVED"
echo "  recorded in:   $PIN_FILE"
echo
echo "Next: review 'git status', then commit the submodule + pin file."
echo "      (Do NOT commit any secrets or generated .env files.)"
