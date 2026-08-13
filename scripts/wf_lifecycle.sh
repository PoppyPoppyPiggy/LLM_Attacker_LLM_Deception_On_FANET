#!/usr/bin/env bash
# H-10 — cold lifecycle reproducibility. `make wf-lifecycle`
#
# A THIN SEQUENCER, DELIBERATELY. It calls the same commands F and G already use, in order,
# and adds no logic of its own: the point of this test is that the EXISTING entrypoints can
# bring the environment up, exercise it, roll it back and tear it down again without hand
# holding. Reimplementing any of that here would test a second copy instead of the real one.
#
# Nothing is injected and nothing flies: no link failure, no arming. Reproducibility is the
# only claim.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PYV="$REPO/.venv/bin/python"
cd "$REPO"

step() { echo; echo "=== [$1] $2 ==="; }
fail=0
run() { "$@"; local rc=$?; [ $rc -eq 0 ] || { echo "STEP_FAILED rc=$rc :: $*"; fail=1; }; return $rc; }

step 1 "wireless plane up"
run "$PYV" scripts/wf_plane.py up || true

step 2 "expected vs observed topology, static routes"
sleep 75            # OLSR convergence; the check below is what decides, not this wait
run "$PYV" scripts/wf_plane.py status || true

# The hub's peer allowlist has to move to the FANET addresses BEFORE the routers do.
# Leaving it on the management addresses is what failed the first cold run: md1 switched, dialled
# in from 10.32.0.21, the hub refused an address it had never been told about, and g1 correctly
# rolled that router back. The bounded procedure did its job; the sequence was missing a step.
step 3a "hub peer allowlist -> FANET addresses"
FANET_IPS="$("$PYV" scripts/wf_plane.py fanet-ips)"
echo "  allowlist: $FANET_IPS"
"$PYV" scripts/gcs_trusted_hub.py stop >/dev/null 2>&1 || true
run "$PYV" scripts/gcs_trusted_hub.py start --vehicle-ips "$FANET_IPS" >/dev/null || true
sleep 12

step 3 "scientific endpoint -> FANET (bounded, md1 first)"
run "$PYV" scripts/wf_scientific.py g1 --pods md1 || true
run "$PYV" scripts/wf_scientific.py g1 --pods md2 md3 md4 hd1 || true

step 4 "GCS read-only MAVLink 5/5 incl. a 2-hop target"
run "$PYV" scripts/wf_scientific.py g2 || true

step 5 "instrumentation separation, attacker ingress, management bypass"
run "$PYV" scripts/wf_scientific.py g456 || true

step 6 "scientific endpoint rollback -> management"
run "$PYV" scripts/wf_scientific.py rollback || true

step 6a "hub peer allowlist -> management addresses"
"$PYV" scripts/gcs_trusted_hub.py stop >/dev/null 2>&1 || true
run "$PYV" scripts/gcs_trusted_hub.py start >/dev/null || true
sleep 15

step 7 "wireless plane down"
run "$PYV" scripts/wf_plane.py down || true

step 8 "final cleanup check"
echo -n "  wf-* containers: "; docker ps -a --format '{{.Names}}' | grep -c '^wf-' || true
echo -n "  wmediumd (exact name): "; pgrep -x wmediumd | wc -l
echo -n "  olsrd (exact name): "; pgrep -x olsrd | wc -l
echo -n "  host phys: "; iw dev 2>/dev/null | grep -c '^phy#'

echo
echo "VERIFY target=wf-lifecycle ts=$(date -Iseconds)"
echo "RESULT=WF-LIFECYCLE:$([ $fail -eq 0 ] && echo PASS || echo FAIL)"
exit $fail
