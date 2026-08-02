#!/usr/bin/env bash
set -euo pipefail

SESSION="dvd-logs"

if tmux has-session -t "$SESSION" 2>/dev/null; then
    tmux attach-session -t "$SESSION"
    exit 0
fi

create_drone_window() {
    local window="$1"
    local companion="$2"
    local controller="$3"

    tmux new-window -t "$SESSION" -n "$window"
    tmux send-keys -t "$SESSION:$window.0" \
        "printf '\033]0;${companion}\007'; docker logs -f --tail 200 --timestamps ${companion}" C-m

    tmux split-window -h -t "$SESSION:$window"
    tmux send-keys -t "$SESSION:$window.1" \
        "printf '\033]0;${controller}\007'; docker logs -f --tail 200 --timestamps ${controller}" C-m

    tmux select-layout -t "$SESSION:$window" even-horizontal
}

tmux new-session -d -s "$SESSION" -n overview

tmux send-keys -t "$SESSION:overview.0" \
    "watch -n 2 \"docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'\"" C-m

create_drone_window "MD1" "md1-companion" "md1-flight-controller"
create_drone_window "MD2" "md2-companion" "md2-flight-controller"
create_drone_window "MD3" "md3-companion" "md3-flight-controller"
create_drone_window "MD4" "md4-companion" "md4-flight-controller"
create_drone_window "HD1" "hd1-companion" "hd1-flight-controller"

tmux new-window -t "$SESSION" -n "GCS"
tmux send-keys -t "$SESSION:GCS.0" \
    "docker logs -f --tail 200 --timestamps swarm-gcs" C-m

SIMULATORS=$(docker ps --format '{{.Names}}' | grep simulator || true)

for simulator in $SIMULATORS; do
    window_name=$(echo "$simulator" | cut -c1-15)
    tmux new-window -t "$SESSION" -n "$window_name"
    tmux send-keys -t "$SESSION:$window_name.0" \
        "docker logs -f --tail 200 --timestamps '$simulator'" C-m
done

tmux select-window -t "$SESSION:overview"
tmux attach-session -t "$SESSION"
