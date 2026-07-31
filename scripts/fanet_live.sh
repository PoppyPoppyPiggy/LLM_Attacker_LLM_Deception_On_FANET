#!/usr/bin/env bash
# fanet_live.sh — FANET GCS-상호작용 라이브 로그 데모.
# results/fanet_run.vec(실제 OMNeT 시뮬 타임스탬프)에서 GCS<->드론 UDP 송·수신과
# AODV 경로탐색(ARP) 이벤트를 뽑아 '시간순'으로 재생(스트리밍)한다.
# 배치 요약(PDR)만이 아니라 시간에 따른 FANET 동작을 눈으로 보게 하는 용도.
#
# 사용: scripts/fanet_live.sh [speed]      speed=실시간 배속(기본 8 = 8배속)
#   먼저 scripts/fanet_measure.sh 로 results/fanet_run.vec 를 만들어 둘 것.
# 출력: 화면 스트림 + results/fanet_timeline.jsonl
set -u
SPEED="${1:-8}"
REPO=/home/user/honeydrone
VEC="$REPO/results/fanet_run.vec"
OUT="$REPO/results"
[ -f "$VEC" ] || { echo "no $VEC — run scripts/fanet_measure.sh first"; exit 1; }
source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1

# GCS/드론의 udp 송·수신 + MD ARP 경로탐색 벡터만 CSV로 추출
opp_scavetool export -T v \
  -f '(module=~"*.udp" and (name=~"packetSent:vector*" or name=~"packetReceived:vector*")) or name=~"arpRequestSent:vector*"' \
  -F CSV-R -o /tmp/fanet_tl.csv "$VEC" 2>/dev/null

python3 - /tmp/fanet_tl.csv "$OUT/fanet_timeline.jsonl" "$SPEED" <<'PY'
import sys, csv, json, time
src, out, speed = sys.argv[1], sys.argv[2], float(sys.argv[3])

events=[]  # (t, node, kind, bytes)
with open(src) as f:
    r=csv.DictReader(f)
    tcol = 'vectime' if 'vectime' in r.fieldnames else None
    vcol = 'vecvalue' if 'vecvalue' in r.fieldnames else None
    for row in r:
        mod=row.get('module',''); name=row.get('name','')
        if not tcol or not row.get(tcol): continue
        times=row[tcol].split(); vals=(row.get(vcol,'') or '').split()
        node=mod.split('.')[1] if '.' in mod else mod   # FanetT3Network.<NODE>.<...>
        if 'arpRequestSent' in name: kind='ROUTE_DISCOVERY(ARP)'
        elif 'packetSent' in name:   kind='TX'
        else:                        kind='RX'
        for i,ts in enumerate(times):
            try: t=float(ts)
            except: continue
            b=vals[i] if i<len(vals) else ''
            events.append((t,node,kind,b))
events.sort(key=lambda e:e[0])

# 아이콘/설명
def line(t,node,kind,b):
    if kind=='TX':
        arrow = f"{node:<3} ▶─────  송신 (uplink/mesh)   {b}B"
    elif kind=='RX':
        arrow = f"{node:<3}  ─────◀ 수신                 {b}B"
    else:
        arrow = f"{node:<3} ??????  AODV 경로탐색(RREQ/ARP)"
    tag = "  ⟵ GCS 상호작용" if node=='GCS' else ""
    return f"[t={t:7.3f}s] {arrow}{tag}"

print(f"── FANET 라이브 재생 (배속 x{speed:.0f}, 실제 시뮬 타임스탬프) ──")
print(f"   총 이벤트 {len(events)}개  |  GCS 관련 {sum(1 for e in events if e[1]=='GCS')}개\n")
of=open(out,"w")
prev=None
for (t,node,kind,b) in events:
    if prev is not None:
        d=(t-prev)/speed
        if d>0: time.sleep(min(d,1.5))   # 배속 재생, 한 스텝 최대 1.5s로 캡
    prev=t
    print(line(t,node,kind,b), flush=True)
    of.write(json.dumps({"relative_time_ms":round(t*1000,3),"source_node":node,
                         "event":kind,"packet_size":b})+"\n")
of.close()
print(f"\n── 끝. 타임라인 저장: {out} ──")
PY
