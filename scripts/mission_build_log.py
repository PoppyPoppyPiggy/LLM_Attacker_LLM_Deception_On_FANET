#!/usr/bin/env python3
"""Merge per-node agent logs -> Docker measurement artifacts + send/receive verification.

Inputs : results/agent_logs/{send_*,recv_*}.jsonl  (from mission_agents_run.sh)
Outputs:
  results/docker_mission_send.jsonl     (merged send events)
  results/docker_mission_receive.jsonl  (merged receive events)
  results/real_mission_log.csv          (OMNeT input source = OFFERED traffic, from SEND)
Also prints the smoke verification (send<->recv message_id match, payload_hash match, dups)
and the SEPARATED counters required for the network validation:

  application_offered : mission messages the application handed to the socket, EXCLUDING the
                        startup window (this is what OMNeT replays)
  docker_delivered    : distinct offered message_ids whose datagram actually arrived, schema-
                        valid and hash-matching
  startup_excluded    : messages sent before every node had bound. Defined WITHOUT relying on
                        the barrier so it is comparable across barrier/no-barrier runs:
                        send_time < max over nodes of (that node's first send time).
                        With the ready barrier this collapses to 0.
  invalid             : receive events that failed schema validation (fail-closed drops)
  duplicate           : receive events for an already-seen message_id

Usage: mission_build_log.py [agent_log_dir] [out_dir]
"""
import os, json, csv, glob, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mission_run_guard import assert_barrier_ok, sha256   # fail-closed guard, FANET-0R s6

AL = sys.argv[1] if len(sys.argv) > 1 else "/home/user/honeydrone/results/agent_logs"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/home/user/honeydrone/results"

def load(pat):
    rows=[]
    for fp in sorted(glob.glob(os.path.join(AL,pat))):
        for ln in open(fp):
            ln=ln.strip()
            if ln:
                try: rows.append(json.loads(ln))
                except: pass
    return rows

def main():
    # FAIL-CLOSED: a partial-barrier run is never converted into real_mission_log.csv.
    guard = assert_barrier_ok(AL)
    print(f"[build] barrier guard PASS ready={guard['ready_peers']}/{guard['expected_peers']} "
          f"epoch={guard['mission_epoch_ns']} pre_barrier={guard['pre_barrier_application_packets']}")
    os.makedirs(OUT, exist_ok=True)
    sends=load("send_*.jsonl"); recvs=load("recv_*.jsonl")
    # merged jsonl
    with open(os.path.join(OUT,"docker_mission_send.jsonl"),"w") as f:
        for r in sends: f.write(json.dumps(r)+"\n")
    with open(os.path.join(OUT,"docker_mission_receive.jsonl"),"w") as f:
        for r in recvs: f.write(json.dumps(r)+"\n")

    # --- startup window: the interval in which some node had not yet bound ---
    # Barrier-independent definition so barrier / no-barrier runs are directly comparable.
    first_by_node={}
    for r in sends:
        n=r["source_node"]; t=r["relative_send_time_ms"]
        if n not in first_by_node or t<first_by_node[n]: first_by_node[n]=t
    startup_end=max(first_by_node.values()) if first_by_node else 0.0
    startup=[r for r in sends if r["relative_send_time_ms"]<startup_end]
    offered=[r for r in sends if r["relative_send_time_ms"]>=startup_end]
    startup_ids={r["message_id"] for r in startup}

    # real_mission_log.csv  (from SEND = offered traffic, startup window EXCLUDED)
    cols=["run_id","message_id","transmission_id","message_type","source_node","destination_node",
          "sequence","relative_send_time_ms","payload_size_bytes","serialized_size_bytes","payload_hash"]
    # deterministic order: send time, then source, dest, type, seq
    sends_sorted=sorted(offered,key=lambda r:(r["relative_send_time_ms"],r["source_node"],
                        r["destination_node"],r["message_type"],r["sequence"]))
    with open(os.path.join(OUT,"real_mission_log.csv"),"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader()
        for r in sends_sorted:
            w.writerow({k:r.get(k,"") for k in cols})

    # verification: join send<->recv by message_id
    send_by_id={r["message_id"]:r for r in sends}
    recv_ok=[r for r in recvs if r.get("schema_valid")]
    recv_ids={}
    dup=0
    for r in recv_ok:
        mid=r.get("message_id")
        recv_ids.setdefault(mid,[]).append(r)
        if r.get("duplicate"): dup+=1
    matched=0; hash_ok=0; hash_bad=0
    for mid,rl in recv_ids.items():
        if mid in send_by_id:
            matched+=1
            if rl[0].get("payload_hash")==send_by_id[mid].get("payload_hash"): hash_ok+=1
            else: hash_bad+=1
    invalid=sum(1 for r in recvs if not r.get("schema_valid"))

    # --- separated counters (startup window excluded from offered AND delivered) ---
    delivered_ids={mid for mid in recv_ids if mid in send_by_id and mid not in startup_ids
                   and recv_ids[mid][0].get("payload_hash")==send_by_id[mid].get("payload_hash")}
    counters={
        "application_offered": len(offered),
        "docker_delivered":    len(delivered_ids),
        "startup_excluded":    len(startup),
        "invalid":             invalid,
        "duplicate":           dup,
        "startup_window_end_ms": round(startup_end,3),
        "sent_total_incl_startup": len(sends),
        "hash_ok": hash_ok, "hash_bad": hash_bad,
        "docker_pdr": round(len(delivered_ids)/max(1,len(offered)),4),
    }
    counters["barrier_ok"]=True
    counters["ready_peers"]=guard["ready_peers"]
    counters["pre_barrier_application_packets"]=guard["pre_barrier_application_packets"]
    counters["barrier_failed"]=0
    json.dump({"counters":counters,"first_send_ms_by_node":first_by_node,
               "barrier":guard},
              open(os.path.join(OUT,"docker_plane_counters.json"),"w"), indent=2)

    print(f"[build] sends={len(sends)} recvs(valid)={len(recv_ok)} invalid_dropped={invalid}")
    print(f"[build] matched send<->recv by message_id = {matched} | hash_ok={hash_ok} hash_bad={hash_bad} | duplicates={dup}")
    print(f"[build] first_send_ms_by_node={ {k:round(v,1) for k,v in sorted(first_by_node.items())} }")
    print(f"[build] startup_window_end={startup_end:.1f} ms")
    print("[build] COUNTERS  application_offered={application_offered}  docker_delivered={docker_delivered}  "
          "startup_excluded={startup_excluded}  invalid={invalid}  duplicate={duplicate}  "
          "docker_pdr={docker_pdr}".format(**counters))
    print(f"[build] real_mission_log.csv rows={len(sends_sorted)} (OFFERED traffic from SEND) -> {OUT}/real_mission_log.csv")
    # message-type breakdown of offered traffic
    from collections import Counter
    bt=Counter(r["message_type"] for r in offered)
    print(f"[build] offered by type: {dict(bt)}")

if __name__=="__main__":
    main()
