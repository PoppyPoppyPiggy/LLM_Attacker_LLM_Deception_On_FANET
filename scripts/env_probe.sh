#!/usr/bin/env bash
# S1 §1 P0 — environment capability probe (Kali). `make env-probe`.
#
# Reports WHAT THIS HOST CAN DO. It never changes the host: modules are probed with
# `modinfo` (file presence) + `lsmod` (loaded), NEVER `modprobe`. Loading a module is an
# environment mutation and needs the operator, so this script prints the exact command
# instead of running it (CLAUDE.md §4: environment operations go through explicit targets).
#
# The hwsim/batman/netem row decides the S3 wireless design branch; the docker row gates
# B1/B2/B3 entirely.
#
# R4-2: probe failures are reported as their real result, never defaulted to a pass.
set -uo pipefail

TS="$(date -Iseconds)"
FAIL=0
EV="logs/env-probe-evidence-$(date +%Y%m%dT%H%M%S).txt"
mkdir -p logs
: > "$EV"

say() { printf '%s\n' "$*"; printf '%s\n' "$*" >> "$EV"; }
hdr() { say ""; say "--- $* ---"; }

# Snapshot lsmod ONCE and query the string.
#
# Do NOT write `lsmod | grep -q ...` here: under `set -o pipefail`, `grep -q` exits at the
# first match, closing the pipe; lsmod then dies of SIGPIPE and pipefail reports the whole
# pipeline as failed even though the match SUCCEEDED. That yields a false "not loaded" whose
# occurrence depends on where the module sits in lsmod's output — i.e. silently wrong,
# per-module, run to run. (Observed 2026-08-07: hwsim+netem false-negative, batman correct.)
LSMOD="$(lsmod)"
is_loaded() { grep -q "^${1//-/_}[[:space:]]" <<<"$LSMOD"; }
# Swallows the probed command's own output so callers never need a redirect (a redirect at
# the call site would also swallow this function's yes/no answer).
yn() { if "$@" >/dev/null 2>&1; then echo yes; else echo no; fi; }

hdr "host"
say "uname=$(uname -r)"
say "os=$(grep -oP '(?<=^PRETTY_NAME=").*(?=")' /etc/os-release 2>/dev/null || echo UNKNOWN)"
say "virt=$(systemd-detect-virt 2>/dev/null || echo UNKNOWN)"
say "cpu=$(nproc)  mem=$(free -g | awk '/^Mem:/{print $2"Gi"}')  disk_avail=$(df -h / | awk 'NR==2{print $4}')"

# Kernel modules that decide the FANET link-dynamics branch (S1 §1, DESIGN §6-1).
hdr "kernel modules (file present / loaded) — NOT loaded by this script"
for m in mac80211_hwsim batman-adv sch_netem mac80211 cfg80211; do
  f="$(modinfo -F filename "$m" 2>/dev/null || true)"
  say "$(printf '%-16s file=%-5s loaded=%s' "$m" \
        "$([ -n "$f" ] && echo yes || echo NO)" "$(yn is_loaded "$m")")"
  [ -n "$f" ] || FAIL=1
done

hdr "hwsim virtual radios (only meaningful once mac80211_hwsim is loaded)"
if is_loaded mac80211_hwsim; then
  say "phy_count=$(iw dev 2>/dev/null | grep -c '^phy#')"
  iw dev 2>/dev/null | grep -E 'phy#|Interface' | sed 's/^/  /' | tee -a "$EV"
else
  say "phy_count=NOT_MEASURED (module not loaded)"
fi

# wmediumd is what turns hwsim radios into a distance-dependent medium. Without it every
# hwsim radio shares one perfect broadcast domain -> no topology, no link breaks.
hdr "userspace tooling"
for b in tc iw batctl olsrd wmediumd tcpdump docker; do
  p="$(command -v "$b" 2>/dev/null || echo MISSING)"
  say "$(printf '%-10s %s' "$b" "$p")"
done
say "wmediumd_apt=$(apt-cache policy wmediumd 2>/dev/null | awk '/Candidate:/{print $2}' || true)"
say "olsrd_apt=$(apt-cache policy olsrd 2>/dev/null | awk '/Candidate:/{print $2}' || true)"

hdr "docker"
if docker info >/dev/null 2>&1; then
  DOCK_OK=direct
elif sg docker -c "docker info" >/dev/null 2>&1; then
  DOCK_OK=via-sg
else
  DOCK_OK=DENIED
fi
say "docker_access=$DOCK_OK"
if [ "$DOCK_OK" = DENIED ]; then
  say "  FIX: sudo usermod -aG docker \$USER   (then start a NEW login session)"
  FAIL=1
else
  # `sg <group> -c` takes ONE command string, so the args cannot be appended as argv.
  dk() { if [ "$DOCK_OK" = via-sg ]; then sg docker -c "docker $*"; else docker "$@"; fi; }
  say "engine=$(dk version --format '{{.Server.Version}}' 2>/dev/null || echo UNKNOWN)"
  say "compose=$(dk compose version --short 2>/dev/null || echo MISSING)"
fi

hdr "operator actions still required (this script does NOT perform them)"
NEED=0
for m in mac80211_hwsim batman-adv sch_netem; do
  is_loaded "$m" || { say "  sudo modprobe $m"; NEED=1; }
done
command -v batctl >/dev/null || { say "  sudo apt-get install -y batctl"; NEED=1; }
[ "$NEED" = 0 ] && say "  (none)"
# Advisory, not a required action: only the S3 wireless branch needs it.
command -v wmediumd >/dev/null || say \
  "NOTE wmediumd is NOT packaged in Kali -> source build (github.com/bcopeland/wmediumd)
     required ONLY if S3 picks the wireless branch. Without it every hwsim radio shares one
     perfect broadcast domain: no distance, no link breaks, no topology."

echo ""
echo "VERIFY target=env-probe ts=$TS"
echo "hwsim_file=$(yn modinfo -F filename mac80211_hwsim)"
echo "hwsim_loaded=$(yn is_loaded mac80211_hwsim)"
echo "batman_loaded=$(yn is_loaded batman-adv)"
echo "netem_loaded=$(yn is_loaded sch_netem)"
echo "hwsim_radios=$(if is_loaded mac80211_hwsim; then iw dev 2>/dev/null | grep -c '^phy#'; else echo NOT_MEASURED; fi)"
echo "wmediumd=$(command -v wmediumd >/dev/null && echo present || echo ABSENT_NOT_PACKAGED)"
echo "docker_access=$DOCK_OK"
echo "EVIDENCE=$EV"
if [ "$FAIL" = 0 ]; then echo "RESULT=PASS"; else echo "RESULT=FAIL"; exit 1; fi
