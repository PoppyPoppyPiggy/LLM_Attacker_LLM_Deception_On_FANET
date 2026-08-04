import sys, time, json
from pymavlink import mavutil
ip=sys.argv[1]; cap=int(sys.argv[2]); dur=float(sys.argv[3])
m=mavutil.mavlink_connection('tcp:%s:5760'%ip, source_system=250)
tgt=None; t=time.time()
while time.time()-t<10:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
    if hb and hb.get_srcSystem() not in (255,0):
        tgt=hb.get_srcSystem(); break
if tgt is None:
    print(json.dumps({'ip':ip,'reason':'no FC','params':{}})); m.close(); sys.exit()
m.mav.param_request_list_send(tgt,1)
seen={}; total=None; t=time.time()
while time.time()-t<dur and len(seen)<cap:
    pv=m.recv_match(type='PARAM_VALUE',blocking=True,timeout=3)
    if pv:
        n=pv.param_id
        if isinstance(n,bytes): n=n.decode(errors='ignore')
        n=n.strip('\x00')
        total=pv.param_count
        if n: seen[n]=round(float(pv.param_value),5)
m.close()
print(json.dumps({'ip':ip,'sysid':tgt,'param_total_reported':total,'param_received':len(seen),'params':seen}))
