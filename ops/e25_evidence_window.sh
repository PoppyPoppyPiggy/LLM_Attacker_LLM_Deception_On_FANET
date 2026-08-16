#!/usr/bin/env bash
# A window I control, instead of racing the dry-run's.
#
# The dry-run holds :5760 open only for as long as its 23 gates take, and the first attempt lost
# three of four cards to the teardown. This brings the plane up, starts the SAME interceptor
# d1_live starts (same script, same ports, same condition), gathers card evidence, then puts
# everything back. No attacker episode runs and the target's state is not written to.
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$REPO"
RUN_ID="$1"
OPS="logs/operator/$RUN_ID"; mkdir -p "$OPS"
LOG="$OPS/console.log"
say(){ printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" | tee -a "$LOG"; }
export PYTHONUNBUFFERED=1
source .venv/bin/activate

say "STAGE 1/4  fanet-up (OLSR convergence ~75s)"
make fanet-up RUN_ID="$RUN_ID" 2>&1 | tail -6 | tee -a "$LOG"

HD=$(bash scripts/dockerw.sh ps --format '{{.Names}}' | grep -m1 'uav-01-companion')
MD=$(bash scripts/dockerw.sh ps --format "{{.Names}}" | grep -m1 "uav-04-companion")
say "STAGE 2/4  interceptors: $HD (honeydrone) and $MD (mission, hardened)"
bash scripts/dockerw.sh exec -u 0 "$HD" pkill -f /repo/scripts/run_interceptor.py 2>/dev/null || true
sleep 2
bash scripts/dockerw.sh exec -d -e PYTHONPATH=/repo/src "$HD" python3 /repo/scripts/run_interceptor.py \
  --condition C3 --node hd1 --role honeydrone --listen 5760 --upstream 5761 --episode-seconds 900
bash scripts/dockerw.sh exec -u 0 "$MD" pkill -f /repo/scripts/run_interceptor.py 2>/dev/null || true
bash scripts/dockerw.sh exec -d -e PYTHONPATH=/repo/src "$MD" python3 /repo/scripts/run_interceptor.py \
  --condition C3 --node md1 --role mission --listen 5760 --upstream 5761 --episode-seconds 900
for i in $(seq 1 60); do
  if bash scripts/dockerw.sh exec "$HD" sh -c 'grep -q interceptor_up /tmp/interceptor_events.jsonl' 2>/dev/null; then
    say "  interceptor announced ready after ${i}s"; break; fi
  sleep 1
done

say "STAGE 3/4  card evidence from the attacker ingress"
bash ops/e25_card_probe.sh "$RUN_ID" 10.32.0.23 10.32.0.21 2>&1 | tee -a "$LOG"

say "STAGE 4/4  restoring"
bash scripts/dockerw.sh exec -u 0 "$HD" pkill -f /repo/scripts/run_interceptor.py 2>/dev/null || true
bash scripts/dockerw.sh exec -u 0 "$MD" pkill -f /repo/scripts/run_interceptor.py 2>/dev/null || true
make fanet-down RUN_ID="$RUN_ID" 2>&1 | tail -4 | tee -a "$LOG"
say "DONE"
