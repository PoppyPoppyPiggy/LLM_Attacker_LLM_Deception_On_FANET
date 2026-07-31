#!/usr/bin/env bash
# fanet_emu_localgate.sh — atomic fresh-run + LOCAL EXTLOWER IPv4 GATE test.
# One invocation: graceful teardown -> fresh veth pairs -> netns -> addresses/routes ->
# disable ALL offloads on all 4 ifaces (+verify) -> launch OMNeT (unique log) -> capture
# the SAME ICMP at sender(femu-uav-c) and host(femu-uav-s) -> Gate A (MD1.eth0) + Gate B
# (MD1.wlan0 local 10.20.0.11). No crcMode/fcsMode changes. No new router/switch/tap/relay.
set +e
FANET=/home/user/honeydrone/simulators/omnetpp/fanet
TS=$(date +%H%M%S)
LOG=/tmp/fanet_sim_${TS}.log
CAPC=/tmp/fanet_capc_${TS}.txt   # sender side (uavns:femu-uav-c)
CAPS=/tmp/fanet_caps_${TS}.txt   # host side (femu-uav-s)
prime(){ echo 'user' | sudo -S -v 2>/dev/null; }
S(){ sudo -n "$@"; }
NS(){ sudo -n ip netns exec "$@"; }
prime

echo "############ 1. FRESH RUN (log=$LOG) ############"
# graceful stop, then SIGKILL only if still alive
S pkill -TERM -f 'opp_run.*T3-EMU' 2>/dev/null; sleep 1
pgrep -f 'opp_run.*T3-EMU' >/dev/null && { S pkill -9 -f 'opp_run.*T3-EMU'; sleep 1; }
S ip netns del uavns 2>/dev/null
S ip netns del gcsns 2>/dev/null
S ip link del femu-uav-s 2>/dev/null
S ip link del femu-gcs-s 2>/dev/null
sleep 1
S ip link add femu-uav-s type veth peer name femu-uav-c
S ip link add femu-gcs-s type veth peer name femu-gcs-c
# PACKET_OTHERHOST fix: give the sim-side veth THE SAME MAC as the sim gateway interface
# (INET assigns deterministic MACs: MD1.eth0=0a:aa:00:00:00:04, GCS.eth0=0a:aa:00:00:00:02).
# Then unicast frames to the gateway are PACKET_HOST at the veth and reach the sim's
# PF_PACKET socket (which is NOT promiscuous). promisc on = belt-and-suspenders.
S ip link set femu-uav-s address 0a:aa:00:00:00:04
S ip link set femu-gcs-s address 0a:aa:00:00:00:02
S ip link set femu-uav-s promisc on
S ip link set femu-gcs-s promisc on
# sim-side ends up in host
S ip link set femu-uav-s up
S ip link set femu-gcs-s up
# container-side ends into netns
S ip netns add uavns
S ip link set femu-uav-c netns uavns
NS uavns ip link set lo up
NS uavns ip link set femu-uav-c up
NS uavns ip addr add 192.168.100.10/24 dev femu-uav-c
NS uavns ip route replace default via 192.168.100.1
S ip netns add gcsns
S ip link set femu-gcs-c netns gcsns
NS gcsns ip link set lo up
NS gcsns ip link set femu-gcs-c up
NS gcsns ip addr add 192.168.200.10/24 dev femu-gcs-c
NS gcsns ip route replace default via 192.168.200.1

echo "############ 2. DISABLE ALL OFFLOADS (4 ifaces) ############"
OFF="rx off tx off tso off gso off gro off lro off"
S ethtool -K femu-uav-s $OFF 2>/dev/null
S ethtool -K femu-gcs-s $OFF 2>/dev/null
NS uavns ethtool -K femu-uav-c $OFF 2>/dev/null
NS gcsns ethtool -K femu-gcs-c $OFF 2>/dev/null
echo "--- femu-uav-s ---";        S ethtool -k femu-uav-s        2>/dev/null | grep -E 'tx-checksumming|tx-checksum-ip-generic|tcp-segmentation-offload|generic-segmentation-offload|generic-receive-offload'
echo "--- uavns:femu-uav-c (SENDER) ---"; NS uavns ethtool -k femu-uav-c 2>/dev/null | grep -E 'tx-checksumming|tx-checksum-ip-generic|tcp-segmentation-offload|generic-segmentation-offload|generic-receive-offload'
echo "--- femu-gcs-s ---";        S ethtool -k femu-gcs-s        2>/dev/null | grep -E 'tx-checksumming|tx-checksum-ip-generic|tcp-segmentation-offload|generic-segmentation-offload|generic-receive-offload'
echo "--- gcsns:femu-gcs-c ---";  NS gcsns ethtool -k femu-gcs-c 2>/dev/null | grep -E 'tx-checksumming|tx-checksum-ip-generic|tcp-segmentation-offload|generic-segmentation-offload|generic-receive-offload'
echo "carrier uav-s=$(cat /sys/class/net/femu-uav-s/carrier) gcs-s=$(cat /sys/class/net/femu-gcs-s/carrier)"

echo "############ 3. LAUNCH OMNeT ############"
cd "$FANET"
source /home/user/omnetpp-6.0.3/setenv >/dev/null 2>&1
source /home/user/inet4.5/setenv >/dev/null 2>&1
nohup opp_run -l /home/user/inet4.5/src/libINET.so -n ned:/home/user/inet4.5/src \
  -u Cmdenv -c T3-EMU-MD1 -r 0 omnetpp.ini emulation.ini > "$LOG" 2>&1 < /dev/null &
disown
sleep 4
echo "  net=$(grep -m1 'Setting up network' "$LOG" | grep -o 'FanetT3[A-Za-z]*') alive=$(pgrep -c opp_run) err=$(grep -cE '<!> Error' "$LOG")"
grep -iE '<!> Error' "$LOG" | head -1

echo "############ 4. CHECKSUM CAPTURE (same ICMP, both ends) ############"
prime
NS uavns ip neigh flush all
S timeout 6 tcpdump -i femu-uav-s -nnvvv -XX icmp > "$CAPS" 2>/dev/null &
NS uavns timeout 6 tcpdump -i femu-uav-c -nnvvv -XX icmp > "$CAPC" 2>/dev/null &
sleep 1
NS uavns ping -c 2 -W 1 192.168.100.1 >/dev/null 2>&1
sleep 2
echo "--- SENDER femu-uav-c: cksum status ---"; grep -iE 'cksum|incorrect|bad' "$CAPC" | head -4
echo "--- HOST   femu-uav-s: cksum status ---"; grep -iE 'cksum|incorrect|bad' "$CAPS" | head -4

echo "############ 5. GATE A: uavns -> MD1.eth0 (192.168.100.1) ############"
prime
NS uavns ping -c 3 -W 1 192.168.100.1 2>&1 | tail -3
echo "############ 5. GATE B: uavns -> MD1.wlan0 local (10.20.0.11) ############"
NS uavns ping -c 3 -W 1 10.20.0.11 2>&1 | tail -3
echo "LOGFILE=$LOG"
