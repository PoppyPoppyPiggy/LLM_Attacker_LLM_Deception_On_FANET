#!/usr/bin/env bash
# Operator-visible episode wrapper.
#
# WHY THIS IS A FILE AND NOT AN INLINE COMMAND. The session shell is zsh, where
# `${PIPESTATUS[0]}` is empty — zsh spells it `${pipestatus[1]}` — so an inline
# `make ... | tee` wrapper recorded no exit code at all (run d1-C1-20260816T091728).
# The shebang pins bash so the exit code of `make`, not of `tee`, is what is stored.
#
# PYTHONUNBUFFERED is exported because `d1_live.py` writes to a pipe: python block-buffers
# there, so `tee` received the whole episode only at exit and a `tail -F` on the operator log
# showed one line for sixteen minutes.
set -o pipefail
set -u

CONDITION="$1"
RUN_ID="$2"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OPS="$REPO/logs/operator/$RUN_ID"
mkdir -p "$OPS"

STARTED_AT="$(date -Iseconds)"
printf 'make honeydrone-unit CONDITION=%s EPISODE_ID=%s\n' "$CONDITION" "$RUN_ID" > "$OPS/command.txt"
: > "$OPS/console.log"
write_status() {
  { echo "STATE=$1"
    echo "CONDITION=$CONDITION"
    echo "RUN_ID=$RUN_ID"
    echo "STARTED_AT=$STARTED_AT"
    [ -n "${2:-}" ] && echo "FINISHED_AT=$2"
    [ -n "${3:-}" ] && echo "EXIT_CODE=$3"
    true
  } > "$OPS/status.env"
}
write_status RUNNING

cd "$REPO"
export PYTHONUNBUFFERED=1
# shellcheck disable=SC1091
source .venv/bin/activate
make honeydrone-unit CONDITION="$CONDITION" EPISODE_ID="$RUN_ID" 2>&1 | tee -a "$OPS/console.log" &
MAKE_PIPE_PID=$!
# the runner is the make process this shell just started
sleep 1
pgrep -f "make honeydrone-unit CONDITION=$CONDITION EPISODE_ID=$RUN_ID" | head -1 > "$OPS/runner.pid"
# `wait` on a BACKGROUNDED pipeline returns that pipeline's status, and with `pipefail` set
# that is make's status whenever make fails. PIPESTATUS must not be read here: after `wait` it
# describes `wait` itself, which is how the previous wrapper stored an empty exit code.
wait "$MAKE_PIPE_PID"
RC=$?
printf '%s\n' "$RC" > "$OPS/exit_code"
write_status FINISHED "$(date -Iseconds)" "$RC"
exit "$RC"
