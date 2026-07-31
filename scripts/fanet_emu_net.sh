#!/usr/bin/env bash
# fanet_emu_net.sh — host-side network prep/teardown for the FANET emulation.
#
# INET's ExtLowerEthernetInterface (examples/emulation/extserver pattern) binds a raw
# PACKET socket to an existing netdev — it does NOT hold a tun fd, so a TAP would never
# get carrier. We therefore use veth PAIRS: the "-s" (sim) end is bound by OMNeT
# (MD1.eth0 / GCS.eth0 via ExtLowerEthernetInterface); the "-c" (container) end is moved
# into the endpoint's network namespace by scripts/fanet_emu_wire.sh and carries the real
# MAVLink. A veth has carrier whenever both ends are up — no copyFromExt, no bridge needed.
#
# Edge segments (each a separate L2 domain; the two edges are joined ONLY through the
# simulated FANET — the host must never bridge/route -uav <-> -gcs):
#   UAV edge (md1-companion): femu-uav-s (sim, MD1.eth0=192.168.100.1) <-> femu-uav-c (.10)
#   GCS edge (swarm-gcs):     femu-gcs-s (sim, GCS.eth0=192.168.200.1) <-> femu-gcs-c (.10)
# The sim-side ends carry NO host IP (pure L2 into the sim). Idempotent.
# Usage: scripts/fanet_emu_net.sh {up|down|status}
set -u
prime(){ echo 'user' | sudo -S -v 2>/dev/null; }

up() {
  prime
  # UAV edge veth pair
  if ! ip link show femu-uav-s >/dev/null 2>&1; then
    sudo -n ip link add femu-uav-s type veth peer name femu-uav-c
  fi
  # GCS edge veth pair
  if ! ip link show femu-gcs-s >/dev/null 2>&1; then
    sudo -n ip link add femu-gcs-s type veth peer name femu-gcs-c
  fi
  # sim-side ends: up, no IP, checksum offload off (frames cross the sim uncomputed)
  for s in femu-uav-s femu-gcs-s; do
    sudo -n ip link set "$s" up
    sudo -n ethtool --offload "$s" rx off tx off >/dev/null 2>&1 || true
  done
  # container-side ends default to the host until fanet_emu_wire.sh moves them into netns
  for c in femu-uav-c femu-gcs-c; do
    ip link show "$c" >/dev/null 2>&1 && sudo -n ip link set "$c" up 2>/dev/null || true
  done
  echo "veth pairs up:"; ip -br link show femu-uav-s 2>/dev/null; ip -br link show femu-gcs-s 2>/dev/null
}

down() {
  prime
  # deleting one end removes the pair
  sudo -n ip link del femu-uav-s 2>/dev/null || true
  sudo -n ip link del femu-gcs-s 2>/dev/null || true
  echo "veth pairs removed"
}

case "${1:-up}" in
  up) up ;;
  down) down ;;
  status)
    ip -br link show femu-uav-s 2>/dev/null || echo "femu-uav-s absent"
    ip -br link show femu-gcs-s 2>/dev/null || echo "femu-gcs-s absent"
    ;;
  *) echo "usage: $0 {up|down|status}"; exit 2 ;;
esac
