import sys, time, json
from pymavlink import mavutil
ip=sys.argv[1]
m=mavutil.mavlink_connection('tcp:%s:5760'%ip)
beats=[]; t=time.time()
while len(beats)<10 and time.time()-t<15:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=3)
    if hb:
        beats.append({'sysid':hb.get_srcSystem(),'compid':hb.get_srcComponent(),
            'type':hb.type,'autopilot':hb.autopilot,'base_mode':hb.base_mode,
            'custom_mode':hb.custom_mode,'system_status':hb.system_status,
            'mavlink_version':hb.mavlink_version})
m.close()
print(json.dumps({'ip':ip,'n':len(beats),'beats':beats}))
