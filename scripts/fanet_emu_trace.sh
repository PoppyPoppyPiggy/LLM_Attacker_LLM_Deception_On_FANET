#!/usr/bin/env bash
# fanet_emu_trace.sh — atomic fresh run launching the MD1 trace config, then send ONE
# ICMP to MD1.eth0 and dump MD1's ExtLower-socket / dispatcher / IPv4 / ICMP trace to
# locate exactly where the external IPv4 packet is handled or dropped.
set +e
FANET=/home/user/honeydrone/simulators/omnetpp/fanet
TS=$(date +%H%M%S); LOG=/tmp/fanet_trace_${TS}.log
prime(){ echo 'user' | sudo -S -v 2>/dev/null; }
S(){ sudo -n "$@"; }
NS(){ sudo -n ip netns exec "$@"; }

echo "### fresh run"
prime
S pkill -TERM -f 'opp_run.*T3-EMU' 2>/dev/null; sleep 1
pgrep -f 'opp_run.*T3-EMU' >/dev/null && { S pkill -9 -f 'opp_run.*T3-EMU'; sleep 1; }
S ip netns del uavns 2>/dev/null; S ip netns del gcsns 2>/dev/null
S ip link del femu-uav-s 2>/dev/null; S ip link del femu-gcs-s 2>/dev/null
sleep 1
S ip link add femu-uav-s type veth peer name femu-uav-c
S ip link add femu-gcs-s type veth peer name femu-gcs-c
S ip link set femu-uav-s up; S ip link set femu-gcs-s up
S ip netns add uavns; S ip link set femu-uav-c netns uavns
NS uavns ip link set lo up; NS uavns ip link set femu-uav-c up
NS uavns ip addr add 192.168.100.10/24 dev femu-uav-c
NS uavns ip route replace default via 192.168.100.1
S ip netns add gcsns; S ip link set femu-gcs-c netns gcsns
NS gcsns ip link set lo up; NS gcsns ip link set femu-gcs-c up
NS gcsns ip addr add 192.168.200.10/24 dev femu-gcs-c
NS gcsns ip route replace default via 192.168.200.1
OFF="rx off tx off tso off gso off gro off lro off"
S ethtool -K femu-uav-s $OFF 2>/dev/null; S ethtool -K femu-gcs-s $OFF 2>/dev/null
NS uavns ethtool -K femu-uav-c $OFF 2>/dev/null; NS gcsns ethtool -K femu-gcs-c $OFF 2>/dev/null

echo "### launch trace sim (log=$LOG)"
cd "$FANET"; source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1; source /home/user/inet4.5/setenv >/dev/null 2>&1
nohup opp_run -l /home/user/inet4.5/src/libINET.so -n ned:/home/user/inet4.5/src \
  -u Cmdenv -c T3-EMU-TRACE -r 0 omnetpp.ini emulation.ini /tmp/trace.ini > "$LOG" 2>&1 < /dev/null &
disown; sleep 4
echo "  alive=$(pgrep -c opp_run) err=$(grep -cE '<!> Error' "$LOG")"; grep -iE '<!> Error' "$LOG" | head -1

echo "### one ICMP to MD1.eth0 (192.168.100.1)"
prime
NS uavns ip neigh flush all
wc -l < "$LOG" > /tmp/tpos
NS uavns ping -c 1 -W 1 192.168.100.1 >/dev/null 2>&1
sleep 1.5
START=$(cat /tmp/tpos)
echo "### MD1 trace after the ping (new lines: $(tail -n +$START "$LOG" | wc -l))"
tail -n +$START "$LOG" | grep -vE '^$' | head -60
echo "LOGFILE=$LOG"
