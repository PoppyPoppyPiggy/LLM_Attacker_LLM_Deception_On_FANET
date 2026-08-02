#!/usr/bin/env python3
"""Docker mission-agent (Measurement-driven FANET analysis).

Runs as a SIDECAR sharing a drone companion's network namespace. Generates and exchanges
REAL mission-coordination JSON with the other drones over the bootstrap-mgmt overlay
(transport only; NOT the FANET). Records every SEND attempt (offered traffic) and every
RECEIPT. The send log is the measurement that OMNeT later replays over the FANET model.

Only MISSION messages here — NO attacker/defender/artifact/credential/decoy content, and
it does NOT touch app.py / rtsp.py / mavlink-routerd or their ports.

READY BARRIER: sidecars are launched sequentially, so without a barrier the first node
starts broadcasting while later nodes have not bound yet — those datagrams are lost to
ICMP port-unreachable and contaminate the measurement. Every agent therefore binds first,
exchanges CONTROL/READY (message_class="CONTROL", never logged as mission traffic, never
part of the offered schedule), and only starts the mission loop at a COMMON epoch
max(all ready_ns)+guard, which every node computes identically. Set READY_BARRIER=0 to
reproduce the pre-barrier behaviour for A/B comparison.

FAIL-CLOSED (FANET-0R section 6): if the barrier does not complete with all 5 peers, the
agent emits ZERO application packets, writes BARRIER_TIMEOUT / BARRIER_INCOMPLETE /
RUN_ABORTED_BEFORE_APPLICATION_TRAFFIC events, marks the run invalid and exits non-zero.
A partial-barrier log must never be converted into real_mission_log.csv.

env: MISSION_NODE_ID, RUN_ID, RUN_START_NS, DURATION_S, LOG_DIR (host-mounted),
     READY_BARRIER (default 1), BARRIER_TIMEOUT_S (default 20), BARRIER_GUARD_MS (default 300)
Usage: python3 mission_agent.py   (config at /config/mission_nodes.json)
"""
import os, sys, json, time, socket, hashlib, threading

CFG = os.environ.get("MISSION_CFG", "/config/mission_nodes.json")
NODE = os.environ["MISSION_NODE_ID"]
RUN_ID = os.environ.get("RUN_ID", "R-DEV")
RUN_START_NS = int(os.environ.get("RUN_START_NS", str(time.time_ns())))
DURATION_S = float(os.environ.get("DURATION_S", "20"))
LOG_DIR = os.environ.get("LOG_DIR", "/logs")
USE_BARRIER = os.environ.get("READY_BARRIER", "1") == "1"
BARRIER_TIMEOUT_S = float(os.environ.get("BARRIER_TIMEOUT_S", "20"))
BARRIER_GUARD_MS = float(os.environ.get("BARRIER_GUARD_MS", "300"))

cfg = json.load(open(CFG))
NODES = {n["node_id"]: n for n in cfg["nodes"]}
ME = NODES[NODE]
PORT = ME["coordination_port"]
MY_IP = ME["coordination_ip"]
PEERS = [n for nid, n in NODES.items() if nid != NODE]
LEADER = cfg["mission_leader"]
IV = cfg["intervals_ms"]
PHASES = cfg["mission_phases"]
FRESH_S = 3.0

os.makedirs(LOG_DIR, exist_ok=True)
send_log = open(os.path.join(LOG_DIR, f"send_{NODE}.jsonl"), "w")
recv_log = open(os.path.join(LOG_DIR, f"recv_{NODE}.jsonl"), "w")
log_lock = threading.Lock()

seqs = {}                         # (source,type) -> next seq  (per-round)
seen_ids = set()                  # dedup on receive
last_heard = {}                   # peer -> monotonic recv time
observed_neighbors = set()

# --- ready-barrier state ---
peer_ready_ns = {}                # node_id -> its (fixed) ready timestamp
MISSION_EPOCH_NS = RUN_START_NS   # common t=0 for every node; replaced by the barrier
BARRIER_OK = not USE_BARRIER      # True once all 5 nodes are known to have bound
BIND_NS = None

def phash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',',':')).encode()).hexdigest()[:16]

def next_seq(mtype):
    k = (NODE, mtype); s = seqs.get(k, 0); seqs[k] = s + 1
    return s

def build(mtype, dst, seq, payload):
    ph = phash(payload)
    mid = f"{RUN_ID}:{NODE}:{dst}:{mtype}:{seq}"
    env = {"schema_version": "1.0", "run_id": RUN_ID, "message_id": mid,
           "transmission_id": mid, "message_class": "MISSION", "message_type": mtype,
           "source_node": NODE, "destination_node": dst, "sequence": seq,
           "send_timestamp_ns": time.time_ns(), "payload": payload, "payload_hash": ph}
    return env

REQ = {"schema_version","run_id","message_id","message_class","message_type",
       "source_node","destination_node","sequence","send_timestamp_ns","payload","payload_hash"}

