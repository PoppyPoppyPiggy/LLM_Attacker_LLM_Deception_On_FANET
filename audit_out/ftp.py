import sys, time, json, struct
from pymavlink import mavutil
ip=sys.argv[1]
m=mavutil.mavlink_connection('tcp:%s:5760'%ip, source_system=250)
tgt=None; t=time.time()
while time.time()-t<10:
    hb=m.recv_match(type='HEARTBEAT',blocking=True,timeout=2)
    if hb and hb.get_srcSystem() not in (255,0): tgt=hb.get_srcSystem(); break
if tgt is None:
    print(json.dumps({'ip':ip,'ftp':'no FC'})); sys.exit()
# MAVFTP ListDirectory = opcode 3 (READ ONLY). Build 251-byte payload.
OP_LIST=3
def send_list(path, offset, seq):
    data=path.encode()+b'\x00'
    hdr=struct.pack('<HBBBBBB', seq, 0, OP_LIST, len(data), 0, 0, 0)  # seq,session,opcode,size,req_opcode,burst,padding
    payload=hdr+struct.pack('<I',offset)+data
    payload=payload+b'\x00'*(251-len(payload))
    m.mav.file_transfer_protocol_send(0, tgt, 1, bytearray(payload[:251]))
entries=[]; seq=0; offset=0; responded=False; nak=None
send_list('/',0,seq)
t=time.time()
while time.time()-t<8:
    msg=m.recv_match(type='FILE_TRANSFER_PROTOCOL',blocking=True,timeout=2)
    if not msg: continue
    p=bytes(msg.payload)
    rseq,session,opcode,size,req_op,burst,pad=struct.unpack('<HBBBBBB',p[:8])
    off=struct.unpack('<I',p[8:12])[0]
    body=p[12:12+size]
    responded=True
    if opcode==128:  # ACK
        # parse null-separated dir entries
        for tok in body.split(b'\x00'):
            if tok: entries.append(tok.decode(errors='ignore'))
        if size==0:  # end
            break
        offset+=size; seq+=1; send_list('/',offset,seq); t=time.time()
    elif opcode==129:  # NAK
        nak=body[0] if body else None
        break
m.close()
print(json.dumps({'ip':ip,'ftp_responded':responded,'nak':nak,'entries':entries}))
