#!/usr/bin/env bash
# fanet_cli_validate.sh — READ-ONLY, CLI+log validation of the DVD runtime and the
# OMNeT/INET FANET. No GUI (Cmdenv only), no NED/INI/C++/Compose edits, no container
# restart. Modes:
#   quick                       env + docker + DVD MAVLink + one OMNeT run (T3-M0-AODV 20s)
#   suite                       + all 3 OMNeT configs
#   run <config> <limit_s>      one OMNeT config
#   capture <seconds>           tcpdump the bootstrap-mgmt bridge (MAVLink UDP)
# Results -> /tmp/fanet_cli_validation_<ts>/ (never added to git).
set -u
OPP=/home/user/omnetpp-6.0.3
INET=/home/user/inet4.5
FANET=/home/user/honeydrone/simulators/omnetpp/fanet
REPO=/home/user/honeydrone
REG="$REPO/docs/audit/runtime/mavlink_vehicle_registry.json"
CONTAINERS="md1-simulator md1-flight-controller md1-companion md2-simulator md2-flight-controller md2-companion md3-simulator md3-flight-controller md3-companion md4-simulator md4-flight-controller md4-companion hd1-simulator hd1-flight-controller hd1-companion swarm-gcs"
MODE="${1:-quick}"
TS="$(date +%Y%m%d_%H%M%S)"
OUT="/tmp/fanet_cli_validation_$TS"
mkdir -p "$OUT/omnet"
log(){ echo "$*" | tee -a "$OUT/summary.txt"; }

# ---------------------------------------------------------------- env
setup_omnet(){ [ -f "$OPP/setenv" ] && { set +u; source "$OPP/setenv" -q 2>/dev/null; set -u; }; }
check_env(){
  log "== ENV =="
  [ -f "$OPP/setenv" ] && log "  setenv: present" || log "  setenv: MISSING"
  setup_omnet
  command -v opp_run >/dev/null && log "  opp_run: $(opp_run -v 2>/dev/null | grep -o 'Version: [0-9.]*' | head -1)" || log "  opp_run: MISSING"
  command -v opp_scavetool >/dev/null && log "  opp_scavetool: present" || log "  opp_scavetool: absent"
  log "  OMNETPP_ROOT=${OMNETPP_ROOT:-<unset>}"
  [ -f "$INET/src/libINET.so" ] && log "  libINET.so: present ($(du -h "$INET/src/libINET.so"|cut -f1))" || log "  libINET.so: MISSING"
  [ -d "$FANET/ned" ] && log "  FANET ned/: present" || log "  FANET ned/: MISSING"
  [ -f "$FANET/omnetpp.ini" ] && log "  omnetpp.ini: present" || log "  omnetpp.ini: MISSING"
  command -v docker >/dev/null && log "  docker: $(docker --version 2>/dev/null | grep -o '[0-9][0-9.]*' | head -1)" || log "  docker: MISSING"
  command -v tcpdump >/dev/null && log "  tcpdump: present" || log "  tcpdump: absent"
}

# ---------------------------------------------------------------- docker
check_docker(){
  log "== DOCKER RUNTIME =="
  { printf "%-28s %-9s %-10s %-45s\n" NAME STATE IP IMAGE
    for c in $CONTAINERS; do
      if docker inspect "$c" >/dev/null 2>&1; then
        st=$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null)
        ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{if .IPAddress}}{{.IPAddress}} {{end}}{{end}}' "$c" 2>/dev/null | awk '{print $1}')
        img=$(docker inspect -f '{{.Config.Image}}' "$c" 2>/dev/null | sed 's#n1ckaleks/damn-vulnerable-drone-##')
        rc=$(docker inspect -f '{{.RestartCount}}' "$c" 2>/dev/null)
        printf "%-28s %-9s %-10s %-45s restart=%s\n" "$c" "$st" "$ip" "$img" "$rc"
      else printf "%-28s %-9s\n" "$c" "MISSING"; fi
    done
  } | tee "$OUT/docker_status.txt"
  docker network ls > "$OUT/docker_networks.txt" 2>&1
  local run; run=$(for c in $CONTAINERS; do docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null; done | grep -c true)
  local sim fc comp gcs
  sim=$(echo "$CONTAINERS"|tr ' ' '\n'|grep -c simulator); fc=$(echo "$CONTAINERS"|tr ' ' '\n'|grep -c flight-controller)
  comp=$(echo "$CONTAINERS"|tr ' ' '\n'|grep -c companion); gcs=$(echo "$CONTAINERS"|tr ' ' '\n'|grep -c swarm-gcs)
  log "  running $run/16 (sim $sim, fc $fc, companion $comp, gcs $gcs)"
  [ "$run" = "16" ] && DVD_CONTAINER_BASELINE=PASS || DVD_CONTAINER_BASELINE=FAIL
}

