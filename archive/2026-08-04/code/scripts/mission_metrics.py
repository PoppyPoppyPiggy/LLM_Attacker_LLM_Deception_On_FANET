#!/usr/bin/env python3
"""Mission coordination metrics from a mission_fanet_trace.csv (per run).

Computes (from the OMNeT delivery trace of the drone<->drone mission plane):
  1 PDR                    delivered / total  (overall + per message_type)
  2 End-to-End Delay       mean + P95 of delay_ms over delivered
  3 Age of Information     mean age of latest state per (dst,src,type), by type
  4 Mission State Consist. fraction of (src->dst) mission_phase links fresh, time-sampled
  5 Recovery Time          longest consecutive-drop gap that then recovers (per flow), max
  6 Route Change Count     passed through from the run (AODV), stored in the trace

Appends one row per run to results/mission_metrics_summary.csv.
Usage: mission_metrics.py <trace_csv> [out_csv]
"""
import sys, csv, os, statistics as st
from collections import defaultdict

def p95(xs):
    if not xs: return ""
    xs=sorted(xs); k=int(round(0.95*(len(xs)-1)))
    return round(xs[k],3)

def main():
    trace=sys.argv[1]
    out=sys.argv[2] if len(sys.argv)>2 else "/home/user/honeydrone/results/mission_metrics_summary.csv"
    rows=list(csv.DictReader(open(trace)))
    if not rows:
        print("empty trace"); return
    run_id=rows[0]["run_id"]; profile=rows[0]["network_profile"]; seed=rows[0]["seed"]
    rc=rows[0].get("route_change_count","")
    for r in rows:
        r["send"]=float(r["send_time_ms"]); r["deliv"]=int(r["delivered"])
        r["delay"]=float(r["delay_ms"]) if r["delay_ms"] else None

    # 1 PDR
    tot=len(rows); dv=sum(r["deliv"] for r in rows)
    pdr=dv/tot
    pdr_type={}
    for t in set(r["message_type"] for r in rows):
        sub=[r for r in rows if r["message_type"]==t]
        pdr_type[t]=sum(x["deliv"] for x in sub)/max(1,len(sub))

    # 2 delay
    delays=[r["delay"] for r in rows if r["deliv"] and r["delay"] is not None]
    d_mean=round(st.mean(delays),3) if delays else ""
    d_p95=p95(delays)

    # 3 AoI: per (dst,src,type) stream, integrate age over [send0, last_send]; age resets on delivery.
    streams=defaultdict(list)
    for r in rows:
        streams[(r["destination_node"],r["source_node"],r["message_type"])].append(r)
    aoi_by_type=defaultdict(list)
    for key,msgs in streams.items():
        msgs.sort(key=lambda r:r["send"])
        if len(msgs)<2: continue
        t0=msgs[0]["send"]; tN=msgs[-1]["send"]
        last_update=None; area=0.0; prev_t=t0
        for r in msgs:
            # age just before this send point
            if last_update is not None:
                area += (r["send"]-prev_t) * ((prev_t-last_update)+(r["send"]-last_update))/2.0
            prev_t=r["send"]
            if r["deliv"]:
                last_update=r["send"]+ (r["delay"] or 0)  # info available at receive time
        dur=max(1e-6,tN-t0)
        aoi_by_type[msgs[0]["message_type"]].append(area/dur/1000.0)  # seconds
    aoi={t:(round(st.mean(v),3) if v else "") for t,v in aoi_by_type.items()}

    # 4 Mission State Consistency: time-sample every 1s; a (src->dst) mission_phase link is
    #   "fresh" if dst received a mission_phase from src within FRESH_S. Consistency = mean
    #   over samples of (fresh links / total links).
    FRESH_S=6.0
    mp=[r for r in rows if r["message_type"]=="mission_phase"]
    links=set((r["source_node"],r["destination_node"]) for r in mp)
    recv_times=defaultdict(list)
    for r in mp:
        if r["deliv"]:
            recv_times[(r["source_node"],r["destination_node"])].append((r["send"]+ (r["delay"] or 0))/1000.0)
    if mp and links:
        t_lo=min(r["send"] for r in mp)/1000.0; t_hi=max(r["send"] for r in mp)/1000.0
        samples=[]
        tt=t_lo+FRESH_S
        while tt<=t_hi:
            fresh=sum(1 for lk in links if any(tt-FRESH_S<=x<=tt for x in recv_times.get(lk,[])))
            samples.append(fresh/len(links)); tt+=1.0
        consistency=round(st.mean(samples),3) if samples else ""
    else:
        consistency=""

    # 5 Recovery Time: per flow, longest run of consecutive drops that is followed by a delivery.
    rec=[]
    for key,msgs in streams.items():
        msgs.sort(key=lambda r:r["send"])
        gap_start=None
        for r in msgs:
            if not r["deliv"]:
                if gap_start is None: gap_start=r["send"]
            else:
                if gap_start is not None:
                    rec.append((r["send"]-gap_start)/1000.0); gap_start=None
    recovery=round(max(rec),3) if rec else 0.0

    os.makedirs(os.path.dirname(out),exist_ok=True)
    new=not os.path.exists(out)
    cols=["run_id","profile","seed","total","delivered","pdr",
          "pdr_heartbeat","pdr_mission_phase","pdr_position_summary","pdr_neighbor_status",
          "delay_ms_mean","delay_ms_p95",
          "aoi_s_heartbeat","aoi_s_mission_phase","aoi_s_position_summary","aoi_s_neighbor_status",
          "state_consistency","recovery_time_s_max","route_change_count"]
    with open(out,"a",newline="") as f:
        w=csv.writer(f)
        if new: w.writerow(cols)
        w.writerow([run_id,profile,seed,tot,dv,round(pdr,4),
            round(pdr_type.get("heartbeat",0),4),round(pdr_type.get("mission_phase",0),4),
            round(pdr_type.get("position_summary",0),4),round(pdr_type.get("neighbor_status",0),4),
            d_mean,d_p95,
            aoi.get("heartbeat",""),aoi.get("mission_phase",""),
            aoi.get("position_summary",""),aoi.get("neighbor_status",""),
            consistency,recovery,rc])
    print(f"[metrics] {run_id} {profile} s{seed}: PDR={pdr:.3f} delay_mean={d_mean} p95={d_p95} "
          f"consistency={consistency} recovery_max={recovery}s -> {out}")

if __name__=="__main__":
    main()
