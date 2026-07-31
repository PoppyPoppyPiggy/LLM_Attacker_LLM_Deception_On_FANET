#!/usr/bin/env python3
"""OMNeT input adapter (Measurement-driven): real_mission_log.csv -> omnet_mission_schedule.csv

Deterministic, fail-closed. Keeps only MISSION messages (attack/defense/management excluded
by construction — the mission log never contains them). Validates node IDs against the node
map, rejects negative times / duplicate message_id / bad sizes, and emits a manifest so the
Docker measurement and the OMNeT input are auditable and hash-linked.

Usage: mission_omnet_adapter.py [real_mission_log.csv] [nodes_json]
Out  : results/omnet_mission_schedule.csv , results/omnet_input_manifest.json
"""
import sys, csv, json, os, hashlib

ADAPTER_VERSION = "1.0"
OUT = "/home/user/honeydrone/results"

def main():
    src = sys.argv[1] if len(sys.argv)>1 else os.path.join(OUT,"real_mission_log.csv")
    nodes_json = sys.argv[2] if len(sys.argv)>2 else "/home/user/honeydrone/config/mission_nodes.json"
    cfg = json.load(open(nodes_json))
    valid_nodes = {n["node_id"] for n in cfg["nodes"]}
    node_mapping_hash = hashlib.sha256(json.dumps(
        {n["node_id"]:n["coordination_ip"] for n in cfg["nodes"]}, sort_keys=True).encode()).hexdigest()[:16]

    raw = open(src,"rb").read()
    source_log_hash = hashlib.sha256(raw).hexdigest()[:16]
    rows = list(csv.DictReader(open(src)))

    accepted=[]; rejected=[]; seen=set()
    for r in rows:
        why=None
        if r.get("message_type") not in ("heartbeat","mission_phase","position_summary","neighbor_status"):
            why="non_mission_type"
        elif r["source_node"] not in valid_nodes or r["destination_node"] not in valid_nodes:
            why="unknown_node"          # fail-closed
        elif r["source_node"]==r["destination_node"]:
            why="self_loop"
        else:
            try:
                st=float(r["relative_send_time_ms"]); sz=int(r["serialized_size_bytes"] or r["payload_size_bytes"])
                if st<0: why="negative_time"
                elif sz<=0: why="bad_size"
                elif r["message_id"] in seen: why="duplicate_message_id"
            except Exception:
                why="parse_error"
        if why: rejected.append((r,why))
        else: seen.add(r["message_id"]); accepted.append(r)

    # deterministic order: send_time, then message_id
    accepted.sort(key=lambda r:(float(r["relative_send_time_ms"]), r["message_id"]))
    cols=["run_id","message_id","transmission_id","message_type","source_node","destination_node",
          "send_time_ms","payload_size_bytes","sequence","payload_hash"]
    with open(os.path.join(OUT,"omnet_mission_schedule.csv"),"w",newline="") as f:
        w=csv.writer(f); w.writerow(cols)
        for r in accepted:
            sz=int(r["serialized_size_bytes"] or r["payload_size_bytes"])
            w.writerow([r["run_id"],r["message_id"],r["transmission_id"],r["message_type"],
                        r["source_node"],r["destination_node"],round(float(r["relative_send_time_ms"]),3),
                        sz,r["sequence"],r["payload_hash"]])

    times=[float(r["relative_send_time_ms"]) for r in accepted]
    manifest={"run_id":accepted[0]["run_id"] if accepted else "",
        "source_log_hash":source_log_hash,"total_send_events":len(rows),
        "accepted_events":len(accepted),"rejected_events":len(rejected),
        "rejected_reasons":{w:sum(1 for _,x in rejected if x==w) for w in set(x for _,x in rejected)},
        "first_send_time_ms":round(min(times),3) if times else None,
        "last_send_time_ms":round(max(times),3) if times else None,
        "node_mapping_hash":node_mapping_hash,"adapter_version":ADAPTER_VERSION}
    json.dump(manifest, open(os.path.join(OUT,"omnet_input_manifest.json"),"w"), indent=2)
    print(f"[adapter] total={len(rows)} accepted={len(accepted)} rejected={len(rejected)} "
          f"{manifest['rejected_reasons']}")
    print(f"[adapter] -> {OUT}/omnet_mission_schedule.csv , omnet_input_manifest.json")

if __name__=="__main__":
    main()