# ---------------------------------------------------------------- DVD MAVLink
check_dvd(){
  log "== DVD MAVLINK =="
  DVD_MAVLINK_IDENTITY=FAIL; DVD_MAVLINK_TELEMETRY=FAIL
  # fresh check via the existing state-preserving validator (read-only to containers)
  if [ -x "$REPO/scripts/dvd_swarm_telemetry_validate.sh" ]; then
    OBS_SECONDS=15 bash "$REPO/scripts/dvd_swarm_telemetry_validate.sh" > "$OUT/dvd_validate.log" 2>&1 || true
  fi
  [ -f "$REG" ] && cp "$REG" "$OUT/dvd_registry_summary.txt" 2>/dev/null
  if [ -f "$REG" ]; then
    python3 - "$REG" <<'PY' | tee -a "$OUT/dvd_registry_summary.txt"
import json,sys
d=json.load(open(sys.argv[1]))
uav=d.get("uav_sysids",[])
print("  uav_sysids:",uav,"| gcs:",d.get("gcs_control_sysids",[]))
tele_ok=True
for v in d.get("vehicles",[]):
    print(f"    SYSID {v['sysid']}: hb={v['heartbeat']} pos={v['position']} vel={v['velocity']} alt={v['altitude']} last_seen={v['last_seen']}")
    if not(v['heartbeat']>0 and v['position']>0 and v['velocity']>0 and v['altitude']>0): tele_ok=False
ident = set([1,2,3,4,5]).issubset(set(uav))
print("  IDENTITY_OK", ident, "TELEMETRY_OK", tele_ok and len(uav)>=5)
PY
    grep -q "IDENTITY_OK True" "$OUT/dvd_registry_summary.txt" && DVD_MAVLINK_IDENTITY=PASS
    grep -q "TELEMETRY_OK True" "$OUT/dvd_registry_summary.txt" && DVD_MAVLINK_TELEMETRY=PASS
  else log "  registry $REG absent — DVD MAVLink NOT RUN"; fi
}

