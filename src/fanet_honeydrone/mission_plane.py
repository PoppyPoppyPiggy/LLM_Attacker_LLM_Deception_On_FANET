"""Mission Coordination Plane — shared definitions for the trace-driven FANET integration.

Scope (see task spec): ONLY drone<->drone mission-state messages among MD1..MD4,HD1 are
subject to the OMNeT++ FANET delivery trace. GCS is a sink/observer only; the attacker and
all deception/credential/artifact traffic are OUT of scope and stay on the Docker direct path.

Two responsibilities:
  gen-apps  : emit an OMNeT UdpBasicApp/UdpSink config for the 5-node mission mesh + a
              deterministic expected-message schedule (one dedicated port per src,dst,type
              flow, so the .vec is unambiguous).
  extract   : read the OMNeT .vec, decide delivered/delay per scheduled message, and write
              results/mission_fanet_trace.csv  (the Stage-1 OMNeT output contract).

No packet injection, no ExtLower/TAP/veth. This is Stage 1 (trace generation) only.
"""
from __future__ import annotations
import sys, csv, os, hashlib, json

# --- mission nodes (attacker/GCS excluded from the coordination mesh) ---
MISSION_NODES = ["MD1", "MD2", "MD3", "MD4", "HD1"]
NODE_ADDR = {"GCS":"10.20.0.1","MD1":"10.20.0.11","MD2":"10.20.0.12",
             "MD3":"10.20.0.13","MD4":"10.20.0.14","HD1":"10.20.0.99"}

# --- the four mission message types + their send periods (ms) and payload size ---
MSG_TYPES = ["heartbeat", "mission_phase", "position_summary", "neighbor_status"]
INTERVAL_MS = {"heartbeat":1000, "position_summary":2000,
               "neighbor_status":3000, "mission_phase":5000}
PAYLOAD_BYTES = 128   # uniform size across types (network delay is size-driven; keep fixed)

def _flows():
    """directed full mesh among mission nodes x message types -> unique port per flow."""
    port = 6000
    for ti, t in enumerate(MSG_TYPES):
        for si, s in enumerate(MISSION_NODES):
            for di, d in enumerate(MISSION_NODES):
                if s == d: continue
                yield {"src":s,"dst":d,"type":t,"port":port,
                       "interval_ms":INTERVAL_MS[t]}
                port += 1

def expected_schedule(start_s=5.0, stop_s=25.0):
    """deterministic list of (trace fields) for every message that WILL be sent."""
    rows=[]
    for fi,f in enumerate(_flows()):
        jitter = (fi % 20) * 0.005              # tiny per-flow stagger, deterministic
        st = start_s + jitter
        iv = f["interval_ms"]/1000.0
        seq=0; t=st
        while t <= stop_s + 1e-9:
            rows.append({"src":f["src"],"dst":f["dst"],"type":f["type"],"port":f["port"],
                         "send_time_ms":round(t*1000,3),"sequence":seq})
            seq+=1; t=st+seq*iv
    return rows

