#!/usr/bin/env bash
# check_prerequisites.sh — read-only host capability check.
# Installs NOTHING and changes NO system state. Reports presence + version only.
# Runs every check to completion and prints a Summary. Only a genuine script
# error (not a missing tool) aborts abnormally.
set -euo pipefail

# ---- status accounting ----------------------------------------------------
# Status vocabulary: PASS | WARN | BLOCKED | NOT_INSTALLED | NOT_APPLICABLE
declare -i N_PASS=0 N_WARN=0 N_BLOCKED=0 N_NOTINST=0 N_NA=0
REQUIRED_MISSING=()

hdr() { printf '\n== %s ==\n' "$*"; }
row() { # row <STATUS> <label> [detail]
  local st="$1" label="$2" detail="${3:-}"
  printf '  [%-13s] %s%s\n' "$st" "$label" "${detail:+ — $detail}"
  case "$st" in
    PASS)          N_PASS+=1 ;;
    WARN)          N_WARN+=1 ;;
    BLOCKED)       N_BLOCKED+=1 ;;
    NOT_INSTALLED) N_NOTINST+=1 ;;
    NOT_APPLICABLE) N_NA+=1 ;;
  esac
}

ver() { "$@" 2>&1 | head -n1 || true; }

# check_req <cmd> <version-args...>  — REQUIRED (missing => non-zero exit)
check_req() {
  local name="$1"; shift
  if command -v "$name" >/dev/null 2>&1; then
    row PASS "$name" "$(ver "$name" "$@")"
  else
    row NOT_INSTALLED "$name" "REQUIRED"
    REQUIRED_MISSING+=("$name")
  fi
}

# check_opt <cmd> <version-args...>  — OPTIONAL (missing => NOT_INSTALLED, non-blocking)
check_opt() {
  local name="$1"; shift
  if command -v "$name" >/dev/null 2>&1; then
    row PASS "$name" "$(ver "$name" "$@")"
  else
    row NOT_INSTALLED "$name" "optional"
  fi
}

# ---- Host classification --------------------------------------------------
hdr "Host classification"
KERNEL="$(uname -r 2>/dev/null || echo '?')"
IS_WSL2=0
if grep -qiE 'microsoft|wsl' /proc/version 2>/dev/null || printf '%s' "$KERNEL" | grep -qiE 'microsoft|wsl'; then
  IS_WSL2=1
  row PASS "WSL2 detected" "$KERNEL"
else
  row NOT_APPLICABLE "WSL2 detected" "native/other: $KERNEL"
fi

# ---- Required: container runtime -----------------------------------------
hdr "Required: container runtime"
check_req docker --version
if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    row PASS "docker compose (v2 plugin)" "$(ver docker compose version)"
  else
    row NOT_INSTALLED "docker compose (v2 plugin)" "REQUIRED"
    REQUIRED_MISSING+=("docker-compose-plugin")
  fi
  if docker info >/dev/null 2>&1; then
    row PASS "docker daemon reachable"
  else
    row WARN "docker daemon" "installed but not reachable (start Docker / check perms)"
  fi
fi

# ---- Required: language & VCS --------------------------------------------
hdr "Required: language & VCS"
check_req python3 --version
check_req pip3 --version
check_req git --version

# ---- Optional: build & network tooling -----------------------------------
hdr "Optional: build & network tooling"
check_opt make --version
check_opt ip -V
check_opt ss --version
check_opt curl --version
check_opt jq --version
check_opt shellcheck --version
# modprobe: presence only — this script NEVER loads modules.
if command -v modprobe >/dev/null 2>&1; then
  row PASS "modprobe" "present (not invoked by this script)"
else
  row NOT_INSTALLED "modprobe" "optional"
fi

# ---- FANET backend prerequisites (Track C; ADR-0001) ---------------------
hdr "FANET backend prerequisites (Track C — see docs/adr/0001-network-backend.md)"
# mac80211_hwsim — Mininet-WiFi/Containernet dependency. Read-only probe only.
if { command -v modinfo >/dev/null 2>&1 && modinfo mac80211_hwsim >/dev/null 2>&1; } \
   || lsmod 2>/dev/null | grep -q '^mac80211_hwsim'; then
  row PASS "mac80211_hwsim" "available"
elif [ "$IS_WSL2" -eq 1 ]; then
  row BLOCKED "mac80211_hwsim" "absent on WSL2 stock kernel — FANET (Track C) BLOCKED; needs custom kernel or native Linux/VM"
else
  row NOT_INSTALLED "mac80211_hwsim" "absent — FANET (Track C) blocked until provided"
fi
if python3 -c "import mn_wifi" >/dev/null 2>&1; then
  row PASS "Mininet-WiFi (mn_wifi)" "importable"
else
  row NOT_INSTALLED "Mininet-WiFi (mn_wifi)" "Track C only"
fi
if command -v containernet >/dev/null 2>&1 || python3 -c "import containernet" >/dev/null 2>&1; then
  row PASS "Containernet" "present"
else
  row NOT_INSTALLED "Containernet" "Track C only"
fi
for t in wmediumd olsrd ovs-vsctl; do
  if command -v "$t" >/dev/null 2>&1; then row PASS "$t"; else row NOT_INSTALLED "$t" "Track C only"; fi
done

# ---- LLM runtime (management net) ----------------------------------------
hdr "LLM runtime (off-board; management net)"
if command -v ollama >/dev/null 2>&1; then
  row PASS "ollama" "$(ver ollama --version)"
else
  row NOT_INSTALLED "ollama" "needed for LLM attacker/honeydrone (Track B); not probed over network"
fi

# ---- Host resources -------------------------------------------------------
hdr "Host resources"
printf '  CPU cores: %s\n' "$(nproc 2>/dev/null || echo '?')"
if command -v free >/dev/null 2>&1; then
  printf '  Memory: %s\n' "$(free -h | awk '/^Mem:/{print $2" total, "$7" available"}')"
fi
printf '  Kernel: %s\n' "$KERNEL"

# ---- Summary --------------------------------------------------------------
hdr "Summary"
printf '  PASS=%d  WARN=%d  BLOCKED=%d  NOT_INSTALLED=%d  NOT_APPLICABLE=%d\n' \
  "$N_PASS" "$N_WARN" "$N_BLOCKED" "$N_NOTINST" "$N_NA"
if [ "$N_BLOCKED" -gt 0 ]; then
  echo "  NOTE: BLOCKED items are expected (e.g. FANET on WSL2) and do not fail this check."
fi
if [ "${#REQUIRED_MISSING[@]}" -eq 0 ]; then
  echo "  All REQUIRED tools present. (Optional/FANET/LLM items may be missing — see above.)"
  exit 0
else
  echo "  Missing REQUIRED items: ${REQUIRED_MISSING[*]}"
  echo "  Install them before proceeding (this script installs nothing)."
  exit 1
fi