def valid(env):
    if not isinstance(env, dict) or not REQ.issubset(env): return False
    if env.get("message_class") != "MISSION": return False
    if env.get("message_type") not in ("heartbeat","mission_phase","position_summary","neighbor_status"):
        return False
    return True

def rel_ms(ns): return round((ns - MISSION_EPOCH_NS)/1e6, 3)

def send_to(sock, env):
    data = json.dumps(env, separators=(',',':')).encode()
    ser = len(data)
    sock.sendto(data, (NODES[env["destination_node"]]["coordination_ip"], PORT))
    rec = {"run_id": RUN_ID, "message_id": env["message_id"], "transmission_id": env["transmission_id"],
           "message_class": "MISSION", "message_type": env["message_type"],
           "source_node": NODE, "destination_node": env["destination_node"], "sequence": env["sequence"],
           "send_timestamp_ns": env["send_timestamp_ns"], "relative_send_time_ms": rel_ms(env["send_timestamp_ns"]),
           "payload_size_bytes": len(json.dumps(env["payload"]).encode()),
           "serialized_size_bytes": ser, "payload_hash": env["payload_hash"],
           "coordination_interface": MY_IP, "coordination_port": PORT,
           "mission_epoch_ns": MISSION_EPOCH_NS, "barrier_enabled": USE_BARRIER,
           "barrier_ok": BARRIER_OK,
           "pre_barrier": env["send_timestamp_ns"] < MISSION_EPOCH_NS}
    with log_lock:
        send_log.write(json.dumps(rec)+"\n"); send_log.flush()

def broadcast(sock, mtype, payload_fn):
    seq = next_seq(mtype)
    for p in PEERS:
        send_to(sock, build(mtype, p["node_id"], seq, payload_fn()))

def receiver(sock, stop):
    while not stop.is_set():
        try:
            sock.settimeout(0.5); data, addr = sock.recvfrom(8192)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            env = json.loads(data.decode())
        except Exception:
            with log_lock:
                recv_log.write(json.dumps({"run_id":RUN_ID,"schema_valid":False,"reason":"json"})+"\n"); recv_log.flush()
            continue
        # CONTROL/READY is barrier signalling, NOT mission traffic: it is never written to
        # recv_log, never counted as invalid, and never appears in the offered schedule.
        if isinstance(env, dict) and env.get("message_class") == "CONTROL":
            if env.get("control") == "READY" and env.get("source_node") in NODES:
                with log_lock:
                    peer_ready_ns.setdefault(env["source_node"], int(env["ready_ns"]))
            continue
        schema_ok = valid(env)
        if not schema_ok:
            with log_lock:
                recv_log.write(json.dumps({"run_id":RUN_ID,"schema_valid":False,
                    "message_id":env.get("message_id"),"reason":"schema"})+"\n"); recv_log.flush()
            continue   # fail-closed: unknown/invalid dropped
        mid = env["message_id"]; dup = mid in seen_ids; seen_ids.add(mid)
        last_heard[env["source_node"]] = time.monotonic()
        rec = {"run_id":RUN_ID,"message_id":mid,"transmission_id":env.get("transmission_id"),
               "message_type":env["message_type"],"source_node":env["source_node"],
               "destination_node":env["destination_node"],"sequence":env["sequence"],
               "receive_timestamp_ns":time.time_ns(),
               "payload_size_bytes":len(json.dumps(env["payload"]).encode()),
               "payload_hash":env["payload_hash"],"duplicate":dup,"schema_valid":True,
               "pre_barrier": env["send_timestamp_ns"] < MISSION_EPOCH_NS,
               "barrier_ok": BARRIER_OK}
        with log_lock:
            recv_log.write(json.dumps(rec)+"\n"); recv_log.flush()

