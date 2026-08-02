import sys, time, json
from pymavlink import mavutil
ip=sys.argv[1]
m=mavutil.mavlink_connection('tcp:%s:5760'%ip)
t=time.time(); got=None
while time.time()-t<10:
    msg=m.recv_match(type='AUTOPILOT_VERSION',blocking=True,timeout=2)
    if msg:
        got={'flight_sw_version':msg.flight_sw_version,'board_version':msg.board_version,
             'vendor_id':msg.vendor_id,'product_id':msg.product_id,
             'uid':msg.uid,'capabilities':msg.capabilities}
        break
m.close()
print(json.dumps({'ip':ip,'autopilot_version':got}))
