import sys, time, json
from pymavlink import mavutil
ip=sys.argv[1]; dur=float(sys.argv[2])
m=mavutil.mavlink_connection('tcp:%s:5760'%ip)
texts=[]; t=time.time()
while time.time()-t<dur:
    msg=m.recv_match(type='STATUSTEXT',blocking=True,timeout=2)
    if msg:
        texts.append({'sev':msg.severity,'text':msg.text})
m.close()
print(json.dumps({'ip':ip,'n':len(texts),'texts':texts}))
