#!/usr/bin/env bash
# docker wrapper used by the Makefile. `make` targets call this instead of `docker`.
#
# Why this exists: `sudo usermod -aG docker $USER` does not affect an already-running login
# session, so on a freshly-provisioned host the operator's current shell still gets
# "permission denied" on /var/run/docker.sock. Rather than have every target fail with a
# confusing error, we transparently fall back to `sg docker -c`.
#
# This is a convenience shim ONLY. It never elevates privileges and never changes the
# command being run. If neither path works it fails loudly (R4-2: no silent default).
set -euo pipefail

# `dockerw.sh resolve <pod> <component>` prints the Docker container name for an evaluator-side
# pod id. Shell and Makefile callers use this instead of assembling "${pod}-companion": the
# attacker-visible components are named after the public alias now, and a string built in six
# different files is six chances for them to disagree. The mapping itself lives in exactly one
# place (src/honeydrone/aliases.py).
if [ "${1:-}" = "resolve" ]; then
  repo="$(cd "$(dirname "$0")/.." && pwd)"
  exec "$repo/.venv/bin/python" -c \
    'import sys; sys.path.insert(0, sys.argv[1] + "/src"); from honeydrone import aliases; \
print(aliases.resolve_container(sys.argv[2], sys.argv[3]))' "$repo" "$2" "$3"
fi

if docker info >/dev/null 2>&1; then
  exec docker "$@"
fi

if sg docker -c "docker info" >/dev/null 2>&1; then
  # Re-quote argv so it survives the single-string `sg -c`.
  cmd="docker"
  for a in "$@"; do cmd+=" $(printf '%q' "$a")"; done
  exec sg docker -c "$cmd"
fi

echo "FAILED: no docker access (user $(id -un) cannot reach /var/run/docker.sock)." >&2
echo "        Run: sudo usermod -aG docker \$USER   then start a NEW login session." >&2
exit 2
