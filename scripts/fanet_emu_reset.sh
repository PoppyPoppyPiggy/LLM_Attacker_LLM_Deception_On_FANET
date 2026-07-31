#!/usr/bin/env bash
# fanet_emu_reset.sh — deterministic bring-up of the FANET emulation host plumbing.
# Tears down any previous state and (re)creates the veth pairs + test namespaces so the
# veths are STABLE before OMNeT binds them (moving a veth end after the sim's packet
# socket binds disturbs reception). After this returns, launch the sim on femu-*-s, then
# probe from uavns/gcsns. With arg "containers", wires the real md1-companion/swarm-gcs
# netns instead of the test namespaces.
#   femu-uav-s (sim, MD1.eth0=.100.1) <-veth-> femu-uav-c -> uavns 192.168.100.10
#   femu-gcs-s (sim, GCS.eth0=.200.1) <-veth-> femu-gcs-c -> gcsns 192.168.200.10
set +e
prime(){ echo 'user' | sudo -S -v 2>/dev/null; }
S(){ sudo -n "$@"; }
prime

echo "## teardown"
S pkill -9 -f 'opp_run.*T3-EMU' 2>/dev/null
sleep 1
S ip netns del uavns 2>/dev/null
S ip netns del gcsns 2>/dev/null
S ip link del femu-uav-s 2>/dev/null
S ip link del femu-gcs-s 2>/dev/null
sleep 1

echo "## veth pairs"
S ip link add femu-uav-s type veth peer name femu-uav-c
S ip link add femu-gcs-s type veth peer name femu-gcs-c
for s in femu-uav-s femu-gcs-s; do S ip link set "$s" up; S ethtool --offload "$s" rx off tx off >/dev/null 2>&1; done

echo "## test namespaces (uavns/gcsns) wired BEFORE sim launch"
# UAV
S ip netns add uavns
S ip link set femu-uav-c netns uavns
S ip netns exec uavns ip link set lo up
S ip netns exec uavns ip link set femu-uav-c up
S ip netns exec uavns ip addr add 192.168.100.10/24 dev femu-uav-c
S ip netns exec uavns ip route replace default via 192.168.100.1
S ip netns exec uavns ethtool --offload femu-uav-c rx off tx off >/dev/null 2>&1
# GCS
S ip netns add gcsns
S ip link set femu-gcs-c netns gcsns
S ip netns exec gcsns ip link set lo up
S ip netns exec gcsns ip link set femu-gcs-c up
S ip netns exec gcsns ip addr add 192.168.200.10/24 dev femu-gcs-c
S ip netns exec gcsns ip route replace default via 192.168.200.1
S ip netns exec gcsns ethtool --offload femu-gcs-c rx off tx off >/dev/null 2>&1

echo "## ready"
echo "  carrier uav-s=$(cat /sys/class/net/femu-uav-s/carrier) gcs-s=$(cat /sys/class/net/femu-gcs-s/carrier)"
echo "  uavns: $(S ip netns exec uavns ip -br addr show femu-uav-c) route=$(S ip netns exec uavns ip route | tr '\n' ' ')"
echo "  gcsns: $(S ip netns exec gcsns ip -br addr show femu-gcs-c)"
