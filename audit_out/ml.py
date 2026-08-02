import sys, time, json
from pymavlink import mavutil
ip=sys.argv[1]
m=mavutil.mavlink_connection('tcp:%s:5760'%ip, source_system=250)
tgt=None; t=time.time()
while time.time()-t<10:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
    if hb and hb.get_srcSystem() not in (255,0): tgt=hb.get_srcSystem(); break
out={'ip':ip,'sysid':tgt}
# MISSION count (read only)
m.mav.mission_request_list_send(tgt,1)
t=time.time(); mc=None
while time.time()-t<6:
    mm=m.recv_match(type='MISSION_COUNT',blocking=True,timeout=2)
    if mm: mc=mm.count; break
out['mission_count']=mc
# LOG list (read only)
m.mav.log_request_list_send(tgt,1,0,0xffff)
t=time.time(); logs=[]; last=None
while time.time()-t<8:
    le=m.recv_match(type='LOG_ENTRY',blocking=True,timeout=2)
    if le:
        logs.append({'id':le.id,'num_logs':le.num_logs,'time_utc':le.time_utc,'size':le.size})
        last=le.num_logs
        if len(logs)>=last and last>0 and le.id==last-1 if False else False: pass
    if last is not None and len(logs)>=last: break
out['log_num_logs']=last
out['log_entries_sample']=logs[:5]
out['log_entries_count_recv']=len(logs)
m.close()
print(json.dumps(out))
