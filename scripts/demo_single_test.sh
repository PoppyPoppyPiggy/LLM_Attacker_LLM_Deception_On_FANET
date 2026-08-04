#!/usr/bin/env bash
# User-runnable single-test demo: watch the attacker LLM and the honeydrone LLM interact
# in real time, with environment-verified effects. NOT experiment data; everything reverts.
#
#   bash scripts/demo_single_test.sh [CYCLES] [MODEL]   # default: 20  qwen2.5:7b
#   bash scripts/demo_single_test.sh 14 qwen2.5:14b     # the working single test
#
# Safety net if you interrupt it mid-run (restores HD's MAVLink router block):
#   scripts/dvd_swarm_boot.sh hd1
set -u
cd "$(dirname "$0")/.."
exec python3 scripts/demo_single_test.py "${1:-20}" ${2:+"$2"}
