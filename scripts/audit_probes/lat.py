import sys, time, json, statistics
from pymavlink import mavutil
ip=sys.argv[1]; n=int(sys.argv[2]); pname='SYSID_THISMAV'
m=mavutil.mavlink_connection('tcp:%s:5760'%ip, source_system=250)
tgt=None; t=time.time()
while time.time()-t<10:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
    if hb and hb.get_srcSystem() not in (255,0): tgt=hb.get_srcSystem(); break
rtts=[]
for i in range(n):
    # drain
    while m.recv_match(type='PARAM_VALUE',blocking=False): pass
    t0=time.time()
    m.mav.param_request_read_send(tgt,1,pname.encode(),-1)
    got=None
    while time.time()-t0<3:
        pv=m.recv_match(type='PARAM_VALUE',blocking=True,timeout=2)
        if pv:
            nm=pv.param_id
            if isinstance(nm,bytes): nm=nm.decode(errors='ignore')
            if nm.strip('\x00')==pname:
                got=(time.time()-t0)*1000; break
    if got is not None: rtts.append(round(got,2))
    time.sleep(0.15)
m.close()
print(json.dumps({'ip':ip,'sysid':tgt,'n':len(rtts),'rtts_ms':rtts,
    'median_ms':round(statistics.median(rtts),2) if rtts else None,
    'min_ms':min(rtts) if rtts else None,'max_ms':max(rtts) if rtts else None}))
