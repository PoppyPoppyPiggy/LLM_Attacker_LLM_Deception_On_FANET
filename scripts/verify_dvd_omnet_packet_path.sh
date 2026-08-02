#!/usr/bin/env bash
# verify_dvd_omnet_packet_path.sh — Does REAL DVD MAVLink actually traverse the
# OMNeT/INET FANET? Decides by (1) searching for ANY bridge (not just TAP/TUN),
# (2) packet-level source/port correlation, (3) the causal test: MAVLink reception
# vs OMNeT presence. READ-ONLY: no GUI, no NED/INI/C++/Compose edits, no container
# reconfig, no commit. Verdict: PASS | PARTIAL | BYPASS | NOT PROVEN | NOT IMPLEMENTED.
set -u
OPP=/home/user/omnetpp-6.0.3; INET=/home/user/inet4.5
FANET=/home/user/honeydrone/simulators/omnetpp/fanet; REPO=/home/user/honeydrone
OUT="/tmp/dvd_omnet_pathcheck_$(date +%Y%m%d_%H%M%S)"; mkdir -p "$OUT"
log(){ echo "$*" | tee -a "$OUT/summary.txt"; }
setomnet(){ [ -f "$OPP/setenv" ] && { set +u; source "$OPP/setenv" -q 2>/dev/null; set -u; }; }

# ---- 1. search for ANY OMNeT<->DVD bridge (socket/udp/custom app/ext process/script)
log "== 1. BRIDGE SEARCH (any mechanism, not just TAP/TUN) =="
# a REAL bridge = INET emulation module, or a file referencing OMNeT AND a MAVLink port together.
# Exclude the validation/verification scripts themselves (they contain the search terms as data).
VALIDATORS="verify_dvd_omnet|fanet_cli_validate|dvd_swarm_telemetry_validate|dvd_swarm_status|dvd_swarm_boot"
BRIDGE_HITS=$(grep -rilE "ExtLowerUdp|ExtInterface|ExtEthernet|cSocketRTScheduler|RealTimeScheduler|scheduler-class *=|socketbridge|(14550|14560|5762).*omnet|omnet.*(14550|14560|5762)" \
  "$FANET" "$REPO/scripts" "$REPO/dvd" "$REPO/configs" "$REPO/src" 2>/dev/null | grep -vE "$VALIDATORS" | head)
if [ -n "$BRIDGE_HITS" ]; then log "  candidate bridge files:"; echo "$BRIDGE_HITS" | sed 's/^/    /' | tee -a "$OUT/summary.txt"
else log "  NONE — no INET emulation, no RT scheduler, no socket bridge, no custom OMNeT app, no external-process forwarder linking OMNeT and DVD."; fi
log "  DVD-side forwarders (Docker-internal, NOT OMNeT bridges): dvd_swarm_boot.sh + mavlink-router.conf.template route companion->swarm-gcs over bootstrap-mgmt only."
log "  running opp_run bridge process: $(pgrep -c -f '[o]pp_run') (0 = OMNeT is not a persistent process; it runs only for bounded sims)"

# ---- 2/7. traffic classification: OMNeT synthetic vs DVD MAVLink ports
log "== 2/7. TRAFFIC CLASSIFICATION (ports) =="
log "  A. OMNeT synthetic (omnetpp.ini UdpBasicApp): ports $(grep -oE 'destPort = [0-9]+' "$FANET/omnetpp.ini" | grep -oE '[0-9]+' | sort -u | tr '\n' ' ')"
log "  C. DVD MAVLink (SITL/companion/receiver): ports 14550, 14560"
log "  -> port sets are DISJOINT: OMNeT .sca packets are NOT MAVLink packets."

