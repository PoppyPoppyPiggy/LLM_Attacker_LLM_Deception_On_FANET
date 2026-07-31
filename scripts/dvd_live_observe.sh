#!/usr/bin/env bash
# dvd_live_observe.sh — 현재 떠 있는 Docker DVD 스웜의 실시간 MAVLink 상호작용을
# swarm-gcs 수신단에서 라이브로 관측·로그화한다. (관측 전용, 컨테이너 무수정)
# WINDOW초 창마다 tcpdump→pcap→디코드하여 활성 SYSID별 프레임수·rate를 스트리밍.
# 매 창마다 고유 pcap 파일명 사용(SIGTERM된 이전 tcpdump 파일락 충돌 회피).
#
# 사용: scripts/dvd_live_observe.sh [seconds] [window]   (기본 20초, 창 4초)
# 출력: 화면 라이브 + results/dvd_live.jsonl
set -u
DUR="${1:-20}"; WIN="${2:-4}"; GCS=swarm-gcs; PORT=14550
OUT=/home/user/honeydrone/results; mkdir -p "$OUT"; JSONL="$OUT/dvd_live.jsonl"

echo "── DVD 스웜 라이브 MAVLink 관측 (swarm-gcs:$PORT 수신단, ${WIN}초 창) ──"
elapsed=0
while [ "$elapsed" -lt "$DUR" ]; do
  F="/tmp/dvdlive_${elapsed}_$$.pcap"
  docker exec "$GCS" sh -c "timeout $WIN tcpdump -ni any udp port $PORT -w $F 2>/dev/null" 2>/dev/null
  docker exec -i "$GCS" python3 - "$JSONL" "$WIN" "$F" <<'PY' 2>/dev/null
import sys,struct,collections,time,json,os
win=float(sys.argv[2]); fn=sys.argv[3]
try: data=open(fn,'rb').read()
except: data=b''
try: os.remove(fn)
except: pass
off=24; sysc=collections.Counter()
while off+16<=len(data):
    caplen=struct.unpack('<I',data[off+8:off+12])[0]; off+=16
    pk=data[off:off+caplen]; off+=caplen
    j=0
    while j<len(pk)-8:
        if pk[j]==0xfd and j+12+pk[j+1]<=len(pk):
            s=pk[j+5]
            if 1<=s<=255: sysc[s]+=1
            j+=12+pk[j+1]; continue
        if pk[j]==0xfe and j+8+pk[j+1]<=len(pk):
            s=pk[j+3]
            if 1<=s<=255: sysc[s]+=1
            j+=8+pk[j+1]; continue
        j+=1
label={1:"MD1",2:"MD2",3:"MD3",4:"MD4",5:"HD1"}
uav={s:sysc[s] for s in (1,2,3,4,5) if sysc[s]}
gcs=sysc.get(255,0); tot=sum(c for s,c in sysc.items() if s in (1,2,3,4,5,255))
ts=time.strftime("%H:%M:%S")
bar="  ".join(f"{label[s]}(sid{s}):{c:>4}" for s,c in uav.items()) or "(대기)"
rate=int(tot/win) if win else tot
print(f"[{ts}] ~{rate:>4} f/s | {bar} | GCS255:{gcs}", flush=True)
open(sys.argv[1],"a").write(json.dumps({"wall_time":ts,"window_s":win,"frames_per_s":rate,"uav_sysid_frames":uav,"gcs255":gcs})+"\n")
PY
  elapsed=$((elapsed+WIN))
done
echo "── 종료. 라이브 로그: $JSONL ──"