def gen_apps(out_ini, start_s=5.0, stop_s=25.0, appmap_path=None):
    """write the OMNeT app config fragment; save app-index->flow map for exact extraction."""
    flows=list(_flows())
    send={n:[] for n in MISSION_NODES}; recv={n:[] for n in MISSION_NODES}
    for fi,f in enumerate(flows):
        send[f["src"]].append((fi,f)); recv[f["dst"]].append((fi,f))
    lines=["# AUTO-GENERATED mission coordination flows (src->dst per message type)"]
    appmap={}   # node -> {app_idx(str): flow-with-start}
    for n in MISSION_NODES:
        apps=[]
        for fi,f in send[n]:
            st=start_s+(fi%20)*0.005
            apps.append(("UdpBasicApp",{"destAddresses":f["dst"],"destPort":f["port"],
                "messageLength":f"{PAYLOAD_BYTES}B","sendInterval":f"{f['interval_ms']/1000.0}s",
                "startTime":f"{st}s","stopTime":f"{stop_s}s"},None))
        base=len(apps)
        for j,(fi,f) in enumerate(recv[n]):
            st=start_s+(fi%20)*0.005
            appmap.setdefault(n,{})[str(base+j)]={"src":f["src"],"dst":f["dst"],
                "type":f["type"],"port":f["port"],"start_s":st,"interval_ms":f["interval_ms"]}
            apps.append(("UdpSink",{"localPort":f["port"]},None))
        lines.append(f"*.{n}.numApps = {len(apps)}")
        for ai,(typ,params,_) in enumerate(apps):
            lines.append(f'*.{n}.app[{ai}].typename = "{typ}"')
            for k,v in params.items():
                val=f'"{v}"' if k=="destAddresses" else v
                lines.append(f"*.{n}.app[{ai}].{k} = {val}")
    lines.append("*.GCS.numApps = 0")     # GCS observer sink only (no mission apps)
    lines.append("*.ATT.numApps = 0")     # attacker excluded from mission plane
    lines.append("**.app[*].endToEndDelay:vector.result-recording-modes = all")
    with open(out_ini,"w") as fp: fp.write("\n".join(lines)+"\n")
    if appmap_path:
        json.dump({"start_s":start_s,"stop_s":stop_s,"appmap":appmap}, open(appmap_path,"w"))
    print(f"[mission] wrote {out_ini} ({len(flows)} flows, "
          f"{len(expected_schedule(start_s,stop_s))} scheduled messages)")

def _read_vec(vec_csv):
    """opp_scavetool CSV-R export -> {module_fullname: [(recv_t_s, delay_s), ...]} (endToEndDelay)."""
    out={}
    with open(vec_csv) as f:
        r=csv.DictReader(f)
        for row in r:
            if "endToEndDelay" not in (row.get("name","") or ""): continue
            vt=(row.get("vectime","") or "").split(); vv=(row.get("vecvalue","") or "").split()
            if not vt: continue
            out.setdefault(row.get("module",""),[]).extend(
                (float(vt[i]),float(vv[i])) for i in range(min(len(vt),len(vv))))
    return out

