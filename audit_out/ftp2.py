import sys, time, json, struct
from pymavlink import mavutil
ip=sys.argv[1]; path=sys.argv[2] if len(sys.argv)>2 else '/'
m=mavutil.mavlink_connection('tcp:%s:5760'%ip, source_system=250)
tgt=None; t=time.time()
while time.time()-t<10:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
    if hb and hb.get_srcSystem() not in (255,0): tgt=hb.get_srcSystem(); break
OP_LIST=3
def send_list(path, offset, seq, incl_null):
    data=path.encode()+(b'\x00' if incl_null else b'')
    hdr=struct.pack('<HBBBBBB', seq, 0, OP_LIST, len(data), 0, 0, 0)
    payload=hdr+struct.pack('<I',offset)+data
    payload=payload+b'\x00'*(251-len(payload))
    m.mav.file_transfer_protocol_send(0, tgt, 0, bytearray(payload[:251]))
results={}
for label,incl in (('with_null',True),('no_null',False)):
    entries=[]; seq=0; offset=0; nak=None; resp=False
    send_list(path,0,seq,incl); t=time.time()
    while time.time()-t<8:
        msg=m.recv_match(type='FILE_TRANSFER_PROTOCOL',blocking=True,timeout=2)
        if not msg: continue
        p=bytes(msg.payload)
        rseq,session,opcode,size,req_op,burst,pad=struct.unpack('<HBBBBBB',p[:8])
        body=p[12:12+size]; resp=True
        if opcode==128:
            if size==0: break
            for tok in body.split(b'\x00'):
                if tok: entries.append(tok.decode(errors='ignore'))
            offset+=size; seq+=1; send_list(path,offset,seq,incl); t=time.time()
        elif opcode==129:
            nak=body[0] if body else None; break
    results[label]={'responded':resp,'nak':nak,'entries':entries}
    if entries: break
m.close()
print(json.dumps({'ip':ip,'path':path,'results':results}))