# ---------------------------------------------------------------- OMNeT run + parse
run_omnet(){
  local cfg="$1" lim="$2" d="$OUT/omnet/$1"; mkdir -p "$d"
  log "== OMNeT $cfg (limit ${lim}s) =="
  setup_omnet
  local t0 rc; t0=$(date +%s)
  ( cd "$FANET" && opp_run -l "$INET/src/libINET.so" -n "ned:$INET/src" -u Cmdenv \
      -c "$cfg" -r 0 --sim-time-limit="${lim}s" --result-dir="$d" ) > "$d/run.log" 2>&1
  rc=$?; local wall=$(( $(date +%s) - t0 ))
  local sca vec rt; sca=$(ls "$d"/*.sca 2>/dev/null|head -1); vec=$(ls "$d"/*.vec 2>/dev/null|head -1); rt=$(ls "$d"/*.rt 2>/dev/null|head -1)
  local errs warns; errs=$(grep -ciE "error|runtime error" "$d/run.log"); warns=$(grep -ciE "warning" "$d/run.log")
  log "  exit=$rc wall=${wall}s sca=$([ -n "$sca" ]&&echo yes||echo NO) vec=$([ -n "$vec" ]&&echo yes||echo NO) rt=$([ -n "$rt" ]&&echo yes||echo NO) errors=$errs warnings=$warns"
  # per-node received (from Cmdenv log) + scalar summary from .sca
  grep -oE "FanetT3Network\.[A-Z0-9]+\.app\[[0-9]+\]: received [0-9]+ packets" "$d/run.log" | sed 's/^/    /' | tee -a "$OUT/summary.txt"
  if [ -n "$sca" ]; then
    grep -E "^scalar .*(packetReceived:count|packetSent:count|rcvdPk:count|sentPk:count|endToEndDelay:mean|dropped)" "$sca" \
      | awk '{printf "    %s %s = %s\n",$2,$3,$4}' | head -30 > "$d/scalars.txt"
    [ -s "$d/scalars.txt" ] && head -12 "$d/scalars.txt" | tee -a "$OUT/summary.txt" || log "    scalars: UNAVAILABLE (no matching names)"
  fi
  # AODV / mobility signals
  log "    AODV/route log lines: $(grep -ciE 'aodv|route' "$d/run.log")"
  log "    mobility/partition log lines: $(grep -ciE 'mobility|BonnMotion|partition|reconnect' "$d/run.log")"
  # verdict for this config
  local recv0=0; grep -qE "received [1-9][0-9]* packets" "$d/run.log" && recv0=1
  if [ "$rc" = "0" ] && [ -n "$sca" ] && [ -n "$vec" ] && [ "$recv0" = "1" ] && [ "$errs" = "0" ]; then
    echo "$cfg=PASS" >> "$OUT/omnet_verdicts.txt"
  else echo "$cfg=FAIL" >> "$OUT/omnet_verdicts.txt"; fi
}

# ---------------------------------------------------------------- integration probe
probe_integration(){
  log "== OMNeT EXTERNAL INTEGRATION PROBE =="
  # look for real INET emulation config in the OMNeT project / DVD overlay (not reserved names)
  local hits; hits=$(grep -rilE "RealTimeScheduler|cSocketRTScheduler|ExtLowerUdp|ExtUpperEthernet|ExtEthernetInterface|scheduler-class *=.*RT|/dev/net/tun" "$FANET" "$REPO/dvd" 2>/dev/null | head)
  if [ -n "$hits" ]; then log "  external-interface config found:"; echo "$hits" | sed 's/^/    /' | tee -a "$OUT/summary.txt"; else log "  no INET emulation / RT-scheduler config in the OMNeT project (expected)"; fi
  log "  host tap/tun interfaces: $(ip -o link show 2>/dev/null | grep -icE ': (tap|tun)')  (veth: $(ip -o link show 2>/dev/null | grep -c veth), Docker-internal)"
  OMNET_DVD_INTEGRATED="NOT IMPLEMENTED"
}

# ---------------------------------------------------------------- capture
do_capture(){
  local secs="${1:-15}"
  log "== LIVE DOCKER CAPTURE (${secs}s, bootstrap-mgmt) =="
  local netid brif
  netid=$(docker network ls --format '{{.Name}} {{.ID}}' 2>/dev/null | grep bootstrap-mgmt | awk '{print $2}' | head -1)
  [ -n "$netid" ] && brif="br-$netid"
  log "  bridge: ${brif:-<not found>}"
  if ! command -v tcpdump >/dev/null; then log "  CAPTURE=NOT RUN"; log "  REASON=tcpdump absent"; return; fi
  if ! tcpdump -D >/dev/null 2>&1; then log "  CAPTURE=NOT RUN"; log "  REASON=permission denied (needs root; no sudo)"; return; fi
  [ -z "$brif" ] && { log "  CAPTURE=NOT RUN"; log "  REASON=bridge not found"; return; }
  timeout "$secs" tcpdump -i "$brif" -nn "udp port 14550 or udp port 14560" -c 200 > "$OUT/capture.txt" 2>&1 || true
  local pkts; pkts=$(grep -c "IP " "$OUT/capture.txt" 2>/dev/null)
  log "  packets: $pkts"
  grep -oE "IP [0-9.]+\.[0-9]+ > [0-9.]+\.[0-9]+" "$OUT/capture.txt" 2>/dev/null | sort | uniq -c | sort -rn | head | sed 's/^/    /' | tee -a "$OUT/summary.txt"
  if [ "${pkts:-0}" = "0" ]; then
    local fw; fw=$(for p in md1 md2 md3 md4 hd1; do docker exec "$p-companion" pgrep -x mavlink-routerd >/dev/null 2>&1 && echo x; done | wc -l)
    log "  host-bridge capture = 0 but $fw/5 forwarders alive: in this WSL2/Docker setup tcpdump on br-* does NOT see intra-bridge container UDP."
    log "  AUTHORITATIVE evidence of the FC->Companion->receiver traffic = the MAVLink registry ($REG) and dvd_swarm_telemetry_validate.sh."
  fi
  log "  NOTE: this traverses Docker bootstrap-mgmt — NOT a FANET path."
}

# ---------------------------------------------------------------- verdicts
final(){
  log ""
  log "FANET CLI VALIDATION COMPLETE"
  local omnet_v="NOT RUN"
  if [ -f "$OUT/omnet_verdicts.txt" ]; then
    grep -q "=FAIL" "$OUT/omnet_verdicts.txt" && omnet_v=FAIL || omnet_v=PASS
  fi
  log "  DVD_CONTAINER_BASELINE=${DVD_CONTAINER_BASELINE:-NOT RUN}"
  log "  DVD_MAVLINK_IDENTITY=${DVD_MAVLINK_IDENTITY:-NOT RUN}"
  log "  DVD_MAVLINK_TELEMETRY=${DVD_MAVLINK_TELEMETRY:-NOT RUN}"
  log "  OMNET_FANET_STANDALONE=$omnet_v"
  local dvd_v=FAIL
  [ "${DVD_CONTAINER_BASELINE:-}" = PASS ] && [ "${DVD_MAVLINK_IDENTITY:-}" = PASS ] && [ "${DVD_MAVLINK_TELEMETRY:-}" = PASS ] && dvd_v=PASS
  log "  DVD_MAVLINK_STANDALONE=$dvd_v"
  log "  OMNET_DVD_INTEGRATED=${OMNET_DVD_INTEGRATED:-NOT IMPLEMENTED}"
  log "  results: $OUT"
  log "  reproduce (long, 3-seed): bash simulators/omnetpp/fanet/scripts/run.sh T3-M0-AODV 250"
}

case "$MODE" in
  quick)  check_env; check_docker; check_dvd; run_omnet T3-M0-AODV 20; probe_integration; final ;;
  suite)  check_env; check_docker; check_dvd
          run_omnet T3-M0-AODV 20; run_omnet T3-M0-AODV-NO-HD1 20; run_omnet T3-M1-AODV-DVD 250
          probe_integration; final ;;
  run)    check_env; run_omnet "${2:?config}" "${3:-20}"; final ;;
  capture) check_env; do_capture "${2:-15}" ;;
  *) echo "usage: $0 {quick|suite|run <config> <limit>|capture <seconds>}"; exit 2 ;;
esac
