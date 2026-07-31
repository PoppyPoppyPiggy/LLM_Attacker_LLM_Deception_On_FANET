#!/usr/bin/env bash
# fanet_measure.sh — OMNeT/FANET OBSERVATION-ONLY run for the decoupled experiment.
# Runs the standalone AODV FANET with SYNTHETIC probe traffic (matching the node map /
# packet size / period), then extracts network characteristics. Does NOT carry real DVD
# or MAVLink bytes and makes no such claim.
#
# Output (repo results/):
#   results/fanet_run.sca, results/fanet_run.vec   (raw OMNeT records)
#   results/fanet_metrics.csv                       (one summary row per profile)
#   results/fanet_events.jsonl                      (per-flow observations)
#
# Usage: scripts/fanet_measure.sh <PROFILE> [run_id] [seed]
#   PROFILE: T3-M0-AODV | T3-M0-AODV-NO-HD1 | T3-M1-AODV-DVD  (an OMNeT config name)
#
# N-SERIES RETIRED (docs/audit/N_SERIES_RETIRED.md). This script used to accept N0..N3 and map
# them onto configs, but the mapping was not a profile series: N3 was a literal placeholder
# pointing at the same T3-M0-AODV config as N0, so two "profiles" were the same run. Pass the
# OMNeT config name directly instead; the N aliases are refused.
set -u
PROFILE="${1:-T3-M0-AODV}"; RUN_ID="${2:-R-${PROFILE}-S00}"; SEED="${3:-0}"
REPO=/home/user/honeydrone
FANET="$REPO/simulators/omnetpp/fanet"
OUT="$REPO/results"; mkdir -p "$OUT"

# config name is passed through verbatim — no profile aliasing
case "$PROFILE" in
  T3-M0-AODV|T3-M0-AODV-NO-HD1|T3-M1-AODV-DVD) CFG="$PROFILE" ;;
  N0|N1|N2|N3) echo "REFUSED: profile '$PROFILE' is retired (N3 was an alias of N0)." \
                    "See docs/audit/N_SERIES_RETIRED.md. Pass an OMNeT config name." >&2; exit 2 ;;
  *)  echo "unknown config $PROFILE"; exit 2 ;;
esac

cd "$FANET"
set +u; source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1; source /home/user/inet4.5/setenv >/dev/null 2>&1; set -u
echo "[fanet_measure] profile=$PROFILE cfg=$CFG run_id=$RUN_ID seed=$SEED"
rm -rf "$FANET/results/${CFG}-"*.sca "$FANET/results/${CFG}-"*.vec 2>/dev/null
timeout 300 opp_run -l /home/user/inet4.5/src/libINET.so -n ned:/home/user/inet4.5/src \
  -u Cmdenv -c "$CFG" -r 0 --seed-set="$SEED" omnetpp.ini > "$OUT/fanet_run.log" 2>&1
rc=$?
SCA=$(ls -t "$FANET/results/${CFG}-"*.sca 2>/dev/null | head -1)
VEC=$(ls -t "$FANET/results/${CFG}-"*.vec 2>/dev/null | head -1)
[ -n "$SCA" ] && cp "$SCA" "$OUT/fanet_run.sca"
[ -n "$VEC" ] && cp "$VEC" "$OUT/fanet_run.vec"
echo "[fanet_measure] opp_run rc=$rc  sca=$(basename "${SCA:-none}")"

python3 - "$OUT/fanet_run.sca" "$OUT" "$PROFILE" "$RUN_ID" "$SEED" <<'PY'
import sys, os, json, csv, re
sca, out, profile, run_id, seed = sys.argv[1:6]
sent=recv=0; delays=[]; hops=[]; rreq=rrep=route_err=0
per_mod={}  # module -> {'sent':..,'recv':..}
if os.path.exists(sca):
    for ln in open(sca):
        p=ln.split()
        if len(p)<4 or p[0]!="scalar": continue
        mod,name,val=p[1],p[2]," ".join(p[3:])
        try: v=float(val)
        except: continue
        if name.endswith("packetSent:count") and ".app[" in mod:
            sent+=v; per_mod.setdefault(mod,{})["sent"]=v
        elif name.endswith("packetReceived:count") and ".app[" in mod:
            recv+=v; per_mod.setdefault(mod,{})["recv"]=v
        elif "endToEndDelay:mean" in name:
            delays.append(v)
        elif name.endswith("hopCount:mean") or name=="hopCountMean":
            hops.append(v)
        elif "rreqSent" in name or "RREQ" in name: rreq+=v
        elif "rrepSent" in name or "RREP" in name: rrep+=v
        elif "RERR" in name or "routeError" in name: route_err+=v

pdr = (recv/sent) if sent>0 else None
delay_ms = (sum(delays)/len(delays)*1000.0) if delays else None
hop = (sum(hops)/len(hops)) if hops else None

# summary row -> fanet_metrics.csv
cols=["run_id","profile","seed","packet_delivery_ratio","end_to_end_delay_ms_mean",
      "hop_count_mean","route_discovery_events","route_change_events","packets_sent","packets_received"]
row=[run_id,profile,seed,
     round(pdr,4) if pdr is not None else "",
     round(delay_ms,3) if delay_ms is not None else "",
     round(hop,3) if hop is not None else "",
     int(rreq), int(route_err+rrep), int(sent), int(recv)]
mp=os.path.join(out,"fanet_metrics.csv"); newf=not os.path.exists(mp)
with open(mp,"a",newline="") as f:
    w=csv.writer(f)
    if newf: w.writerow(cols)
    w.writerow(row)

# per-flow observations -> fanet_events.jsonl
ep=os.path.join(out,"fanet_events.jsonl")
with open(ep,"w") as f:
    for mod,d in sorted(per_mod.items()):
        s=d.get("sent",0); r=d.get("recv",0)
        f.write(json.dumps({
            "run_id":run_id,"profile":profile,"seed":int(seed),
            "source_node":mod, "packets_sent":int(s),"packets_received":int(r),
            "delivered": (r>0),
            "delivery_ratio": round(r/s,4) if s>0 else None,
        })+"\n")

print(f"[fanet_measure] PDR={pdr} delay_ms={delay_ms} hop={hop} sent={int(sent)} recv={int(recv)} rreq={int(rreq)}")
print(f"[fanet_measure] wrote {mp}, {ep}")
PY
echo "[fanet_measure] done -> $OUT/{fanet_metrics.csv,fanet_events.jsonl,fanet_run.sca,fanet_run.vec}"
