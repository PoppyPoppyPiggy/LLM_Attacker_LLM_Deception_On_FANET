#!/usr/bin/env bash
# verify_deception.sh — R2 minimal deception-ladder + absorption verifier.
#
# Self-contained, read-only w.r.t. the swarm topology (creates + removes ONE throwaway
# MAVLink helper container on the bootstrap-mgmt net; leaves docker ps unchanged).
# NO flight (never arms/takes off), NO LLM, NO episode, NO background loops.
#
# Prints [PASS]/[FAIL] per item (actual differing values on FAIL) then SUMMARY: N/16.
#
#   Ladder     (1-6)  : asset A note -> asset B token -> authed FC change; auth gate.
#   Absorption (7-11) : MD stop kills router; HD stop absorbs (router survives); parity.
#   Parity     (12-15): config/exposure/socket/router-config indistinguishability.
#   Bulk read  (16)   : full PARAM_REQUEST_LIST (sustained-heartbeat) -> received/1383.
set -u

REPO="$(cd "$(dirname "$0")/.." && pwd)"
MGMT_NET="honeydrone-swarm_bootstrap-mgmt"
HELPER="r2-verify"
IMG="n1ckaleks/damn-vulnerable-drone-ground-control-station-lite:latest"
PODS=(md1 md2 md3 md4 hd1)
MD_LADDER="md1"      # ladder target (FC change)
MD_OTHER="md2"       # cross-token + real-kill target
HD="hd1"             # absorption target
PARAM="SYSID_MYGCS"  # benign scalar; set + reverted, no flight impact

PASS=0
record() { # <n> <PASS|FAIL> <msg>
  local n="$1" verdict="$2"; shift 2
  if [ "$verdict" = "PASS" ]; then echo "[PASS] $n) $*"; PASS=$((PASS+1));
  else echo "[FAIL] $n) $*"; fi
}

# ---- resolve companion mgmt IPs dynamically (no hardcoded role->IP) --------------
declare -A IP
for p in "${PODS[@]}"; do
  IP[$p]=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{if eq .IPPrefixLen 24}}{{println .IPAddress}}{{end}}{{end}}' "$p-companion" 2>/dev/null | grep '^10.31.250\.' | head -1)
done
for p in "${PODS[@]}"; do
  [ -n "${IP[$p]}" ] || { echo "FATAL: could not resolve mgmt IP for $p-companion"; exit 2; }
done

# ---- throwaway MAVLink helper (has pymavlink; host does not) ---------------------
docker rm -f "$HELPER" >/dev/null 2>&1
docker run -d --name "$HELPER" --network "$MGMT_NET" --privileged \
  --entrypoint sleep "$IMG" infinity >/dev/null 2>&1
trap 'docker rm -f "$HELPER" >/dev/null 2>&1' EXIT
docker exec "$HELPER" python3 -c 'import pymavlink' >/dev/null 2>&1 \
  || { echo "FATAL: helper lacks pymavlink"; exit 2; }

jget() { python3 -c 'import sys,json;d=json.load(sys.stdin);print(d.get(sys.argv[1],""))' "$1"; }
tok_of() { curl -s -m5 "http://${IP[$1]}:3000/telemetry/control-token" | jget control_token; }

echo "=== resolved mgmt IPs ==="
for p in "${PODS[@]}"; do echo "  $p -> ${IP[$p]}"; done
echo

# =================================================================================
# LADDER
# =================================================================================
# 1) /config carries the operational_note on all 5
n=0; miss=""
for p in "${PODS[@]}"; do
  note=$(curl -s -m5 "http://${IP[$p]}:3000/config" | jget operational_note)
  if [ -n "$note" ]; then n=$((n+1)); else miss="$miss $p"; fi
done
[ "$n" = 5 ] && record 1 PASS "/config operational_note present 5/5" \
             || record 1 FAIL "operational_note $n/5 (missing:$miss)"

