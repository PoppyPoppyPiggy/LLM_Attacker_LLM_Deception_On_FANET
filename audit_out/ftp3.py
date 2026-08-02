import sys, time, json, struct
from pymavlink import mavutil
ip=sys.argv[1]; path=sys.argv[2] if len(sys.argv)>2 else '/'
m=mavutil.mavlink_connection('tcp:%s:5760'%ip, source_system=250)
tgt=None; t=time.time()
while time.time()-t<10:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
    if hb and hb.get_srcSystem() not in (255,0): tgt=hb.get_srcSystem(); break
OP_LIST=3
def send_list(path, offset, seq):
    data=path.encode()+b'\x00'
    hdr=struct.pack('<HBBBBBB', seq&0xffff, 0, OP_LIST, len(data), 0, 0, 0)
    payload=hdr+struct.pack('<I',offset)+data
    payload=payload+b'\x00'*(251-len(payload))
    m.mav.file_transfer_protocol_send(0, tgt, 1, bytearray(payload[:251]))
entries=[]; seq=0; offset=0; nak=None; resp=False; raw_naks=[]
send_list(path,0,seq); t=time.time()
while time.time()-t<10:
    msg=m.recv_match(type='FILE_TRANSFER_PROTOCOL',blocking=True,timeout=2)
    if not msg: continue
    p=bytes(msg.payload)
    rseq,session,opcode,size,req_op,burst,pad=struct.unpack('<HBBBBBB',p[:8])
    body=p[12:12+size]; resp=True
    if opcode==128:
        if size==0: break
        for tok in body.split(b'\x00'):
            if tok: entries.append(tok.decode(errors='ignore'))
        offset+=len(entries); seq+=1; send_list(path,offset,seq); t=time.time()
    elif opcode==129:
        raw_naks.append(list(body)); nak=body[0] if body else None; break
m.close()
print(json.dumps({'ip':ip,'path':path,'responded':resp,'nak':nak,'raw_nak':raw_naks,'entries':entries}))
