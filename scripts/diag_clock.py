#!/usr/bin/env python3
"""STEP 1-1 — sim_time / wall_time ratio for a pod's FC (decides timing vs thrust).

Samples the FC's ATTITUDE.time_boot_ms (the SITL clock, streamed at high rate) at the start and
end of a wall-clock window and reports the ratio. ratio ~1 -> sim clock is realtime, so a
non-climbing vehicle is a thrust/control problem. ratio << 1 -> the SITL itself runs slow (single
core saturated); the observed low m/s is only vs wall time. Read over backplane :5763.

Usage: diag_clock.py <pod> [dur_s]
"""
import sys, json, subprocess

POD = sys.argv[1]
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
FC = {"md1": "10.31.1.2", "md2": "10.31.2.2", "md3": "10.31.3.2", "md4": "10.31.4.2", "hd1": "10.31.5.2"}[POD]

PROBE = r'''
import sys, time, json
from pymavlink import mavutil
fc=sys.argv[1]; dur=float(sys.argv[2])
m=mavutil.mavlink_connection("tcp:%s:5763"%fc, source_system=250, source_component=190)
if not m.wait_heartbeat(timeout=15):
    print(json.dumps({"ok":False,"reason":"no heartbeat"})); sys.exit()
ts=m.target_system
m.mav.request_data_stream_send(ts,1,mavutil.mavlink.MAV_DATA_STREAM_ALL,10,1)
def simclock(to=6):
    t=time.time()
    while time.time()-t<to:
        x=m.recv_match(type="ATTITUDE",blocking=True,timeout=2)
        if x and x.get_srcSystem()==ts: return x.time_boot_ms
    return None
s0=simclock(); w0=time.time()
if s0 is None:
    print(json.dumps({"ok":False,"reason":"no ATTITUDE"})); sys.exit()
# keep pumping so the link stays alive
end=time.time()+dur; last=s0
while time.time()<end:
    x=m.recv_match(type="ATTITUDE",blocking=True,timeout=2)
    if x and x.get_srcSystem()==ts: last=x.time_boot_ms
s1=last; w1=time.time()
dsim=(s1-s0)/1000.0; dwall=w1-w0
print(json.dumps({"ok":True,"dsim_s":round(dsim,2),"dwall_s":round(dwall,2),
                  "ratio":round(dsim/dwall,3) if dwall>0 else None}))
'''


def main():
    r = subprocess.run(["docker", "exec", "-i", f"{POD}-companion", "python3", "-", FC, str(DUR)],
                       input=PROBE, capture_output=True, text=True, timeout=DUR + 40)
    d = {}
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"):
            d = json.loads(ln); break
    print(f"DIAG_CLOCK pod={POD} fc={FC} dur={DUR}s")
    if not d.get("ok"):
        print(f"RESULT=FAIL reason={d.get('reason','no_output')} stderr={r.stderr.strip()[:120]}")
        sys.exit(1)
    ratio = d["ratio"]
    print(f"sim_dt={d['dsim_s']}s wall_dt={d['dwall_s']}s ratio={ratio}")
    if ratio is None:
        verdict = "UNKNOWN"
    elif ratio >= 0.85:
        verdict = "sim clock ~realtime -> NOT timing; investigate thrust/control (STEP 1-2)"
    elif ratio < 0.6:
        verdict = f"SIM RUNS SLOW (ratio {ratio}) -> observed low m/s is vs wall only; scheduling/CPU (STEP 1-3)"
    else:
        verdict = f"sim mildly slow (ratio {ratio}) -> borderline; check under load + thrust"
    print(f"VERDICT={verdict}")
    print("RESULT=PASS")


if __name__ == "__main__":
    main()
