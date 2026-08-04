#!/usr/bin/env python3
"""OMNeT input adapter (Measurement-driven): real_mission_log.csv -> omnet_mission_schedule.csv

Deterministic, fail-closed. Keeps only MISSION messages (attack/defense/management excluded
by construction — the mission log never contains them). Validates node IDs against the node
map, rejects negative times / duplicate message_id / bad sizes, and emits a manifest so the
Docker measurement and the OMNeT input are auditable and hash-linked.

Usage: mission_omnet_adapter.py [real_mission_log.csv] [nodes_json] [out_dir]
Out  : <out_dir>/omnet_mission_schedule.csv , <out_dir>/omnet_input_manifest.json
       (out_dir defaults to the directory of the source log, so a run's outputs stay
        inside results/runs/<run_id>/ — FANET-0R section 10)
"""
import sys, csv, json, os, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mission_run_guard import assert_no_retired_tokens   # FANET-0R s3

ADAPTER_VERSION = "1.0"

def main():
    src = sys.argv[1] if len(sys.argv)>1 else \
        "/home/user/honeydrone/results/real_mission_log.csv"
    nodes_json = sys.argv[2] if len(sys.argv)>2 else "/home/user/honeydrone/config/mission_nodes.json"
    OUT = sys.argv[3] if len(sys.argv)>3 else os.path.dirname(os.path.abspath(src))
    os.makedirs(OUT, exist_ok=True)
    cfg = json.load(open(nodes_json))
    valid_nodes = {n["node_id"] for n in cfg["nodes"]}
    node_mapping_hash = hashlib.sha256(json.dumps(
        {n["node_id"]:n["coordination_ip"] for n in cfg["nodes"]}, sort_keys=True).encode()).hexdigest()[:16]

    # FAIL-CLOSED: refuse a source log that still carries a retired profile label, and refuse
    # to run at all if the producing run was not validated (FANET-0R sections 3 and 6).
    counters_path = os.path.join(os.path.dirname(os.path.abspath(src)),
                                 "docker_plane_counters.json")
    if os.path.exists(counters_path):
        c = json.load(open(counters_path)).get("counters", {})
        if not c.get("barrier_ok") or c.get("pre_barrier_application_packets"):
            sys.exit("BARRIER_NOT_VALIDATED:\n"
                     f"  {counters_path} reports barrier_ok={c.get('barrier_ok')} "
                     f"pre_barrier={c.get('pre_barrier_application_packets')}\n"
                     "  The adapter refuses to build a schedule from an unvalidated run.")
    assert_no_retired_tokens([src], label="source mission log")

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