def ready_barrier(sock):
    """Block until every node has bound, then agree on a COMMON mission epoch.

    Each node's ready_ns is fixed at its first announcement and re-announced verbatim, so
    once a node knows all 5 values, max(...)+guard is identical on every node. Fail-open on
    timeout, but BARRIER_OK=False is recorded on every message so the run is auditable.
    """
    global MISSION_EPOCH_NS, BARRIER_OK
    my_ready = time.time_ns()
    with log_lock:
        peer_ready_ns[NODE] = my_ready
    hello = json.dumps({"schema_version":"1.0","run_id":RUN_ID,"message_class":"CONTROL",
                        "control":"READY","source_node":NODE,"ready_ns":my_ready},
                       separators=(',',':')).encode()

    def announce():
        for p in PEERS:
            try: sock.sendto(hello, (p["coordination_ip"], PORT))
            except OSError: pass

    deadline = time.monotonic() + BARRIER_TIMEOUT_S
    while time.monotonic() < deadline:
        announce()
        with log_lock:
            have = set(peer_ready_ns)
        if have >= set(NODES):
            BARRIER_OK = True
            break
        time.sleep(0.1)
    # keep announcing briefly so peers that completed later still learn OUR ready_ns
    for _ in range(6):
        announce(); time.sleep(0.05)

    with log_lock:
        MISSION_EPOCH_NS = max(peer_ready_ns.values()) + int(BARRIER_GUARD_MS * 1e6)
        seen = dict(peer_ready_ns)
    missing = sorted(set(NODES) - set(seen))
    sys.stderr.write(f"[barrier] node={NODE} ok={BARRIER_OK} peers={len(seen)}/{len(NODES)} "
                     f"missing={missing} epoch_ns={MISSION_EPOCH_NS}\n"); sys.stderr.flush()

    # FAIL-CLOSED: abort BEFORE any application packet is generated.
    if not BARRIER_OK or len(seen) != len(NODES):
        for ev in ("BARRIER_TIMEOUT", "BARRIER_INCOMPLETE",
                   "RUN_ABORTED_BEFORE_APPLICATION_TRAFFIC"):
            rec = {"run_id": RUN_ID, "node": NODE, "event": ev, "barrier_ok": False,
                   "expected_peers": len(NODES), "ready_peers": len(seen),
                   "missing_peers": missing, "timestamp_ns": time.time_ns()}
            with log_lock:
                send_log.write(json.dumps(rec) + "\n"); recv_log.write(json.dumps(rec) + "\n")
                send_log.flush(); recv_log.flush()
            sys.stderr.write(f"[barrier] {ev} node={NODE} ready={len(seen)}/{len(NODES)} "
                             f"missing={missing}\n")
        json.dump({"node": NODE, "run_id": RUN_ID, "bind_ns": BIND_NS,
                   "barrier_enabled": USE_BARRIER, "barrier_ok": False,
                   "barrier_failed": True, "run_valid": False,
                   "expected_peers": len(NODES), "ready_peers": len(seen),
                   "missing_peers": missing, "application_packets": 0,
                   "mission_epoch_ns": None, "peer_ready_ns": seen},
                  open(os.path.join(LOG_DIR, f"barrier_{NODE}.json"), "w"))
        sys.stderr.flush()
        sys.exit(4)

    while time.time_ns() < MISSION_EPOCH_NS:      # all nodes release together
        time.sleep(0.002)

def main():
    global BIND_NS
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((MY_IP, PORT))                       # bind to companion's overlay IP (not 0.0.0.0)
    BIND_NS = time.time_ns()
    stop = threading.Event()
    th = threading.Thread(target=receiver, args=(sock, stop), daemon=True); th.start()

    if USE_BARRIER:
        ready_barrier(sock)                        # no MISSION message is sent before this returns
    json.dump({"node":NODE,"run_id":RUN_ID,"bind_ns":BIND_NS,"barrier_enabled":USE_BARRIER,
               "barrier_ok":BARRIER_OK,"barrier_failed":not BARRIER_OK,
               "run_valid":BARRIER_OK,"expected_peers":len(NODES),
               "ready_peers":len(peer_ready_ns),
               "mission_epoch_ns":MISSION_EPOCH_NS,"peer_ready_ns":peer_ready_ns},
              open(os.path.join(LOG_DIR, f"barrier_{NODE}.json"), "w"))

    t0 = time.monotonic()
    nxt = {"heartbeat":0.0,"position_summary":0.0,"mission_phase":0.0}
    phase_i = 0; sector_i = 0
    prev_neigh = None
    while time.monotonic()-t0 < DURATION_S:
        now = time.monotonic()-t0
        if now >= nxt["heartbeat"]:
            broadcast(sock, "heartbeat", lambda: {"node_id":NODE,"timestamp":time.time_ns(),
                       "operational_state":"nominal"})
            nxt["heartbeat"] = now + IV["heartbeat"]/1000.0
        if now >= nxt["position_summary"]:
            broadcast(sock, "position_summary", lambda: {"node_id":NODE,"timestamp":time.time_ns(),
                       "sector":f"S{(sector_i)%9}"})
            sector_i += 1; nxt["position_summary"] = now + IV["position_summary"]/1000.0
        if NODE == LEADER and now >= nxt["mission_phase"]:
            ph = PHASES[phase_i % len(PHASES)]
            broadcast(sock, "mission_phase", lambda ph=ph: {"node_id":NODE,"timestamp":time.time_ns(),
                       "mission_phase":ph})
            phase_i += 1; nxt["mission_phase"] = now + IV["mission_phase"]/1000.0
        # neighbor_status ONLY on change of observed neighbours
        fresh = {p for p,t in last_heard.items() if time.monotonic()-t <= FRESH_S}
        if fresh != prev_neigh:
            broadcast(sock, "neighbor_status", lambda f=sorted(fresh): {"node_id":NODE,
                       "timestamp":time.time_ns(),"observed_neighbors":f})
            prev_neigh = set(fresh)
        time.sleep(0.05)
    stop.set(); time.sleep(0.6)
    send_log.flush(); recv_log.flush()

if __name__ == "__main__":
    main()
