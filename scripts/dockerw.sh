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
