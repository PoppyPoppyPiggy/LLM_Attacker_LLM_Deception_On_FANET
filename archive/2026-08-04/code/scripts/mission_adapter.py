#!/usr/bin/env python3
"""Mission Coordination Adapter (Stage 2 of trace-driven FANET integration).

Reads results/mission_fanet_trace.csv (OMNeT delivery decisions) and REPLAYS mission
messages onto the real Docker drone companions:
  - delivered=0 -> drop (never sent -> target companion never receives it)
  - delivered=1 -> deliver to the DESTINATION drone companion after delay_ms, exactly once
It keeps trace_id / sequence / payload_hash from send to receive so the two sides can be
joined and verified. GCS is NOT used as a relay; each message is delivered directly to the
destination drone companion's mission-inbox port. No attacker/deception traffic here.

No packet injection into OMNeT, no ExtLower/TAP/veth. Pure host-side trace replay.

Usage: mission_adapter.py <trace_csv> <run_id> [--scale S] [--port P]
Outputs: results/mission_coordination_events.jsonl , results/mission_coordination_summary.csv
"""
import sys, csv, os, json, time, socket, hashlib, subprocess, argparse

NODES = ["MD1","MD2","MD3","MD4","HD1"]
COMP_IP = {"MD1":"10.31.250.5","MD2":"10.31.250.3","MD3":"10.31.250.4",
           "MD4":"10.31.250.7","HD1":"10.31.250.6"}
RESULTS = "/home/user/honeydrone/results"

RECEIVER = (
    "import socket,json,time\n"
    "s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)\n"
    "s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
    "s.bind(('0.0.0.0',{port}))\n"
    "f=open('/tmp/mission_rx.jsonl','w')\n"
    "while True:\n"
    "  d,_=s.recvfrom(4096)\n"
    "  try: m=json.loads(d.decode())\n"
    "  except: continue\n"
    "  m['recv_ms']=time.time()*1000.0\n"
    "  f.write(json.dumps(m)+'\\n'); f.flush()\n"
)

def phash(trace_id, mtype, src, dst, seq):
    return hashlib.sha256(f"{trace_id}|{mtype}|{src}|{dst}|{seq}".encode()).hexdigest()[:16]