def extract(vec_csv, appmap_path, run_id, profile, seed, out_csv,
            route_change_count="", net="FanetT3Network"):
    """exact per-flow join (app-index -> flow) -> results/mission_fanet_trace.csv."""
    meta=json.load(open(appmap_path)); appmap=meta["appmap"]
    start_s=meta["start_s"]; stop_s=meta["stop_s"]
    vec=_read_vec(vec_csv)
    cols=["run_id","network_profile","seed","trace_id","message_type","source_node",
          "destination_node","send_time_ms","delivered","receive_time_ms","delay_ms",
          "hop_count","route_change_count","drop_reason","connectivity_state"]
    rows=[]; tid=0
    for node in sorted(appmap):
        for aidx in sorted(appmap[node], key=int):
            fl=appmap[node][aidx]
            iv=fl["interval_ms"]/1000.0; st0=fl["start_s"]
            # expected send times for this flow
            exp=[]; k=0; t=st0
            while t<=stop_s+1e-9: exp.append((k, t)); k+=1; t=st0+k*iv
            obs=sorted(vec.get(f"{net}.{node}.app[{aidx}]",[]))   # [(recv_t, delay)]
            obs=[(rt-dl, dl, rt) for (rt,dl) in obs]              # (send_t, delay, recv_t)
            used=[False]*len(obs)
            for (seq, est) in exp:
                best=-1; bestd=0.03
                for i,(os_,dl,rt) in enumerate(obs):
                    if used[i]: continue
                    d=abs(os_-est)
                    if d<bestd: bestd=d; best=i
                trace_id=f"{run_id}-{tid:06d}"; tid+=1
                base={"run_id":run_id,"network_profile":profile,"seed":seed,"trace_id":trace_id,
                      "message_type":fl["type"],"source_node":fl["src"],"destination_node":node,
                      "send_time_ms":round(est*1000,3),"hop_count":"",
                      "route_change_count":route_change_count,
                      "connectivity_state":connectivity_state()}
                if best>=0:
                    used[best]=True; os_,dl,rt=obs[best]
                    base.update(delivered=1,receive_time_ms=round(rt*1000,3),
                                delay_ms=round(dl*1000,3),drop_reason="")
                else:
                    base.update(delivered=0,receive_time_ms="",delay_ms="",drop_reason="no_delivery")
                rows.append(base)
    rows.sort(key=lambda r:(r["send_time_ms"], r["source_node"], r["destination_node"]))
    # renumber trace_id in global send order so it's monotonic + unique
    for i,r in enumerate(rows): r["trace_id"]=f"{run_id}-{i:06d}"
    with open(out_csv,"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader()
        for r in rows: w.writerow(r)
    dv=sum(1 for r in rows if r["delivered"]==1)
    print(f"[mission] extract: {len(rows)} msgs, delivered {dv} "
          f"({dv/max(1,len(rows))*100:.1f}%) -> {out_csv}")

def _sched_port(dst, src, typ):
    idx={n:i for i,n in enumerate(MISSION_NODES)}; tidx={t:i for i,t in enumerate(MSG_TYPES)}
    return 6000 + idx[dst]*100 + idx[src]*10 + tidx[typ]

def gen_apps_from_schedule(sched_csv, out_ini, appmap_path):
    """MEASUREMENT-DRIVEN replay: one single-fire UdpBasicApp per measured message, at its
    exact send_time and serialized size; shared UdpSink per (dst,src,type) flow."""
    from collections import defaultdict
    rows=list(csv.DictReader(open(sched_csv)))
    send_by_node=defaultdict(list); flows=set()
    for r in rows:
        send_by_node[r["source_node"]].append(r)
        flows.add((r["destination_node"],r["source_node"],r["message_type"]))
    sinks_by_node=defaultdict(list)
    for f in sorted(flows): sinks_by_node[f[0]].append(f)
    lines=["# AUTO mission REPLAY apps (single-fire per measured message)"]; appmap={}
    for n in MISSION_NODES:
        apps=[]
        for (dst,src,typ) in sinks_by_node.get(n,[]):
            p=_sched_port(dst,src,typ)
            appmap.setdefault(n,{})[str(len(apps))]={"role":"sink","src":src,"type":typ,"port":p}
            apps.append(("UdpSink",{"localPort":p}))
        for r in send_by_node.get(n,[]):
            st=float(r["send_time_ms"])/1000.0
            p=_sched_port(r["destination_node"],r["source_node"],r["message_type"])
            apps.append(("UdpBasicApp",{"destAddresses":r["destination_node"],"destPort":p,
                "messageLength":f"{int(r['payload_size_bytes'])}B","sendInterval":"100000s",
                "startTime":f"{st}s","stopTime":f"{st+0.0005}s"}))
        lines.append(f"*.{n}.numApps = {len(apps)}")
        for ai,(typ,params) in enumerate(apps):
            lines.append(f'*.{n}.app[{ai}].typename = "{typ}"')
            for k,v in params.items():
                lines.append(f'*.{n}.app[{ai}].{k} = '+(f'"{v}"' if k=="destAddresses" else str(v)))
    lines.append("*.GCS.numApps = 0"); lines.append("*.ATT.numApps = 0")
    lines.append("**.app[*].endToEndDelay:vector.result-recording-modes = all")
    open(out_ini,"w").write("\n".join(lines)+"\n")
    json.dump({"appmap":appmap}, open(appmap_path,"w"))
    print(f"[mission] replay apps: {len(rows)} messages, {len(flows)} sink-flows -> {out_ini}")

def extract_results(vec_csv, appmap_path, sched_csv, run_id, profile, seed, out_csv,
                    route_change_count="", net="FanetT3Network"):
    """match OMNeT deliveries back to measured messages -> results/omnet_mission_results.csv."""
    from collections import defaultdict
    appmap=json.load(open(appmap_path))["appmap"]
    flows=defaultdict(list)
    for r in csv.DictReader(open(sched_csv)):
        flows[(r["destination_node"],r["source_node"],r["message_type"])].append(r)
    for k in flows: flows[k].sort(key=lambda r:float(r["send_time_ms"]))
    vec=_read_vec(vec_csv)
    cols=["run_id","network_profile","seed","message_id","transmission_id","message_type",
          "source_node","destination_node","send_time_ms","delivered","receive_time_ms",
          "delay_ms","hop_count","route_change_count","drop_reason","connectivity_state",
          "payload_size_bytes","payload_hash"]
    out=[]
    for node in appmap:
        for aidx,info in appmap[node].items():
            if info.get("role")!="sink": continue
            src=info["src"]; typ=info["type"]
            msgs=flows.get((node,src,typ),[])
            obs=sorted(vec.get(f"{net}.{node}.app[{aidx}]",[]))
            obs=[(rt-dl,dl,rt) for (rt,dl) in obs]; used=[False]*len(obs)
            for r in msgs:
                est=float(r["send_time_ms"])/1000.0; best=-1; bestd=0.05
                for i,(os_,dl,rt) in enumerate(obs):
                    if used[i]: continue
                    d=abs(os_-est)
                    if d<bestd: bestd=d; best=i
                row={"run_id":run_id,"network_profile":profile,"seed":seed,
                     "message_id":r["message_id"],"transmission_id":r["transmission_id"],
                     "message_type":typ,"source_node":src,"destination_node":node,
                     "send_time_ms":round(est*1000,3),"hop_count":"",
                     "route_change_count":route_change_count,
                     "connectivity_state":connectivity_state(),
                     "payload_size_bytes":r["payload_size_bytes"],"payload_hash":r["payload_hash"]}
                if best>=0:
                    used[best]=True; os_,dl,rt=obs[best]
                    row.update(delivered=1,receive_time_ms=round(rt*1000,3),
                               delay_ms=round(dl*1000,3),drop_reason="")
                else:
                    row.update(delivered=0,receive_time_ms="",delay_ms="",drop_reason="no_delivery")
                out.append(row)
    out.sort(key=lambda r:(r["send_time_ms"],r["source_node"],r["destination_node"]))
    with open(out_csv,"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader()
        for r in out: w.writerow(r)
    dv=sum(1 for r in out if r["delivered"]==1)
    print(f"[mission] results: {len(out)} messages, delivered {dv} "
          f"({dv/max(1,len(out))*100:.1f}%) -> {out_csv}")

def connectivity_state():
    """Connectivity is NOT evaluated by this recorder — see FANET-0R section 5.

    A connectivity value may only be written by something that actually computed the
    connected-component count, the reachable-pair ratio and the isolated-node count for the
    instant being recorded. This pipeline computes none of them, so it reports
    "not_evaluated" rather than a default.

    "connected" was previously emitted for every row simply because the topology is static,
    and before that `profile_partition()` stamped "partitioned"/"loss" from the PROFILE NAME
    in contradiction of the geometry. Both are gone. A future topology verifier owns this
    field; nothing else may set it.
    """
    return "not_evaluated"

if __name__=="__main__":
    cmd=sys.argv[1]
    if cmd=="gen-apps":
        gen_apps(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5])
    elif cmd=="extract":
        # extract <vec_csv> <appmap> <run_id> <profile> <seed> <out_csv> [route_changes]
        rc = sys.argv[8] if len(sys.argv)>8 else ""
        extract(sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],sys.argv[6],sys.argv[7],rc)
    elif cmd=="gen-replay":
        # gen-replay <schedule_csv> <out_ini> <appmap>
        gen_apps_from_schedule(sys.argv[2],sys.argv[3],sys.argv[4])
    elif cmd=="extract-results":
        # extract-results <vec_csv> <appmap> <schedule_csv> <run_id> <profile> <seed> <out_csv> [route_changes]
        rc = sys.argv[9] if len(sys.argv)>9 else ""
        extract_results(sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],sys.argv[6],
                        sys.argv[7],sys.argv[8],rc)
    else:
        print("usage: mission_plane.py {gen-apps|extract|schedule-count} ...")
