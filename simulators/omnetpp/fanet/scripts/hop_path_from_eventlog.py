#!/usr/bin/env python3
"""N1-1 forwarding evidence — per-node UDP data-packet send counts from an OMNeT++ eventlog.

Maps eventlog module ids -> owning FANET node, then counts UDP data-packet (UdpBasicAppData)
sends per node. A node that originates no app data (a pure relay/leaf) but SENDS UDP data is
FORWARDING it. Run against a MISSION-ONLY eventlog (only F1/F2/F3 flows) to get direct evidence
of which nodes carry mission transit — in particular HD1. Real packet evidence, not inference.

Usage: hop_path_from_eventlog.py <eventlog.elog>
Prints per-node send counts and the HD1 mission-forwarding count; exit 0 always (reporting tool).
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict

NODES = {"GCS", "MD1", "MD2", "MD3", "MD4", "HD1", "ATT"}


def main():
    elog = sys.argv[1]
    parent, name = {}, {}
    mc = re.compile(r"^MC id (\d+) .*?(?: pid (\d+))? n (\S+)")
    for line in open(elog, errors="ignore"):
        if line.startswith("MC "):
            m = mc.match(line)
            if m:
                parent[int(m.group(1))] = int(m.group(2)) if m.group(2) else None
                name[int(m.group(1))] = m.group(3)

    def node_of(mid):
        seen = 0
        while mid is not None and seen < 25:
            if name.get(mid) in NODES:
                return name[mid]
            mid = parent.get(mid); seen += 1
        return None

    cur = None
    e_re = re.compile(r"^E # \d+ t \S+ m (\d+)")
    bs_re = re.compile(r"^BS id \d+ .* n (\S+)")
    dist = defaultdict(int)
    for line in open(elog, errors="ignore"):
        if line.startswith("E # "):
            m = e_re.match(line); cur = int(m.group(1)) if m else None
        elif line.startswith("BS "):
            m = bs_re.match(line)
            if m and m.group(1).startswith("UdpBasicAppData") and cur is not None:
                nd = node_of(cur)
                if nd:
                    dist[nd] += 1
    out = {
        "udp_data_send_counts": dict(dist),
        "hd1_udp_data_sends": dist.get("HD1", 0),
        "note": ("run on a MISSION-ONLY eventlog (F1/F2/F3 only, ATT/HD1 apps disabled): a "
                 "non-zero HD1 count means HD1 forwards some mission data (transient AODV "
                 "discovery/repair via the lower ATT-HD1-MD2 branch); HD1 is NOT a leaf."),
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
