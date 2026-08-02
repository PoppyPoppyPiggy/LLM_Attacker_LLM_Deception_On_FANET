import sys, socket, time, json
from pymavlink import mavutil
targets=[('md1','10.31.250.5'),('md2','10.31.250.3'),('md3','10.31.250.4'),
         ('md4','10.31.250.7'),('hd1','10.31.250.6')]
res=[]
for name,ip in targets:
    row={'name':name,'ip':ip}
    for p in (5760,5762,5763):
        s=socket.socket(); s.settimeout(2.0); ok=False
        try: s.connect((ip,p)); ok=True
        except Exception as e: row['%d_err'%p]=type(e).__name__
        s.close(); row['tcp_%d'%p]=ok
    hb=None
    if row.get('tcp_5760'):
        try:
            m=mavutil.mavlink_connection('tcp:%s:5760'%ip)
            t=time.time()
            while time.time()-t<6:
                h=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
                if h and h.get_srcSystem() not in (255,0): hb=h.get_srcSystem(); break
            m.close()
        except Exception as e: row['hb_err']=str(e)[:60]
    row['fc_sysid_via_5760']=hb
    res.append(row)
print(json.dumps(res,indent=0))