def start_receivers(port):
    host_rx="/tmp/mission_rx.py"
    with open(host_rx,"w") as f: f.write(RECEIVER.format(port=port))
    for n in NODES:
        c=f"{n.lower()}-companion"
        subprocess.run(["docker","exec",c,"sh","-c","pkill -f mission_rx 2>/dev/null; rm -f /tmp/mission_rx.jsonl"],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(["docker","cp",host_rx,f"{c}:/tmp/mission_rx.py"],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(["docker","exec","-d",c,"python3","/tmp/mission_rx.py","mission_rx"],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    time.sleep(2.0)
    up=0
    for n in NODES:
        r=subprocess.run(["docker","exec",f"{n.lower()}-companion","sh","-c",
            "ss -uln 2>/dev/null | grep -c 14555"],capture_output=True,text=True)
        up += 1 if r.stdout.strip() not in ("","0") else 0
    print(f"[adapter] receivers bound: {up}/{len(NODES)}")

def stop_receivers():
    for n in NODES:
        subprocess.run(["docker","exec",f"{n.lower()}-companion","sh","-c","pkill -f mission_rx 2>/dev/null"],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def collect_receipts():
    got={}   # trace_id -> {recv_ms, hash, seq}
    for n in NODES:
        r=subprocess.run(["docker","exec",f"{n.lower()}-companion","cat","/tmp/mission_rx.jsonl"],
                         capture_output=True,text=True)
        for ln in r.stdout.splitlines():
            try: m=json.loads(ln)
            except: continue
            got.setdefault(m["trace_id"],[]).append(m)
    return got

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("trace_csv"); ap.add_argument("run_id")
    ap.add_argument("--scale",type=float,default=1.0)
    ap.add_argument("--port",type=int,default=14555)
    a=ap.parse_args()

    msgs=[]
    with open(a.trace_csv) as f:
        for r in csv.DictReader(f):
            r["send_time_ms"]=float(r["send_time_ms"])
            r["delay_ms"]=float(r["delay_ms"]) if r["delay_ms"] else 0.0
            r["delivered"]=int(r["delivered"])
            msgs.append(r)
    msgs.sort(key=lambda r:r["send_time_ms"])
    t0=msgs[0]["send_time_ms"] if msgs else 0.0
    # per (dst,src,type) monotonic sequence
    seqc={}
    for r in msgs:
        k=(r["destination_node"],r["source_node"],r["message_type"])
        r["sequence"]=seqc.get(k,0); seqc[k]=r["sequence"]+1
        r["payload_hash"]=phash(r["trace_id"],r["message_type"],
                                r["source_node"],r["destination_node"],r["sequence"])

    print(f"[adapter] {len(msgs)} msgs, delivered={sum(m['delivered'] for m in msgs)} "
          f"drop={sum(1 for m in msgs if not m['delivered'])} | starting receivers")
    start_receivers(a.port)
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)

    epoch=time.time()
    events=[]
    # build a schedule of (fire_time_rel_s, msg) for delivered=1 (fire at send+delay)
    plan=[]
    for m in msgs:
        rel=(m["send_time_ms"]-t0)/1000.0*a.scale
        if m["delivered"]:
            fire=(m["send_time_ms"]+m["delay_ms"]-t0)/1000.0*a.scale
            plan.append((fire,m,rel))
        else:
            events.append({"run_id":a.run_id,"trace_id":m["trace_id"],"message_type":m["message_type"],
                "source_node":m["source_node"],"destination_node":m["destination_node"],
                "scheduled_send_time_ms":round(m["send_time_ms"]-t0,3),"actual_send_time_ms":"",
                "delivered":0,"scheduled_delay_ms":"","actual_receive_time_ms":"",
                "sequence":m["sequence"],"payload_hash":m["payload_hash"]})
    plan.sort(key=lambda x:x[0])
    for fire,m,rel in plan:
        now=time.time()-epoch
        if fire>now: time.sleep(min(fire-now,5.0))
        payload=json.dumps({"trace_id":m["trace_id"],"seq":m["sequence"],
                            "hash":m["payload_hash"],"type":m["message_type"],
                            "src":m["source_node"]}).encode()
        sock.sendto(payload,(COMP_IP[m["destination_node"]],a.port))
        events.append({"run_id":a.run_id,"trace_id":m["trace_id"],"message_type":m["message_type"],
            "source_node":m["source_node"],"destination_node":m["destination_node"],
            "scheduled_send_time_ms":round(m["send_time_ms"]-t0,3),
            "actual_send_time_ms":round((time.time()-epoch)*1000,3),"delivered":1,
            "scheduled_delay_ms":round(m["delay_ms"],3),"actual_receive_time_ms":None,
            "sequence":m["sequence"],"payload_hash":m["payload_hash"]})
    time.sleep(1.0)  # drain
    receipts=collect_receipts()
    stop_receivers()

    # join receipts, verify exactly-once + hash
    dup=hashmis=0
    by_tid={e["trace_id"]:e for e in events}
    for tid,rl in receipts.items():
        if tid not in by_tid: continue
        e=by_tid[tid]
        if len(rl)>1: dup+=1
        r=rl[0]
        e["actual_receive_time_ms"]=round(r["recv_ms"]-epoch*1000,3)
        if r.get("hash")!=e["payload_hash"]: hashmis+=1
    # a delivered=1 with no receipt = lost in Docker delivery (should be ~0)
    delivered=[e for e in events if e["delivered"]==1]
    received=[e for e in delivered if e["actual_receive_time_ms"] is not None]

    os.makedirs(RESULTS,exist_ok=True)
    with open(os.path.join(RESULTS,"mission_coordination_events.jsonl"),"w") as f:
        for e in events: f.write(json.dumps(e)+"\n")
    prof=msgs[0]["network_profile"] if msgs else ""
    seed=msgs[0]["seed"] if msgs else ""
    sm=os.path.join(RESULTS,"mission_coordination_summary.csv"); new=not os.path.exists(sm)
    with open(sm,"a",newline="") as f:
        w=csv.writer(f)
        if new: w.writerow(["run_id","profile","seed","total","trace_delivered","trace_dropped",
                            "docker_received","duplicates","hash_mismatches"])
        w.writerow([a.run_id,prof,seed,len(msgs),len(delivered),len(msgs)-len(delivered),
                    len(received),dup,hashmis])
    print(f"[adapter] trace_delivered={len(delivered)} docker_received={len(received)} "
          f"dropped_not_received={len(msgs)-len(delivered)} dup={dup} hash_mismatch={hashmis}")
    print(f"[adapter] -> {RESULTS}/mission_coordination_events.jsonl , mission_coordination_summary.csv")

if __name__=="__main__":
    main()