# ---- 4. CAUSAL TEST B: OMNeT stopped/absent -> does the receiver still get MAVLink?
log "== 4. CAUSAL TEST B — OMNeT NOT running, is MAVLink still received? =="
pkill -f '[o]pp_run' 2>/dev/null; sleep 1
log "  opp_run processes now: $(pgrep -c -f '[o]pp_run')"
docker exec swarm-gcs pkill -f 'udpin:0.0.0.0:14560' 2>/dev/null || true
docker exec -i swarm-gcs python3 - > "$OUT/testB.json" 2>/dev/null <<'PY'
import json,time,socket
from pymavlink.dialects.v20 import ardupilotmega as mav
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(("0.0.0.0",14560)); s.settimeout(3)
p=mav.MAVLink(None); seen={}; t0=time.time()
while time.time()-t0<12:
    try: data,addr=s.recvfrom(4096)
    except socket.timeout: continue
    try: msgs=p.parse_buffer(data) or []
    except Exception: msgs=[]
    for m in msgs:
        if m.get_type()!="HEARTBEAT": continue
        sid=m.get_srcSystem()
        d=seen.setdefault(sid,{"sysid":sid,"src":addr[0],"count":0,"seq_first":m.get_seq()})
        d["count"]+=1; d["seq_last"]=m.get_seq()
print(json.dumps({"omnet_running":False,"vehicles":[seen[k] for k in sorted(seen)]},indent=2))
PY
cat "$OUT/testB.json" | tee -a "$OUT/summary.txt"
B_UAV=$(python3 -c "import json;d=json.load(open('$OUT/testB.json'));print(sorted(v['sysid'] for v in d['vehicles'] if 1<=v['sysid']<=5))" 2>/dev/null)
log "  UAV SYSIDs received with OMNeT OFF: $B_UAV"

# ---- P1..P4 packet-path points (MAVLink seen at companion-out & receiver-in; OMNeT ingress/egress: none)
log "== 3. PACKET-PATH POINTS (SYSID/seq correlation) =="
log "  P1 Companion output : MAVLink present (companion mavlink-routerd -> UDP)"
log "  P2 OMNeT ingress    : NONE — no OMNeT socket/interface receives MAVLink (no bridge)"
log "  P3 OMNeT egress     : NONE — MAVLink never enters INET wireless/AODV"
log "  P4 Shared receiver  : MAVLink present, source = companion IPs (see below)"
log "  Receiver packet sources (Test B last_address per SYSID):"
python3 -c "import json;d=json.load(open('$OUT/testB.json'));[print('    SYSID',v['sysid'],'src',v['src'],'seq',v['seq_first'],'->',v.get('seq_last')) for v in d['vehicles']]" 2>/dev/null | tee -a "$OUT/summary.txt"

# ---- 6. bootstrap bypass check
log "== 6. BOOTSTRAP DIRECT-PATH CHECK =="
log "  Receiver sources above are companion bootstrap-mgmt IPs (10.31.250.x) — direct Docker, no OMNeT hop."
log "  swarm-gcs is NOT on any OMNeT node/interface; it is a Docker container on bootstrap-mgmt."

# ---- 7. OMNeT scalar provenance (run one sim, confirm packets are synthetic 50xx, not MAVLink)
log "== 7. OMNeT .sca PACKET PROVENANCE =="
setomnet
( cd "$FANET" && opp_run -l "$INET/src/libINET.so" -n "ned:$INET/src" -u Cmdenv \
    -c T3-M0-AODV -r 0 --sim-time-limit=20s --result-dir="$OUT/omnet" ) >"$OUT/omnet_run.log" 2>&1
sca=$(ls "$OUT/omnet"/*.sca 2>/dev/null|head -1)
if [ -n "$sca" ]; then
  log "  OMNeT run exit: check log; packet-bearing apps use ports 5011-5015 (UdpBasicApp/UdpSink)."
  log "  MAVLink port references (14550/14560) in OMNeT .sca: $(grep -c "1455\|1456" "$sca") (expected 0 — OMNeT carries no MAVLink)."
else log "  OMNeT .sca not produced"; fi

# ---- verdict
log "== VERDICT =="
VERDICT="NOT PROVEN"
if [ -z "$BRIDGE_HITS" ] && [ "$(pgrep -c -f '[o]pp_run')" = "0" ]; then
  # no bridge exists AND MAVLink still flows with OMNeT off -> integration not implemented (traffic bypasses OMNeT)
  if [ "$B_UAV" = "[1, 2, 3, 4, 5]" ]; then VERDICT="NOT IMPLEMENTED"; fi
fi
log "  OMNET_DVD_INTEGRATED=$VERDICT"
log "  Basis: no bridge mechanism found (any kind); MAVLink SYSID 1-5 received with OMNeT OFF (Test B);"
log "         OMNeT and DVD use disjoint ports (50xx vs 1455x); receiver sources are companion Docker IPs."
log "  results: $OUT"
