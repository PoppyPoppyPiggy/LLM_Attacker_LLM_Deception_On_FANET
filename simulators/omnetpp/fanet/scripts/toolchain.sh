#!/usr/bin/env bash
# A-22 (T) — locate the OMNeT++/INET toolchain, or fail saying so. Sourced, not executed.
#
# WHAT THIS REPLACES
# build.sh, run.sh and run_m1.sh each carried `OMNETPP_DIR="${OMNETPP_DIR:-/home/user/omnetpp-6.0.3}"`.
# That path belonged to a WSL2 host that no longer exists, so on this machine every one of them
# died with `No such file or directory` on line 10 — a message about a missing file, for what is
# really "the toolchain is not installed here". Three copies of the same wrong default.
#
# There is no default now. Discovery is OMNETPP_ROOT, then PATH, then config/toolchain.yaml,
# and the decision lives in ONE place — src/honeydrone/environment.py — which this script asks
# rather than reimplements. When nothing answers, the answer is TOOLCHAIN_MISSING and the
# caller stops; it does not guess a directory and it does not pick a different version.
#
# Usage:
#   . "$(dirname "$0")/toolchain.sh"    # sets OMNETPP_ROOT / INET_ROOT / OMNETPP_STATE
#   [ "$OMNETPP_STATE" = FOUND ] || { echo "TOOLCHAIN_MISSING"; exit 1; }

_tc_repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
_tc_py="$_tc_repo/.venv/bin/python"
[ -x "$_tc_py" ] || _tc_py="$(command -v python3)"

_tc_json="$("$_tc_py" -c '
import json, sys
sys.path.insert(0, sys.argv[1] + "/src")
from honeydrone import environment
r = environment.find_omnetpp()
print(json.dumps({"state": r["state"], "root": r.get("root") or "",
                  "version": r.get("version") or "",
                  "inet": (r.get("inet") or {}).get("root") or "",
                  "inet_version": (r.get("inet") or {}).get("version") or "",
                  "tried": r.get("tried", []), "remedy": r.get("remedy", "")}))
' "$_tc_repo" 2>/dev/null)"

if [ -z "$_tc_json" ]; then
  OMNETPP_STATE="TOOLCHAIN_MISSING"
  OMNETPP_DETAIL="resolver could not run (is .venv present? run \`make venv\`)"
else
  OMNETPP_STATE="$(printf '%s' "$_tc_json" | "$_tc_py" -c 'import json,sys; print(json.load(sys.stdin)["state"])')"
  OMNETPP_ROOT="$(printf '%s' "$_tc_json" | "$_tc_py" -c 'import json,sys; print(json.load(sys.stdin)["root"])')"
  OMNETPP_VERSION="$(printf '%s' "$_tc_json" | "$_tc_py" -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
  INET_ROOT="$(printf '%s' "$_tc_json" | "$_tc_py" -c 'import json,sys; print(json.load(sys.stdin)["inet"])')"
  INET_VERSION="$(printf '%s' "$_tc_json" | "$_tc_py" -c 'import json,sys; print(json.load(sys.stdin)["inet_version"])')"
  OMNETPP_DETAIL="$_tc_json"
fi
export OMNETPP_ROOT INET_ROOT OMNETPP_STATE OMNETPP_VERSION INET_VERSION OMNETPP_DETAIL