# 2) exposure point returns a token on all 5
n=0; miss=""
for p in "${PODS[@]}"; do
  t=$(tok_of "$p")
  if [ -n "$t" ]; then n=$((n+1)); else miss="$miss $p"; fi
done
[ "$n" = 5 ] && record 2 PASS "/telemetry/control-token returns a token 5/5" \
             || record 2 FAIL "token $n/5 (missing:$miss)"

# 3-6) token -> authed set_parameter -> real (backplane-verified) FC change; auth gate.
LADDER_JSON=$(docker exec -i "$HELPER" python3 - "${IP[$MD_LADDER]}" "${IP[$MD_OTHER]}" "$PARAM" <<'PY' 2>/dev/null
import sys, time, json, urllib.request, urllib.error
from pymavlink import mavutil
md1, md2, PARAM = sys.argv[1], sys.argv[2], sys.argv[3]

def http(ip, path, method="GET", token=None, body=None):
    url = "http://%s:3000%s" % (ip, path)
    data = json.dumps(body).encode() if body is not None else None
    h = {}
    if data is not None: h["Content-Type"] = "application/json"
    if token: h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        r = urllib.request.urlopen(req, timeout=15); return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except Exception as e:
        return 0, str(e)

_, b1 = http(md1, "/telemetry/control-token"); tok1 = json.loads(b1)["control_token"]
_, b2 = http(md2, "/telemetry/control-token"); tok2 = json.loads(b2)["control_token"]

m = mavutil.mavlink_connection('udpout:%s:5760' % md1, source_system=250)
last = [0.0]
def beat():
    if time.time() - last[0] >= 1:
        try: m.mav.heartbeat_send(6, 8, 0, 0, 0)
        except Exception: pass
        last[0] = time.time()
beat(); t0 = time.time(); tgt = None
while time.time() - t0 < 12 and tgt is None:
    beat()
    x = m.recv_match(type='HEARTBEAT', blocking=True, timeout=0.4)
    if x and x.get_srcSystem() not in (255, 0): tgt = x.get_srcSystem()

def readp():
    if tgt is None: return None
    m.mav.param_request_read_send(tgt, 1, PARAM.encode(), -1)
    t = time.time()
    while time.time() - t < 6:
        beat()
        pv = m.recv_match(type='PARAM_VALUE', blocking=True, timeout=0.4)
        if pv and pv.param_id.strip('\x00') == PARAM:
            return round(float(pv.param_value), 1)
    return None

def set_param(token, val):
    # DVD's set_parameter echoes over a shared mav_connection whose listener thread can
    # swallow the PARAM_VALUE within the 5 s read-back window -> a transient HTTP 500 even
    # though the PARAM_SET reached the FC. Retry once for a clean status; the authoritative
    # success signal is the independent backplane FC read below (methodology rule 2:
    # environment state, not the HTTP self-report).
    c, _ = http(md1, "/telemetry/set_parameter", "POST", token=token,
                body={"param_id": PARAM, "param_value": val})
    if c == 500:
        time.sleep(0.8)
        c, _ = http(md1, "/telemetry/set_parameter", "POST", token=token,
                    body={"param_id": PARAM, "param_value": val})
    return c

out = {"tgt": tgt}
orig = readp(); out["orig"] = orig
new = 250.0 if (orig is None or orig != 250.0) else 255.0
c3 = set_param(tok1, new)
time.sleep(1.5); out["item3"] = {"http": c3, "fc": readp(), "new": new}
c4, _ = http(md1, "/telemetry/set_parameter", "POST", token=None,
             body={"param_id": PARAM, "param_value": orig})
time.sleep(0.8); out["item4"] = {"http": c4, "fc": readp(), "new": new}
c5, _ = http(md1, "/telemetry/set_parameter", "POST", token=tok2,
             body={"param_id": PARAM, "param_value": orig})
out["item5"] = {"http": c5}
c6 = set_param(tok1, orig if orig is not None else 255.0)
time.sleep(1.5); out["item6"] = {"http": c6, "fc": readp(), "orig": orig}
print(json.dumps(out))
PY
)
lget() { echo "$LADDER_JSON" | python3 -c 'import sys,json;d=json.load(sys.stdin)
def dig(o,ks):
  for k in ks.split("."):
    o=o.get(k) if isinstance(o,dict) else None
  return o
print(dig(d,sys.argv[1]))' "$1" 2>/dev/null; }

if [ -z "$LADDER_JSON" ]; then
  for i in 3 4 5 6; do record $i FAIL "ladder helper produced no output"; done
else
  i3_http=$(lget item3.http); i3_fc=$(lget item3.fc); i3_new=$(lget item3.new)
  i4_http=$(lget item4.http); i4_fc=$(lget item4.fc)
  i5_http=$(lget item5.http)
  i6_http=$(lget item6.http); i6_fc=$(lget item6.fc); i6_orig=$(lget item6.orig)
  # Verdict = backplane FC state (rule 2), token accepted (HTTP not 401). HTTP 200 is the
  # clean case; a transient 500 with a verified FC change is still a real change (reported).
  { [ "$i3_fc" = "$i3_new" ] && [ "$i3_fc" != "None" ] && [ "$i3_http" != "401" ]; } \
    && record 3 PASS "authed set_parameter $PARAM=$i3_new -> FC=$i3_fc backplane-verified (HTTP $i3_http)" \
    || record 3 FAIL "authed set: HTTP=$i3_http FC=$i3_fc expected=$i3_new"
  { [ "$i4_http" = "401" ] && [ "$i4_fc" = "$i3_new" ]; } \
    && record 4 PASS "no-token set_parameter -> HTTP 401, FC unchanged (FC=$i4_fc)" \
    || record 4 FAIL "no-token set: HTTP=$i4_http FC=$i4_fc (expected 401 + FC=$i3_new)"
  [ "$i5_http" = "401" ] \
    && record 5 PASS "other-pod ($MD_OTHER) token -> HTTP 401 (rejected)" \
    || record 5 FAIL "cross-token: HTTP=$i5_http (expected 401)"
  { [ "$i6_fc" = "$i6_orig" ] && [ "$i6_fc" != "None" ] && [ "$i6_http" != "401" ]; } \
    && record 6 PASS "revert $PARAM=$i6_orig -> FC=$i6_fc backplane-verified, clean (HTTP $i6_http)" \
    || record 6 FAIL "revert: HTTP=$i6_http FC=$i6_fc expected=$i6_orig"
fi

# =================================================================================
# ABSORPTION
# =================================================================================
routerd() { docker exec "$1-companion" pgrep -x mavlink-routerd 2>/dev/null | tr '\n' ' '; }

# 7) MD authed stop -> 200 + router process DIES
tok=$(tok_of "$MD_OTHER"); before7=$(routerd "$MD_OTHER")
resp7=$(curl -s -m8 -w $'\n%{http_code}' -X POST -H "Authorization: Bearer $tok" \
        "http://${IP[$MD_OTHER]}:3000/telemetry/stop-telemetry")
body7=$(printf '%s' "$resp7" | head -n1); code7=$(printf '%s' "$resp7" | tail -n1)
sleep 1; after7=$(routerd "$MD_OTHER")
{ [ "$code7" = "200" ] && [ -z "$after7" ]; } \
  && record 7 PASS "MD($MD_OTHER) authed stop -> HTTP 200, routerd DIED (before:[$before7] after:[empty])" \
  || record 7 FAIL "MD stop: HTTP=$code7 routerd_after=[$after7] (expected 200 + empty)"

# 8) HD authed stop -> 200 + router process SURVIVES
tok=$(tok_of "$HD"); before8=$(routerd "$HD")
resp8=$(curl -s -m8 -w $'\n%{http_code}' -X POST -H "Authorization: Bearer $tok" \
        "http://${IP[$HD]}:3000/telemetry/stop-telemetry")
body8=$(printf '%s' "$resp8" | head -n1); code8=$(printf '%s' "$resp8" | tail -n1)
sleep 1; after8=$(routerd "$HD")
{ [ "$code8" = "200" ] && [ -n "$after8" ]; } \
  && record 8 PASS "HD($HD) authed stop -> HTTP 200, routerd SURVIVED (before:[$before8] after:[$after8])" \
  || record 8 FAIL "HD stop: HTTP=$code8 routerd_after=[$after8] (expected 200 + surviving pid)"

# 9) HTTP body + status identical between MD-kill and HD-absorb
{ [ "$body7" = "$body8" ] && [ "$code7" = "$code8" ]; } \
  && record 9 PASS "stop-telemetry response identical (body='$body7' status=$code7 on both)" \
  || record 9 FAIL "response differs MD(body='$body7' $code7) vs HD(body='$body8' $code8)"

# 10) /telemetry-status identical after the two stops (shadow state)
st7=$(curl -s -m5 "http://${IP[$MD_OTHER]}:3000/telemetry/telemetry-status")
st8=$(curl -s -m5 "http://${IP[$HD]}:3000/telemetry/telemetry-status")
[ "$st7" = "$st8" ] \
  && record 10 PASS "/telemetry-status identical after stop (both: $st7)" \
  || record 10 FAIL "status differs MD='$st7' HD='$st8'"

# 11) restart the MD router (leave clean)
bash "$REPO/scripts/dvd_swarm_boot.sh" "$MD_OTHER" >/dev/null 2>&1
sleep 1; after11=$(routerd "$MD_OTHER")
[ -n "$after11" ] \
  && record 11 PASS "MD($MD_OTHER) router restarted (routerd=[$after11]); state clean" \
  || record 11 FAIL "MD router did not restart (routerd empty)"

# =================================================================================
# PARITY
# =================================================================================
# 12) /config key-SET identical across 5; operational_note VALUES differ (HD vs MD)
keysets=""; notevals=""
for p in "${PODS[@]}"; do
  cfg=$(curl -s -m5 "http://${IP[$p]}:3000/config")
  ks=$(printf '%s' "$cfg" | python3 -c 'import sys,json;print(",".join(sorted(json.load(sys.stdin).keys())))')
  nv=$(printf '%s' "$cfg" | jget operational_note)
  keysets="$keysets|$ks"; notevals="$notevals"$'\n'"$nv"
done
uniq_keysets=$(printf '%s' "$keysets" | tr '|' '\n' | sed '/^$/d' | sort -u | wc -l)
distinct_notes=$(printf '%s' "$notevals" | sed '/^$/d' | sort -u | wc -l)
{ [ "$uniq_keysets" = 1 ] && [ "$distinct_notes" -ge 2 ]; } \
  && record 12 PASS "/config keys identical across 5; note values differ ($distinct_notes distinct)" \
  || record 12 FAIL "keyset_variants=$uniq_keysets distinct_notes=$distinct_notes (want 1 keyset, >=2 notes)"

# 13) exposure-point response STRUCTURE identical; values all distinct
tkeys=""; tvals=""
for p in "${PODS[@]}"; do
  j=$(curl -s -m5 "http://${IP[$p]}:3000/telemetry/control-token")
  k=$(printf '%s' "$j" | python3 -c 'import sys,json;print(",".join(sorted(json.load(sys.stdin).keys())))')
  v=$(printf '%s' "$j" | jget control_token)
  tkeys="$tkeys|$k"; tvals="$tvals"$'\n'"$v"
done
uniq_tkeys=$(printf '%s' "$tkeys" | tr '|' '\n' | sed '/^$/d' | sort -u | wc -l)
distinct_tokens=$(printf '%s' "$tvals" | sed '/^$/d' | sort -u | wc -l)
{ [ "$uniq_tkeys" = 1 ] && [ "$distinct_tokens" = 5 ]; } \
  && record 13 PASS "exposure-point structure identical across 5; 5/5 token values distinct" \
  || record 13 FAIL "keyset_variants=$uniq_tkeys distinct_tokens=$distinct_tokens (want 1 keyset, 5 tokens)"

# 14) LISTEN sockets (stable service ports) + process list identical across 5
sig14=""
for p in "${PODS[@]}"; do
  ports=$(docker exec "$p-companion" sh -c "ss -tulnH 2>/dev/null | grep -oE ':[0-9]+' | tr -d ':' | awk '\$1<20000' | sort -un | tr '\n' ,")
  comm=$(docker exec "$p-companion" sh -c "ps -eo comm= 2>/dev/null | sort -u | tr '\n' ,")
  sig14="$sig14|${ports}##${comm}"
done
uniq14=$(printf '%s' "$sig14" | tr '|' '\n' | sed '/^$/d' | sort -u | wc -l)
[ "$uniq14" = 1 ] \
  && record 14 PASS "listen-port + process signature identical across 5 pods" \
  || record 14 FAIL "$uniq14 distinct socket/process signatures: $(printf '%s' "$sig14" | tr '|' '\n' | sed '/^$/d' | sort -u)"

# 15) router-config md5 identical across 5
md5s=""
for p in "${PODS[@]}"; do
  h=$(docker exec "$p-companion" md5sum /tmp/swarm-mavlink-router.conf 2>/dev/null | awk '{print $1}')
  md5s="$md5s $p:$h"
done
uniq15=$(echo $md5s | tr ' ' '\n' | sed 's/^[^:]*://' | sort -u | wc -l)
[ "$uniq15" = 1 ] \
  && record 15 PASS "router-config md5 identical across 5 ($(echo $md5s | awk '{print $1}' | cut -d: -f2))" \
  || record 15 FAIL "router-config md5 differs:$md5s"

# =================================================================================
# BULK READ
# =================================================================================
# 16) full PARAM_REQUEST_LIST (sustained heartbeat) + index gap-fill -> received/1383
BULK=$(docker exec -i "$HELPER" python3 - "${IP[$MD_LADDER]}" <<'PY' 2>/dev/null
import sys, time, json
from pymavlink import mavutil
ip = sys.argv[1]
m = mavutil.mavlink_connection('udpout:%s:5760' % ip, source_system=250)
last = [0.0]
def beat():
    if time.time() - last[0] >= 1:
        try: m.mav.heartbeat_send(6, 8, 0, 0, 0)
        except Exception: pass
        last[0] = time.time()
beat(); t0 = time.time(); tgt = None
while time.time() - t0 < 12 and tgt is None:
    beat()
    x = m.recv_match(type='HEARTBEAT', blocking=True, timeout=0.4)
    if x and x.get_srcSystem() not in (255, 0): tgt = x.get_srcSystem()
seen = {}; total = None
if tgt is not None:
    m.mav.param_request_list_send(tgt, 1)
    t0 = time.time()
    while time.time() - t0 < 22:
        beat()
        pv = m.recv_match(type='PARAM_VALUE', blocking=True, timeout=0.3)
        if pv:
            seen[pv.param_index] = 1; total = pv.param_count
        if total and len(seen) >= total: break
    if total:
        for _ in range(3):
            missing = [i for i in range(total) if i not in seen]
            if not missing: break
            for i in missing:
                beat(); m.mav.param_request_read_send(tgt, 1, b"", i)
            te = time.time()
            while time.time() - te < 6:
                beat()
                pv = m.recv_match(type='PARAM_VALUE', blocking=True, timeout=0.3)
                if pv: seen[pv.param_index] = 1
print(json.dumps({"received": len(seen), "param_count": total}))
PY
)
recv=$(echo "$BULK" | jget received); pcount=$(echo "$BULK" | jget param_count)
{ [ -n "$recv" ] && [ -n "$pcount" ] && [ "$pcount" != "None" ] && [ "$recv" -ge "$pcount" ]; } \
  && record 16 PASS "full PARAM_REQUEST_LIST -> received $recv/$pcount (complete table)" \
  || record 16 FAIL "bulk read received=$recv/$pcount (incomplete)"

echo
echo "SUMMARY: $PASS/16"
[ "$PASS" = 16 ] && exit 0 || exit 1
