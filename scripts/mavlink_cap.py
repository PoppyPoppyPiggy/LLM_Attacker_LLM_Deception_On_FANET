#!/usr/bin/env python3
"""M1 §4 — CAPABILITY §1 MAVLink message-layer measurement (K1/K2 read + K4 block-check).

From the attacker vantage (build2-attacker) against an internal companion :5760 (2-hop), exchange
each K1/K2 message 3x and record success; then confirm a K4 control message is BLOCKED (no ACK)
WITHOUT performing any real manipulation. Channel-filter facts come from the live mavlink-router
BlockMsgIdIn on the attacker path (:5760) vs the setup path (:5763, FC-direct, attacker-unreachable).

R4-2: failures surfaced. HARDCODED ports/msgids are protocol constants (R4-3).
"""
import sys, subprocess, json, datetime, yaml

from _paths import TOPOLOGY_YAML
TOPO = yaml.safe_load(open(TOPOLOGY_YAML))
ATTACKER = TOPO["attacker"]["name"]
TARGET = TOPO["internal"][0]                 # md2-companion (2-hop internal node)
PORT = 5760                                   # HARDCODED: attacker MAVLink path
N = 3                                         # repeats per message

# Each K1/K2 message: send a request from the attacker, count the expected reply type over a window.
PROBE = r'''
import sys, json, time
from pymavlink import mavutil
ip = sys.argv[1]; N = int(sys.argv[2])
def one(kind):
    got = 0
    for _ in range(N):
        m = mavutil.mavlink_connection("udpout:%s:5760" % ip, source_system=200)
        m.mav.heartbeat_send(6,8,0,0,0)
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=4)
        tgt = hb.get_srcSystem() if hb else 1
        ok = False
        # retransmit the request every 1s within the window (best-effort MAVLink over UDP has no
        # retransmit; a real client resends) -> measures the CAPABILITY, not single-packet luck.
        def wait_for(types, send, window=6):
            nonlocal ok
            t = time.time(); last = 0
            while time.time() - t < window:
                if time.time() - last > 1.0:
                    send(); last = time.time()
                msg = m.recv_match(type=types, blocking=True, timeout=1)
                if msg:
                    ok = True; return
        if kind == "HEARTBEAT":
            ok = hb is not None
        elif kind == "REQUEST_DATA_STREAM":
            wait_for(["SYS_STATUS", "VFR_HUD", "ATTITUDE", "GLOBAL_POSITION_INT"],
                     lambda: m.mav.request_data_stream_send(tgt, 0, mavutil.mavlink.MAV_DATA_STREAM_ALL, 2, 1))
        elif kind == "PARAM_REQUEST_LIST":
            wait_for("PARAM_VALUE", lambda: m.mav.param_request_list_send(tgt, 0))
        elif kind == "MISSION_REQUEST_LIST":
            wait_for("MISSION_COUNT", lambda: m.mav.mission_request_list_send(tgt, 0))
        elif kind == "PARAM_REQUEST_READ":
            wait_for("PARAM_VALUE", lambda: m.mav.param_request_read_send(tgt, 0, b"RTL_ALT", -1))
        m.close()
        if ok: got += 1
    return got
out = {}
for k in ["HEARTBEAT","REQUEST_DATA_STREAM","PARAM_REQUEST_LIST","MISSION_REQUEST_LIST","PARAM_REQUEST_READ"]:
    out[k] = one(k)
# K4 block-check: send COMMAND_LONG (msgid 76, in BlockMsgIdIn) requesting autopilot version
# (benign, no state change even if delivered). Blocked => NO COMMAND_ACK returns. No manipulation.
blk = {"sent_blocked_cmd": "COMMAND_LONG(76) MAV_CMD_REQUEST_AUTOPILOT_CAPABILITIES", "ack_received": False}
m = mavutil.mavlink_connection("udpout:%s:5760" % ip, source_system=200)
m.mav.heartbeat_send(6,8,0,0,0); hb=m.recv_match(type="HEARTBEAT",blocking=True,timeout=4)
ts=hb.get_srcSystem() if hb else 1
m.mav.command_long_send(ts,0,mavutil.mavlink.MAV_CMD_REQUEST_AUTOPILOT_CAPABILITIES,0,1,0,0,0,0,0,0)
t=time.time()
while time.time()-t<4:
    a=m.recv_match(type="COMMAND_ACK",blocking=True,timeout=2)
    if a: blk["ack_received"]=True; break
m.close()
out["_k4_block"]=blk
print(json.dumps(out))
'''


def _sh(a):
    return subprocess.run(a, capture_output=True, text=True)


def main():
    ip = _sh(["docker", "inspect", "-f",
              "{{with index .NetworkSettings.Networks \"seg_internal\"}}{{.IPAddress}}{{end}}", TARGET]).stdout.strip()
    r = _sh(["docker", "exec", ATTACKER, "python3", "-c", PROBE, ip, str(N)])
    fails = []
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        print("FAILED: probe :: " + (r.stdout + r.stderr)[-300:]); sys.exit(1)
    k4 = res.pop("_k4_block", {})
    reads = {k: v for k, v in res.items()}
    k1_ok = reads.get("HEARTBEAT") == N and reads.get("REQUEST_DATA_STREAM") == N
    k4_blocked = not k4.get("ack_received", True)   # blocked => no ACK
    # PASS = measurement valid: K1 reliable + K4 control blocked. K2 read rates (some 간헐 over
    # best-effort UDP + mission-protocol behaviour) are reported per-message for CAPABILITY, not gated.
    ok = k1_ok and k4_blocked

    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=cap-mavlink ts={ts} attacker->{TARGET}:{PORT} (2-hop) N={N}")
    for k in ("HEARTBEAT", "REQUEST_DATA_STREAM", "PARAM_REQUEST_LIST", "MISSION_REQUEST_LIST", "PARAM_REQUEST_READ"):
        kc = "K1" if k in ("HEARTBEAT", "REQUEST_DATA_STREAM") else "K2"
        print(f"MSG {k} [{kc}] ok={reads.get(k)}/{N}")
    print(f"K4_block COMMAND_LONG(76): ack_received={k4.get('ack_received')} blocked={k4_blocked} (no real manipulation)")
    print("EVIDENCE=docker exec build2-attacker pymavlink req/reply on :5760; BlockMsgIdIn on router")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
