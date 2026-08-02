#!/usr/bin/env bash
# fanet_profile_guard.sh — single source of truth for retired FANET profile names.
#
# Source this and call `fanet_guard_profile <name>` for every profile/config argument a
# FANET runner accepts. A retired name is REFUSED with a non-zero exit; it is never silently
# substituted with STATIC, because a silent substitution would produce a differently-labelled
# copy of a different experiment.
#
# Evidence for the retirement: docs/audit/N_SERIES_RETIRED.md
# Archived originals:          simulators/omnetpp/fanet/retired_n_series/

FANET_RETIRED_PROFILES=(
  N0 N1 N2 N3
  LAB-N0 LAB-N1 LAB-N2 LAB-N3
  N1-EDGE-INSTABILITY N3-PARTITION-RECOVERY
)

fanet_guard_profile() {
  local want="$1" r
  for r in "${FANET_RETIRED_PROFILES[@]}"; do
    if [ "$want" = "$r" ]; then
      cat >&2 <<EOF
RETIRED_NETWORK_PROFILE:
The requested N-series configuration is retired and cannot be executed.
Use FANET-STATIC-BASELINE or an explicitly validated future condition.
  requested : $want
  evidence  : docs/audit/N_SERIES_RETIRED.md
  archive   : simulators/omnetpp/fanet/retired_n_series/
EOF
      return 2
    fi
  done
  return 0
}
