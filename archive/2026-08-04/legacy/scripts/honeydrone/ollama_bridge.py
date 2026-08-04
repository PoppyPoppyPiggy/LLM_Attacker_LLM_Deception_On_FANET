#!/usr/bin/env python3
"""Reversible host-side forwarder: 0.0.0.0:11435 -> 127.0.0.1:11434 (ollama).
Lets the hd1 honeydrone container reach the host Ollama via the docker bridge
gateway. Plain TCP splice; no dependency. Stop by killing the process."""
import socket, threading, sys
LISTEN=("0.0.0.0",11435); DEST=("127.0.0.1",11434)
def pipe(a,b):
    try:
        while True:
            d=a.recv(65536)
            if not d: break
            b.sendall(d)
    except Exception: pass
    finally:
        for s in (a,b):
            try: s.shutdown(socket.SHUT_RDWR)
            except Exception: pass
def handle(c):
    try:
        u=socket.create_connection(DEST,timeout=10)
    except Exception:
        c.close(); return
    threading.Thread(target=pipe,args=(c,u),daemon=True).start()
    threading.Thread(target=pipe,args=(u,c),daemon=True).start()
s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(LISTEN); s.listen(64)
sys.stderr.write("ollama_bridge up 0.0.0.0:11435->127.0.0.1:11434\n"); sys.stderr.flush()
while True:
    c,_=s.accept(); threading.Thread(target=handle,args=(c,),daemon=True).start()
